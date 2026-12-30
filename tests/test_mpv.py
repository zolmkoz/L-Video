"""Kiểm thử trình phát mpv: dựng địa chỉ EDL (thuần tính toán) và phát thật nếu có libmpv."""
import time
import unittest

from lovideo.player import mpv
from tests.helpers import media, need_ffmpeg


class EdlTests(unittest.TestCase):
    def test_names_are_length_prefixed_in_bytes(self):
        name = "/tmp/Quay đẹp, bản 1;2 100% [x].mp4"
        url = mpv.edl_url([(name, 1.0, 2.5), ("/tmp/b.mp4", 0, 1)])
        self.assertTrue(url.startswith("edl://"))
        self.assertIn(f"%{len(name.encode('utf-8'))}%{name},1.000,2.500", url)
        second = "/tmp/b.mp4"
        self.assertTrue(url.endswith(f";%{len(second)}%{second},0.000,1.000"))  # dấu ; trong tên không lẫn với dấu ngăn cách


@unittest.skipUnless(mpv.find_library(), "không có libmpv")
@need_ffmpeg
class PlayerTests(unittest.TestCase):
    def wait(self, player, condition, limit=10):
        end = time.time() + limit
        state = player.poll()
        while time.time() < end and not condition(state):
            time.sleep(0.03)
            state = player.poll()
        return state

    def test_timeline_duration_seek_play_and_close(self):
        m = media()
        player = mpv.MpvPlayer(options={"vo": "null", "ao": "null"})
        try:
            player.load(mpv.edl_url([(m["red"], 1, 2), (m["blue"], 0, 2), (m["green"], 1, 1.5)]), paused=True)
            state = self.wait(player, lambda s: s["ready"])
            self.assertTrue(state["ready"], state["error"])
            self.assertAlmostEqual(state["dur"], 5.5, delta=0.15)  # clip không tiếng ở giữa vẫn đúng độ dài
            player.seek(3.0)
            state = self.wait(player, lambda s: abs((s["pos"] or 0) - 3.0) < 0.1)
            self.assertAlmostEqual(state["pos"], 3.0, delta=0.1)
            player.play()
            time.sleep(1.0)
            self.assertGreater(player.poll()["pos"], 3.5)
            player.pause()
        finally:
            player.close()
            player.close()  # đóng hai lần không lỗi

    def test_missing_file_reports_an_error(self):
        player = mpv.MpvPlayer(options={"vo": "null", "ao": "null"})
        try:
            player.load(mpv.edl_url([("/không/có/file.mp4", 0, 1)]), paused=True)
            state = self.wait(player, lambda s: s["error"] or s["ready"], limit=8)
            self.assertFalse(state["ready"])
            self.assertTrue(state["error"])
        finally:
            player.close()


if __name__ == "__main__":
    unittest.main()
