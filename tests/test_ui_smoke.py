"""Kiểm thử giao diện: cửa sổ chính và trình chỉnh sửa timeline (cần màn hình; không có thì tự bỏ qua).

Mỗi test dùng thư mục tạm cho cài đặt, lịch sử và file xuất nên không đụng tới dữ liệu thật của bạn."""
import os
import sys
import tempfile
import time
import tkinter as tk
import subprocess
import unittest
from types import SimpleNamespace
from pathlib import Path
from tkinter import simpledialog, filedialog, messagebox
from unittest import mock

from lovideo.app.window import App
from lovideo.ffmpeg.probe import probe
from lovideo.player import mpv
from lovideo.timeline import merged
from tests.helpers import FFMPEG, media, need_display, need_ffmpeg


def pump(root, seconds):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.02)


def until(root, condition, limit=30):
    end = time.time() + limit
    while time.time() < end:
        root.update()
        if condition():
            return True
        time.sleep(0.03)
    return False


@need_display
@need_ffmpeg
class UiTestCase(unittest.TestCase):
    """Dựng cửa sổ chính một lần cho cả lớp. Lớp con đặt USE_MPV = True để thử đường phát bằng mpv."""
    USE_MPV = False

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        cls.shown = []
        cls.patches = [
            mock.patch("lovideo.config.SETTINGS", tmp / "settings.json"),
            mock.patch("lovideo.app.history.HISTORY", tmp / "history.json"),
            mock.patch("lovideo.timeline.projectio.AUTOSAVE", tmp / "tu_luu.json"),  # không đụng bản tự lưu thật
            mock.patch("lovideo.timeline.clockocr.SAVED", tmp / "ocr.json"),
            mock.patch.object(messagebox, "askyesno", lambda *a, **k: False),
            mock.patch.object(messagebox, "showerror", lambda *a, **k: cls.shown.append(a)),
            mock.patch.object(messagebox, "showinfo", lambda *a, **k: cls.shown.append(a)),
            mock.patch.object(messagebox, "askyesnocancel", lambda *a, **k: False),
        ]
        if not cls.USE_MPV:
            cls.patches.append(mock.patch.dict(os.environ, {"LOV_NO_MPV": "1"}))
        elif sys.platform.startswith("linux"):  # máy chủ không màn hình/không card âm thanh: dùng đầu ra giả
            original = mpv.MpvPlayer.__init__
            cls.patches.append(mock.patch.object(
                mpv.MpvPlayer, "__init__",
                lambda self, wid=None, options=None: original(self, wid, {"vo": "x11", "ao": "null", **(options or {})})))
        for p in cls.patches:
            p.start()
        cls.root = tk.Tk()
        cls.root.geometry("+0+0")
        cls.app = App(cls.root, FFMPEG)
        cls.out = tmp / "out"
        cls.out.mkdir()
        cls.app.folder.set(str(cls.out))
        cls.app.quality.set("Nhỏ gọn")
        cls.app.use_gpu.set(False)
        cls.files = [media()[n] for n in ("red", "blue", "green")]
        cls.app.box.add_files(cls.files)
        pump(cls.root, 1.5)

    @classmethod
    def tearDownClass(cls):
        try:
            for job in cls.root.tk.splitlist(cls.root.tk.call("after", "info")):  # dọn lệnh hẹn giờ còn treo
                try:
                    cls.root.after_cancel(job)
                except tk.TclError:
                    pass
            cls.root.destroy()
        finally:
            for p in reversed(cls.patches):
                p.stop()
            cls.tmp.cleanup()

    def pump(self, seconds):
        pump(self.root, seconds)

    def until(self, condition, limit=30):
        return until(self.root, condition, limit)

    def run_job(self, limit=90):
        """Bấm Bắt đầu rồi đợi việc xong."""
        self.app.start()
        self.assertTrue(self.until(lambda: str(self.app.go["state"]) != "disabled", limit), "việc không xong")


class MainWindowTests(UiTestCase):
    def test_all_tabs_exist_in_order(self):
        kinds = [t.kind for t in self.app.tabs]
        self.assertEqual(kinds, ["audio", "video", "orient", "gif", "edit", "merge", "cut", "shrink", "fix", "mark",
                                 "mask", "zip"])

    def test_convert_video_to_mkv_through_the_job_pipeline(self):
        video = self.app.tabs[1]
        self.app.book.select(video)
        video.fmt.set("mkv")
        video.size.set("480p")
        self.run_job()
        outputs = sorted(self.out.glob("*.mkv"))
        self.assertEqual({p.stem for p in outputs}, {"red", "blue", "green"})
        self.assertEqual([self.app.box.state.get(f) for f in self.files], ["Xong ✓"] * 3)


class EditorFlowMixin:
    """Các kịch bản chung của trình chỉnh sửa, chạy cho cả hai đường xem trước (khung tĩnh và mpv)."""

    def open_editor(self):
        app = self.app
        app.book.select(app.edit_tab)
        app.start()
        ed = app.editor
        self.assertIsNotNone(ed)
        self.assertTrue(self.until(lambda: len(ed.project.clips) == 3 and len(ed.thumbs.sets) == 3))
        self.pump(0.5)
        return ed

    def close_editor(self, ed):
        ed.dirty = False
        ed.close()
        self.pump(0.3)
        self.assertIsNone(self.app.editor)

    def test_edit_undo_export_and_project_roundtrip(self):
        ed = self.open_editor()
        ed.set_time(7.0)
        ed.op_split()
        self.assertEqual(len(ed.project.clips), 4)
        ed.sel = 1
        ed.op_delete()
        self.assertEqual(len(ed.project.clips), 3)
        ed.op_undo()
        self.assertEqual(len(ed.project.clips), 4)
        total = ed.project.total()
        # lưu rồi mở lại dự án
        path = str(self.out / "demo.lovproj")
        with mock.patch.object(filedialog, "asksaveasfilename", lambda **k: path), \
                mock.patch.object(filedialog, "askopenfilename", lambda **k: path):
            self.assertTrue(ed.save_project())
            snapshot = [(c.path.name, round(c.src_in, 3), round(c.src_out, 3)) for c in ed.project.clips]
            ed.project.clips.clear()
            ed.open_project()
            self.assertTrue(self.until(lambda: len(ed.project.clips) == 4))
        self.assertEqual([(c.path.name, round(c.src_in, 3), round(c.src_out, 3)) for c in ed.project.clips], snapshot)
        # xuất qua hệ thống xử lý chung
        ed.shape.set("Ngang 16:9")
        ed.side.set("480p")
        ed.export()
        self.assertTrue(self.until(lambda: str(self.app.go["state"]) != "disabled", 90))
        outputs = sorted(self.out.glob("*_bientap*.mp4"))
        self.assertTrue(outputs, self.app.status.get())
        info = probe(FFMPEG, outputs[-1])
        self.assertAlmostEqual(info["dur"], sum(c.dur for c in merged(ed.project.clips)), delta=0.3)
        self.assertAlmostEqual(info["dur"], total, delta=0.3)
        self.assertEqual((info["w"], info["h"]), (852, 480))
        self.close_editor(ed)

    def test_q_jumps_to_start_of_the_cut_piece(self):
        ed = self.open_editor()
        start = ed.project.starts()[1]
        ed.set_time(start + 2.0)
        ed.op_trim("left")
        self.assertAlmostEqual(ed.t, start)
        self.close_editor(ed)

    def test_stack_by_dragging_hide_save_and_export(self):
        ed = self.open_editor()
        ed.zoom_fit()
        ed.update()
        x0, x1 = ed.spans()[1]
        x = (x0 + x1) / 2 - ed.tl.canvasx(0)
        low = int(ed.track_top(0) + 20)
        ed.press(SimpleNamespace(x=x, y=low))
        ed.motion(SimpleNamespace(x=x - 30, y=low - 30))  # nhấc clip lên thì V2, V3 mới hiện
        ed.update()
        high = int(ed.track_top(1) + 20)
        ed.motion(SimpleNamespace(x=x - 30, y=high))
        ed.release(SimpleNamespace(x=x - 30, y=high))
        self.assertEqual((len(ed.project.clips), len(ed.project.upper)), (2, 1))
        self.pump(1.0)
        ed.toggle_track(1)
        self.assertEqual(ed.eyes[1].cget("text"), "V2 Ẩn")
        self.pump(0.5)
        path = str(self.out / "tang.lovproj")
        with mock.patch.object(filedialog, "asksaveasfilename", lambda **k: path), \
                mock.patch.object(filedialog, "askopenfilename", lambda **k: path):
            self.assertTrue(ed.save_project())
            ed.open_project()
            self.assertTrue(self.until(lambda: len(ed.project.clips) == 2 and len(ed.project.upper) == 1))
        self.assertEqual(ed.project.hidden, {1})
        ed.toggle_track(1)
        ed.side.set("480p")
        ed.export()
        self.assertTrue(self.until(lambda: str(self.app.go["state"]) != "disabled", 90))
        outputs = sorted(self.out.glob("*_bientap*.mp4"))
        self.assertTrue(outputs, self.app.status.get())
        self.assertAlmostEqual(probe(FFMPEG, outputs[-1])["dur"], ed.project.total(), delta=0.3)
        self.close_editor(ed)

    def test_snap_marks_and_export_marked_parts(self):
        ed = self.open_editor()
        ed.update()
        self.assertEqual(ed.snapped(6.0 + 3 / ed.pps, ed.snap_points()), 6.0)
        ed.toggle_snap()
        self.assertNotEqual(ed.snapped(6.0 + 3 / ed.pps, ed.snap_points()), 6.0)
        ed.set_time(2.0)
        with mock.patch.object(simpledialog, "askstring", lambda *a, **k: "xe lạ"):
            ed.add_mark()
        self.assertEqual(len(ed.project.marks), 1)
        ed.open_marks()
        self.assertEqual(ed.mark_list.size(), 1)
        folder = self.out / f"moc_{id(ed)}"
        folder.mkdir()
        with mock.patch.object(filedialog, "askdirectory", lambda **k: str(folder)):
            ed.export_marks()
            self.assertTrue(self.until(lambda: not ed.marks_busy))
        self.assertEqual(len(list(folder.glob("moc01_*.mp4"))), 1, ed.status.get())
        self.assertIn("xe lạ", next(folder.glob("*.csv")).read_text(encoding="utf-8-sig"))
        if ed.player:
            self.assertTrue(self.until(lambda: ed.player.poll()["ready"]))
            ed.zoom_preview(2.0)
            self.assertAlmostEqual(float(ed.player.get("video-zoom")), 1.0, places=2)
            ed.bright.set(30)
            ed.apply_look()
            ed.look_on_export.set(True)
            self.assertEqual(ed.export_look(), (30, 0))
            ed.export()
            self.assertTrue(self.until(lambda: str(self.app.go["state"]) != "disabled", 90))
            self.assertTrue(list(self.out.glob("*_bientap*.mp4")), self.app.status.get())
            ed.reset_look()
            self.assertEqual(ed.vzoom, 1.0)
        self.close_editor(ed)

    def test_audio_panel_applies_to_preview_and_export(self):
        ed = self.open_editor()
        ed.open_audio()
        ed.set_audio(denoise=True)
        ed.set_audio(lufs=-16, norm=True)
        if ed.player:
            self.assertIn("arnndn", ed.player.get("af") or "")
            ed.set_time(0.0)
            ed.toggle_play()
            self.pump(1.5)
            self.assertGreater(ed.t, 0.5)  # bộ lọc không làm đứng phát
            ed.pause()
        ed.export()
        self.assertTrue(self.until(lambda: str(self.app.go["state"]) != "disabled", 90))
        self.assertTrue(list(self.out.glob("*_bientap*.mp4")), self.app.status.get())
        ed.set_audio(denoise=False, norm=False)
        self.close_editor(ed)

    def test_export_other_kinds(self):
        ed = self.open_editor()
        for fmt, mb in (("mp3", None), ("gif", None), ("webm", None), ("mp4", 0.5)):
            before = set(self.out.iterdir())
            ed.export({"fmt": fmt, "mb": mb})
            self.assertTrue(self.until(lambda: str(self.app.go["state"]) != "disabled", 90))
            new = [p for p in set(self.out.iterdir()) - before if p.suffix == "." + fmt]
            self.assertTrue(new and new[0].stat().st_size > 0, (fmt, self.app.status.get()))
        ed.open_export()
        self.close_editor(ed)

    def test_titles_export(self):
        ed = self.open_editor()
        logo = self.out / "logo.ppm"
        logo.write_bytes(b"P6 32 32 255\n" + b"\xff" * 32 * 32 * 3)
        from lovideo.choices import LOGO_XY, TEXT_XY
        base = {"start": 0, "end": 3, "pos": next(iter(TEXT_XY))}
        ed.titles = [{**base, "kind": "Chữ", "value": "Cổng số 1: 100%"},
                     {**base, "kind": "Giờ quay", "value": "31/12/2026 14:30:00"},
                     {**base, "kind": "Logo", "value": str(logo), "pos": next(iter(LOGO_XY))}]
        ed.open_titles()
        before = set(self.out.iterdir())
        ed.export()
        self.assertTrue(self.until(lambda: str(self.app.go["state"]) != "disabled", 90))
        self.assertTrue(set(self.out.iterdir()) - before, self.app.status.get())
        self.close_editor(ed)

    def test_title_layers_drag_edit_delete_undo(self):
        ed = self.open_editor()
        from lovideo.choices import TEXT_XY
        ed.project.titles.append({"kind": "Chữ", "value": "a", "pos": next(iter(TEXT_XY)),
                                  "start": 1.0, "end": 4.0, "layer": 0})
        ed.toggle_snap()
        ed.update()
        x = ed.X(2.5) - ed.tl.canvasx(0)
        ed.press(SimpleNamespace(x=x, y=ed.title_top(0) + 5))
        to = SimpleNamespace(x=x + 2 * ed.pps, y=ed.title_top(2) + 5)
        ed.motion(to)
        ed.release(to)
        t = ed.titles[0]
        self.assertAlmostEqual(t["start"], 3.0, delta=0.05)
        self.assertEqual(t["layer"], 2)
        ed.open_titles(0)
        ed.op_delete()
        self.assertEqual(ed.titles, [])
        ed.op_undo()
        self.assertEqual(len(ed.titles), 1)
        self.close_editor(ed)

    def test_motion_scan_pins_the_moment_something_moves(self):
        ed = self.open_editor()
        src = self.out / "cam.mp4"
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x180:d=12:r=10",
                        "-f", "lavfi", "-i", "color=c=white:s=40x40:d=12:r=10", "-filter_complex",
                        "overlay=x='40*t':y=60:enable='between(t,4,6)'", "-pix_fmt", "yuv420p", str(src)],
                       check=True)
        from dataclasses import replace
        ed.project.clips = [replace(ed.project.clips[0], path=src, src_in=0.0, src_out=12.0, src_dur=12.0)]
        ed.scan_motion("Vừa")
        self.assertTrue(self.until(lambda: not ed.motion_busy))
        self.assertEqual(len(ed.project.marks), 1, ed.status.get())
        self.assertAlmostEqual(ed.project.marks[0].t, 4.0, delta=0.6)
        self.close_editor(ed)

    def test_preview_area_follows_window_size(self):
        ed = self.open_editor()
        self.pump(0.5)
        ed.geometry("1300x820+0+0")
        ed.update()
        self.pump(1.0)
        # đổi timeline (nạp lại mpv) rồi kiểm tra lần nữa: khung hình luôn bằng khung chứa
        ed.set_time(2.0)
        ed.op_split()
        self.pump(1.0)
        holder = (ed.holder.winfo_width(), ed.holder.winfo_height())
        inner = ed.mpv_frame if ed.mpv_frame is not None else ed.view
        self.assertEqual((inner.winfo_width(), inner.winfo_height()), holder)
        self.assertGreater(holder[0], 800)
        self.close_editor(ed)

    def test_goto_and_clock_handle_long_times(self):
        ed = self.open_editor()
        ed.goto.delete(0, "end")
        ed.goto.insert(0, "0:00:08.5")
        ed.goto_time()
        self.assertAlmostEqual(ed.t, 8.5, places=1)
        self.pump(0.3)  # nhãn đồng hồ cập nhật ở lần vẽ lại kế tiếp
        self.assertEqual(ed.clock_now.cget("text"), "0:08.5")
        ed.goto.delete(0, "end")
        ed.goto.insert(0, "99:00:00")
        ed.goto_time()
        self.assertAlmostEqual(ed.t, ed.project.total(), places=1)  # nhảy quá cuối thì kẹp ở cuối
        self.close_editor(ed)


class EditorWithStillFramesTests(EditorFlowMixin, UiTestCase):
    def test_frame_preview_is_shown(self):
        ed = self.open_editor()
        self.assertIsNone(ed.player)
        ed.set_time(1.0)
        self.assertTrue(self.until(lambda: ed.photo is not None))
        self.close_editor(ed)


@unittest.skipUnless(mpv.find_library(), "không có libmpv")
class EditorWithMpvTests(EditorFlowMixin, UiTestCase):
    USE_MPV = True

    def test_play_pause_and_playhead_follows(self):
        ed = self.open_editor()
        self.assertIsNotNone(ed.player)
        self.assertTrue(self.until(lambda: ed.player.poll()["ready"]))
        ed.set_time(0.0)
        self.pump(0.5)
        ed.toggle_play()
        self.pump(1.5)
        self.assertTrue(ed.playing)
        self.assertGreater(ed.t, 0.8)
        self.assertLess(ed.t, 2.2)
        ed.toggle_play()
        held = ed.t
        self.pump(0.5)
        self.assertFalse(ed.playing)
        self.assertEqual(ed.t, held)
        self.close_editor(ed)


if __name__ == "__main__":
    unittest.main()
