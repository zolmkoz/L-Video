import unittest

from lovideo.timeline.feedback import remaining


class RemainingTest(unittest.TestCase):
    def test_remaining(self):
        self.assertEqual(remaining(0, None, 10), "")
        self.assertIn("10 giây", remaining(0, 0.5, 10))
        self.assertIn("1 phút 30", remaining(0, 0.25, 30))
