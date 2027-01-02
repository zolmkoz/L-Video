import unittest

from lovideo.timeline.clockocr import find_time, parse_clock


class ClockOcrTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_clock("50H74136 19:10:18 04/12/26"), 69018)
        self.assertEqual(parse_clock("22/12/2026 Tue 21:12/40"), 76360)
        self.assertIsNone(parse_clock("04/12/26"))

    def test_find_with_time_jump(self):
        read = lambda t: int(31860 + t + (30 if t >= 60 else 0))
        self.assertAlmostEqual(find_time(read, 120, 31877), 17, delta=0.1)
        self.assertAlmostEqual(find_time(read, 120, 31960), 70, delta=0.1)

    def test_outside_video(self):
        with self.assertRaises(ValueError):
            find_time(lambda t: int(1000 + t), 60, 5000)


class SegmentsTest(unittest.TestCase):
    def test_jump_and_misread(self):
        from lovideo.timeline.clockocr import segments
        samples = [(t, 1000 + t) for t in range(10)] + [(t, 5000 + t) for t in range(10, 20)]
        samples[4] = (4, 77)  # một lần đọc nhầm
        self.assertEqual(len(segments(samples)), 2)
        self.assertEqual(len(segments(samples[:10])), 1)
