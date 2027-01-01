"""Bảng chức năng nằm ngay trong trình chỉnh sửa (chiếm cột phải), thay cho cửa sổ bật riêng."""

import tkinter as tk

from lovideo.timeline.constants import BG, FONT, FONT_B, MUTED, TEXT


class DockPanel(tk.Frame):
    """Khung nội dung dùng được như Toplevel: các hàm mở bảng cũ giữ nguyên cách xếp widget."""

    def __init__(self, editor):
        self.box = tk.Frame(editor.props, bg=BG)
        head = tk.Frame(self.box, bg=BG)
        head.pack(fill="x", padx=10, pady=(8, 4))
        self.heading = tk.Label(head, bg=BG, fg=TEXT, font=FONT_B, anchor="w")
        self.heading.pack(side="left")
        tk.Button(head, text="✕", command=self.destroy, bg=BG, fg=MUTED, activebackground=BG,
                  activeforeground=TEXT, font=FONT, bd=0, highlightthickness=0).pack(side="right")
        super().__init__(self.box, bg=BG)
        self.pack(fill="both", expand=True)
        self.editor, self.closed = editor, False
        self.box.place(x=0, y=0, relwidth=1, relheight=1)

    def title(self, text):
        self.heading.config(text=text)

    def transient(self, *args):
        pass  # các lệnh riêng của cửa sổ, khung thì không cần

    def resizable(self, *args):
        pass

    def destroy(self):
        if self.closed:
            return
        self.closed = True
        editor, box = self.editor, self.box
        super().destroy()
        box.destroy()
        if editor.panel is self:
            editor.panel = None
            if not editor.closing:
                editor.set_props_width(240)


class DockMixin:
    panel = None

    def dock(self):
        """Mở một bảng mới ở cột phải (đóng bảng đang mở)."""
        if str(self.props) not in map(str, self.hsplit.panes()):
            self.toggle_props()
        if self.panel is not None:
            self.panel.destroy()
        self.set_props_width(380)
        self.panel = DockPanel(self)
        return self.panel

    def set_props_width(self, width):
        if str(self.props) in map(str, self.hsplit.panes()):
            self.hsplit.paneconfigure(self.props, width=int(width * self.k))
