"""Trang chủ: thẻ lớn cho từng chức năng và gợi ý việc nên làm theo file đã thêm."""

import re
import tkinter as tk
from tkinter import ttk

from lovideo import optional
from lovideo.ui.icon_data import PNG

BG, CARD, HOVER, TEXT, MUTED, ACCENT, SOFT = "#0e0e10", "#1a1a1d", "#2a2a2f", "#ececee", "#8b8b92", "#2de2e6", "#26262a"
# (thứ tự tab trong app.tabs, tên, mô tả, icon)
CARDS = [(4, "Timeline", "Cắt ghép nhiều lớp", "clapperboard"), (6, "Cắt / chia", "Lấy đoạn cần thiết", "scissors"),
         (5, "Ghép video", "Nối nhiều file", "combine"), (7, "Rút gọn", "Tua nhanh video dài", "fast-forward"),
         (11, "Nén", "Giảm dung lượng để gửi", "package"), (1, "Đổi video", "Đổi định dạng", "film"),
         (2, "Dọc/Ngang", "Đổi khung hình", "smartphone"), (0, "Âm thanh", "Tách, đổi tiếng", "audio-lines"),
         (8, "Sửa & lọc", "Chỉnh hình, tiếng", "pencil"), (9, "Chữ & logo", "Đóng dấu lên video", "type"),
         (10, "Che vùng", "Làm mờ chỗ riêng tư", "eye-off"), (3, "GIF", "Tạo ảnh động", "image")]


def suggest(infos):
    """Chọn tối đa 3 việc hợp với các file, dựa trên dòng thông tin trong danh sách."""
    videos = [s for s in infos if re.search(r"\d+x\d+", s)]
    sizes = [float(v) * (1024 if u == "GB" else 1) for s in infos for v, u in re.findall(r"([\d.]+) (MB|GB)", s)]
    long = any(re.search(r"\d+:\d\d:\d\d|\b[1-9]\d:\d\d", s) for s in videos)
    picks = []
    if long:
        picks += [(7, "Video dài: rút gọn"), (6, "Video dài: cắt đoạn cần")]
    if any(mb > 25 for mb in sizes):
        picks.append((11, "File nặng: nén để gửi"))
    if len(videos) > 1:
        picks.append((5, f"Ghép {len(videos)} video"))
    if any("(dọc)" in s for s in videos):
        picks.append((2, "Có video dọc: đổi khung"))
    if infos and not videos:
        picks.append((0, "Đổi định dạng âm thanh"))
    if videos:
        picks.append((4, "Mở timeline để dựng"))
    return picks[:3]


class Home(tk.Frame):
    no_icons = True  # thẻ tự đặt icon

    def __init__(self, app, parent):
        super().__init__(parent, bg=BG, padx=18, pady=14)
        self.app, self.seen, self.images = app, None, {}
        head = tk.Frame(self, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="Bạn muốn làm gì?", bg=BG, fg=TEXT, font=("Segoe UI", 18, "bold")).pack(side="left")
        self.button(head, " Thêm file…", "file-plus", app.box.add).pack(side="right", ipadx=8, ipady=4)
        self.status = tk.Label(self, bg=BG, fg=MUTED, anchor="w")
        self.status.pack(fill="x", pady=(4, 6))
        self.tips = tk.Frame(self, bg=BG)
        self.tips.pack(fill="x", pady=(0, 8))
        grid = tk.Frame(self, bg=BG)
        grid.pack(fill="both", expand=True)
        hero = self.button(grid, "  Dự án mới\nMở timeline, cắt ghép nhiều lớp", "clapperboard",
                           lambda: self.open(4), bg=ACCENT, hover="#7af3f5", fg="#00181a", tone="dark")
        hero.config(font=("Segoe UI", 14, "bold"), justify="left")
        hero.grid(row=0, column=0, columnspan=4, sticky="nsew", padx=5, pady=(5, 10))
        for n, (tab, name, about, icon) in enumerate(CARDS[1:]):
            card = self.button(grid, f"{name}\n{about}", icon, lambda t=tab: self.open(t), compound="top")
            card.grid(row=1 + n // 4, column=n % 4, columnspan=2 if n == len(CARDS) - 2 else 1,
                      sticky="nsew", padx=5, pady=5)
        for i in range(4):
            grid.columnconfigure(i, weight=1, uniform="c")
        grid.rowconfigure(0, weight=2)
        for i in (1, 2, 3):
            grid.rowconfigure(i, weight=2, uniform="r")
        if optional.TkinterDnD:  # kéo thả file thẳng vào trang chủ
            for widget in (self, head, grid, *grid.winfo_children()):
                if hasattr(widget, "drop_target_register"):
                    widget.drop_target_register(optional.DND_FILES)
                    widget.dnd_bind("<<Drop>>", app.box.drop)
        self.refresh()

    def button(self, parent, text, icon, command, compound="left", bg=CARD, hover=HOVER, fg=TEXT, tone="light"):
        size = 24 if compound == "top" else 16
        image = self.images[f"{icon}{size}{tone}"] = tk.PhotoImage(master=self, data=PNG[f"{icon}/{tone}/{size}"])
        b = tk.Button(parent, text=text, image=image, compound=compound, command=command, bg=bg, fg=fg, highlightthickness=0,
                      activebackground=hover, activeforeground=fg, relief="flat", bd=0, cursor="hand2", pady=6)
        b.bind("<Enter>", lambda e: b.config(bg=hover))
        b.bind("<Leave>", lambda e: b.config(bg=bg))
        return b

    def open(self, tab):
        self.app.book.select(tab)
        self.place_forget()
        if tab == 4:  # timeline mở thẳng trình chỉnh sửa
            self.app.open_editor()

    def show(self):
        self.place(x=0, y=0, relwidth=1, relheight=1)
        self.lift()

    def refresh(self):
        box = self.app.box
        infos = tuple(str(box.info.get(p, "")) for p in box.files)
        if infos != self.seen:
            self.seen = infos
            for child in self.tips.winfo_children():
                child.destroy()
            self.status.config(text=f"{len(infos)} file đã thêm. Gợi ý:" if infos else
                               "Thêm hoặc kéo thả file vào đây để được gợi ý, hoặc chọn thẳng một chức năng.")
            for tab, text in suggest(infos):
                icon = next(c[3] for c in CARDS if c[0] == tab)
                self.button(self.tips, f" {text}", icon, lambda t=tab: self.open(t), bg=SOFT).pack(
                    side="left", padx=(0, 8), ipadx=8)
        self.app.root.after(500, self.refresh)
