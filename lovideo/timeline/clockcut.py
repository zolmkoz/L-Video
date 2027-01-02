"""Cắt theo giờ in trên video: khớp giờ một lần cho mỗi file, sau đó gõ lệnh kiểu "8:51:03 đến 08h55p40s"."""

import re
import subprocess
import threading
import tkinter as tk
from datetime import datetime, timedelta

from lovideo.config import NO_WINDOW
from lovideo.timeline.clockocr import OcrClockMixin, load_box
from lovideo.ffmpeg.probe import frame_png
from lovideo.timeline.constants import ACCENT, BG, FONT, FONT_B, MUTED, PANEL2, TEXT
from lovideo.timeline.widgets import flat_button

DAY = 86400
TIME = re.compile(r"(?<![\d.,])([01]?\d|2[0-3])\s*(?:giờ|h|g|:)\s*"
                  r"(?:([0-5]?\d)(?!\d)(?:\s*(?:phút|ph|p|:|'|’)?\s*(?:([0-5]?\d)(?!\d)\s*(?:giây|s|\")?)?)?)?")
SPAN = re.compile(r"(?:lấy|thêm|trong|dài)\s*(\d+)\s*(tiếng|giờ|phút|ph|p|giây|s)(?!\w)")
UNITS = {"tiếng": 3600, "giờ": 3600, "phút": 60, "ph": 60, "p": 60, "giây": 1, "s": 1}


def seconds(m):
    return int(m[1]) * 3600 + int(m[2] or 0) * 60 + int(m[3] or 0)


def clock_text(value):
    value = int(round(value)) % DAY
    return f"{value // 3600:02d}:{value // 60 % 60:02d}:{value % 60:02d}"


STAMP = re.compile(r"(?<!\d)(20\d{12})(?!\d)")


def name_start(path):
    """Giờ bắt đầu ghi trong tên file camera (…_20261215115959_…), hoặc None."""
    for m in STAMP.finditer(path.stem):
        try:
            return datetime.strptime(m[1], "%Y%m%d%H%M%S")
        except ValueError:
            pass
    return None


def out_name(path, first, last):
    """Tên file theo giờ, kèm ngày nếu tên gốc có ghi."""
    start = name_start(path)
    day = "" if start is None else f"{start + timedelta(days=int(first // DAY)):%Y-%m-%d}_"
    a, b = (clock_text(v).replace(":", "h", 1).replace(":", "m") + "s" for v in (first, last))
    return f"{day}{a}-{b}"


def parse_command(text):
    """Trả về (giờ đầu, giờ cuối) tính bằng giây trong ngày; None nếu không hiểu."""
    text = text.lower()
    span = SPAN.search(text)
    if span:
        text = text[:span.start()] + " " + text[span.end():]
    times = [seconds(m) for m in TIME.finditer(text)]
    if span and len(times) == 1:
        return times[0], times[0] + int(span[1]) * UNITS[span[2]]
    if span or len(times) != 2:
        return None
    first, last = times
    return first, last + DAY if last <= first else last  # qua nửa đêm


class ClockMixin(OcrClockMixin):
    range_fast = False

    def open_clock(self):
        win = self.dock()
        win.title("Cắt theo giờ trên video")
        if not hasattr(self, "ocr_boxes"):
            self.ocr_boxes = {}
        start, end, quick, shown = (tk.StringVar(win) for _ in range(4))

        def label(parent, text, **kw):
            widget = tk.Label(parent, text=text, bg=BG, fg=MUTED, font=FONT, anchor="w", justify="left",
                              wraplength=int(330 * self.k), **kw)
            widget.pack(fill="x", padx=12, pady=(6, 2))
            return widget

        def entry(parent, var, action, **pack):
            box = tk.Entry(parent, textvariable=var, bg=PANEL2, fg=TEXT, insertbackground=TEXT, relief="flat",
                           font=FONT_B, width=10)
            box.pack(ipady=4, **pack)
            box.bind("<Return>", lambda e: action())

        def row():
            frame = tk.Frame(win, bg=BG)
            frame.pack(fill="x", padx=12, pady=(2, 0))
            return frame

        def fold(title):
            """Mục thu gọn: bấm tiêu đề để mở / đóng."""
            body = tk.Frame(win, bg=BG)
            head = flat_button(win, "▸ " + title, lambda: toggle())
            head.pack(fill="x", padx=12, pady=(8, 0))

            def toggle():
                opened = bool(body.winfo_manager())
                body.pack_forget() if opened else body.pack(fill="x", after=head)
                head.config(text=("▸ " if opened else "▾ ") + title)

            return body

        def reply(message):
            answer.config(text=message)

        def cut():
            text = quick.get().strip()
            if not text:
                first, last = start.get().strip(), end.get().strip()
                text = f"{first} {last}" if last.startswith("lấy") else f"{first} đến {last}"
            for shot in shots:
                shot.config(image="", text="")
            self.cut_by_clock(text, reply, show_ends)

        def show_ends(clip, lo, hi, times):
            for shot, name, t, value in zip(shots, ("Đầu", "Cuối"), (lo, max(hi - 0.1, lo)), times):
                data = frame_png(self.tools.ffmpeg, clip.path, t, int(160 * self.k), int(90 * self.k))
                shot.photo = tk.PhotoImage(master=win, data=data) if data else None
                shot.config(image=shot.photo or "", compound="top",
                            text=f"{name}: {'không đọc được' if value is None else clock_text(value)}")

        def read_now():
            spot = self.clock_spot()
            if not spot:
                return reply("Chưa có video trên V1.")
            clip, at = spot

            def done(value):
                now.config(text="Giờ trên hình: " + ("không đọc được" if value is None else clock_text(value)))
                reply("")

            self.ocr_run(clip, lambda reader: reader.clock(at), done, reply)

        now = tk.Label(win, text="Giờ trên hình: chưa đọc", bg=BG, fg=ACCENT, font=FONT_B, anchor="w")
        now.pack(fill="x", padx=12, pady=(4, 2))
        tools = row()
        for text, action in (("Đọc giờ", read_now), ("Khoanh vùng", lambda: self.ocr_pick(reply)),
                             ("Dừng", self.ocr_cancel)):
            flat_button(tools, text, action, padx=4).pack(side="left", expand=True, fill="x", padx=1)
        span = row()
        for text, var in (("Từ", start), ("Đến", end)):
            tk.Label(span, text=text, bg=BG, fg=MUTED, font=FONT).pack(side="left", padx=(0, 4))
            entry(span, var, cut, side="left", expand=True, fill="x", padx=(0, 8))
        label(win, "Hoặc gõ nhanh, ví dụ: 08:51 lấy 5 phút")
        entry(win, quick, cut, fill="x", padx=12)
        flat_button(win, "Cắt", cut, accent=True).pack(fill="x", padx=12, pady=(8, 0))

        def scan_all():
            spot = self.clock_spot()
            self.ocr_scan(spot[0], reply) if spot else reply("Chưa có video trên V1.")

        flat_button(win, "Quét toàn bộ: tìm giờ bị nhảy / chèn", scan_all).pack(fill="x", padx=12, pady=(6, 0))
        answer = label(win, "")
        ends = row()
        shots = [tk.Label(ends, bg=BG, fg=TEXT, font=FONT) for _ in range(2)]
        for shot in shots:
            shot.pack(side="left", expand=True)

        many = fold("Xuất nhiều đoạn")
        label(many, "Mỗi dòng một khung giờ, mỗi đoạn thành một file.")
        lines = tk.Text(many, height=4, bg=PANEL2, fg=TEXT, insertbackground=TEXT, relief="flat", font=FONT)
        lines.pack(fill="x", padx=12)
        self.range_box = lines
        lines.insert("1.0", self.ranges_text)
        lines.bind("<KeyRelease>", lambda e: self.keep_ranges())
        lines.bind("<<Paste>>", lambda e: self.after(20, self.keep_ranges))
        for text, action in (("Đầu đoạn (I)", self.range_in), ("Cuối đoạn (O)", self.range_out),
                             ("Xem nhanh (ước lượng)", lambda: reply(self.view_range(True)))):
            flat_button(many, text, action).pack(fill="x", padx=12, pady=(4, 0))
        fast = tk.BooleanVar(win, value=False)
        tk.Checkbutton(many, text="Nhanh (không nén, đầu đoạn có thể lệch vài giây)", variable=fast, bg=BG,
                       fg=TEXT, selectcolor=PANEL2, activebackground=BG, activeforeground=TEXT, font=FONT, bd=0,
                       highlightthickness=0, anchor="w",
                       command=lambda: setattr(self, "range_fast", fast.get())).pack(fill="x", padx=12, pady=(4, 0))
        fast.set(self.range_fast)
        flat_button(many, "Xuất từng đoạn", lambda: self.export_ranges(lines.get("1.0", "end"), reply),
                    accent=True).pack(fill="x", padx=12, pady=(6, 0))

        more = fold("Nâng cao: khớp giờ bằng tay")
        label(more, "Chỉ dùng khi đọc sai: gõ giờ đang hiện trên hình.")
        calibrate = lambda: reply(self.calibrate_clock(shown.get()))
        entry(more, shown, calibrate, fill="x", padx=12)
        flat_button(more, "Khớp giờ", calibrate).pack(fill="x", padx=12, pady=(4, 0))

        def clear():
            spot = self.clock_spot()
            if spot:
                self.clocks.pop(spot[0].path, None)
            reply("Đã xoá giờ khớp tay, app sẽ đọc giờ trên hình.")

        flat_button(more, "Xoá giờ đã khớp", clear).pack(fill="x", padx=12, pady=(4, 0))
        spot = self.clock_spot()
        if spot and spot[0].path in self.clocks:
            reply("Video này đang dùng giờ khớp tay (xem mục Nâng cao).")
        elif spot and (spot[0].path in self.ocr_boxes or load_box()):
            read_now()

    def clock_base(self, clip):
        """Giờ trong ngày tại giây 0 của file: ưu tiên giờ người dùng khớp, sau đó tới tên file."""
        if clip.path in self.clocks:
            return self.clocks[clip.path]
        start = name_start(clip.path)
        return None if start is None else start.hour * 3600 + start.minute * 60 + start.second

    def keep_ranges(self):
        if self.range_box is not None and self.range_box.winfo_exists():
            self.ranges_text = self.range_box.get("1.0", "end-1c")
            self.later_redraw()

    def line_span(self, line, clip):
        """(giây đầu, giây cuối) trong file của một dòng giờ; None nếu không hiểu hoặc ngoài file."""
        base, wanted = self.clock_base(clip), parse_command(line)
        if base is None or not wanted:
            return None
        first, last = (v - base for v in wanted)
        if last <= 0:
            first, last = first + DAY, last + DAY
        lo, hi = max(first, 0), min(last, clip.src_dur)
        return (lo, hi) if hi - lo >= 0.1 else None

    def show_source(self, clip, at):
        """Tua tới giây `at` của file gốc, nếu chỗ đó còn trên V1."""
        for start, c in zip(self.project.starts(), self.project.clips):
            if c.path == clip.path and c.src_in - 0.5 <= at <= c.src_out:
                self.pause()
                self.set_time(start + max(at - c.src_in, 0))
                self.ensure_visible()
                return True
        return False

    def view_range(self, play):
        spot = self.clock_spot()
        line = self.range_box.get("insert linestart", "insert lineend")
        if not spot or not line.strip():
            return ""
        span = self.line_span(line, spot[0])
        if not span or not self.show_source(spot[0], span[0]):
            return "Dòng này không hiểu, ngoài video hoặc đã bị cắt khỏi timeline."
        if play:
            self.after(200, self.toggle_play)
        return ""

    def range_in(self):
        spot = self.clock_spot()
        if not spot or self.clock_base(spot[0]) is None:
            self.status.set("Cần khớp giờ trong bảng Cắt theo giờ trước.")
            return
        self.range_start = (spot[0].path, self.clock_base(spot[0]) + spot[1])
        self.status.set(f"Đầu đoạn: {clock_text(self.range_start[1])}. Tua tới cuối sự việc rồi bấm O.")

    def range_out(self):
        spot = self.clock_spot()
        start = self.range_start
        if not spot or not start or start[0] != spot[0].path:
            self.status.set("Bấm I ở đầu đoạn trước (cùng một video).")
            return
        end = self.clock_base(spot[0]) + spot[1]
        if round(end) <= round(start[1]):
            self.status.set("Cuối đoạn phải sau đầu đoạn.")
            return
        line = f"{clock_text(start[1])} - {clock_text(end)}"
        self.range_start = None
        self.keep_ranges()
        self.ranges_text = f"{self.ranges_text.rstrip()}\n{line}".lstrip()
        if self.range_box is None or not self.range_box.winfo_exists():
            self.open_clock()
        else:
            self.range_box.delete("1.0", "end")
            self.range_box.insert("1.0", self.ranges_text)
        self.later_redraw()
        self.status.set(f"Đã thêm đoạn {line}.")

    def draw_ranges(self, c, lo, hi):
        """Tô dải xanh trên thước cho các đoạn trong danh sách."""
        if not self.ranges_text:
            return
        spans = {}
        for start, clip in zip(self.project.starts(), self.project.clips):
            if clip.path not in spans:
                spans[clip.path] = [s for s in (self.line_span(x, clip) for x in self.ranges_text.splitlines()) if s]
            for a, b in spans[clip.path]:
                a, b = max(a, clip.src_in), min(b, clip.src_out)
                if b > a:
                    x0, x1 = self.X(start + a - clip.src_in), self.X(start + b - clip.src_in)
                    if x1 >= lo and x0 <= hi:
                        c.create_rectangle(max(x0, lo), (self.RULER - 6) * self.k, min(max(x1, x0 + 2), hi), self.RULER * self.k,
                                           fill=ACCENT, outline="")

    def export_ranges(self, text, reply):
        spot = self.clock_spot()
        if not spot:
            return reply("Chưa có video trên V1.")
        clip = spot[0]
        rows = [(n, parse_command(x)) for n, x in enumerate(text.splitlines(), 1) if x.strip()]
        bad = [str(n) for n, w in rows if not w]
        if bad or not rows:
            return reply(f"Dòng {', '.join(bad)} không hiểu." if bad else "Chưa có dòng nào.")
        wanted = [w for _, w in rows]

        def start(spans):
            jobs = [(lo, hi, out_name(clip.path, first, last))
                    for (lo, hi), (first, last) in zip(spans, wanted) if hi - lo >= 0.1]
            if len(jobs) != len(wanted):
                return reply("Có dòng nằm ngoài video, chưa xuất gì.")
            if "ranges" in self.tasks:
                return reply("Đang xuất rồi, đợi xong hoặc bấm Dừng.")
            stop = self.range_stop = threading.Event()

            def halt():
                stop.set()
                for proc in list(self.procs):
                    if getattr(proc, "ranges", False) and proc.poll() is None:
                        proc.kill()

            self.busy_start("ranges", "Đang xuất từng đoạn", halt)
            threading.Thread(target=self.run_ranges, args=(clip.path, jobs), daemon=True).start()
            reply(f"Đang xuất {len(jobs)} đoạn vào thư mục của video gốc…")

        base = self.clocks.get(clip.path)
        if base is None:
            return self.ocr_spans(clip, wanted, start, reply)
        start([self.clamp_span(base, w, clip) for w in wanted])

    def clamp_span(self, base, wanted, clip):
        """Đổi giờ thành giây trong file theo giờ đã khớp tay."""
        first, last = (v - base for v in wanted)
        if last <= 0:  # file quay qua nửa đêm
            first, last = first + DAY, last + DAY
        return max(first, 0.0), min(last, clip.src_dur)

    def run_ranges(self, path, jobs):
        done = 0
        for lo, hi, name in jobs:
            if self.closing or self.range_stop.is_set():
                break
            target, n = path.with_name(f"{name}.mp4"), 2
            while target.exists():  # không ghi đè file đã có
                target, n = path.with_name(f"{name} ({n}).mp4"), n + 1
            proc = subprocess.Popen(
                [self.tools.ffmpeg, "-v", "error", "-n", *self.tools.probe_opts, "-ss", f"{lo:.3f}", "-i", str(path), "-t", f"{hi - lo:.3f}",
                 "-map", "0:v:0", "-map", "0:a:0?",
                 *(["-c:v", "copy"] if self.range_fast else ["-c:v", "libx264", "-crf", "18", "-preset", "veryfast"]),
                 "-c:a", "aac", str(target)],
                creationflags=NO_WINDOW)
            proc.ranges = True
            self.procs.add(proc)
            ok = proc.wait() == 0
            done += ok
            if not ok:
                target.unlink(missing_ok=True)  # không để lại file dở
            self.procs.discard(proc)
            self.q.put(("busy", ("ranges", done / len(jobs))))
            self.q.put(("motion_step", f"Đã xuất {done}/{len(jobs)} đoạn: {target.name}" if ok else
                        "Dừng hoặc lỗi khi xuất. Kiểm tra dung lượng ổ đĩa rồi thử lại."))
        self.q.put(("busy_end", "ranges"))

    def clock_spot(self):
        """(clip V1 dưới đầu phát, giây trong file gốc) hoặc None."""
        found = self.project.locate(self.t)
        if not found:
            return None
        clip = self.project.clips[found[0]]
        return clip, clip.src_in + found[1]

    def calibrate_clock(self, text):
        spot, m = self.clock_spot(), TIME.search(text.lower())
        if not spot or not m:
            return "Cần có video trên V1 và giờ dạng 08:51:16."
        clip, at = spot
        self.clocks[clip.path] = seconds(m) - at
        first = self.clocks[clip.path]
        return f"Đã khớp. File này từ {clock_text(first)} đến {clock_text(first + clip.src_dur)}."

    def cut_by_clock(self, text, reply, shown=None):
        spot, wanted = self.clock_spot(), parse_command(text)
        if not spot:
            return reply("Chưa có video trên V1.")
        if not wanted:
            return reply("Chưa hiểu lệnh. Cần hai mốc giờ, hoặc một mốc kèm “lấy 5 phút”.")
        clip = spot[0]

        def apply(spans, how="đọc trên hình"):
            lo, hi = spans[0]
            if hi - lo < 0.1 or clip not in self.project.clips:
                return reply("Không cắt được: giờ nằm ngoài video hoặc clip đã bị xoá.")
            self.pause()
            self.project.checkpoint()
            clip.src_in, clip.src_out = lo, hi
            self.t = self.project.starts()[self.project.clips.index(clip)]
            self.changed()
            self.zoom_fit()
            reply(f"Đã cắt theo giờ {how}. Kiểm tra đầu, cuối rồi bấm Xuất…; Ctrl+Z để lấy lại.")
            if shown is None:
                return
            base = self.clocks.get(clip.path)
            if base is not None:
                return shown(clip, lo, hi, [int(base + lo), int(base + hi - 0.1)])
            self.ocr_run(clip, lambda r: [r.clock(lo), r.clock(max(hi - 0.1, lo))],
                         lambda times: shown(clip, lo, hi, times), reply)

        base = self.clocks.get(clip.path)
        if base is None:
            return self.ocr_spans(clip, [wanted], apply, reply)
        apply([self.clamp_span(base, wanted, clip)], "bạn đã khớp")

