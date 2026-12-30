"""Dựng toàn bộ các tab của cửa sổ chính, chia theo nhóm trên thanh bên."""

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
