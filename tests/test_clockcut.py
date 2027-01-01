import unittest

from lovideo.timeline.clockcut import parse_command


class ParseTests(unittest.TestCase):
    def test_commands(self):
        a, b = 8 * 3600 + 51 * 60 + 3, 8 * 3600 + 55 * 60 + 40
        for text in ("cắt từ 8:51:03 đến 08h55p40s", "8h51p03s-8h55p40", "từ 08 giờ 51 phút 3 giây tới 8g55:40"):
            self.assertEqual(parse_command(text), (a, b), text)
        self.assertEqual(parse_command("8h51-8h55"), (31860, 32100))
        self.assertEqual(parse_command("08:51 lấy 5 phút"), (31860, 32160))
        self.assertEqual(parse_command("23:59 đến 0:01"), (86340, 86460))
        for text in ("cắt 8:51", "xin chào", "8:75 đến 9:00 đến 10:00"):
            self.assertIsNone(parse_command(text), text)

    def test_names(self):
        from pathlib import Path
        from lovideo.timeline.clockcut import name_start, out_name
        path = Path("Camera5_20261215115959_20261215132035_51.mp4")
        self.assertEqual(name_start(path).hour, 11)
        self.assertEqual(out_name(path, 46800, 46860), "2026-12-15_13h00m00s-13h01m00s")
        self.assertIsNone(name_start(Path("phuc.mp4")))
