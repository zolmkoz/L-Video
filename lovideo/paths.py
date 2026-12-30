"""Đường dẫn gốc của app và các nơi tìm file đi kèm (ffmpeg.exe, icon.ico, libmpv, font.ttf).

Chạy từ mã nguồn: gốc là thư mục chứa lo_video.py. Đã đóng gói bằng PyInstaller: gốc là thư mục giải nén
tạm (_MEIPASS), và file thả cạnh file .exe cũng được tìm thấy."""
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(getattr(sys, "_MEIPASS", None) or Path(__file__).resolve().parent.parent)
ENTRY = ROOT / "lo_video.py"  # file khởi động: dùng khi khởi động lại app hoặc tạo lối tắt Gửi tới


ASSETS = "assets"  # thư mục gom ffmpeg.exe, libmpv-2.dll, icon.ico, font.ttf


def resource(name):
    """Đường dẫn file đi kèm app (khi đã đóng gói thì nằm trong exe)."""
    inside = ROOT / ASSETS / name
    return inside if inside.exists() else ROOT / name


def search_dirs():
    """Các thư mục sẽ tìm file đi kèm, theo thứ tự ưu tiên."""
    if getattr(sys, "frozen", False):
        beside = Path(sys.executable).parent
        return [Path(getattr(sys, "_MEIPASS", sys.executable)), beside, beside / ASSETS]
    return [ROOT / ASSETS, ROOT]


def find_ffmpeg():
    """Tìm FFmpeg: ưu tiên bản đóng gói trong app, rồi tới file cạnh app, cuối cùng là PATH."""
    name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    for folder in search_dirs():
        if (folder / name).exists():
            return str(folder / name)
    return shutil.which("ffmpeg")
