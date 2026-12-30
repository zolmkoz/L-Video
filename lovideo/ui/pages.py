"""Hai kiểu điều hướng chức năng: thanh bên (hiện đại) và hàng tab ngang (cổ điển)."""

import tkinter as tk
from tkinter import ttk


class Pages(ttk.Frame):
    """Thanh chọn chức năng bên trái. Bên phải: danh sách file dùng chung (top) + tuỳ chọn (body)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.side = ttk.Frame(self, style="Side.TFrame", padding=(8, 8))
        self.side.pack(side="left", fill="y")
        right = ttk.Frame(self)
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.body = ttk.Frame(right)  # đóng gói trước: màn nhỏ thì danh sách co lại, tuỳ chọn vẫn hiện
        self.body.pack(side="bottom", fill="x", pady=(10, 0))
        self.top = ttk.Frame(right)
        self.top.pack(fill="both", expand=True)
        self.pages, self.current, self.shown = [], tk.IntVar(value=0), None

    def heading(self, text):
        ttk.Label(self.side, text=text, style="Group.TLabel").pack(anchor="w", padx=8, pady=(8, 1))

    def add(self, widget, text=""):
        self.pages.append(widget)
        ttk.Radiobutton(self.side, text=text.strip(), style="Side.Toolbutton",
                        variable=self.current, value=len(self.pages) - 1,
                        command=self.show).pack(fill="x", pady=1)
        if len(self.pages) == 1:
            self.show()

    def show(self):
        if self.shown is not None:
            self.shown.pack_forget()
        self.shown = self.pages[self.current.get()]
        self.shown.pack(in_=self.body, fill="x")

    def index(self, _which="current"):
        return self.current.get()

    def select(self, which):
        self.current.set(which if isinstance(which, int) else self.pages.index(which))
        self.show()


class TopTabs(ttk.Frame):
    """Giao diện cổ điển: hàng tab ngang phía trên. Dùng như Pages."""

    def __init__(self, parent):
        super().__init__(parent)
        self.strip = ttk.Notebook(self)
        self.strip.pack(fill="x")
        self.body = ttk.Frame(self)
        self.body.pack(side="bottom", fill="x", pady=(8, 0))
        self.top = ttk.Frame(self)
        self.top.pack(fill="both", expand=True, pady=(8, 0))
        self.pages, self.shown = [], None
        self.strip.bind("<<NotebookTabChanged>>", lambda e: self.show())

    def heading(self, text):
        pass

    def add(self, widget, text=""):
        self.pages.append(widget)
        self.strip.add(ttk.Frame(self.strip, height=1), text=text.strip())

    def show(self):
        page = self.pages[self.strip.index("current")]
        if page is not self.shown:
            if self.shown is not None:
                self.shown.pack_forget()
            page.pack(in_=self.body, fill="x")
            self.shown = page

    def index(self, _which="current"):
        return self.strip.index("current")

    def select(self, which):
        self.strip.select(which if isinstance(which, int) else self.pages.index(which))
        self.show()
