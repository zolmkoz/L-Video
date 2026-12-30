"""Kiểm thử các bộ dựng lệnh FFmpeg (gói lovideo.ffmpeg): phần thuần tính toán và phần chạy thật."""
import subprocess
import unittest

from lovideo.choices import CUT_MODES, FIT_MODES, GRID, SHAPES
from lovideo.config import QUALITY
from lovideo.ffmpeg.compose import cut_cmd, fit_filter, merge_cmd, orient_cmd
from lovideo.ffmpeg.convert import convert_cmd
from lovideo.ffmpeg.core import h264
from lovideo.ffmpeg.cutting import cut_spans
from lovideo.ffmpeg.gpu import gpu_cmd
from lovideo.ffmpeg.grid import grid_cmd, grid_plan
from lovideo.ffmpeg.probe import PROBE_OPTS, describe, probe, with_probe
from lovideo.util import fmt_time, to_seconds
from tests.helpers import FFMPEG, black_fraction, media, need_ffmpeg

Q = QUALITY["Nhỏ gọn"]


def fake_infos(n):
    """Thông tin giả của n camera (đủ cho grid_plan): ngang 16:9, 4:3 và dọc 9:16 xen kẽ."""
    shapes = [(1280, 720), (640, 480), (720, 1280)]
    return [{"w": shapes[i % 3][0], "h": shapes[i % 3][1], "fps": "30", "dur": 5, "audio": None} for i in range(n)]


class TimeTests(unittest.TestCase):
    def test_to_seconds(self):
        self.assertEqual(to_seconds("1:23:45"), 5025)
        self.assertEqual(to_seconds("83:45"), 5025)
        self.assertEqual(to_seconds("90,5"), 90.5)

    def test_fmt_time_roundtrip(self):
        self.assertEqual(fmt_time(65), "1:05")
        self.assertEqual(fmt_time(3725.5), "1:02:05.5")
        self.assertEqual(fmt_time(to_seconds("1:02:05.5")), "1:02:05.5")


class GridPlanTests(unittest.TestCase):
    def test_cells_tile_the_canvas_exactly(self):
        """Mọi tổ hợp số camera / bố cục / khung ra: các ô khít khung, không hở, không chồng, kích thước chẵn."""
        for n in range(2, 6):
            for layout in GRID:
                for shape in SHAPES:
                    with self.subTest(n=n, layout=layout, shape=shape):
                        w, h, cells = grid_plan(n, layout, "480p", shape, fake_infos(n))
                        self.assertEqual(len(cells), n)
                        self.assertEqual((w % 2, h % 2), (0, 0))
                        covered = [[0] * (w // 2) for _ in range(h // 2)]
                        for x, y, cw, ch in cells:
                            self.assertTrue(cw > 0 and ch > 0 and x >= 0 and y >= 0 and x + cw <= w and y + ch <= h)
                            for yy in range(y // 2, (y + ch) // 2):
                                for xx in range(x // 2, (x + cw) // 2):
                                    covered[yy][xx] += 1
                        self.assertTrue(all(c == 1 for row in covered for c in row), "ô chồng nhau hoặc để hở")


class CutSpanTests(unittest.TestCase):
    def test_modes(self):
        one = {"mode": CUT_MODES[0], "spans": [(2, 3)]}
        self.assertEqual(cut_spans(one, 10), [(2, 3)])
        parts = {"mode": CUT_MODES[2], "parts": 4}
        self.assertEqual(cut_spans(parts, 10), [(0, 2.5), (2.5, 2.5), (5, 2.5), (7.5, 2.5)])
        chunk = {"mode": CUT_MODES[3], "chunk": 4}
        self.assertEqual(cut_spans(chunk, 10), [(0, 4), (4, 4), (8, 2)])

    def test_errors(self):
        with self.assertRaises(ValueError):
            cut_spans({"mode": CUT_MODES[0], "spans": [(20, 3)]}, 10)  # bắt đầu sau khi video hết
        with self.assertRaises(ValueError):
            cut_spans({"mode": CUT_MODES[3], "chunk": 30}, 10)  # mỗi phần dài hơn cả video


class CommandTextTests(unittest.TestCase):
    def test_gpu_cmd_keeps_quality_level(self):
        cmd = ["ffmpeg", "-i", "x.mp4", *h264(QUALITY["Cân bằng"]), "out.mp4"]
        out = gpu_cmd(cmd, "h264_nvenc")
        self.assertIn("h264_nvenc", out)
        self.assertNotIn("libx264", out)
        self.assertNotIn("-crf", out)
        self.assertEqual(out[out.index("-cq") + 1], str(QUALITY["Cân bằng"]["crf"]))

    def test_fit_filter_modes(self):
        for fit in FIT_MODES:
            text = fit_filter("[0:v:0]", 640, 360, fit, "x")
            self.assertTrue(text.startswith("[0:v:0]") and text.endswith("[x]"), fit)
        self.assertIn("boxblur", fit_filter("[0:v:0]", 640, 360, FIT_MODES[1], "x"))
        self.assertIn("pad=640:360", fit_filter("[0:v:0]", 640, 360, FIT_MODES[3], "x"))

    def test_with_probe_goes_before_every_input(self):
        cmd = with_probe(["ffmpeg", "-i", "a.mp4", "-i", "b.mp4", "out.mp4"])
        positions = [i for i, token in enumerate(cmd) if token == "-i"]
        self.assertEqual(len(positions), 2)
        for i in positions:
            self.assertEqual(cmd[i - len(PROBE_OPTS):i], list(PROBE_OPTS))


@need_ffmpeg
class RunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = media()

    def run_cmd(self, cmd):
        r = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 0, r.stderr[-400:])

    def test_probe_and_describe(self):
        red = probe(FFMPEG, self.m["red"])
        self.assertEqual((red["w"], red["h"]), (640, 360))
        self.assertAlmostEqual(red["dur"], 6.0, delta=0.1)
        self.assertTrue(red["audio"])
        self.assertFalse(probe(FFMPEG, self.m["green"])["audio"])
        self.assertIn("640x360", describe(red, 123456))
        blue = probe(FFMPEG, self.m["blue"])
        self.assertIn("dọc", describe(blue, 1))

    def test_convert_to_mkv(self):
        out = self.m["red"].with_name("converted.mkv")
        cmd = convert_cmd(FFMPEG, self.m["red"], out, "mkv", "480p", 0, 5, Q)
        self.run_cmd(cmd)
        info = probe(FFMPEG, out)
        self.assertEqual(info["h"], 360)  # độ phân giải chỉ hạ khi nguồn cao hơn mức chọn
        self.assertAlmostEqual(info["dur"], 6.0, delta=0.2)

    def test_cut_exact(self):
        out = self.m["red"].with_name("cut.mp4")
        self.run_cmd(cut_cmd(FFMPEG, self.m["red"], out, 1.0, 2.0, Q))
        self.assertAlmostEqual(probe(FFMPEG, out)["dur"], 2.0, delta=0.2)

    def test_orient_vertical_has_requested_size(self):
        out = self.m["red"].with_name("vertical.mp4")
        self.run_cmd(orient_cmd(FFMPEG, self.m["red"], out, "Dọc 9:16", "Nền mờ", "480p", Q))
        info = probe(FFMPEG, out)
        self.assertEqual((info["w"], info["h"]), (480, 852))

    def test_sequence_merge_fits_leave_no_black_bars(self):
        """Ghép nối tiếp clip khác tỉ lệ: Phủ kín và Nền mờ không để lại viền đen, Viền đen thì có."""
        files = [self.m["small"], self.m["red"]]
        infos = [probe(FFMPEG, f) for f in files]
        black = {}
        for i, fit in enumerate(FIT_MODES):
            out = self.m["red"].with_name(f"seq{i}.mp4")
            self.run_cmd(merge_cmd(FFMPEG, files, infos, out, "480p", Q, fit))
            black[fit] = black_fraction(out, at=5.0)  # giây 5 rơi vào clip red 16:9 trong khung 4:3
        self.assertLess(black[FIT_MODES[0]], 0.02)
        self.assertLess(black[FIT_MODES[1]], 0.02)
        self.assertGreater(black[FIT_MODES[3]], 0.1)

    def test_grid_output_matches_plan(self):
        files = [self.m["red"], self.m["blue"], self.m["green"], self.m["small"]]
        infos = [probe(FFMPEG, f) for f in files]
        for n, layout, shape, fit in ((2, GRID[0], SHAPES[0], FIT_MODES[0]), (4, GRID[0], SHAPES[1], FIT_MODES[1]),
                                      (3, GRID[1], SHAPES[0], FIT_MODES[0])):
            with self.subTest(n=n, layout=layout, shape=shape, fit=fit):
                out = self.m["red"].with_name(f"grid{n}.mp4")
                cmd = grid_cmd(FFMPEG, files[:n], infos[:n], out, layout, "480p", shape, fit, "Không tiếng", False, None, Q)
                self.run_cmd(cmd[:-1] + ["-t", "1", str(out)])
                w, h, _ = grid_plan(n, layout, "480p", shape, infos[:n])
                info = probe(FFMPEG, out)
                self.assertEqual((info["w"], info["h"]), (w, h))
                if fit != FIT_MODES[3]:
                    self.assertLess(black_fraction(out, at=0.5), 0.02)


if __name__ == "__main__":
    unittest.main()
