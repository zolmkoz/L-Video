"""Đọc thông tin file (thời lượng, khung hình, tiếng), mô tả ngắn và lấy một khung hình."""

import base64
import re
import subprocess
from pathlib import Path

from lovideo.config import NO_WINDOW
from lovideo.util import fmt_time, to_seconds


_PROBES = {}  # nhớ kết quả đọc file: mỗi file chỉ phải đọc một lần, kể cả khi xử lý lô lớn

PROBE_OPTS = ["-analyzeduration", "100M", "-probesize", "100M"]


def with_probe(cmd):
    """Cho FFmpeg dò sâu hơn ở đầu file: cứu được video camera mà thông tin mã hoá đến muộn."""
    cmd = list(cmd)
    for i in reversed([i for i, x in enumerate(cmd) if x == "-i"]):
        cmd[i:i] = PROBE_OPTS
    return cmd


def explain_error(detail):
    """Dịch lỗi FFmpeg thường gặp sang lời dễ hiểu, giữ chi tiết gốc để tra cứu."""
    low = detail.lower()
    hints = (
        (("pps id out of range", "dimensions not set", "could not find codec parameters",
          "unspecified size"),
         "File thiếu thông tin mã hoá ở phần đầu (hay gặp ở video camera bị ngắt hoặc file bị cắt "
         "mất đoạn đầu). App đã thử dò sâu hơn mà vẫn không được. Thử: chức năng Sửa & lọc → "
         "Kỹ (nén lại), hoặc cắt bỏ vài giây đầu."),
        (("moov atom not found",),
         "File MP4 bị mất phần cuối (thường do ngắt điện lúc đang ghi) nên không đọc được. "
         "FFmpeg không cứu được loại lỗi này."),
        (("invalid data found",), "File hỏng hoặc không phải video hợp lệ. Thử chức năng Sửa & lọc."),
        (("no space left",), "Ổ đĩa đã đầy. Hãy giải phóng dung lượng hoặc chọn thư mục lưu khác."),
        (("permission denied", "access is denied"),
         "Không ghi được vào thư mục lưu. Hãy chọn thư mục khác."),
    )
    for keys, text in hints:
        if any(k in low for k in keys):
            return f"{text}\n\n(Chi tiết kỹ thuật: {detail[-200:].strip()})"
    return detail or "FFmpeg báo lỗi không rõ nguyên nhân."


def probe(ffmpeg, path):
    """Đọc thời lượng, hình và tiếng của một file."""
    try:
        st = Path(path).stat()
        key = (str(path), st.st_mtime_ns, st.st_size)
    except OSError:
        key = None
    if key in _PROBES:
        return dict(_PROBES[key])
    for extra in ([], PROBE_OPTS):  # không thấy kích thước hình thì dò sâu hơn
        text = subprocess.run([ffmpeg, "-hide_banner", *extra, "-i", str(path)], capture_output=True,
                              encoding="utf-8", errors="replace", creationflags=NO_WINDOW).stderr
        if re.search(r"Video: \w+.*?, \d{2,5}x\d{2,5}", text) or "Audio:" in text:
            break
    dur = re.search(r"Duration: (\d+:\d+:\d+\.\d+)", text)
    video = re.search(r"Video: (\w+).*?, (\d{2,5})x(\d{2,5})", text)
    audio = re.search(r"Audio: (\w+).*?, (\d+) Hz, ([^,\n]+)", text)
    fps = re.search(r"([\d.]+) fps", text)
    info = {"dur": to_seconds(dur[1]) if dur else 0, "video": None,
            "audio": audio.groups() if audio else None, "fps": fps[1] if fps else "30"}
    if video:
        w, h = int(video[2]), int(video[3])
        if re.search(r"(rotation of|rotate\s*:)\s*-?(90|270)\b", text):  # video quay dọc
            w, h = h, w
        info.update(video=video[1], w=w, h=h)
    if key and (info["video"] or info["audio"]):
        _PROBES[key] = info
    return dict(info)


def describe(info, size):
    """Một dòng mô tả file: khung hình, thời lượng, dung lượng."""
    mb = f"{size / 1048576:.1f} MB"
    if not info["video"] and not info["audio"]:
        return f"Không đọc được định dạng · {mb}"
    parts = []
    if info["video"]:
        w, h = info["w"], info["h"]
        shape = "dọc" if h > w else "ngang" if w > h else "vuông"
        parts.append(f"{w}x{h} ({shape})")
        try:
            parts.append(f"{float(info['fps']):g} fps")
        except ValueError:
            pass
    else:
        parts.append(f"{info['audio'][0]} {info['audio'][1]} Hz")
    if info["dur"]:
        parts.append(fmt_time(round(info["dur"])))
    return " · ".join(parts + [mb])


def frame_png(ffmpeg, src, t, w, h):
    """Một khung hình của video ở giây t, dạng PNG mã hoá base64 (rỗng nếu lỗi)."""
    cmd = with_probe([ffmpeg, "-hide_banner", "-v", "error", "-ss", str(t), "-i", str(src),
                      "-frames:v", "1", "-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease",
                      "-f", "image2pipe", "-vcodec", "png", "-"])
    try:
        data = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL, timeout=30,
                              creationflags=NO_WINDOW).stdout
    except (OSError, subprocess.TimeoutExpired):
        data = b""
    return base64.b64encode(data).decode("ascii")
