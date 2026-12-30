"""Cửa sổ khoanh vùng cần che bằng chuột trên một khung hình (tab Che vùng)."""

import threading
import tkinter as tk
from tkinter import ttk

from lovideo.ffmpeg.probe import frame_png
from lovideo.util import fmt_time


class RegionPicker(tk.Toplevel):
    """Khoanh các vùng cần che (biển số, khuôn mặt…) bằng chuột trên một khung hình."""

    W, H = 760, 430

    def __init__(self, app, tab, src, dur):
        super().__init__(app.root)
        self.app, self.tab, self.src, self.dur = app, tab, src, dur
        self.title(f"Chọn vùng che · {src.name}")
        self.transient(app.root)
        self.resizable(False, False)
        self.regions = list(tab.regions)  # (x, y, rộng, cao) theo tỉ lệ 0–1 của khung hình
        self.photo, self.bounds, self.drag, self.busy, self.dirty = None, (0, 0, self.W, self.H), None, False, False
        body = ttk.Frame(self, padding=10)
        body.pack()
        ttk.Label(body, text="Kéo chuột trên hình để khoanh vùng cần che; có thể khoanh nhiều vùng. "
                  "Kéo thanh trượt để chọn khung hình thấy rõ vùng đó.",
                  wraplength=self.W).pack(anchor="w", pady=(0, 6))
        self.canvas = tk.Canvas(body, width=self.W, height=self.H, bg="#111827",
                                highlightthickness=0, cursor="crosshair")
        self.canvas.pack()
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.move)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.clock = ttk.Label(body)
        self.clock.pack(anchor="w", pady=(6, 0))
        self.scale = ttk.Scale(body, from_=0, to=dur, command=self.slide, takefocus=False)
        self.scale.pack(fill="x", pady=4)
        self.scale.bind("<ButtonRelease-1>", lambda e: self.request())
        row = ttk.Frame(body)
        row.pack(fill="x", pady=(6, 0))
        ttk.Button(row, text="Xoá vùng vừa khoanh", command=self.undo).pack(side="left")
        ttk.Button(row, text="Xoá hết", command=self.clear).pack(side="left", padx=8)
        ttk.Button(row, text="Xong", command=self.finish).pack(side="right")
        self.pos = round(dur * 0.1, 1)
        self.scale.set(self.pos)
        self.slide(self.pos)
        self.request()

    def slide(self, value):
        self.pos = round(float(value), 1)
        self.clock.config(text=f"Khung hình ở {fmt_time(self.pos)} / {fmt_time(self.dur)} · "
                               f"đã khoanh {len(self.regions)} vùng")

    def request(self):
        if self.busy:
            self.dirty = True
            return
        self.busy, self.dirty = True, False
        t = min(self.pos, max(self.dur - 0.1, 0))
        threading.Thread(target=lambda: self.app.events.put(
            ("frame", (self, frame_png(self.app.ffmpeg, self.src, t, self.W, self.H)))),
            daemon=True).start()

    def show(self, data):
        """Chạy ở luồng chính khi đã có khung hình."""
        self.busy = False
        if not self.winfo_exists():
            return
        if data:
            self.photo = tk.PhotoImage(data=data)
            iw, ih = self.photo.width(), self.photo.height()
            x0, y0 = (self.W - iw) // 2, (self.H - ih) // 2
            self.bounds = (x0, y0, x0 + iw, y0 + ih)
            self.canvas.delete("frame")
            self.canvas.create_image(self.W // 2, self.H // 2, image=self.photo, tags="frame")
            self.canvas.tag_lower("frame")
            self.redraw()
        if self.dirty:
            self.request()

    def clamp(self, x, y):
        x0, y0, x1, y1 = self.bounds
        return min(max(x, x0), x1), min(max(y, y0), y1)

    def redraw(self):
        x0, y0, x1, y1 = self.bounds
        self.canvas.delete("region")
        for fx, fy, fw, fh in self.regions:
            self.canvas.create_rectangle(
                x0 + fx * (x1 - x0), y0 + fy * (y1 - y0), x0 + (fx + fw) * (x1 - x0),
                y0 + (fy + fh) * (y1 - y0), outline="#ef4444", width=2, fill="#ef4444",
                stipple="gray50", tags="region")
        self.slide(self.pos)

    def press(self, e):
        if self.photo:
            self.drag = self.clamp(e.x, e.y)

    def move(self, e):
        if self.drag:
            x, y = self.clamp(e.x, e.y)
            self.canvas.delete("drag")
            self.canvas.create_rectangle(*self.drag, x, y, outline="#facc15", width=2, tags="drag")

    def release(self, e):
        if not self.drag:
            return
        (ax, ay), (bx, by) = self.drag, self.clamp(e.x, e.y)
        self.drag = None
        self.canvas.delete("drag")
        x0, y0, x1, y1 = self.bounds
        if abs(bx - ax) >= 8 and abs(by - ay) >= 8 and x1 > x0 and y1 > y0:
            left, top = min(ax, bx), min(ay, by)
            self.regions.append(((left - x0) / (x1 - x0), (top - y0) / (y1 - y0),
                                 abs(bx - ax) / (x1 - x0), abs(by - ay) / (y1 - y0)))
            self.redraw()

    def undo(self):
        if self.regions:
            self.regions.pop()
            self.redraw()

    def clear(self):
        self.regions.clear()
        self.redraw()

    def finish(self):
        self.tab.regions[:] = self.regions
        self.tab.count.set(f"Đã chọn {len(self.regions)} vùng" if self.regions
                           else "Chưa chọn vùng nào")
        self.destroy()
