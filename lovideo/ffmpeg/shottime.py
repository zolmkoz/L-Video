"""Giờ quay của video: đọc từ tên file hoặc từ giờ sửa file."""

import re
from datetime import datetime


def name_time(path):
    """Giờ quay đọc từ tên file (20261215_073121 hoặc 15122026_073121); không có thì None."""
    m = re.search(r"(?<!\d)(\d{8})[_-]?(\d{6})(?!\d)", path.name)
    if m:
        for fmt in ("%Y%m%d", "%d%m%Y"):
            try:
                day = datetime.strptime(m[1] + m[2], fmt + "%H%M%S")
            except ValueError:
                continue
            if 2000 <= day.year <= 2100:
                return day.timestamp()
    return None


def shot_time(path):
    """Giờ quay để sắp xếp: từ tên file, không có thì lấy giờ sửa file."""
    found = name_time(path)
    if found is not None:
        return found
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def shot_start(path, dur):
    """Giờ bắt đầu quay. Giờ sửa file là lúc quay xong nên phải lùi lại đúng thời lượng clip."""
    found = name_time(path)
    if found is not None:
        return found
    try:
        return path.stat().st_mtime - dur
    except OSError:
        return 0.0
