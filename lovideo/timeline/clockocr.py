"""Cắt theo giờ đọc trực tiếp trên hình (OCR), không suy ra từ độ dài video.

Người dùng khoanh vùng đồng hồ một lần; app đọc giờ ở từng khung và dò nhị phân tới khung đầu tiên
đạt giờ cần tìm, nên camera rớt hình hay nhảy giờ vẫn cắt đúng."""

import re
import subprocess
import threading
import tkinter as tk

from lovideo.config import NO_WINDOW
from lovideo.ffmpeg.probe import frame_png
from lovideo.paths import search_dirs
from lovideo.timeline.widgets import flat_button

MODEL, DAY = "ocr_rec.onnx", 86400
# chữ OSD hay bị đọc ":" thành "/" hoặc làm rơi mất; phần chặn cuối để không bắt nhầm chữ số của ngày
SEP = r"\s*[:：./;,'’|]?\s*"
STRICT = re.compile(r"([0-2]\d)[:：]([0-5]\d)[:：]([0-5]\d)")
CLOCK = re.compile(rf"([0-2]\d){SEP}([0-5]\d){SEP}([0-5]\d)(?!{SEP}\d)")
# đọc hình gốc trước; không ra thì chỉ giữ điểm gần trắng (chữ trắng trên nền sáng, nhiều chi tiết)
FILTERS = ("", ",format=gray,lut=y='if(gt(val,225),0,255)'", ",format=gray,lut=y='if(gt(val,200),0,255)'")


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
    for extra, width, step in [(e, w, st) for e in FILTERS[:2] for w, st in ((.25, .1), (.16, .06), (.4, .2))]:
        for y in (0, .02, .04, .06, .08, .10, .90, .94):
            for height in (.045, .065):
                x = 0.0
                while x + width <= 1.001:
                    reader.box = (x, y, width, min(height, 1 - y))
                    if STRICT.search(reader.text(0.0, extra)):
                        value = reader.clock(0.0)
                        # đồng hồ thật phải đổi sau vài giây, dòng chữ đứng yên thì không
                        if value is not None and reader.clock(3.0) not in (None, value):
                            # chữ bị cắt mép hay đọc nhầm số: nới ra mà khác thì bỏ
                            box = reader.box
                            reader.box = (max(x - .012, 0), y, width + .024, box[3])
                            if reader.clock(0.0) == value:
                                return box
                            reader.box = box
                    x += step
    return None


class Reader:
    def __init__(self, ffmpeg, path, box, model):
        import numpy as np
        import onnxruntime as ort
        self.np, self.ffmpeg, self.path, self.box = np, ffmpeg, path, box
        self.session = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])
        meta = self.session.get_modelmeta().custom_metadata_map
        self.chars = [""] + meta["character"].splitlines() + [" "]

    def text(self, t, extra=""):
        x, y, w, h = self.box
        proc = subprocess.run(
            [self.ffmpeg, "-v", "error", "-ss", f"{t:.3f}", "-i", str(self.path), "-frames:v", "1",
             "-vf", f"crop=iw*{w:.4f}:ih*{h:.4f}:iw*{x:.4f}:ih*{y:.4f},scale=-2:48{extra}",
             "-f", "image2pipe", "-c:v", "ppm", "-"],
            capture_output=True, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW, timeout=60)
        head = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", proc.stdout)
        if not head:
            return ""
        np = self.np
        image = np.frombuffer(proc.stdout, np.uint8, offset=head.end()).reshape(int(head[2]), int(head[1]), 3)
        blob = (image[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255 - 0.5) / 0.5
        out = self.session.run(None, {self.session.get_inputs()[0].name: blob})[0][0]
        last, chars = 0, []
        for i in out.argmax(1):
            if i and i != last:
                chars.append(self.chars[i])
            last = i
        return "".join(chars)

    def clock(self, t):
        for extra in FILTERS:
            value = parse_clock(self.text(t, extra))
            if value is not None:
                return value
        return None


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


def find_model():
    return next((d / MODEL for d in search_dirs() if (d / MODEL).is_file()), None)


class OcrClockMixin:
    ocr_busy = False

    def ocr_buttons(self, win, command, reply):
        """Hai nút thêm vào bảng Cắt theo giờ."""
        if not hasattr(self, "ocr_boxes"):
            self.ocr_boxes = {}
        flat_button(win, "OCR: khoanh vùng giờ trên hình", lambda: self.ocr_pick(reply)).pack(
            fill="x", padx=12, pady=(10, 0))
        flat_button(win, "OCR: cắt theo giờ đọc được (lệnh ở ô 2)",
                    lambda: self.ocr_cut(command.get(), reply), accent=True).pack(fill="x", padx=12, pady=(6, 0))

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
            return reply("Thiếu ocr_rec.onnx trong assets.")
        if self.ocr_busy:
            return reply("Đang đọc giờ, đợi một chút.")
        self.ocr_busy, result = True, []

        def job():
            try:
                reader = Reader(self.tools.ffmpeg, clip.path, box, model)
                if box is None:
                    reader.box = auto_box(reader)
                    if reader.box is None:
                        raise ValueError("Không tự tìm được giờ, hãy khoanh vùng giờ bằng tay.")
                    self.ocr_boxes[clip.path] = reader.box
                result.append((True, work(reader)))
            except Exception as e:  # thiếu thư viện, mô hình lỗi, đọc không ra
                result.append((False, str(e)))

        def poll():
            if thread.is_alive():
                return self.after(100, poll)
            self.ocr_busy = False
            ok, value = result[0]
            done(value) if ok else reply(value)

        reply("Đang đọc giờ trên hình…")
        thread = threading.Thread(target=job, daemon=True)
        thread.start()
        poll()

    def ocr_cut(self, text, reply):
        from lovideo.timeline.clockcut import parse_command
        spot, wanted = self.clock_spot(), parse_command(text)
        if not spot or not wanted:
            return reply("Cần video trên V1 và lệnh có hai mốc giờ.")
        clip = spot[0]

        def work(reader):
            return tuple(find_time(reader.clock, max(clip.src_dur - 0.1, 0), t % DAY) for t in wanted)

        def done(span):
            lo, hi = span
            if hi - lo < 0.1 or clip not in self.project.clips:
                return reply("Không cắt được: đoạn rỗng hoặc clip đã bị xoá.")
            self.pause()
            self.project.checkpoint()
            clip.src_in, clip.src_out = lo, hi
            self.t = self.project.starts()[self.project.clips.index(clip)]
            self.changed()
            self.zoom_fit()
            reply("Đã cắt theo giờ đọc trên hình. Kiểm tra đầu, cuối rồi bấm Xuất…; Ctrl+Z để lấy lại.")

        self.ocr_run(clip, work, done, reply)
