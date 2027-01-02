"""Dựng toàn bộ các tab của cửa sổ chính, chia theo nhóm trên thanh bên."""

from tkinter import ttk

from lovideo.app.tabs.convert import build_convert_tabs
from lovideo.app.tabs.edit import build_edit_tabs
from lovideo.app.tabs.send import build_send_tabs


def build_tabs(app, book):
    """Dựng các tab theo nhóm rồi chốt danh sách app.tabs (đúng thứ tự hiện trên màn hình)."""
    a, v, o, g = build_convert_tabs(app, book)
    ed, m, c, r, f, mk, mz = build_edit_tabs(app, book)
    z = build_send_tabs(app, book)
    app.tabs = [a, v, o, g, ed, m, c, r, f, mk, mz, z]
    for t in app.tabs:
        t.freeze()
    group_camera(app, book, mz)


def group_camera(app, book, mask_tab):
    """Nhóm CAMERA trên thanh bên. Chỉ xếp lại nút, giữ nguyên thứ tự app.tabs để cài đặt cũ vẫn đúng."""
    book.heading("CAMERA")
    ttk.Button(book.side, text="Xem lại & cắt theo giờ", style="Side.Toolbutton",
               command=lambda: open_camera(app)).pack(fill="x", pady=1)
    for button in book.side.winfo_children():
        if isinstance(button, ttk.Radiobutton) and str(button.cget("value")) == str(app.tabs.index(mask_tab)):
            button.pack_forget()
            button.pack(fill="x", pady=1)


def open_camera(app):
    """Mở timeline kèm bảng cắt theo giờ (nhận dạng AI nằm trên thanh công cụ của cửa sổ đó)."""
    app.open_editor()
    app.editor.after(200, app.editor.open_clock)
