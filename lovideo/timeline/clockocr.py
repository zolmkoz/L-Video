"""Cắt theo giờ đọc trực tiếp trên hình (OCR), không suy ra từ độ dài video.

Người dùng khoanh vùng đồng hồ một lần; app đọc giờ ở từng khung và dò nhị phân tới khung đầu tiên
đạt giờ cần tìm, nên camera rớt hình hay nhảy giờ vẫn cắt đúng."""

import json
import re
import subprocess
import threading
import tkinter as tk
from pathlib import Path

from lovideo.config import NO_WINDOW
from lovideo.ffmpeg.probe import frame_png
from lovideo.paths import search_dirs

MODEL, DAY = "ocr_rec.onnx", 86400
# chữ OSD hay bị đọc ":" thành "/" hoặc làm rơi mất; phần chặn cuối để không bắt nhầm chữ số của ngày
SEP = r"\s*[:：./;,'’|]?\s*"
STRICT = re.compile(r"([0-2]\d)[:：]([0-5]\d)[:：]([0-5]\d)")
CLOCK = re.compile(rf"([0-2]\d){SEP}([0-5]\d){SEP}([0-5]\d)(?!{SEP}\d)")
WHITES = (0, 225, 200)  # đọc hình gốc trước, không ra thì lọc chữ trắng


def parse_clock(text):
    """Giây trong ngày của cụm HH:MM:SS cuối cùng trong chữ đọc được; None nếu không có."""
    # ưu tiên đúng dạng HH:MM:SS (ngày in ngay sau giờ không làm nhiễu); đọc lỏng thì phải còn một dấu ":"
    found = [m for m in STRICT.finditer(text) if int(m[1]) < 24]
    found = found or [m for m in CLOCK.finditer(text) if int(m[1]) < 24 and ":" in m[0]]
    return None if not found else int(found[-1][1]) * 3600 + int(found[-1][2]) * 60 + int(found[-1][3])


def auto_box(reader):
    """Tự tìm vùng đồng hồ ở mép trên rồi mép dưới khung hình đầu. Trả về (x, y, rộng, cao) hoặc None.
    Chỉ nhận chỗ đọc đủ HH:MM:SS để không dính biển số, toạ độ in cùng dòng; nới cửa sổ một chút phải ra cùng giờ."""
    # lượt đầu đọc hình gốc; lượt sau lọc chữ trắng cho nền sáng, nhiều chi tiết
    for white, width, step in [(e, w, st) for e in WHITES[:2] for w, st in ((.25, .1), (.16, .06), (.4, .2))]:
        for y in (0, .02, .04, .06, .08, .10, .90, .94):
            for height in (.045, .065):
                x = 0.0
                while x + width <= 1.001:
                    reader.box = (x, y, width, min(height, 1 - y))
                    if STRICT.search(reader.text(0.0, white)):
                        value = reader.clock(0.0)
                        # đồng hồ thật phải đổi sau vài giây, dòng chữ đứng yên thì không
                        if value is not None and reader.clock(3.0) not in (None, value):
                            # chữ bị cắt mép (nửa dưới số 8 thành số 0) thì nới ra sẽ đọc khác: bỏ.
                            # Cần ít nhất một vùng nới ra cùng giờ và không vùng nào đọc ra giờ khác.
                            box, others = reader.box, []
                            for pad in (.006, .012, .025):
                                top = max(y - pad / 2, 0)
                                reader.box = (max(x - pad, 0), top, width + 2 * pad, box[3] + y - top + pad)
                                others.append(reader.clock(0.0))
                            reader.box = box
                            if value in others and all(v in (None, value) for v in others):
                                return box
                    x += step
    return None


class Reader:
    """Đọc giờ trong một vùng. Mỗi khung chỉ giải mã một lần rồi cắt trong bộ nhớ, nên dò vùng nhanh."""

    def __init__(self, ffmpeg, path, box, model, probe_opts=(), stop=None):
        import numpy as np
        import onnxruntime as ort
        self.np, self.ffmpeg, self.path, self.box = np, ffmpeg, path, box
        self.probe_opts, self.stop, self.frames = list(probe_opts), stop, {}
        self.session = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])
        meta = self.session.get_modelmeta().custom_metadata_map
        self.chars = [""] + meta["character"].splitlines() + [" "]

    def frame(self, t):
        if self.stop is not None and self.stop.is_set():
            raise ValueError("Đã dừng.")
        key = round(t, 3)
        if key not in self.frames:
            proc = subprocess.run(
                [self.ffmpeg, "-v", "error", *self.probe_opts, "-ss", f"{t:.3f}", "-i", str(self.path),
                 "-frames:v", "1", "-f", "image2pipe", "-c:v", "ppm", "-"],
                capture_output=True, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW, timeout=60)
            head = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", proc.stdout)
            if len(self.frames) >= 4:
                self.frames.pop(next(iter(self.frames)))
            self.frames[key] = None if not head else self.np.frombuffer(
                proc.stdout, self.np.uint8, offset=head.end()).reshape(int(head[2]), int(head[1]), 3)
        return self.frames[key]

    def text(self, t, white=0):
        """white > 0: chỉ giữ điểm sáng hơn ngưỡng đó (chữ trắng trên nền nhiều chi tiết)."""
        image, np = self.frame(t), self.np
        if image is None:
            return ""
        x, y, w, h = self.box
        rows, cols = image.shape[:2]
        image = image[int(y * rows):int((y + h) * rows), int(x * cols):int((x + w) * cols)].astype(np.float32)
        if min(image.shape[:2]) < 2:
            return ""
        if white:
            gray = image @ np.array([0.299, 0.587, 0.114], np.float32)
            image = np.repeat(np.where(gray > white, 0, 255)[:, :, None], 3, 2).astype(np.float32)
        # phóng về cao 48 điểm (nội suy song tuyến)
        rows, cols = image.shape[:2]
        ys = np.clip((np.arange(48) + 0.5) * rows / 48 - 0.5, 0, rows - 1)
        wide = max(round(cols * 48 / rows), 8)
        xs = np.clip((np.arange(wide) + 0.5) * cols / wide - 0.5, 0, cols - 1)
        y0, x0 = ys.astype(int), xs.astype(int)
        y1, x1 = np.minimum(y0 + 1, rows - 1), np.minimum(x0 + 1, cols - 1)
        fy, fx = (ys - y0)[:, None, None], (xs - x0)[None, :, None]
        top = image[y0][:, x0] * (1 - fx) + image[y0][:, x1] * fx
        low = image[y1][:, x0] * (1 - fx) + image[y1][:, x1] * fx
        image = top * (1 - fy) + low * fy
        blob = (image[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255 - 0.5) / 0.5
        out = self.session.run(None, {self.session.get_inputs()[0].name: blob})[0][0]
        last, chars = 0, []
        for i in out.argmax(1):
            if i and i != last:
                chars.append(self.chars[i])
            last = i
        return "".join(chars)

    def clock(self, t):
        for white in WHITES:
            value = parse_clock(self.text(t, white))
            if value is not None:
                return value
        return None


def segments(samples, slack=2):
    """samples: [(giây trong file, giờ đọc được)]. Chia thành các đoạn giờ chạy liền mạch.
    Một lần đọc lệch đơn lẻ bị coi là đọc nhầm; phải hai lần liên tiếp khớp nhau mới tính là nhảy giờ."""
    def fits(a, b):
        return abs((b[1] - a[1] + DAY // 2) % DAY - DAY // 2 - (b[0] - a[0])) <= slack

    parts, pending = [], None
    for sample in samples:
        if parts and fits(parts[-1][1], sample):
            parts[-1][1], pending = sample, None
        elif pending and fits(pending, sample):
            parts.append([pending, sample])
            pending = None
        else:
            pending = sample
    return parts


def scan(reader, dur, progress):
    """Đọc giờ mỗi giây bằng một lượt giải mã, trả về [(giây, giờ)]."""
    cmd = [reader.ffmpeg, "-v", "error", *reader.probe_opts, "-i", str(reader.path), "-vf", "fps=1",
           "-f", "image2pipe", "-c:v", "ppm", "-"]
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            creationflags=NO_WINDOW)
    found, n, np = [], 0, reader.np
    try:
        while proc.stdout.readline().strip() == b"P6":
            width, height = map(int, proc.stdout.readline().split())
            proc.stdout.readline()
            data = proc.stdout.read(width * height * 3)
            if len(data) < width * height * 3:
                break
            reader.frames = {float(n): np.frombuffer(data, np.uint8).reshape(height, width, 3)}
            value = reader.clock(float(n))  # ném lỗi khi người dùng bấm Dừng
            if value is not None:
                found.append((n, value))
            n += 1
            progress(min(n / max(dur, 1), 1.0))
    finally:
        proc.kill()
        proc.stdout.close()
        proc.wait()
    return found


def find_time(read, dur, target):
    """Giây trong file của khung đầu tiên có giờ >= target (giây trong ngày).
    read(t) trả về giờ đọc được hoặc None. File phải ngắn hơn 24 giờ."""
    def near(t, accept):
        for shift in (0, 0.12, -0.12, 0.4, -0.4, 1.1, -1.1):
            at = min(max(t + shift, 0.0), dur)
            value = read(at)
            if value is not None and accept(value):
                return at, value
        raise ValueError(f"Không đọc được giờ quanh giây {t:.1f}. Hãy khoanh sát riêng phần giờ:phút:giây.")

    lo, first = near(0.0, lambda v: True)
    goal = (target - first) % DAY
    hi, last = near(max(dur - 0.5, 0.0), lambda v: True)
    low, high = 0, (last - first) % DAY
    if goal > high:
        if goal > DAY - 2:  # chỉ sớm hơn đầu file một chút
            return 0.0
        raise ValueError("Giờ cần cắt nằm ngoài video.")
    if goal == 0:
        return 0.0
    while hi - lo > 0.05:
        mid = (lo + hi) / 2
        # giá trị ngoài khoảng đã biết là đọc nhầm nên bỏ qua
        at, value = near(mid, lambda v: low <= (v - first) % DAY <= high)
        passed = (value - first) % DAY
        if passed >= goal:
            if at >= hi:
                break
            hi, high = at, passed
        else:
            if at <= lo:
                break
            lo, low = at, passed
    return hi


SAVED = Path.home() / ".lo_video_ocr.json"  # vùng giờ dùng gần nhất


def find_model():
    return next((d / MODEL for d in search_dirs() if (d / MODEL).is_file()), None)


def load_box():
    try:
        box = tuple(float(v) for v in json.loads(SAVED.read_text(encoding="utf-8")))
        return box if len(box) == 4 else None
    except (OSError, ValueError, TypeError):
        return None


def save_box(box):
    try:
        SAVED.write_text(json.dumps(box), encoding="utf-8")
    except OSError:
        pass


class OcrClockMixin:
    ocr_busy = False
    ocr_stop = None

    def ocr_cancel(self):
        if self.ocr_stop is not None:
            self.ocr_stop.set()

    def ocr_pick(self, reply):
        spot = self.clock_spot()
        if not spot:
            return reply("Chưa có video trên V1.")
        clip, at = spot
        data = frame_png(self.tools.ffmpeg, clip.path, at, 960, 540)
        if not data:
            return reply("Không đọc được khung hình này.")
        top = tk.Toplevel(self)
        top.title("Khoanh sát phần giờ:phút:giây, không cần ngày")
        photo = tk.PhotoImage(master=top, data=data)
        width, height = photo.width(), photo.height()
        canvas = tk.Canvas(top, width=width, height=height, highlightthickness=0, cursor="crosshair")
        canvas.pack()
        canvas.create_image(0, 0, image=photo, anchor="nw")
        canvas.photo, start = photo, []

        def press(e):
            start[:] = [e.x, e.y]

        def drag(e):
            canvas.delete("box")
            canvas.create_rectangle(*start, e.x, e.y, outline="#facc15", width=2, tags="box")

        def release(e):
            x0, x1 = sorted((start[0], min(max(e.x, 0), width)))
            y0, y1 = sorted((start[1], min(max(e.y, 0), height)))
            if x1 - x0 < 20 or y1 - y0 < 8:
                return
            self.ocr_boxes[clip.path] = (x0 / width, y0 / height, (x1 - x0) / width, (y1 - y0) / height)
            save_box(self.ocr_boxes[clip.path])
            top.destroy()
            self.ocr_run(clip, lambda r: r.clock(at), lambda v: reply(
                "Không đọc ra giờ, hãy khoanh lại." if v is None else
                f"Đọc được {v // 3600:02d}:{v // 60 % 60:02d}:{v % 60:02d}. Đúng thì gõ lệnh rồi bấm cắt."), reply)

        canvas.bind("<ButtonPress-1>", press)
        canvas.bind("<B1-Motion>", drag)
        canvas.bind("<ButtonRelease-1>", release)

    def ocr_run(self, clip, work, done, reply):
        """Chạy work(reader) ở luồng riêng, xong thì gọi done(kết quả) ở luồng giao diện."""
        model, box = find_model(), self.ocr_boxes.get(clip.path)
        if model is None:
            return reply("Thiếu ocr_rec.onnx: chép file vào thư mục assets rồi build lại.")
        if self.ocr_busy:
            return reply("Đang đọc giờ, đợi một chút.")
        self.ocr_busy, result, stop = True, [], threading.Event()
        self.ocr_stop = stop

        def job():
            try:
                reader = Reader(self.tools.ffmpeg, clip.path, box, model, self.tools.probe_opts, stop)
                if box is None:
                    reader.box = load_box()  # thử vùng của lần trước
                    if reader.box is None or reader.clock(0.0) is None:
                        reader.box = auto_box(reader)
                    if reader.box is None:
                        raise ValueError("Không tự tìm được giờ, hãy khoanh vùng giờ.")
                    self.ocr_boxes[clip.path] = reader.box
                    save_box(reader.box)
                result.append((True, work(reader)))
            except Exception as e:  # thiếu thư viện, mô hình lỗi, đọc không ra
                result.append((False, str(e)))

        def poll():
            if self.closing:
                return stop.set()
            if thread.is_alive():
                return self.after(100, poll)
            self.ocr_busy = False
            self.busy_end("ocr")
            ok, value = result[0]
            if stop.is_set():
                return reply("Đã dừng.")
            done(value) if ok else reply(value)

        reply("Đang đọc giờ trên hình…")
        self.busy_start("ocr", "Đang đọc giờ", stop.set)
        thread = threading.Thread(target=job, daemon=True)
        thread.start()
        poll()

    def ocr_scan(self, clip, reply):
        """Quét cả file, báo các chỗ giờ bị nhảy hoặc chèn."""
        def work(reader):
            shown = [None]

            def progress(part):
                if int(part * 100) != shown[0]:
                    shown[0] = int(part * 100)
                    self.q.put(("busy", ("ocr", part)))

            found = scan(reader, clip.src_dur, progress)
            return len(found), segments(found)

        def done(result):
            count, parts = result
            if not parts:
                return reply("Không đọc được giờ. Hãy khoanh lại vùng giờ rồi quét lại.")
            missed = max(int(clip.src_dur) - count, 0)

            def hms(v):
                return f"{v // 3600:02d}:{v // 60 % 60:02d}:{v % 60:02d}"

            rows = [f"{a // 60}:{a % 60:02d}–{b // 60}:{b % 60:02d} trong file: {hms(x)} → {hms(y)}"
                    for (a, x), (b, y) in parts[:12]]
            head = ("✓ Giờ chạy liền mạch." if len(parts) == 1 else
                    f"⚠ Giờ bị nhảy: {len(parts)} đoạn. Xem kỹ các chỗ nối trước khi cắt.")
            note = f"\nKhông đọc được khoảng {missed} giây." if missed > 2 else ""
            reply("\n".join([head, *rows]) + ("\n…" if len(parts) > 12 else "") + note)

        self.ocr_run(clip, work, done, reply)

    def ocr_spans(self, clip, wanted, done, reply):
        """wanted: [(giờ đầu, giờ cuối)] → done([(giây đầu, giây cuối trong file)])."""
        def work(reader):
            end = max(clip.src_dur - 0.1, 0)
            return [tuple(find_time(reader.clock, end, t % DAY) for t in pair) for pair in wanted]

        self.ocr_run(clip, work, done, reply)
