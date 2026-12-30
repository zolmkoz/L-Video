"""Cửa sổ xem thử bố cục ghép nhiều camera trước khi xuất (tab Ghép video)."""

import base64
import subprocess
import tempfile
import threading
import tkinter as tk
from tkinter import ttk

from lovideo.config import NO_WINDOW
from lovideo.ffmpeg.grid import grid_extras, grid_still_cmd
from lovideo.ffmpeg.probe import probe


class LayoutPreview(tk.Toplevel):
    """Xem thử một khung hình của kết quả ghép nhiều camera trước khi xuất."""

    W, H = 760, 460

    def __init__(self, app, tab):
        super().__init__(app.root)
        self.app, self.tab, self.photo = app, tab, None
        self.busy, self.dirty = False, False
        self.title("Xem thử bố cục nhiều camera")
        self.transient(app.root)
        self.resizable(False, False)
        body = ttk.Frame(self, padding=10)
        body.pack()
        self.canvas = tk.Canvas(body, width=self.W, height=self.H, bg="#111827",
                                highlightthickness=0)
        self.canvas.pack()
        self.caption = tk.StringVar(value="Đang dựng…")
        ttk.Label(body, textvariable=self.caption, wraplength=self.W).pack(anchor="w", pady=(8, 0))
        row = ttk.Frame(body)
        row.pack(fill="x", pady=(8, 0))
        ttk.Button(row, text="Làm mới theo tuỳ chọn hiện tại", command=self.render).pack(side="left")
        ttk.Button(row, text="Đóng", command=self.destroy).pack(side="right")
        self.render()

    def render(self):
        if self.busy:  # đang dựng, dựng lại sau khi xong
            self.dirty = True
            return
        t = self.tab
        job = (list(t.files), t.layout.get(), t.size.get(), t.shape.get(), t.fitm.get(),
               t.names.get(), t.stamp.get(), t.align.get())
        self.busy, self.dirty = True, False
        self.caption.set("Đang dựng…")
        threading.Thread(target=self.grab, args=job, daemon=True).start()

    def grab(self, files, layout, size, shape, fit, names, stamp, align):
        data, caption = b"", ""
        try:
            infos = [probe(self.app.ffmpeg, f) for f in files]
            for f, info in zip(files, infos):
                if not info["video"]:
                    raise ValueError(f"Không đọc được video: {f.name}")
            at = min(2.0, min(i["dur"] for i in infos) * 0.4)
            with tempfile.TemporaryDirectory() as work:
                x = grid_extras(files, infos, names, stamp, align, work)
                cmd, (w, h) = grid_still_cmd(self.app.ffmpeg, files, infos, layout, size, shape,
                                             fit, at, self.W, self.H, x)
                data = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL,
                                      timeout=60, creationflags=NO_WINDOW).stdout
            caption = f"Khung ra {w}x{h} · {len(files)} camera · hình lấy ở giây {at:.1f}"
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            caption = str(e) or "Không dựng được."
        self.app.events.put(("layout", (self, base64.b64encode(data).decode("ascii"), caption)))

    def show(self, data, caption):
        """Chạy ở luồng chính khi đã dựng xong."""
        self.busy = False
        if not self.winfo_exists():
            return
        self.canvas.delete("all")
        if data:
            self.photo = tk.PhotoImage(data=data)
            self.canvas.create_image(self.W // 2, self.H // 2, image=self.photo)
            self.caption.set(caption)
        else:
            self.caption.set(caption or "Không dựng được khung hình này.")
        if self.dirty:
            self.render()
