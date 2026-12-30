"""Tiện ích nhỏ dùng chung: thời gian, tên file đầu ra, sắp xếp, mở file/thư mục."""

import os
import re
import subprocess
import sys
from pathlib import Path


def eta_text(percent, left):
    minutes, seconds = divmod(int(left), 60)
    time_left = f"{minutes} phút {seconds} giây" if minutes else f"{seconds} giây"
    return f"{percent:.0f}% · còn {time_left}"


def to_seconds(text):
    total = 0.0
    for part in text.strip().replace(",", ".").split(":"):
        total = total * 60 + float(part)
    return total


def read_time(text):
    """Đọc thời gian người dùng gõ, báo lỗi dễ hiểu."""
    try:
        value = to_seconds(text)
    except ValueError:
        raise ValueError(f"Thời gian '{text.strip()}' chưa đúng. "
                         "Nhập số giây, phút:giây hoặc giờ:phút:giây.") from None
    if value < 0:
        raise ValueError("Thời gian không được âm.")
    return value


def fmt_time(sec):
    """Giây → 'p:gg' hoặc 'g:pp:gg', giữ một số lẻ nếu có."""
    sec = max(float(sec), 0.0)
    whole = int(sec)
    tenth = round(sec - whole, 1)
    if tenth >= 1:
        whole, tenth = whole + 1, 0
    hours, rest = divmod(whole, 3600)
    minutes, seconds = divmod(rest, 60)
    text = f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"
    return text + (f"{tenth:.1f}"[1:] if tenth else "")


def output_path(folder, stem, ext):
    """Không bao giờ ghi đè file đã có."""
    out, n = Path(folder) / f"{stem}.{ext}", 1
    while out.exists():
        out, n = Path(folder) / f"{stem}_{n}.{ext}", n + 1
    return out


def natural_key(path):
    """Xếp tên theo số: file2 đứng trước file10."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", path.name)]


def size_text(a, b):
    mb = lambda n: f"{n / 1048576:.0f}" if n >= 10 * 1048576 else f"{n / 1048576:.1f}"
    text = f"{mb(a)} → {mb(b)} MB"
    return text + (f" (−{round((1 - b / a) * 100)}%)" if a and b < a else "")


def reveal(path):
    """Mở thư mục và chọn sẵn file; file đã bị di chuyển hoặc xoá thì mở thư mục chứa nó."""
    path = Path(path)
    if os.name != "nt":
        return
    if path.exists():
        subprocess.Popen(f'explorer /select,"{path}"')
    else:
        folder = next((q for q in path.parents if q.exists()), None)
        if folder:
            os.startfile(folder)


def open_file(path):
    """Mở file bằng chương trình mặc định của hệ điều hành."""
    if os.name == "nt":
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])
