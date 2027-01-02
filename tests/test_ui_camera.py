"""Chạy thật các tính năng camera trên giao diện: nhóm CAMERA, cắt theo giờ (OCR), xuất, quét, thanh tiến độ."""

import subprocess
import unittest
from tkinter import ttk

from lovideo.ffmpeg.probe import probe
from lovideo.timeline import clockocr
from tests import test_ui_smoke as ui
from tests.helpers import FFMPEG, media

BASE = 1797324660  # 08:51:00 UTC


def walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from walk(child)


def clock_video(folder):
    """20 giây từ 08:51:00, rồi giờ nhảy tới 08:51:50 thêm 20 giây."""
    parts = []
    for n, start in enumerate((BASE, BASE + 50)):
        text = f"drawtext=text='%{{pts\\:gmtime\\:{start}\\:%H\\\\\\:%M\\\\\\:%S}}':x=20:y=20:fontsize=40:" \
               "fontcolor=white:box=1:boxcolor=black"
        part = folder / f"p{n}.mp4"
        done = subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=1280x720:r=25:d=20",
                               "-vf", text, "-pix_fmt", "yuv420p", str(part)], capture_output=True)
        if done.returncode:
            raise unittest.SkipTest("ffmpeg không có bộ lọc drawtext hoặc thiếu phông")
        parts.append(part)
    listing, out = folder / "list.txt", folder / "camera.mp4"
    listing.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy",
                    str(out)], check=True)
    return out


@ui.need_display
@ui.need_ffmpeg
class CameraUiTest(ui.UiTestCase):
    @classmethod
    def setUpClass(cls):
        if clockocr.find_model() is None:
            raise unittest.SkipTest("thiếu assets/ocr_rec.onnx")
        try:
            import numpy, onnxruntime  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("thiếu numpy hoặc onnxruntime")
        media()
        super().setUpClass()
        cls.video = clock_video(ui.Path(cls.tmp.name))

    def setUp(self):
        with ui.mock.patch.object(self.app.box, "checked_files", return_value=[]):  # timeline trống
            self.app.open_editor()
        self.ed = self.app.editor
        self.addCleanup(self.close_editor)

    def close_editor(self):
        self.ed.dirty = False
        self.ed.close()
        ui.pump(self.root, 0.3)

    def load(self):
        self.ed.read_many([(self.video, None, None)], False)
        self.assertTrue(ui.until(self.root, lambda: self.ed.project.clips), "không nạp được video")
        self.ed.open_clock()
        ui.pump(self.root, 0.5)
        return self.ed.project.clips[0]

    def test_sidebar_and_panel(self):
        texts = [str(w.cget("text")).strip() for w in walk(self.app.book.side) if isinstance(w, (ttk.Label, ttk.Button))]
        self.assertIn("CAMERA", texts)
        self.assertIn("Xem lại & cắt theo giờ", texts)
        self.ed.open_clock()
        ui.pump(self.root, 0.3)

    def test_empty_hint_and_busy_bar(self):
        ui.pump(self.root, 0.5)
        shown = [self.ed.tl.itemcget(i, "text") for i in self.ed.tl.find_all() if self.ed.tl.type(i) == "text"]
        self.assertTrue(any("Kéo video vào đây" in t for t in shown))
        stopped = []
        self.ed.busy_start("x", "Đang thử", lambda: stopped.append(1))
        ui.pump(self.root, 0.3)
        self.assertTrue(self.ed.busy_bar.winfo_ismapped(), "thanh tiến độ không hiện")
        self.ed.busy_stop()
        self.ed.busy_end("x")
        ui.pump(self.root, 0.2)
        self.assertEqual(stopped, [1])
        self.assertFalse(self.ed.busy_bar.winfo_ismapped())

    def test_cut_by_ocr(self):
        clip, replies = self.load(), []
        self.ed.cut_by_clock("08:51:05 đến 08:51:12", replies.append)
        self.assertTrue(ui.until(self.root, lambda: clip.src_in > 1, 90), replies)
        self.assertAlmostEqual(clip.src_in, 5, delta=0.2)
        self.assertAlmostEqual(clip.src_out, 12, delta=0.2)

    def test_export_both_modes(self):
        self.load()
        for fast in (False, True):
            self.ed.range_fast = fast
            before = set(self.video.parent.glob("*.mp4"))
            self.ed.export_ranges("08:51:05 - 08:51:10", lambda m: None)
            self.assertTrue(ui.until(self.root, lambda: "ranges" in self.ed.tasks, 90))
            self.assertTrue(ui.until(self.root, lambda: "ranges" not in self.ed.tasks, 90))
            new = set(self.video.parent.glob("*.mp4")) - before
            self.assertEqual(len(new), 1)
            self.assertGreater(probe(FFMPEG, new.pop())["dur"], 3)

    def test_scan_finds_jump(self):
        clip, replies = self.load(), []
        self.ed.ocr_scan(clip, replies.append)
        self.assertTrue(ui.until(self.root, lambda: any("đoạn" in m or "liền" in m for m in replies), 120), replies)
        self.assertIn("2 đoạn", replies[-1])
