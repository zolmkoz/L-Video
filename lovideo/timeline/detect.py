"""Nhận dạng người, xe máy, ô tô… bằng YOLOX-tiny (ONNX Runtime, offline).

Chỉ chạy AI trên khung hình có chuyển động, và chỉ tính vật thể nằm đúng chỗ đang động,
nên xe đậu sẵn không bị ghim mốc mỗi khi lá cây lay."""

import subprocess
import threading
import time
import tkinter as tk

from lovideo.config import NO_WINDOW
from lovideo.paths import search_dirs
from lovideo.timeline.constants import BG, FONT, PANEL2, TEXT
from lovideo.timeline.widgets import flat_button

MODEL, SIZE, FPS, GAP = "yolox_tiny.onnx", 416, 2, 5.0
LABELS = {"Người": (0,), "Xe máy": (3,), "Ô tô": (2,), "Xe buýt / tải": (5, 7)}  # mã lớp COCO
MIN_SCORE = 0.45


def find_model():
    return next((d / MODEL for d in search_dirs() if (d / MODEL).is_file()), None)


def open_session(ort, np, model):
    """Trả về (phiên chạy, tên thiết bị). Có DirectML thì thử từng card rồi lấy cái nhanh nhất, kể cả CPU."""
    devices = [("CPU", ["CPUExecutionProvider"])]
    if "DmlExecutionProvider" in ort.get_available_providers():
        devices += [(f"card đồ hoạ {i + 1}", [("DmlExecutionProvider", {"device_id": i}), "CPUExecutionProvider"])
                    for i in range(2)]
    best, blank = None, np.zeros((1, 3, SIZE, SIZE), np.float32)
    for name, providers in devices:
        try:
            options = ort.SessionOptions()
            if name != "CPU":  # DirectML yêu cầu hai thiết lập này
                options.enable_mem_pattern = False
                options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
            session = ort.InferenceSession(str(model), options, providers=providers)
            if name != "CPU" and "DmlExecutionProvider" not in session.get_providers():
                continue
            feed = {session.get_inputs()[0].name: blank}
            session.run(None, feed)  # lần đầu có khởi động, không tính giờ
            start = time.perf_counter()
            for _ in range(3):
                session.run(None, feed)
            spent = time.perf_counter() - start
        except Exception:  # không có card thứ hai hoặc driver lỗi
            if name == "CPU":
                raise
            continue
        if best is None or spent < best[0]:
            best = (spent, session, name)
    return best[1], best[2]


class Detector:
    def __init__(self, model):
        import numpy as np
        import onnxruntime as ort
        self.np = np
        self.session, self.device = open_session(ort, np, model)
        grids, strides = [], []
        for stride in (8, 16, 32):
            n = SIZE // stride
            x, y = np.meshgrid(np.arange(n), np.arange(n))
            grids.append(np.stack((x, y), 2).reshape(-1, 2))
            strides.append(np.full((n * n, 1), stride))
        self.grid, self.stride = np.concatenate(grids), np.concatenate(strides)

    def find(self, frame, wanted):
        """frame: ảnh BGR SIZE×SIZE. Trả về [(tên, điểm, (x0, y0, x1, y1))] sau khi bỏ khung trùng."""
        np = self.np
        blob = frame.transpose(2, 0, 1)[None].astype(np.float32)
        out = self.session.run(None, {self.session.get_inputs()[0].name: blob})[0][0]
        xy = (out[:, :2] + self.grid) * self.stride
        wh = np.exp(out[:, 2:4]) * self.stride
        boxes = np.concatenate((xy - wh / 2, xy + wh / 2), 1)
        found = []
        for name in wanted:
            score = out[:, 4] * out[:, [5 + c for c in LABELS[name]]].max(1)
            order = [i for i in np.argsort(-score) if score[i] >= MIN_SCORE]
            while order:
                best, rest = order[0], order[1:]
                found.append((name, float(score[best]), tuple(boxes[best])))
                order = [i for i in rest if overlap(boxes[best], boxes[i]) < 0.45]
        return found


def overlap(a, b):
    """Tỉ lệ giao / hợp của hai khung."""
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    inter = max(w, 0) * max(h, 0)
    return inter / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter + 1e-9)


def group(hits, gap=GAP):
    """[(giây, {tên: số lượng})] → [(giây bắt đầu, ghi chú)]; các lần thấy cách nhau <= gap là một sự việc."""
    events, last = [], None
    for t, counts in hits:
        if last is None or t - last > gap:
            events.append((t, {}))
        for name, n in counts.items():
            events[-1][1][name] = max(n, events[-1][1].get(name, 0))
        last = t
    return [(t, ", ".join(f"{k} ×{n}" if n > 1 else k for k, n in c.items())) for t, c in events]


def scan_file(detector, ffmpeg, probe_opts, path, start, dur, wanted, procs, stop, progress=None):
    """Quét một đoạn file, trả về [(giây trong file, ghi chú)]."""
    np = detector.np
    fit = (f"fps={FPS},scale={SIZE}:{SIZE}:force_original_aspect_ratio=decrease,"
           f"pad={SIZE}:{SIZE}:0:0:color=0x727272,format=bgr24")
    cmd = [ffmpeg, "-v", "error", *probe_opts, "-hwaccel", "auto", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(path),
           "-an", "-vf", fit, "-f", "rawvideo", "-"]
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    procs.add(proc)
    hits, previous, n, size = [], None, 0, SIZE * SIZE * 3
    try:
        while not stop.is_set():
            data = proc.stdout.read(size)
            if len(data) < size:
                break
            frame = np.frombuffer(data, np.uint8).reshape(SIZE, SIZE, 3)
            gray = frame.mean(2)
            # khung đầu tiên coi như động hết, để thấy cả người đã đứng sẵn trong hình
            moved = np.ones_like(gray, bool) if previous is None else np.abs(gray - previous) > 25
            previous = gray
            if moved.mean() >= 0.002:
                counts = {}
                for name, _, box in detector.find(frame, wanted):
                    x0, y0, x1, y1 = (int(min(max(v, 0), SIZE)) for v in box)
                    if x1 > x0 and y1 > y0 and moved[y0:y1, x0:x1].mean() >= 0.04:
                        counts[name] = counts.get(name, 0) + 1
                if counts:
                    hits.append((start + n / FPS, counts))
            n += 1
            if progress:
                progress(n / FPS)
    finally:
        if stop.is_set():
            proc.kill()
        proc.stdout.close()
        code = proc.wait()
        procs.discard(proc)
    if not stop.is_set() and (code != 0 or n == 0):
        raise OSError("FFmpeg không đọc được video")
    return group(hits)


class DetectMixin:
    """Cửa sổ Nhận dạng AI; kết quả thành mốc sự việc."""

    detect_stop = None

    def open_detect(self):
        win = self.dock()
        win.title("Nhận dạng AI")
        win.transient(self)
        win.resizable(False, False)
        picks = {}
        for name in LABELS:
            picks[name] = tk.BooleanVar(win, value=True)
            tk.Checkbutton(win, text=name, variable=picks[name], bg=BG, fg=TEXT, selectcolor=PANEL2,
                           activebackground=BG, activeforeground=TEXT, font=FONT, bd=0,
                           highlightthickness=0, anchor="w").pack(fill="x", padx=16, pady=3)
        flat_button(win, "Bắt đầu quét", lambda: self.scan_objects([k for k, v in picks.items() if v.get()]),
                    accent=True).pack(fill="x", padx=16, pady=(10, 4))
        flat_button(win, "Dừng", self.stop_detect).pack(fill="x", padx=16, pady=(0, 12))

    def stop_detect(self):
        if self.detect_stop:
            self.detect_stop.set()

    def scan_objects(self, wanted):
        clips = [*self.project.clips, *self.project.upper]
        if self.motion_busy or not clips or not wanted:
            self.status.set("Đang quét rồi." if self.motion_busy else "Cần có clip và chọn ít nhất một loại.")
            return
        if find_model() is None:
            self.status.set(f"Thiếu {MODEL}: chép file vào thư mục assets rồi build lại.")
            return
        self.motion_busy, self.detect_stop = True, threading.Event()
        spans = [(c.path, c.src_in, c.dur) for c in clips]
        self.busy_start("ai", "Đang nhận dạng AI", self.stop_detect)
        args = (self.project, spans, wanted, self.detect_stop)
        threading.Thread(target=self.run_detect, args=args, daemon=True).start()

    def run_detect(self, project, spans, wanted, stop):
        found, failed = [], 0
        try:
            detector = Detector(find_model())
        except Exception as e:  # thiếu onnxruntime/numpy hoặc mô hình hỏng
            self.q.put(("motion_step", f"Không chạy được AI: {e}. Cài onnxruntime-directml và numpy rồi build lại."))
            self.q.put(("busy_end", "ai"))
            self.motion_busy = False
            return
        total, done = sum(d for _, _, d in spans) or 1.0, 0.0
        shown = [None]
        for n, (path, start, dur) in enumerate(spans, 1):
            if self.closing or stop.is_set():
                break

            def progress(seconds, n=n, path=path, done=done, dur=dur):
                part = min((done + min(seconds, dur)) / total, 1.0)
                self.q.put(("busy", ("ai", part)))
                percent = int(part * 100)
                if percent == shown[0]:
                    return
                shown[0] = percent
                self.q.put(("motion_step", f"AI ({detector.device}) · {n}/{len(spans)}: {path.name}"))

            progress(0)
            try:
                hits = scan_file(detector, self.tools.ffmpeg, self.tools.probe_opts, path, start, dur,
                                 wanted, self.procs, stop, progress)
                found += [(path, t, note) for t, note in hits]
            except Exception:  # một file lỗi không làm dừng cả lượt quét
                failed += 1
            done += dur
        self.q.put(("busy_end", "ai"))
        self.q.put(("motion_done", (project, found, failed)))
