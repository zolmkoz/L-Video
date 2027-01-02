"""Cắt theo giờ in trên video: khớp giờ một lần cho mỗi file, sau đó gõ lệnh kiểu "8:51:03 đến 08h55p40s"."""

import re
import subprocess
import threading
import tkinter as tk
from datetime import datetime, timedelta

from lovideo.config import NO_WINDOW
from lovideo.timeline.clockocr import OcrClockMixin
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
    def open_clock(self):
        win = self.dock()
        win.title("Cắt theo giờ trên video")
        shown, command = tk.StringVar(win), tk.StringVar(win)

        def field(text, var, button, action):
            tk.Label(win, text=text, bg=BG, fg=MUTED, font=FONT, anchor="w", justify="left",
                     wraplength=int(330 * self.k)).pack(fill="x", padx=12, pady=(10, 4))
            entry = tk.Entry(win, textvariable=var, bg=PANEL2, fg=TEXT, insertbackground=TEXT, relief="flat",
                             font=FONT_B)
            entry.pack(fill="x", padx=12, ipady=5)
            entry.bind("<Return>", lambda e: action())
            flat_button(win, button, action, accent=True).pack(fill="x", padx=12, pady=(6, 0))

        field("1. Chỉ dùng khi app đọc giờ sai: tua tới chỗ bất kỳ, gõ đúng giờ đang hiện trên hình (ví dụ 08:51:16)", shown, "Khớp giờ",
              lambda: reply(self.calibrate_clock(shown.get())))
        field("2. Gõ lệnh, ví dụ: cắt từ 8:51:03 đến 08h55p40s · 8h51-8h55 · 08:51 lấy 5 phút", command, "Cắt",
              lambda: self.cut_by_clock(command.get(), reply))
        answer = tk.Label(win, bg=BG, fg=TEXT, font=FONT, anchor="w", justify="left", wraplength=int(330 * self.k))
        answer.pack(fill="x", padx=12, pady=12)

        def reply(message):
            answer.config(text=message)

        self.ocr_buttons(win, reply)
        tk.Label(win, text="3. Xuất nhiều đoạn: mỗi dòng một khung giờ. Mỗi đoạn thành một file đặt tên theo giờ.",
                 bg=BG, fg=MUTED, font=FONT, anchor="w", justify="left",
                 wraplength=int(330 * self.k)).pack(fill="x", padx=12, pady=(4, 4), before=answer)
        lines = tk.Text(win, height=5, bg=PANEL2, fg=TEXT, insertbackground=TEXT, relief="flat", font=FONT)
        lines.pack(fill="x", padx=12, before=answer)
        self.range_box = lines
        lines.insert("1.0", self.ranges_text)
        lines.bind("<KeyRelease>", lambda e: self.keep_ranges())
        lines.bind("<<Paste>>", lambda e: self.after(20, self.keep_ranges))
        lines.bind("<ButtonRelease-1>", lambda e: reply(self.view_range(False)))
        marks = tk.Frame(win, bg=BG)
        marks.pack(fill="x", padx=12, pady=(6, 0), before=answer)
        for text, action in (("Đầu đoạn (I)", self.range_in), ("Cuối đoạn (O)", self.range_out)):
            flat_button(marks, text, action, padx=6).pack(side="left", expand=True, fill="x", padx=1)
        flat_button(win, "▶ Xem đoạn ở dòng đang chọn", lambda: reply(self.view_range(True))).pack(
            fill="x", padx=12, pady=(6, 0), before=answer)
        flat_button(win, "Xuất từng đoạn", lambda: self.export_ranges(lines.get("1.0", "end"), reply),
                    accent=True).pack(fill="x", padx=12, pady=(6, 0), before=answer)
        spot = self.clock_spot()
        if spot and self.clock_base(spot[0]) is not None:
            base = self.clock_base(spot[0])
            shown.set(clock_text(base + spot[1]))
            reply(f"✓ Đã có giờ: file này từ {clock_text(base)} đến {clock_text(base + spot[0].src_dur)}. "
                  "Nếu giờ trên hình khác thì gõ lại ở bước 1.")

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
            if self.closing:
                return
            target, n = path.with_name(f"{name}.mp4"), 2
            while target.exists():  # không ghi đè file đã có
                target, n = path.with_name(f"{name} ({n}).mp4"), n + 1
            proc = subprocess.Popen(
                [self.tools.ffmpeg, "-v", "error", "-n", *self.tools.probe_opts, "-ss", f"{lo:.3f}", "-i", str(path), "-t", f"{hi - lo:.3f}",
                 "-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-c:a", "aac", str(target)],
                creationflags=NO_WINDOW)
            self.procs.add(proc)
            done += proc.wait() == 0
            self.procs.discard(proc)
            self.q.put(("motion_step", f"Đã xuất {done}/{len(jobs)} đoạn: {target.name}"))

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

    def cut_by_clock(self, text, reply):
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

        base = self.clocks.get(clip.path)
        if base is None:
            return self.ocr_spans(clip, [wanted], apply, reply)
        apply([self.clamp_span(base, wanted, clip)], "bạn đã khớp")

