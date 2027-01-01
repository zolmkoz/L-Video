"""Cầu nối giữa cửa sổ chính và trình chỉnh sửa timeline."""

from types import SimpleNamespace

from lovideo import timeline
from lovideo.choices import FIT_MODES, SIZES
from lovideo.config import QUALITY
from lovideo.ffmpeg.compose import fit_filter
from lovideo.ffmpeg.core import base_cmd, h264
from lovideo.ffmpeg.probe import PROBE_OPTS, frame_png, probe


class EditorMixin:
    """Mở trình chỉnh sửa timeline và nhận timeline để xuất."""

    def open_editor(self):
        """Mở (hoặc đưa lên trước) cửa sổ chỉnh sửa timeline."""
        if self.editor is not None and self.editor.winfo_exists():
            self.editor.deiconify()
            self.editor.lift()
            self.root.withdraw()
            return
        tools = SimpleNamespace(
            ffmpeg=self.ffmpeg, probe=probe, probe_opts=PROBE_OPTS, frame=frame_png,
            base_cmd=base_cmd, h264=h264, fit_filter=fit_filter, FIT_MODES=FIT_MODES,
            export=self.export_timeline, ticked=self.box.checked_files)
        self.editor = timeline.TimelineWindow(
            self.root, tools, self.box.checked_files(),
            on_close=self.editor_closed)
        self.root.withdraw()  # đang dựng thì ẩn trang chủ

    def editor_closed(self):
        self.editor = None
        self.root.deiconify()
        self.root.lift()

    def export_timeline(self, clips, shape, side, fit, upper=(), look=None, sound_fx="", output=None):
        """Nhận timeline từ cửa sổ chỉnh sửa và xuất bằng chung hệ thống xử lý của app
        (tiến độ, card đồ hoạ, lịch sử, huỷ). Trả về (ok, thông báo)."""
        if str(self.go.cget("state")) == "disabled":
            return False, "Đang có việc chạy ở cửa sổ chính. Hãy đợi xong rồi xuất."
        files = list(dict.fromkeys(c.path for c in [*clips, *upper]))
        opt = {"kind": "edit", "folder": self.folder.get(), "fmt": "mp4", "size": SIZES[0],
               "start": 0, "length": 5, "q": QUALITY[self.quality.get()],
               "clips": list(clips), "upper": list(upper), "look": look, "sound_fx": sound_fx, "output": output or {"fmt": "mp4"}, "shape": shape, "side": side, "fit": fit}
        self.launch(self.edit_tab, files, opt)
        self.root.deiconify()
        self.root.lift()
        return True, "Đã bắt đầu xuất, theo dõi tiến độ ở cửa sổ chính."
