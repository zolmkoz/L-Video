"""Tiện ích dùng chung cho các test: tìm ffmpeg, tạo video mẫu, đo tỉ lệ điểm ảnh đen."""
import atexit
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FFMPEG = shutil.which("ffmpeg")
need_ffmpeg = unittest.skipUnless(FFMPEG, "không có ffmpeg trong PATH")


def display_available():
    try:
        import tkinter as tk
        root = tk.Tk()
        root.destroy()
        return True
    except Exception:
        return False


need_display = unittest.skipUnless(display_available(), "không có màn hình (chạy bằng xvfb-run)")

_MEDIA = {}


def _run(*args):
    subprocess.run([FFMPEG, "-v", "error", "-y", *args], check=True, stdin=subprocess.DEVNULL)


def media():
    """Video mẫu (tạo một lần cho cả phiên test): red 6 s ngang có tiếng, blue 5 s dọc có tiếng,
    green 4 s ngang không tiếng, small 4:3. Trả về dict tên → Path."""
    if _MEDIA:
        return _MEDIA
    folder = Path(tempfile.mkdtemp(prefix="lov_test_"))
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    enc = ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-g", "15"]
    _run("-f", "lavfi", "-i", "color=c=red:s=640x360:d=6:r=30", "-f", "lavfi", "-i", "sine=f=300:d=6",
         *enc, "-c:a", "aac", str(folder / "red.mp4"))
    _run("-f", "lavfi", "-i", "color=c=blue:s=360x640:d=5:r=30", "-f", "lavfi", "-i", "sine=f=500:d=5",
         *enc, "-c:a", "aac", str(folder / "blue.mp4"))
    _run("-f", "lavfi", "-i", "color=c=lime:s=640x360:d=4:r=30", *enc, str(folder / "green.mp4"))
    _run("-f", "lavfi", "-i", "gradients=s=640x480:d=4:r=30:c0=cyan:c1=lime:c2=blue:c3=white:speed=0.05",
         *enc, str(folder / "small.mp4"))
    _MEDIA.update({p.stem: p for p in folder.glob("*.mp4")})
    return _MEDIA


def black_fraction(path, at=1.0):
    """Tỉ lệ điểm ảnh gần đen ở khung hình tại giây `at` (0..1)."""
    raw = subprocess.run([FFMPEG, "-v", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
    return sum(1 for b in raw if b < 20) / max(len(raw), 1)


def dominant_color(path, at):
    """Màu chủ đạo ('red' | 'green' | 'blue') của khung hình tại giây `at`."""
    raw = subprocess.run([FFMPEG, "-v", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1",
                          "-vf", "scale=64:36", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True).stdout
    n = len(raw) // 3
    means = {name: sum(raw[i::3]) / n for i, name in enumerate(("red", "green", "blue"))}
    return max(means, key=means.get)
