"""Hàm thuần cho hít mép, mốc sự việc và phóng to khung xem trước."""

from dataclasses import dataclass
from pathlib import Path

SNAP_PX = 8  # khoảng cách (điểm ảnh) để hít vào mép
MAX_ZOOM = 16.0


@dataclass
class Mark:
    """Mốc sự việc, gắn vào giây trong file gốc nên cắt hay dời clip không làm mốc lệch."""
    path: Path
    t: float
    note: str = ""


def snap(value, points, limit):
    """Điểm gần `value` nhất nếu cách không quá `limit` giây, không thì None."""
    best = min(points, key=lambda p: abs(p - value), default=None)
    return best if best is not None and abs(best - value) <= limit else None


def mark_time(project, mark):
    """Giây trên timeline của mốc, hoặc None nếu đoạn đó đã bị cắt khỏi timeline."""
    placed = [(c, s) for s, c in zip(project.starts(), project.clips)]
    placed += [(c, c.start) for c in project.upper]
    for c, start in placed:
        if c.path == mark.path and c.src_in <= mark.t < c.src_out:
            return start + mark.t - c.src_in
    return None


def zoom_pan(zoom, pan, factor, point, view, video):
    """Phóng to/thu nhỏ sao cho chi tiết dưới con trỏ đứng yên.
    point, view, video là (x, y) theo điểm ảnh; pan tính theo phần của hình đã phóng (kiểu mpv).
    Trả về (zoom mới, (pan_x, pan_y))."""
    new = min(max(zoom * factor, 1.0), MAX_ZOOM)
    fit = min(view[0] / video[0], view[1] / video[1])
    out = []
    for axis in (0, 1):
        size = video[axis] * fit
        offset = point[axis] - view[axis] / 2
        under = offset / (size * zoom) - pan[axis]
        out.append(clamp_pan(offset / (size * new) - under, size * new, view[axis]))
    return new, tuple(out)


def clamp_pan(pan, scaled, view):
    """Không cho kéo hình ra khỏi khung: hình nhỏ hơn khung thì giữ ở giữa."""
    limit = max(scaled - view, 0.0) / (2 * scaled)
    return min(max(pan, -limit), limit)


def look_filter(look):
    """Bộ lọc FFmpeg gần giống thanh Độ sáng / Gamma của mpv (mỗi thanh -100…100)."""
    bright, gamma = look
    return f"eq=brightness={bright / 200:.3f}:gamma={2 ** (gamma / 100):.3f}"
