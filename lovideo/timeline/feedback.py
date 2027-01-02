"""Chú thích khi rê chuột và thanh tiến độ chung cho các việc chạy lâu."""

import time
import tkinter as tk

from lovideo.timeline.constants import ACCENT, BG, FONT, PANEL2, TEXT
from lovideo.timeline.widgets import flat_button

TIPS = {
    "Chia (S)": "Chia clip tại đầu đọc (S)", "Cắt trái (Q)": "Bỏ phần trước đầu đọc (Q)",
    "Cắt phải (W)": "Bỏ phần sau đầu đọc (W)", "Xoá (Del)": "Xoá clip đang chọn (Del)",
    "↶": "Hoàn tác (Ctrl+Z)", "↷": "Làm lại (Ctrl+Y)", "Ghim (M)": "Ghim mốc tại đầu đọc (M)",
    "Danh sách mốc": "Xem các mốc đã ghim", "snap": "Bật/tắt: mép clip tự dính vào nhau",
    "fit": "Thu phóng để thấy hết timeline", "|◀": "Về đầu", "▶|": "Tới cuối",
    "◀ 0,1": "Lùi 0,1 giây", "0,1 ▶": "Tiến 0,1 giây",
}


def add_tip(widget, text):
    """Hiện chú thích sau khi rê chuột nửa giây."""
    state = {"job": None, "win": None}

    def show():
        state["job"] = None
        win = state["win"] = tk.Toplevel(widget)
        win.wm_overrideredirect(True)
        win.wm_geometry(f"+{widget.winfo_rootx()}+{max(widget.winfo_rooty() - 30, 0)}")
        tk.Label(win, text=text, bg=PANEL2, fg=TEXT, font=FONT, padx=8, pady=3).pack()

    def hide(_=None):
        if state["job"]:
            widget.after_cancel(state["job"])
        if state["win"]:
            state["win"].destroy()
        state.update(job=None, win=None)

    def enter(_):
        hide()
        state["job"] = widget.after(500, show)

    widget.bind("<Enter>", enter, add="+")
    for event in ("<Leave>", "<ButtonPress>", "<Destroy>"):
        widget.bind(event, hide, add="+")


def remaining(began, part, now):
    """Chữ thời gian còn lại; rỗng khi chưa đủ dữ liệu để ước lượng."""
    if part is None or not 0.02 < part < 1:
        return ""
    left = int((now - began) * (1 - part) / part)
    return f" · còn khoảng {left // 60} phút {left % 60:02d} giây" if left >= 60 else f" · còn khoảng {left} giây"


class BusyMixin:
    """Một thanh tiến độ + nút Dừng. Chỉ gọi từ luồng giao diện; luồng nền gửi qua self.q."""

    def build_busy(self, parent):
        self.tasks = {}  # khoá → [tiêu đề, hàm dừng, phần đã xong, giờ bắt đầu]
        # xếp ngay sau dòng trạng thái để không bị phần giữa chiếm hết chỗ
        self.busy_anchor = parent.pack_slaves()[-1]
        self.busy_bar = tk.Frame(parent, bg=BG)
        self.busy_text = tk.Label(self.busy_bar, bg=BG, fg=TEXT, font=FONT, anchor="w")
        self.busy_text.pack(side="left")
        flat_button(self.busy_bar, "Dừng", self.busy_stop).pack(side="right")
        self.busy_line = tk.Canvas(self.busy_bar, height=6, bg=PANEL2, highlightthickness=0)
        self.busy_line.pack(side="left", fill="x", expand=True, padx=10)

    def busy_start(self, key, title, stop):
        self.tasks.pop(key, None)
        self.tasks[key] = [title, stop, None, time.monotonic()]
        self.busy_bar.pack(side="bottom", fill="x", padx=10, after=self.busy_anchor)
        self.busy_draw()

    def busy_update(self, key, part):
        if key in self.tasks:
            self.tasks[key][2] = part
            self.busy_draw()

    def busy_end(self, key):
        self.tasks.pop(key, None)
        self.busy_draw() if self.tasks else self.busy_bar.pack_forget()

    def busy_stop(self):
        if self.tasks:
            next(reversed(self.tasks.values()))[1]()

    def busy_draw(self):
        title, _, part, began = next(reversed(self.tasks.values()))
        percent = "" if part is None else f" {int(part * 100)}%"
        self.busy_text.config(text=title + percent + remaining(began, part, time.monotonic()))
        line = self.busy_line
        line.delete("all")
        if part is not None:
            line.create_rectangle(0, 0, line.winfo_width() * part, 8, fill=ACCENT, outline="")
