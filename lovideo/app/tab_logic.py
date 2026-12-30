"""Hành vi riêng của từng tab: bật/tắt ô theo kiểu chọn, mẫu có sẵn, xem trước, chọn logo/vùng che."""

from pathlib import Path
from tkinter import filedialog
from tkinter import messagebox

from lovideo.choices import (
    CUT_MODES, FIT_MODES, FIX, MERGE_MODES, ORIENT_PRESETS, SHRINK, TIME_SOURCES, ZIP_PRESETS,
)
from lovideo.ffmpeg.probe import probe
from lovideo.ui.cut_preview import Preview
from lovideo.ui.layout_preview import LayoutPreview
from lovideo.ui.region_picker import RegionPicker


class TabLogicMixin:
    """Logic giao diện của từng tab."""

    def apply_preset(self, tab):
        value = (ORIENT_PRESETS if tab.kind == "orient" else ZIP_PRESETS)[tab.preset.get()]
        if value is None:
            return
        if tab.kind == "orient":
            tab.ratio.set(value[0])
            tab.fit.set(value[1])
            tab.side.set(value[2])
        else:
            tab.mb.set(str(value))

    @staticmethod
    def g(*variables):
        """Các ô (nhãn + hộp) của combo()/entry() để ẩn hoặc hiện cùng nhau."""
        return [w for var in variables for w in (var.label, var.box)]

    def video_mode(self):
        v = self.video
        v.show_only(self.g(v.size) + [v.norm_box] if v.fast.get() else [])

    def mark_mode(self):
        t, hidden = self.mark_tab, []
        if not t.use_time.get():
            hidden += self.g(t.time_pos, t.time_fmt, t.time_src) + [t.rows[1]]
        elif t.time_src.get() != TIME_SOURCES[1]:
            hidden += [t.rows[1]]  # chỉ hiện ô gõ ngày giờ khi chọn "Tự nhập"
        if not t.use_text.get():
            hidden += self.g(t.text, t.text_pos)
        if not t.use_logo.get():
            hidden += [t.logo_btn, t.logo_label] + self.g(t.logo_pos, t.logo_size, t.logo_alpha)
        t.show_only(hidden)

    def shrink_mode(self):
        """Tăng tốc chỉ hiện ô Tốc độ; bỏ đoạn tĩnh chỉ hiện ô Độ nhạy."""
        r = self.shrink
        r.show_only(self.g(r.sens) if r.mode.get() == SHRINK[0] else self.g(r.speed))

    def merge_mode(self):
        m, grid = self.merge, self.merge.mode.get() == MERGE_MODES[1]
        if getattr(m, "was_grid", None) != grid:  # đổi kiểu ghép thì đặt lại cách lấp khung cho hợp
            m.fitm.set(FIT_MODES[0] if grid else FIT_MODES[3])
            m.was_grid = grid
        hidden = []
        if grid:
            hidden += [m.fast_box]
        else:
            hidden += self.g(m.layout, m.audio, m.shape, m.names) + [m.stamp_box, m.align_box, m.view]
            if m.fast.get():
                hidden += self.g(m.size, m.fitm) + [m.norm_box]
        m.show_only(hidden)

    def preview_layout(self):
        m = self.merge
        if not 2 <= len(m.files) <= 5:
            messagebox.showinfo("Xem thử bố cục", "Thêm từ 2 đến 5 video (mỗi camera một file) rồi xem thử.")
            return
        LayoutPreview(self, m)

    def fix_mode(self):
        f, mode = self.fix, self.fix.mode.get()
        hidden = []
        if mode != FIX[0]:
            hidden += self.g(f.repair)
        if mode != FIX[1]:
            hidden += self.g(f.vden, f.aden)
        if mode not in FIX[2:]:
            hidden += self.g(f.level)
        f.show_only(hidden)

    def pick_logo(self):
        chosen = filedialog.askopenfilename(
            title="Chọn ảnh logo", filetypes=[("Ảnh", "*.png *.jpg *.jpeg *.webp *.bmp"),
                                              ("Tất cả", "*.*")])
        if chosen:
            self.mark_tab.logo.set(chosen)
            self.mark_tab.logo_label.config(text="  " + Path(chosen).name)
            self.mark_tab.use_logo.set(True)

    def pick_regions(self):
        t = self.mask
        src = self.box.current()
        if src is None:
            messagebox.showinfo("Thiếu file", "Hãy thêm video vào danh sách (bấm một dòng để chọn video cần xem).")
            return
        try:
            info = probe(self.ffmpeg, src)
        except OSError:
            info = {"video": None, "dur": 0}
        if not info["video"] or not info["dur"]:
            messagebox.showerror("Không xem được", f"Không đọc được video: {src.name}")
            return
        RegionPicker(self, t, src, info["dur"])

    def cut_mode(self, name=None):
        """Chỉ hiện các ô nhập thuộc chế độ cắt đang chọn."""
        c = self.cut
        if name:
            c.mode.set(name)
        active = CUT_MODES.index(c.mode.get())
        c.show_only([row for i, row in enumerate(c.rows[1:5]) if i != active])

    def preview(self):
        c = self.cut
        src = self.box.current()
        if src is None:
            messagebox.showinfo("Thiếu file", "Hãy thêm video vào danh sách (bấm một dòng để chọn video cần xem).")
            return
        try:
            info = probe(self.ffmpeg, src)
        except OSError:
            info = {"video": None, "dur": 0}
        if not info["video"] or not info["dur"]:
            messagebox.showerror("Không xem được", f"Không đọc được video: {src.name}")
            return
        Preview(self, c, src, info["dur"])
