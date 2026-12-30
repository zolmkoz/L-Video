"""Khung một chức năng: các ô tuỳ chọn riêng và hàng tuỳ chọn tự xuống dòng."""

import tkinter as tk
from tkinter import messagebox
from tkinter import ttk


class Tab(ttk.Frame):
    """Một chức năng: chỉ chứa mô tả ngắn và các tuỳ chọn riêng. File lấy từ danh sách dùng chung."""

    def __init__(self, app, book, title, kind, hint):
        super().__init__(book)
        book.add(self, text=title)
        self.app, self.kind = app, kind
        self.frozen, self.hidden = None, set()
        short = hint.split(". ")[0].rstrip(".") + "."
        head = ttk.Frame(self)
        head.pack(fill="x")
        self.hint = ttk.Label(head, text=short, style="Hint.TLabel", justify="left", wraplength=560)
        self.hint.pack(side="left", fill="x", expand=True)
        if short != hint:
            ttk.Button(head, text="Chi tiết…",
                       command=lambda: messagebox.showinfo(title.strip(), hint)).pack(side="right")
        self.bind("<Configure>", lambda e: self.hint.config(wraplength=max(260, e.width - 110)))
        self.card = ttk.LabelFrame(self, text="Tuỳ chọn", padding=(10, 6))
        self.card.pack(fill="x", pady=(8, 0))
        self.options = ttk.Frame(self.card)
        self.options.pack(fill="x")
        self.rows = [self.options]

    @property
    def files(self):
        """Các file đang được tick trong danh sách dùng chung, theo thứ tự trong danh sách."""
        return self.app.box.checked_files()

    def set_cell(self, path, column, text):
        self.app.box.set_cell(path, column, text)

    def new_row(self):
        """Mở một hàng tuỳ chọn mới bên dưới; combo() và entry() sau đó đặt vào hàng này."""
        self.options = ttk.Frame(self.card)
        self.options.pack(fill="x", pady=(6, 0))
        self.rows.append(self.options)

    def combo(self, label, values, width=None):
        var = tk.StringVar(value=values[0])
        var.label = ttk.Label(self.options, text=label)
        var.label.pack(side="left")
        box = ttk.Combobox(self.options, textvariable=var, values=values, state="readonly",
                           width=width or max(11, max(len(v) for v in values) + 1))
        box.pack(side="left", padx=(6, 16))
        var.box = box
        return var

    def entry(self, label, value, width=10, gap=16):
        var = tk.StringVar(value=value)
        var.label = ttk.Label(self.options, text=label)
        var.label.pack(side="left")
        box = ttk.Entry(self.options, textvariable=var, width=width)
        box.pack(side="left", padx=(6, gap))
        var.box = box
        return var

    def freeze(self):
        """Ghi nhớ vị trí các ô để ẩn/hiện từng ô mà không làm xô lệch hàng."""
        info = lambda w: {k: v for k, v in w.pack_info().items() if k != "in"}
        self.frozen = [(row, info(row), [(w, info(w)) for w in row.pack_slaves()])
                       for row in self.card.pack_slaves()]
        self.relayout()

    def show_only(self, hidden):
        """Ẩn hẳn các ô (hoặc cả hàng) trong `hidden`, hiện phần còn lại."""
        self.hidden = set(hidden)
        self.relayout()

    def relayout(self):
        if self.frozen is None:
            return
        for row, _, cells in self.frozen:
            row.pack_forget()
            for w, _ in cells:
                w.pack_forget()
        shown = False
        for row, row_info, cells in self.frozen:
            visible = [(w, i) for w, i in cells if w not in self.hidden]
            if row in self.hidden or not visible:
                continue
            row.pack(**row_info)
            for w, i in visible:
                w.pack(**i)
            shown = True
        if shown:  # chức năng không có tuỳ chọn nào thì ẩn luôn khung Tuỳ chọn
            self.card.pack(fill="x", pady=(8, 0))
        else:
            self.card.pack_forget()
