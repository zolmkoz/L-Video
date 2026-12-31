"""Kiểm thử trình chỉnh sửa timeline (gói lovideo.timeline): mô hình dữ liệu và xuất video."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from lovideo.choices import FIT_MODES
from lovideo.config import QUALITY
from lovideo.ffmpeg.compose import fit_filter
from lovideo.ffmpeg.core import base_cmd, h264
from lovideo.ffmpeg.probe import probe, with_probe
from lovideo.timeline import (MAX_EXPORT_CLIPS, MIN_CLIP, OUT_SHAPES, Clip, Project, canvas_size, export_cmd, flatten, fmt,
                              merged, parse_time, window_clips, window_upper)
from lovideo.timeline.extras import Mark, mark_time, snap, zoom_pan
from lovideo.timeline.audiofx import audio_filters, clean_fx, find_model
from tests.helpers import FFMPEG, dominant_color, media, need_ffmpeg

TOOLS = SimpleNamespace(base_cmd=base_cmd, h264=h264, fit_filter=fit_filter)
Q = QUALITY["Nhỏ gọn"]


def clip(name, a, b, dur=10.0, w=640, h=360, audio=True):
    return Clip(Path(f"{name}.mp4"), a, b, dur, w, h, "30", audio)


class FormatTests(unittest.TestCase):
    def test_parse_time(self):
        self.assertEqual(parse_time("1:23:45"), 5025)
        self.assertEqual(parse_time("83:45"), 5025)
        self.assertEqual(parse_time("5025"), 5025)
        self.assertEqual(parse_time("1:02:03,5"), 3723.5)
        for bad in ("", "abc", "-5"):
            self.assertIsNone(parse_time(bad))

    def test_fmt_handles_more_than_24_hours(self):
        self.assertEqual(fmt(90006), "25:00:06.0")
        self.assertEqual(fmt(65.4), "1:05.4")


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.p = Project([clip("a", 0, 6), clip("b", 0, 5)])

    def test_locate(self):
        self.assertEqual(self.p.locate(0)[0], 0)
        self.assertEqual(self.p.locate(5.99)[0], 0)
        self.assertEqual(self.p.locate(6.0)[0], 1)
        self.assertEqual(self.p.locate(99), (1, 5.0))  # ngoài phạm vi thì kẹp vào cuối

    def test_split_keeps_total_and_respects_margins(self):
        self.assertIsNone(self.p.split(MIN_CLIP / 2))
        self.assertIsNone(self.p.split(6 - MIN_CLIP / 2))
        self.assertEqual(self.p.split(2.0), 1)
        self.assertEqual([(c.src_in, c.src_out) for c in self.p.clips], [(0, 2), (2, 6), (0, 5)])
        self.assertAlmostEqual(self.p.total(), 11)

    def test_delete_move_and_undo_redo(self):
        self.p.split(2.0)
        self.p.delete(1)
        self.assertAlmostEqual(self.p.total(), 7)
        self.assertTrue(self.p.move(0, 1))
        self.assertEqual(self.p.clips[0].path.name, "b.mp4")
        self.assertFalse(self.p.move(0, 0))
        steps = 0
        while self.p.undo():
            steps += 1
        self.assertEqual(steps, 3)
        self.assertEqual([(c.path.name, c.src_in, c.src_out) for c in self.p.clips], [("a.mp4", 0, 6), ("b.mp4", 0, 5)])
        self.assertTrue(self.p.redo())

    def test_trim_to_playhead(self):
        self.assertEqual(self.p.trim_left_to(1.0), 0)
        self.assertEqual(self.p.clips[0].src_in, 1.0)
        self.assertIsNone(self.p.trim_right_to(self.p.clips[0].dur))  # đúng ranh giới sang clip sau: từ chối
        self.assertEqual(self.p.trim_right_to(0.5), 0)
        self.assertAlmostEqual(self.p.clips[0].src_out, 1.5)

    def test_set_in_out_are_clamped(self):
        self.p.set_in(0, 99)
        self.assertLessEqual(self.p.clips[0].src_in, self.p.clips[0].src_out - MIN_CLIP)
        self.p.set_out(1, 999)
        self.assertEqual(self.p.clips[1].src_out, self.p.clips[1].src_dur)

    def test_merged_joins_contiguous_pieces_of_one_file(self):
        parts = [clip("a", 0, 2), clip("a", 2, 4), clip("a", 5, 6), clip("b", 0, 1)]
        self.assertEqual([(c.path.name, c.src_in, c.src_out) for c in merged(parts)],
                         [("a.mp4", 0, 4), ("a.mp4", 5, 6), ("b.mp4", 0, 1)])

    def test_window_clips_cuts_a_range_of_the_timeline(self):
        win = window_clips([clip("a", 0, 6), clip("b", 0, 5)], 5.0, 3.0)
        self.assertEqual([(c.path.name, c.src_in, c.src_out) for c in win], [("a.mp4", 5, 6), ("b.mp4", 0, 2)])
        self.assertAlmostEqual(sum(c.dur for c in win), 3.0)

    def test_canvas_size(self):
        first = clip("a", 0, 1, w=640, h=360)
        self.assertEqual(canvas_size(OUT_SHAPES[0], "Giữ nguyên", first), (640, 360))
        self.assertEqual(canvas_size(OUT_SHAPES[0], "480p", clip("v", 0, 1, w=360, h=640)), (480, 852))
        self.assertEqual(canvas_size(OUT_SHAPES[2], "720p", first), (720, 1280))
        self.assertEqual(canvas_size(OUT_SHAPES[3], "Giữ nguyên", first), (1080, 1080))


class TrackTests(unittest.TestCase):
    def setUp(self):
        self.p = Project([clip("a", 0, 6), clip("b", 0, 5)])

    def seen(self):
        return [(c.path.stem if c else None, round(src, 3), round(n, 3)) for c, src, n in flatten(self.p)]

    def test_place_cover_hide_and_undo(self):
        self.p.place(0, 1, 1, start=2.0)  # đưa b lên V2 tại giây 2
        self.assertEqual(self.seen(), [("a", 0, 2), ("b", 0, 5)])
        self.p.hidden.add(1)
        self.assertEqual(self.seen(), [("a", 0, 6), (None, 0.0, 1)])
        self.assertTrue(self.p.undo())
        self.assertEqual((len(self.p.clips), len(self.p.upper)), (2, 0))

    def test_same_track_never_overlaps_and_edges_are_clamped(self):
        self.p.place(0, 1, 2, start=1.0)
        self.p.place(0, 0, 2, start=3.0)
        first, second = self.p.lane(2)
        self.assertGreaterEqual(second.start, first.end)
        self.p.set_out(0, 99, 2)
        self.assertLessEqual(first.end, second.start + 1e-9)
        self.p.set_in(1, -99, 2)
        self.assertGreaterEqual(second.start, first.end - 1e-9)

    def test_trim_and_split_on_upper_track(self):
        self.p.place(0, 1, 1, start=2.0)
        self.assertEqual(self.p.trim_left_to(3.0, 1), 0)
        self.assertEqual((self.p.upper[0].start, self.p.upper[0].src_in), (3.0, 1.0))
        self.assertEqual(self.p.split(5.0, 1), 1)
        self.assertEqual([(c.start, c.dur) for c in self.p.lane(1)], [(3, 2), (5, 2)])
        self.assertEqual([(c.start, c.src_in) for c in window_upper(self.p.upper, 4.0, 2.0)], [(0, 2), (1, 3)])


@need_ffmpeg
class StackedExportTests(unittest.TestCase):
    def test_upper_track_covers_base_mixes_audio_and_extends(self):
        m = media()

        def real(name, a, b, track=0, start=0.0):
            info = probe(FFMPEG, m[name])
            return Clip(m[name], a, b, info["dur"], info["w"], info["h"], str(info["fps"]),
                        bool(info["audio"]), track, start)
        out = m["red"].with_name("stack_out.mp4")

        def run(clips, upper):
            cmd, total = export_cmd(TOOLS, FFMPEG, clips, out, (640, 360), FIT_MODES[3], Q, upper)
            out.unlink(missing_ok=True)
            r = subprocess.run(with_probe(cmd), capture_output=True, text=True, stdin=subprocess.DEVNULL)
            self.assertEqual(r.returncode, 0, r.stderr[-600:])
            info = probe(FFMPEG, out)
            self.assertAlmostEqual(info["dur"], total, delta=0.25)
            self.assertTrue(info["audio"])
        # V2 xanh lá ở giây 1–3, V3 xanh dương (video dọc) ở giây 5–8, dài hơn đường chính 6 s
        run([real("red", 0, 6)], [real("green", 0, 2, 1, 1.0), real("blue", 0, 3, 2, 5.0)])
        for t, color in ((0.5, "red"), (2.0, "green"), (4.0, "red"), (7.0, "blue")):
            self.assertEqual(dominant_color(out, t), color, f"giây {t}")
        run([], [real("green", 0, 2, 1, 1.0)])  # chỉ có V2
        self.assertEqual(dominant_color(out, 2.0), "green")


class ExtrasTests(unittest.TestCase):
    def test_snap(self):
        self.assertEqual(snap(4.9, [0, 5, 9], 0.2), 5)
        self.assertIsNone(snap(4.0, [0, 5], 0.2))

    def test_mark_follows_its_source_frame_through_edits_and_undo(self):
        p = Project([clip("a", 0, 6), clip("b", 0, 5)])
        p.checkpoint()
        p.marks.append(Mark(Path("b.mp4"), 2.0, "x"))
        self.assertEqual(mark_time(p, p.marks[0]), 8.0)
        p.delete(0)
        self.assertEqual(mark_time(p, p.marks[0]), 2.0)
        p.trim_left_to(3.0)
        self.assertIsNone(mark_time(p, p.marks[0]))
        while p.undo():
            pass
        self.assertEqual(p.marks, [])

    def test_zoom_keeps_point_under_cursor_and_returns_to_centre(self):
        zoom, pan = zoom_pan(1.0, (0, 0), 2.0, (600, 180), (640, 360), (640, 360))
        self.assertEqual(zoom, 2.0)
        self.assertAlmostEqual((600 - 320) / (640 * 2) - pan[0], (600 - 320) / 640)
        self.assertEqual(zoom_pan(zoom, pan, 0.1, (0, 0), (640, 360), (640, 360)), (1.0, (0.0, 0.0)))


@need_ffmpeg
class AudioFxTests(unittest.TestCase):
    def test_denoise_lowers_noise_and_norm_hits_target(self):
        folder = Path(tempfile.mkdtemp(prefix="lov_af_"))
        self.addCleanup(shutil.rmtree, folder, True)
        src, out = folder / "noise.mp4", folder / "out.mp4"
        subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=320x180:d=8",
                        "-f", "lavfi", "-i", "anoisesrc=d=8:a=0.1:r=48000", "-pix_fmt", "yuv420p",
                        "-shortest", str(src)], check=True)
        info = probe(FFMPEG, src)
        one = [Clip(src, 0, 8, info["dur"], info["w"], info["h"], str(info["fps"]), True)]

        def level(fx):
            out.unlink(missing_ok=True)
            cmd, _ = export_cmd(TOOLS, FFMPEG, one, out, (320, 180), FIT_MODES[3], Q,
                                sound_fx=audio_filters(clean_fx(fx), find_model()))
            r = subprocess.run(with_probe(cmd), capture_output=True, text=True, stdin=subprocess.DEVNULL)
            self.assertEqual(r.returncode, 0, r.stderr[-600:])
            r = subprocess.run([FFMPEG, "-i", str(out), "-af", "volumedetect", "-vn", "-f", "null", "-"],
                               capture_output=True, text=True)
            return float(r.stderr.split("mean_volume:")[1].split()[0])

        plain = level({})
        self.assertLess(level({"denoise": True}), plain - 10)
        self.assertNotAlmostEqual(level({"norm": True, "lufs": -23}), level({"norm": True, "lufs": -11}), delta=6)


class ExportCommandTests(unittest.TestCase):
    def test_contiguous_clips_become_one_input(self):
        cmd, total = export_cmd(TOOLS, "ffmpeg", [clip("a", 0, 1), clip("a", 1, 2), clip("a", 2, 3)],
                                Path("o.mp4"), (640, 360), FIT_MODES[3], Q)
        self.assertEqual(cmd.count("-i"), 1)
        self.assertAlmostEqual(total, 3)

    def test_errors(self):
        with self.assertRaises(ValueError):
            export_cmd(TOOLS, "ffmpeg", [], Path("o.mp4"), (640, 360), FIT_MODES[3], Q)
        many = [clip("a", i * 0.2, i * 0.2 + 0.1) for i in range(MAX_EXPORT_CLIPS + 1)]
        with self.assertRaises(ValueError):
            export_cmd(TOOLS, "ffmpeg", many, Path("o.mp4"), (640, 360), FIT_MODES[3], Q)


@need_ffmpeg
class ExportRunTests(unittest.TestCase):
    def test_export_order_duration_and_audio(self):
        m = media()

        def real(name, a, b):
            info = probe(FFMPEG, m[name])
            return Clip(m[name], a, b, info["dur"], info["w"], info["h"], str(info["fps"]), bool(info["audio"]))
        clips = [real("red", 1, 3), real("blue", 0, 2), real("green", 1, 2.5), real("red", 4, 5)]
        out = m["red"].with_name("timeline_out.mp4")
        for fit in (FIT_MODES[1], FIT_MODES[3]):
            cmd, total = export_cmd(TOOLS, FFMPEG, clips, out, canvas_size(OUT_SHAPES[1], "480p", clips[0]), fit, Q)
            out.unlink(missing_ok=True)
            r = subprocess.run(with_probe(cmd), capture_output=True, text=True, stdin=subprocess.DEVNULL)
            self.assertEqual(r.returncode, 0, r.stderr[-400:])
            info = probe(FFMPEG, out)
            self.assertAlmostEqual(info["dur"], 6.5, delta=0.25)
            self.assertEqual((info["w"], info["h"]), (852, 480))
            self.assertTrue(info["audio"], "clip không tiếng vẫn phải có luồng tiếng im lặng")
        for t, color in ((0.5, "red"), (2.5, "blue"), (4.5, "green"), (6.0, "red")):
            self.assertEqual(dominant_color(out, t), color, f"giây {t}")


if __name__ == "__main__":
    unittest.main()
