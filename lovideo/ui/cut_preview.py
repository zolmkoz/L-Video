"""Cửa sổ xem từng khung hình để chọn điểm cắt (tab Cắt / chia)."""

import base64
import subprocess
import threading
import tkinter as tk
from tkinter import messagebox
from tkinter import ttk

from lovideo.choices import CUT_MODES
from lovideo.config import NO_WINDOW
from lovideo.util import fmt_time, to_seconds


class Preview(tk.Toplevel):
    """Xem từng khung hình của video để chọn điểm cắt."""

    W, H = 640, 360

    def __init__(self, app, tab, src, dur):
        super().__init__(app.root)
        self.app, self.tab, self.src, self.dur = app, tab, src, dur
        self.title(f"Xem trước · {src.name}")
        self.transient(app.root)
        self.resizable(False, False)
        self.pos, self.busy, self.dirty = 0.0, False, False
        self.pending, self.photo = None, None
        self.begin = self.guess(tab.start.get(), 0.0)
        self.end = self.guess(tab.end.get(), min(dur, 30.0))
        self.begin_text, self.end_text = tk.StringVar(), tk.StringVar()

        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(body, width=self.W, height=self.H, bg="black",
                                highlightthickness=0)
        self.canvas.pack()
        self.clock = ttk.Label(body, font=("Segoe UI", 12, "bold"))
        self.clock.pack(pady=(8, 0))
        self.scale = ttk.Scale(body, from_=0, to=dur, command=self.slide, takefocus=False)
        self.scale.pack(fill="x", pady=4)
        nudge = ttk.Frame(body)
        nudge.pack()
        for text, step in (("◀◀ 5 giây", -5), ("◀ 1 giây", -1), ("◀ 0,1", -0.1),
                           ("0,1 ▶", 0.1), ("1 giây ▶", 1), ("5 giây ▶▶", 5)):
            ttk.Button(nudge, text=text, width=10,
                       command=lambda s=step: self.go(self.pos + s)).pack(side="left", padx=2)
        ttk.Label(body, text="Mẹo: phím ← → để lùi/tiến 1 giây.").pack(pady=(4, 0))

        for var, text, which in ((self.begin_text, "Đặt làm điểm BẮT ĐẦU", "begin"),
                                 (self.end_text, "Đặt làm điểm KẾT THÚC", "end")):
            row = ttk.Frame(body)
            row.pack(fill="x", pady=(8, 0))
            ttk.Button(row, text=text, width=24,
                       command=lambda w=which: self.set_mark(w)).pack(side="left")
            ttk.Label(row, textvariable=var, width=18).pack(side="left", padx=10)
            ttk.Button(row, text="Đi tới",
                       command=lambda w=which: self.go(getattr(self, w))).pack(side="left")
        self.refresh_marks()

        foot = ttk.Frame(body)
        foot.pack(fill="x", pady=(12, 0))
        ttk.Button(foot, text="➕ Thêm đoạn vào danh sách", command=self.add_span).pack(side="left")
        ttk.Button(foot, text="✔ Dùng cho ô Từ / Đến",
                   command=self.use_fields).pack(side="left", padx=8)
        ttk.Button(foot, text="Đóng", command=self.destroy).pack(side="right")
        self.note = ttk.Label(body, text="")
        self.note.pack(anchor="w", pady=(6, 0))

        self.bind("<Left>", lambda e: self.go(self.pos - 1))
        self.bind("<Right>", lambda e: self.go(self.pos + 1))
        self.focus_set()
        self.go(self.begin)

    def guess(self, text, default):
        try:
            return min(max(to_seconds(text), 0.0), self.dur)
        except ValueError:
            return default

    def go(self, t):
        t = round(min(max(t, 0.0), self.dur), 1)
        self.scale.set(t)
        self.slide(t)

    def slide(self, value):
        self.pos = round(float(value), 1)
        self.clock.config(text=f"{fmt_time(self.pos)} / {fmt_time(self.dur)}")
        if self.pending:
            self.after_cancel(self.pending)
        self.pending = self.after(150, self.request)  # chờ người dùng dừng tay rồi mới lấy hình

    def request(self):
        self.pending = None
        if self.busy:  # đang lấy một khung hình, lấy lại sau khi xong
            self.dirty = True
            return
        self.busy, self.dirty = True, False
        threading.Thread(target=self.grab, args=(self.pos,), daemon=True).start()

    def grab(self, t):
        t = min(t, max(self.dur - 0.1, 0))
        cmd = [self.app.ffmpeg, "-hide_banner", "-v", "error", "-ss", str(t),
               "-i", str(self.src), "-frames:v", "1",
               "-vf", f"scale={self.W}:{self.H}:force_original_aspect_ratio=decrease",
               "-f", "image2pipe", "-vcodec", "png", "-"]
        try:
            data = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL,
                                  timeout=30, creationflags=NO_WINDOW).stdout
        except (OSError, subprocess.TimeoutExpired):
            data = b""
        self.app.events.put(("frame", (self, base64.b64encode(data).decode("ascii"))))

    def show(self, data):
        """Chạy ở luồng chính khi đã có khung hình."""
        self.busy = False
        if not self.winfo_exists():
            return
        self.canvas.delete("all")
        if data:
            self.photo = tk.PhotoImage(data=data)
            self.canvas.create_image(self.W // 2, self.H // 2, image=self.photo)
        else:
            self.canvas.create_text(self.W // 2, self.H // 2, fill="white",
                                    text="Không đọc được khung hình này")
        if self.dirty:
            self.request()

    def refresh_marks(self):
        self.begin_text.set(f"Bắt đầu: {fmt_time(self.begin)}")
        self.end_text.set(f"Kết thúc: {fmt_time(self.end)}")

    def set_mark(self, which):
        setattr(self, which, self.pos)
        self.refresh_marks()

    def valid(self):
        if self.end <= self.begin:
            messagebox.showwarning("Chưa đúng", "Điểm kết thúc phải sau điểm bắt đầu.",
                                   parent=self)
            return False
        return True

    def use_fields(self):
        if self.valid():
            self.tab.start.set(fmt_time(self.begin))
            self.tab.end.set(fmt_time(self.end))
            self.app.cut_mode(CUT_MODES[0])
            self.note.config(text="Đã điền vào ô Từ / Đến.")

    def add_span(self):
        if self.valid():
            piece = f"{fmt_time(self.begin)}-{fmt_time(self.end)}"
            old = self.tab.ranges.get().strip().rstrip(";,")
            self.tab.ranges.set(f"{old}; {piece}" if old else piece)
            self.app.cut_mode(CUT_MODES[1])
            self.note.config(text=f"Đã thêm đoạn {piece}. Chọn tiếp đoạn khác hoặc bấm Đóng.")

    def destroy(self):
        if self.pending:
            self.after_cancel(self.pending)
        super().destroy()
