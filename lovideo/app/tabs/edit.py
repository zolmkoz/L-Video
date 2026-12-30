"""Nhóm CHỈNH SỬA: Timeline, Ghép video, Cắt/chia, Rút gọn, Sửa & lọc, Chữ & logo, Che vùng."""

import tkinter as tk
from datetime import datetime
from tkinter import ttk

from lovideo.choices import (
    ADEN, AUDIO_PICK, CUT_MODES, FIT_MODES, FIX, GRID, LEVELS, LOGO_ALPHAS, LOGO_SIZES, MASK_STYLES,
    MERGE_MODES, NAME_MODES, POSITIONS, REPAIR, SENS, SHAPES, SHRINK, SIZES, SPEEDS, TIME_FORMATS,
    TIME_SOURCES, VDEN,
)
from lovideo.ui.tab import Tab


def build_edit_tabs(app, book):
    """Dựng các tab của nhóm CHỈNH SỬA, trả về (timeline, ghép, cắt, rút gọn, sửa, chữ, che)."""
    book.heading("CHỈNH SỬA")
    ed = Tab(app, book, " Timeline ", "edit",
             "Chỉnh sửa kiểu timeline: kéo để cắt, chia, xoá, đổi thứ tự clip rồi xuất thành một "
             "video. Bấm ‘Mở trình chỉnh sửa’; các file đang tick ☑ trong danh sách được đưa vào "
             "timeline sẵn, có thể thêm clip khác trong cửa sổ chỉnh sửa. Phím tắt: S chia, "
             "Q/W cắt đầu/đuôi tới đầu đọc, Del xoá, Ctrl+Z hoàn tác, Space phát/dừng, ← → nhích đầu đọc. "
             "Có file libmpv-2.dll cạnh app thì xem trước phát trực tiếp có tiếng ngay trong cửa sổ.")
    ttk.Button(ed.options, text="Mở trình chỉnh sửa timeline…", command=app.open_editor).pack(
        side="left")
    app.edit_tab = ed
    m = Tab(app, book, " Ghép video ", "merge",
            "Nối tiếp: ghép theo thứ tự từ trên xuống. Nhiều camera: xếp 2–5 camera chạy cùng lúc "
            "trên một màn hình, theo thứ tự trong danh sách; có thể ghi tên camera, hiện giờ quay, căn các "
            "camera theo giờ quay thật (đọc từ tên file) và chọn hoặc trộn tiếng. "
            "Khung ra ‘Tự động’ dựng theo tỉ lệ camera, "
            "‘Lấp ô’ quyết định hình lệch kích thước được phủ kín, làm nền mờ, kéo giãn hay để viền đen. "
            "Bấm ‘Xem thử bố cục’ để xem trước một khung hình.")
    m.mode = m.combo("Kiểu", MERGE_MODES, width=27)
    m.size = m.combo("Độ phân giải", SIZES)
    m.fast = tk.BooleanVar()
    m.fast_box = ttk.Checkbutton(m.options, variable=m.fast, command=app.merge_mode,
                                 text="Ghép nhanh (các file phải cùng thông số)")
    m.fast_box.pack(side="left")
    m.new_row()
    m.layout = m.combo("Bố cục", GRID, width=26)
    m.audio = m.combo("Tiếng", AUDIO_PICK, width=20)
    m.new_row()
    m.shape = m.combo("Khung ra", SHAPES, width=22)
    m.fitm = m.combo("Lấp ô / khung", FIT_MODES, width=22)
    m.view = ttk.Button(m.options, text="Xem thử bố cục…", command=app.preview_layout)
    m.view.pack(side="left")
    m.new_row()
    m.names = m.combo("Ghi tên ô", NAME_MODES, width=16)
    m.stamp, m.align, m.norm = tk.BooleanVar(), tk.BooleanVar(), tk.BooleanVar()
    m.stamp_box = ttk.Checkbutton(m.options, variable=m.stamp, text="Hiện giờ quay")
    m.align_box = ttk.Checkbutton(m.options, variable=m.align, text="Căn theo giờ quay")
    m.norm_box = ttk.Checkbutton(m.options, variable=m.norm, text="Chuẩn hoá âm lượng")
    for box in (m.stamp_box, m.align_box, m.norm_box):
        box.pack(side="left", padx=(0, 14))
    app.merge = m
    m.mode.box.bind("<<ComboboxSelected>>", lambda e: app.merge_mode())
    app.merge_mode()
    c = Tab(app, book, " Cắt / chia ", "cut",
            "Cắt một hay nhiều đoạn, hoặc chia video thành các phần. Thời gian nhập dạng "
            "giây, phút:giây hoặc giờ:phút:giây. Nếu không tick 'Cắt chính xác' thì cắt "
            "rất nhanh và không giảm chất lượng, nhưng điểm cắt có thể lệch vài giây.")
    c.mode = c.combo("Chế độ", CUT_MODES, width=28)
    ttk.Button(c.options, text="Xem trước & chọn điểm cắt…",
               command=app.preview).pack(side="left", padx=(0, 16))
    c.exact = tk.BooleanVar(value=True)
    ttk.Checkbutton(c.options, variable=c.exact,
                    text="Cắt chính xác (chậm hơn)").pack(side="left")
    c.new_row()
    c.start = c.entry("Từ", "0:00")
    c.end = c.entry("Đến", "0:30")
    c.new_row()
    c.ranges = c.entry("Nhiều đoạn", "", width=46)
    ttk.Label(c.options, text="vd: 0:10-0:40; 1:20-2:00").pack(side="left")
    c.new_row()
    c.parts = c.entry("Chia thành", "3", width=5, gap=6)
    ttk.Label(c.options, text="phần bằng nhau").pack(side="left", padx=(0, 24))
    c.new_row()
    c.chunk = c.entry("Mỗi phần dài", "10:00", width=8, gap=6)
    ttk.Label(c.options, text="(10:00 = 10 phút)").pack(side="left")
    app.cut = c
    c.mode.box.bind("<<ComboboxSelected>>", lambda e: app.cut_mode())
    app.cut_mode()
    r = Tab(app, book, "Rút gọn", "shrink",
            "Rút ngắn video camera: tăng tốc (timelapse) hoặc bỏ các đoạn đứng yên. "
            "Video ra không có tiếng.")
    r.mode = r.combo("Kiểu", SHRINK, width=22)
    r.speed = r.combo("Tốc độ", SPEEDS)
    r.speed.set("8x")
    r.sens = r.combo("Độ nhạy", list(SENS))
    r.sens.set("Vừa")
    app.shrink = r
    r.mode.box.bind("<<ComboboxSelected>>", lambda e: app.shrink_mode())
    app.shrink_mode()
    f = Tab(app, book, " Sửa & lọc ", "fix",
            "Sửa file lỗi: cứu file không tua được hoặc phát giật (không cứu được MP4 bị "
            "ngắt điện làm mất phần cuối). Khử nhiễu: giảm hạt trong video tối, tiếng ù, tiếng rè. "
            "Làm sáng: kéo sáng video tối (camera ban đêm). Chống rung: làm êm hình quay cầm tay.")
    f.mode = f.combo("Kiểu", FIX, width=24)
    f.repair = f.combo("Cách sửa", REPAIR)
    f.new_row()
    f.vden = f.combo("Khử nhiễu hình", list(VDEN))
    f.vden.set("Vừa")
    f.aden = f.combo("Khử ồn tiếng", list(ADEN))
    f.aden.set("Vừa")
    f.new_row()
    f.level = f.combo("Mức làm sáng / chống rung", LEVELS)
    f.level.set("Vừa")
    app.fix = f
    f.mode.box.bind("<<ComboboxSelected>>", lambda e: app.fix_mode())
    app.fix_mode()
    mk = Tab(app, book, " Chữ & logo ", "mark",
             "Chèn giờ quay (đọc từ tên file hoặc tự nhập, chạy theo video), chữ tuỳ ý hoặc logo lên video. "
             "Tên file không có giờ quay thì lấy từ giờ sửa file. Tự nhập: giờ bạn gõ là giờ ở "
             "khung hình đầu tiên của video.")
    mk.use_time = tk.BooleanVar(value=True)
    ttk.Checkbutton(mk.options, variable=mk.use_time, text="Hiện giờ quay").pack(
        side="left", padx=(0, 12))
    mk.time_pos = mk.combo("Vị trí", POSITIONS)
    mk.time_pos.set("Dưới trái")
    mk.time_fmt = mk.combo("Dạng", list(TIME_FORMATS))
    mk.time_src = mk.combo("Giờ lấy từ", TIME_SOURCES, width=19)
    mk.new_row()  # hàng tự nhập ngày giờ (chỉ hiện khi chọn "Tự nhập")
    now = datetime.now()
    mk.t_parts = []
    for label, value, width in (("Ngày", now.day, 3), ("/", now.month, 3), ("/", now.year, 5),
                                ("  Giờ", now.hour, 3), (":", now.minute, 3), (":", now.second, 3)):
        mk.t_parts.append(mk.entry(label, f"{value:02d}" if width < 5 else str(value),
                                   width=width, gap=3))
    mk.chain = tk.BooleanVar(value=True)
    ttk.Checkbutton(mk.options, variable=mk.chain,
                    text="Các file nối tiếp nhau").pack(side="left", padx=(14, 0))
    mk.new_row()
    mk.use_text = tk.BooleanVar()
    ttk.Checkbutton(mk.options, variable=mk.use_text, text="Chèn chữ").pack(
        side="left", padx=(0, 6))
    mk.text = mk.entry("", "", width=30)
    mk.text_pos = mk.combo("Vị trí", POSITIONS)
    mk.text_pos.set("Dưới phải")
    mk.new_row()
    mk.use_logo, mk.logo = tk.BooleanVar(), tk.StringVar()
    ttk.Checkbutton(mk.options, variable=mk.use_logo, text="Chèn logo").pack(
        side="left", padx=(0, 6))
    mk.logo_btn = ttk.Button(mk.options, text="Chọn ảnh logo…", command=app.pick_logo)
    mk.logo_btn.pack(side="left")
    mk.logo_label = ttk.Label(mk.options, text="  chưa chọn")
    mk.logo_label.pack(side="left")
    mk.new_row()
    mk.logo_pos = mk.combo("Vị trí logo", POSITIONS)
    mk.logo_pos.set("Trên phải")
    mk.logo_size = mk.combo("Cỡ (so với bề ngang)", LOGO_SIZES)
    mk.logo_size.set("10%")
    mk.logo_alpha = mk.combo("Độ đậm", LOGO_ALPHAS)
    app.mark_tab = mk
    for var in (mk.use_time, mk.use_text, mk.use_logo, mk.time_src):
        var.trace_add("write", lambda *a: app.mark_mode())
    app.mark_mode()
    mz = Tab(app, book, " Che vùng ", "mask",
             "Che biển số, khuôn mặt… bằng cách khoanh vùng trên một khung hình. Vùng được che "
             "suốt cả video, hợp với camera đặt cố định. Các file trong danh sách dùng chung "
             "các vùng đã khoanh.")
    mz.style = mz.combo("Kiểu che", MASK_STYLES)
    mz.regions, mz.count = [], tk.StringVar(value="Chưa chọn vùng nào")
    ttk.Button(mz.options, text="Chọn vùng che…", command=app.pick_regions).pack(
        side="left", padx=(0, 12))
    ttk.Label(mz.options, textvariable=mz.count).pack(side="left")
    app.mask = mz
    return ed, m, c, r, f, mk, mz
