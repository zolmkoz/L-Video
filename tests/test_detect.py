import importlib.util
import unittest

from lovideo.timeline.detect import group, overlap

READY = all(importlib.util.find_spec(m) for m in ("numpy", "onnxruntime"))


class DetectTests(unittest.TestCase):
    def test_group_and_overlap(self):
        hits = [(1.0, {"Người": 1}), (2.0, {"Người": 2, "Xe máy": 1}), (20.0, {"Ô tô": 1})]
        self.assertEqual(group(hits), [(1.0, "Người ×2, Xe máy"), (20.0, "Ô tô")])
        self.assertEqual(overlap((0, 0, 1, 1), (2, 2, 3, 3)), 0)
        self.assertAlmostEqual(overlap((0, 0, 2, 2), (0, 0, 2, 2)), 1, places=5)


if __name__ == "__main__":
    unittest.main()
