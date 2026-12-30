"""Nhóm CHUYỂN ĐỔI: Âm thanh, Đổi video, Dọc/Ngang, GIF."""

import tkinter as tk
from tkinter import ttk

from lovideo.choices import AUDIO, FITS, ORIENT_PRESETS, ORIENT_SIZES, RATIOS, SIZES, VIDEO
from lovideo.ui.tab import Tab


def build_convert_tabs(app, book):
    """Dựng các tab của nhóm CHUYỂN ĐỔI, trả về (âm thanh, video, dọc/ngang, gif)."""
    book.heading("CHUYỂN ĐỔI")
    a = Tab(app, book, " Âm thanh ", "audio",
            "Đổi định dạng âm thanh, hoặc tách tiếng từ video.")
    a.fmt = a.combo("Đổi sang", list(AUDIO))
    a.norm = tk.BooleanVar()
    ttk.Checkbutton(a.options, variable=a.norm, text="Chuẩn hoá âm lượng").pack(side="left")
    v = Tab(app, book, " Đổi video ", "video", "Đổi định dạng và hạ độ phân giải video.")
    v.fmt = v.combo("Đổi sang", list(VIDEO))
    v.size = v.combo("Độ phân giải", SIZES)
    v.fast, v.norm = tk.BooleanVar(), tk.BooleanVar()
    v.fast_box = ttk.Checkbutton(v.options, variable=v.fast, text="Đổi nhanh (không nén)")
    v.fast_box.pack(side="left")
    v.norm_box = ttk.Checkbutton(v.options, variable=v.norm, text="Chuẩn hoá âm lượng")
    v.norm_box.pack(side="left", padx=(16, 0))
    app.video = v
    v.fast.trace_add("write", lambda *a: app.video_mode())
    app.video_mode()
    o = Tab(app, book, " Dọc/Ngang ", "orient",
            "Đổi khung hình video dọc sang ngang (hoặc ngược lại, hoặc vuông) "
            "để đăng TikTok, YouTube, Facebook…")
    o.preset = o.combo("Mẫu", list(ORIENT_PRESETS))
    o.ratio = o.combo("Chuyển sang", list(RATIOS))
    o.fit = o.combo("Lấp khung", FITS)
    o.side = o.combo("Độ phân giải", ORIENT_SIZES)
    o.preset.box.bind("<<ComboboxSelected>>", lambda e: app.apply_preset(o))
    g = Tab(app, book, " GIF ", "gif", "Cắt một đoạn video thành ảnh GIF.")
    g.start = g.entry("Bắt đầu (giây)", "0")
    g.length = g.entry("Độ dài (giây)", "5")
    g.mb = g.entry("Tối đa (MB, 0 = không giới hạn)", "2", width=5)
    return a, v, o, g
