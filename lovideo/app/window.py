"""Cửa sổ chính của Lò Video: ghép các nhóm chức năng lại thành một ứng dụng."""

import queue
import threading
import tkinter as tk
from tkinter import ttk

from lovideo.app.bottom import build_bottom
from lovideo.app.editor import EditorMixin
from lovideo.app.history import HistoryMixin, load_history
from lovideo.app.jobs import JobsMixin
from lovideo.app.prepare import PrepareMixin
from lovideo.app.system import SystemMixin
from lovideo.app.tab_logic import TabLogicMixin
from lovideo.app.tabs.__init__ import build_tabs
from lovideo.app.theme import ThemeMixin
from lovideo.config import APP_NAME, AUTHOR, VERSION, load_settings
from lovideo.paths import resource
from lovideo.ui.filebox import FileBox
from lovideo.ui.home import Home
from lovideo.ui.icons import install as install_icons
from lovideo.ui.pages import Pages
from lovideo.ui.round import install as install_round


class App(ThemeMixin, TabLogicMixin, SystemMixin, EditorMixin, JobsMixin, PrepareMixin, HistoryMixin):
    """Cửa sổ chính của Lò Video. Phần việc được chia theo nhóm trong các mixin: giao diện (theme), logic
    từng tab, hệ thống, trình chỉnh sửa, chạy việc, dựng lệnh và lịch sử."""

    def __init__(self, root, ffmpeg):
        self.root, self.ffmpeg = root, ffmpeg
        self.cancelled, self.events = False, queue.Queue()
        self.active, self.job, self.engine = None, "", "CPU"
        self.procs, self.tmps, self.lock = set(), set(), threading.Lock()
        self.editor = None  # cửa sổ chỉnh sửa timeline đang mở
        self.pct, self.finished, self.njobs, self.began = {}, 0, 1, 0.0
        root.title(APP_NAME)
        k = max(1.0, root.winfo_fpixels("1i") / 96)  # hệ số phóng to của Windows
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        w, h = min(int(1280 * k), sw - 40), min(int(840 * k), sh - 90)
        root.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(0, (sh - h) // 2 - 20)}")
        root.minsize(min(int(800 * k), w), min(int(540 * k), h))
        self.theme()
        self.icon = tk.PhotoImage(width=32, height=32)  # biểu tượng nút phát
        self.icon.put("#2de2e6", to=(0, 0, 32, 32))
        for y in range(8, 25):
            self.icon.put("white", to=(11, y, 24 - abs(y - 16) * 13 // 8, y + 1))
        try:  # ưu tiên logo icon.ico nếu có đi kèm, không thì dùng hình vẽ sẵn
            root.iconbitmap(default=str(resource("icon.ico")))
        except tk.TclError:
            root.iconphoto(True, self.icon)
        self.last_folder = self.last_out = None
        self.history, self.history_window, self.card_names = load_history(), None, {}
        root.protocol("WM_DELETE_WINDOW", self.close)
        main = ttk.Frame(root, padding=10)
        main.pack(fill="both", expand=True)
        bottom = ttk.Frame(main)  # đóng gói trước để nút Bắt đầu luôn hiện, kể cả màn nhỏ
        bottom.pack(side="bottom", fill="x")

        self.book = book = Pages(main)
        book.pack(fill="both", expand=True)
        ttk.Label(book.side, text=f"{APP_NAME} v{VERSION}\n{AUTHOR}", style="Foot.TLabel",
                  justify="left").pack(side="bottom", anchor="w", padx=8)
        self.box = FileBox(self, book.top)  # danh sách file dùng chung cho mọi chức năng
        self.box.pack(fill="both", expand=True)
        build_tabs(self, book)
        settings = load_settings()
        book.select(min(settings["tab"], len(self.tabs) - 1))
        build_bottom(self, bottom, settings)
        self.book, self.home = book, None
        self.home = Home(self, root)
        back = ttk.Button(book.side, text="Trang chủ", command=self.home.show)
        back.pack(fill="x", pady=(0, 4), before=book.side.winfo_children()[0])
        self.home.show()
        install_icons(root)
        install_round(root)
        self.poll()
