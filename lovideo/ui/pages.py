"""Điều hướng chức năng bằng thanh bên."""

import tkinter as tk
from tkinter import ttk


class Pages(ttk.Frame):
    """Thanh chọn chức năng bên trái. Bên phải: danh sách file dùng chung (top) + tuỳ chọn (body)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.side = ttk.Frame(self, style="Side.TFrame", padding=(8, 8))
        self.side.rounded = True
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


