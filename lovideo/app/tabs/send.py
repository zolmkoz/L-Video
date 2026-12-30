"""Nhóm GỬI ĐI: Nén video."""

from lovideo.choices import ZIP_PRESETS
from lovideo.ui.tab import Tab


def build_send_tabs(app, book):
    """Dựng tab của nhóm GỬI ĐI, trả về tab nén."""
    book.heading("GỬI ĐI")
    z = Tab(app, book, " Nén ", "zip",
            "Giảm dung lượng để gửi Zalo, email. Kết quả xấp xỉ số MB đã nhập.")
    z.preset = z.combo("Mẫu", list(ZIP_PRESETS))
    z.mb = z.entry("Dung lượng mong muốn (MB)", "25")
    z.preset.box.bind("<<ComboboxSelected>>", lambda e: app.apply_preset(z))
    return z
