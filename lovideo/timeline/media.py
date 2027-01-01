"""Kho file bên trái kiểu trình dựng phim: ảnh thu nhỏ của các file đang có trên timeline."""

import threading
import tkinter as tk
from pathlib import Path

from lovideo import optional

from lovideo.timeline.constants import FONT, MUTED, PANEL, PANEL2, TEXT
from lovideo.timeline.model import fmt
from lovideo.timeline.widgets import flat_button


class MediaMixin:
    def build_media(self, parent):
        box = tk.Frame(parent, bg=PANEL)
        bar = tk.Frame(box, bg=PANEL)
        bar.pack(fill="x", padx=8, pady=8)
        flat_button(bar, "Nhập", self.add_dialog, accent=True).pack(side="left")
        ticked = flat_button(bar, "Thêm file đã tick", self.add_ticked)
        ticked.icon_only = True
        ticked.pack(side="left", padx=6)
        self.media_grid = tk.Frame(box, bg=PANEL)
        self.media_grid.pack(fill="both", expand=True, padx=6)
        self.media_sig, self.media_images = None, []
        return box

    def refresh_media(self):
        clips = {}
        for clip in [*self.project.clips, *self.project.upper]:
            clips.setdefault(clip.path, clip)
        thumbs = {p: None if self.thumbs.is_lazy(p) else self.thumbs.get(p, c.src_in) for p, c in clips.items()}
        sig = tuple((str(p), bool(t)) for p, t in thumbs.items())
        if sig == self.media_sig:
            return
        self.after_idle(self.setup_drop)  # ô mới cũng nhận được file thả vào
        self.media_sig, self.media_images = sig, []
        for child in self.media_grid.winfo_children():
            child.destroy()
        if not clips:
            tk.Label(self.media_grid, text="Chưa có file.\nBấm ‘Nhập’ để thêm.", bg=PANEL, fg=MUTED,
                     font=FONT).pack(pady=30)
        for n, (path, clip) in enumerate(clips.items()):
            name = path.name if len(path.name) <= 17 else path.name[:16] + "…"
            item = tk.Button(self.media_grid, text=f"{name}\n{fmt(clip.src_dur)}", bg=PANEL, fg=TEXT, font=FONT,
                             activebackground=PANEL2, activeforeground=TEXT, relief="flat", bd=0,
                             highlightthickness=0, cursor="hand2", command=lambda p=path: self.pick_media(p))
            item.no_icons = True
            if thumbs[path]:
                image = thumbs[path].zoom(int(max(self.k, 1) + 0.5))
                self.media_images.append(image)
                item.config(image=image, compound="top")
            item.grid(row=n // 2, column=n % 2, sticky="n", padx=2, pady=4)
        for column in (0, 1):
            self.media_grid.columnconfigure(column, weight=1, uniform="m")

    def pick_media(self, path):
        for track in (0, 1, 2):
            for i, (start, clip) in enumerate(zip(self.project.lane_starts(track), self.project.lane(track))):
                if clip.path == path:
                    self.sel, self.sel_track = i, track
                    self.set_time(start)
                    self.ensure_visible()
                    self.update_info()
                    return

    def setup_drop(self):
        if not optional.TkinterDnD:
            return
        grid = self.media_grid
        for widget in (self.tl, self.media, grid, *grid.winfo_children()):
            try:
                widget.drop_target_register(optional.DND_FILES)
                widget.dnd_bind("<<DropEnter>>", self.files_enter)
                widget.dnd_bind("<<DropLeave>>", self.files_leave)
                widget.dnd_bind("<<Drop>>", self.files_drop)
            except (AttributeError, tk.TclError):
                return

    def files_enter(self, event):
        self.file_drag = True
        self.redraw()
        return event.action

    def files_leave(self, event):
        self.file_drag = False
        self.redraw()
        return event.action

    def files_drop(self, event):
        self.file_drag = False
        paths = [p for p in map(Path, self.tk.splitlist(event.data)) if p.is_file()]
        track, start = 0, 0.0
        if str(event.widget) == str(self.tl):
            track = self.track_at(event.y_root - self.tl.winfo_rooty())
            start = max(0.0, self.time_at(self.tl.canvasx(event.x_root - self.tl.winfo_rootx())))
        self.redraw()
        if paths and track:
            items = [(p, None, (track, start, True)) for p in paths]
            threading.Thread(target=self.read_many, args=(items, False), daemon=True).start()
        elif paths:
            self.add_files(paths)
        return event.action
