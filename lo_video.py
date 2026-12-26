"""Chuyển đổi, cắt, ghép âm thanh và video bằng FFmpeg, chạy hoàn toàn trên máy."""
import base64
import json
import math
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, font, messagebox, ttk
from types import SimpleNamespace

import timeline  # trình chỉnh sửa timeline (file timeline.py cùng thư mục)

try:  # kéo thả file (không có thư viện thì app vẫn chạy)
    from tkinterdnd2 import DND_FILES, TkinterDnD
except ImportError:
    TkinterDnD = None
try:  # tiếng báo khi xong việc (chỉ có trên Windows)
    import winsound
except ImportError:
    winsound = None
APP_NAME = "Lò Video"  # tên hiện trên cửa sổ và trong phần Giới thiệu
AUTHOR = "Made by zolmkoz"  # người tạo app, hiện ở cuối cửa sổ và trong phần Giới thiệu
VERSION = "2.1"
UI_FONT = "Segoe UI"
BG, ACCENT, TEXT, MUTED, LINE = "#f3f4f6", "#2563eb", "#111827", "#6b7280", "#d1d5db"
SENDTO = Path(os.environ.get("APPDATA", ".")) / "Microsoft" / "Windows" / "SendTo" / "Lò Video.lnk"
SETTINGS = Path.home() / ".lo_video.json"  # nơi ghi nhớ cài đặt

QUALITY = {  # mức chất lượng: CRF/preset cho hình, bitrate hoặc mức nén cho tiếng
    "Nhỏ gọn": {"crf": 28, "preset": "fast", "vp9": 36, "vabr": "128k",
                "mp3": "5", "m4a": "128k", "ogg": "3", "opus": "96k"},
    "Cân bằng": {"crf": 23, "preset": "medium", "vp9": 32, "vabr": "160k",
                 "mp3": "2", "m4a": "192k", "ogg": "5", "opus": "128k"},
    "Cao (chậm hơn)": {"crf": 18, "preset": "slow", "vp9": 27, "vabr": "256k",
                       "mp3": "0", "m4a": "256k", "ogg": "7", "opus": "192k"},
}
DEFAULT_QUALITY = "Cân bằng"


def load_settings():
    try:
        data = json.loads(SETTINGS.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError
    except (OSError, ValueError):
        data = {}
    folder = data.get("folder")
    return {
        "folder": folder if isinstance(folder, str) and Path(folder).is_dir() else "",
        "gpu": bool(data.get("gpu", True)),
        "quality": data.get("quality") if data.get("quality") in QUALITY else DEFAULT_QUALITY,
        "sound": bool(data.get("sound", True)),
        "ui": "classic" if data.get("ui") == "classic" else "modern",
        "parallel": 2 if data.get("parallel") == 2 else 1,
        "tab": data["tab"] if isinstance(data.get("tab"), int) and data["tab"] >= 0 else 0,
    }


def save_settings(settings):
    try:
        SETTINGS.write_text(json.dumps(settings), encoding="utf-8")
    except OSError:
        pass


def eta_text(percent, left):
    minutes, seconds = divmod(int(left), 60)
    time_left = f"{minutes} phút {seconds} giây" if minutes else f"{seconds} giây"
    return f"{percent:.0f}% · còn {time_left}"


AUDIO = ("mp3", "m4a", "wav", "ogg", "opus", "flac")
VIDEO = ("mp4", "mkv", "mov", "webm")
SIZES = ["Giữ nguyên", "1080p", "720p", "480p"]
ORIENT_SIZES = ["1080p", "720p", "480p"]
RATIOS = {  # tên: (rộng, cao, đuôi tên file)
    "Dọc 9:16": (9, 16, "_doc"),
    "Ngang 16:9": (16, 9, "_ngang"),
    "Vuông 1:1": (1, 1, "_vuong"),
}
FITS = ["Nền mờ", "Viền đen", "Cắt vừa khung"]
FIT_MODES = ["Phủ kín (cắt mép)", "Nền mờ (thấy đủ hình)", "Kéo giãn (có thể méo)", "Viền đen"]
SHAPES = ["Tự động (khớp camera)", "Ngang 16:9", "Dọc 9:16", "Vuông 1:1"]
SHRINK = ["Tăng tốc (timelapse)", "Bỏ đoạn tĩnh"]
SPEEDS = ["2x", "4x", "8x", "16x", "32x", "60x"]
SENS = {"Nhạy cao": (384, 192), "Vừa": (768, 320), "Nhạy thấp": (1536, 640)}  # ngưỡng mpdecimate
ORIENT_PRESETS = {  # mẫu: (tỉ lệ, kiểu lấp khung, độ phân giải)
    "Tự chọn": None,
    "TikTok / Reels / Shorts": ("Dọc 9:16", "Nền mờ", "1080p"),
    "YouTube": ("Ngang 16:9", "Nền mờ", "1080p"),
    "Facebook / Instagram (vuông)": ("Vuông 1:1", "Nền mờ", "1080p"),
}
ZIP_PRESETS = {"Tự nhập": None, "Email · 10 MB": 10, "Zalo / Messenger · 25 MB": 25,
               "Gửi nhanh · 5 MB": 5}
CUT_MODES = ["Cắt một đoạn (Từ - Đến)", "Cắt nhiều đoạn",
             "Chia thành N phần bằng nhau", "Chia mỗi phần dài X"]
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # ẩn cửa sổ đen trên Windows


def audio_args(fmt, q):
    return {
        "mp3": ["-c:a", "libmp3lame", "-q:a", q["mp3"]],
        "m4a": ["-c:a", "aac", "-b:a", q["m4a"]],
        "wav": ["-c:a", "pcm_s16le"],
        "ogg": ["-c:a", "libvorbis", "-q:a", q["ogg"]],
        "opus": ["-c:a", "libopus", "-b:a", q["opus"]],
        "flac": ["-c:a", "flac"],
    }[fmt]


def h264(q):
    return ["-c:v", "libx264", "-crf", str(q["crf"]), "-preset", q["preset"],
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", q["vabr"]]


def video_args(fmt, q):
    if fmt == "webm":
        return ["-c:v", "libvpx-vp9", "-crf", str(q["vp9"]), "-b:v", "0", "-c:a", "libopus"]
    return h264(q)


def find_ffmpeg():
    """Tìm FFmpeg: ưu tiên bản đóng gói trong app, rồi tới file cạnh app, cuối cùng là PATH."""
    name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    if getattr(sys, "frozen", False):
        folders = [Path(getattr(sys, "_MEIPASS", sys.executable)), Path(sys.executable).parent]
    else:
        folders = [Path(__file__).parent]
    for folder in folders:
        if (folder / name).exists():
            return str(folder / name)
    return shutil.which("ffmpeg")


def resource(name):
    """Đường dẫn file đi kèm app (khi đã đóng gói thì nằm trong exe)."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / name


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


def output_path(folder, stem, ext):
    """Không bao giờ ghi đè file đã có."""
    out, n = Path(folder) / f"{stem}.{ext}", 1
    while out.exists():
        out, n = Path(folder) / f"{stem}_{n}.{ext}", n + 1
    return out


def base_cmd(ffmpeg):
    return [ffmpeg, "-hide_banner", "-v", "error", "-nostats", "-progress", "pipe:1", "-n"]


def convert_cmd(ffmpeg, src, out, fmt, size, start, length, q, norm=False):
    cmd = base_cmd(ffmpeg)
    if fmt == "gif":
        cmd += ["-ss", str(start), "-t", str(length)]
    cmd += ["-i", str(src)]
    if fmt in AUDIO:
        cmd += ["-vn", *(["-af", LOUDNORM] if norm else []), *audio_args(fmt, q)]
    elif fmt == "gif":
        cmd += ["-filter_complex",
                "fps=12,scale='min(480,iw)':-1:flags=lanczos,"
                "split[a][b];[a]palettegen[p];[b][p]paletteuse", "-loop", "0"]
    else:
        h = "ih" if size == SIZES[0] else f"min({size[:-1]},ih)"
        cmd += ["-vf", f"scale=-2:'trunc({h}/2)*2'", *(["-af", LOUDNORM] if norm else []),
                *video_args(fmt, q)]
    return cmd + [str(out)]


def fit_filter(src, w, h, fit, tag):
    """Đưa một hình về đúng w×h theo cách lấp khung đã chọn.
    Chuỗi trả về đi từ nhãn `src` (vd '[0:v:0]') tới nhãn `[tag]`."""
    cover = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
    inside = f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2"
    if fit == FIT_MODES[0]:  # phủ kín: phóng to vừa đủ rồi cắt phần thừa ở mép
        return f"{src}{cover},setsar=1[{tag}]"
    if fit == FIT_MODES[1]:  # nền mờ: hình gốc nguyên vẹn nằm giữa, nền là chính nó phóng to và làm mờ
        radius = max(4, min(w, h) // 30)
        return (f"{src}split[{tag}a][{tag}b];[{tag}a]{cover},boxblur={radius}:2[{tag}c];"
                f"[{tag}b]{inside}[{tag}d];"
                f"[{tag}c][{tag}d]overlay=(W-w)/2:(H-h)/2,setsar=1[{tag}]")
    if fit == FIT_MODES[2]:  # kéo giãn: lấp đầy ô, chấp nhận hình hơi méo
        return f"{src}scale={w}:{h},setsar=1[{tag}]"
    return f"{src}{inside},pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1[{tag}]"  # viền đen


def merge_cmd(ffmpeg, files, infos, out, size, q, fit=FIT_MODES[3], norm=False):
    """Ghép nối tiếp có nén lại: đưa mọi video về cùng khung hình theo cách lấp khung đã chọn."""
    w, h = infos[0]["w"], infos[0]["h"]
    if size != SIZES[0]:
        target = int(size[:-1])
        ratio = target / min(w, h)
        w, h = w * ratio, h * ratio
    w, h = int(w) // 2 * 2, int(h) // 2 * 2
    cmd, parts, labels = base_cmd(ffmpeg), [], ""
    for i, (src, info) in enumerate(zip(files, infos)):
        cmd += ["-i", str(src)]
        parts.append(fit_filter(f"[{i}:v:0]", w, h, fit, f"f{i}"))
        parts.append(f"[f{i}]fps={infos[0]['fps']},format=yuv420p[v{i}]")
        source = (f"[{i}:a:0]{LOUDNORM + ',' if norm else ''}aresample=48000,"
                  "aformat=channel_layouts=stereo,apad"
                  if info["audio"] else "anullsrc=r=48000:cl=stereo")
        parts.append(f"{source},atrim=duration={info['dur']}[a{i}]")
        labels += f"[v{i}][a{i}]"
    parts.append(f"{labels}concat=n={len(files)}:v=1:a=1[v][a]")
    return cmd + ["-filter_complex", ";".join(parts), "-map", "[v]", "-map", "[a]",
                  *h264(q), str(out)]


def fast_merge_cmd(ffmpeg, files, listfile, out):
    """Ghép nhanh, giữ nguyên chất lượng. Chỉ dùng cho các file cùng thông số."""
    lines = ["file '%s'" % str(f).replace("'", "'\\''") for f in files]
    Path(listfile).write_text("\n".join(lines), encoding="utf-8")
    return base_cmd(ffmpeg) + ["-f", "concat", "-safe", "0", "-i", str(listfile),
                               "-map", "0:v:0", "-map", "0:a?", "-c", "copy", str(out)]


def copy_cmd(ffmpeg, src, out, start=0, length=None):
    """Đổi định dạng hoặc cắt mà không nén lại."""
    cmd = base_cmd(ffmpeg) + (["-ss", str(start)] if start else []) + ["-i", str(src)]
    if length:
        cmd += ["-t", str(length)]
    return cmd + ["-map", "0:v:0", "-map", "0:a?", "-c", "copy",
                  "-avoid_negative_ts", "make_zero", str(out)]


def cut_cmd(ffmpeg, src, out, start, length, q):
    """Cắt chính xác: nén lại đoạn được chọn."""
    return base_cmd(ffmpeg) + ["-ss", str(start), "-i", str(src), "-t", str(length),
                               "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", *h264(q), str(out)]


def orient_cmd(ffmpeg, src, out, ratio, fit, side, q):
    """Đổi khung hình dọc ↔ ngang ↔ vuông: nền mờ, viền đen hoặc cắt vừa khung."""
    rw, rh, _ = RATIOS[ratio]
    short = int(side[:-1])
    w = short * rw // rh if rw > rh else short
    h = short * rh // rw if rh > rw else short
    w, h = w // 2 * 2, h // 2 * 2
    inside = f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2"
    cover = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
    if fit == FITS[0]:
        graph = (f"[0:v:0]split[a][b];[a]{cover},boxblur=20:3[bg];[b]{inside}[fg];"
                 f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p[v]")
    elif fit == FITS[1]:
        graph = (f"[0:v:0]{inside},pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,"
                 "setsar=1,format=yuv420p[v]")
    else:
        graph = f"[0:v:0]{cover},setsar=1,format=yuv420p[v]"
    return base_cmd(ffmpeg) + ["-i", str(src), "-filter_complex", graph,
                               "-map", "[v]", "-map", "0:a?", *h264(q), str(out)]


def find_font():
    """Phông chữ dùng để vẽ chữ lên video (có dấu tiếng Việt)."""
    if os.name == "nt":
        fonts = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        found = [fonts / n for n in ("segoeui.ttf", "arial.ttf", "tahoma.ttf")]
    else:
        found = [Path(x) for x in (
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/TTF/DejaVuSans.ttf",
            "/Library/Fonts/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf")]
    for font_file in [resource("font.ttf")] + found:
        if font_file.exists():
            return font_file
    raise ValueError("Không tìm thấy phông chữ trên máy để vẽ chữ lên video.")


def fpath(path):
    """Đường dẫn dùng bên trong filter FFmpeg: dùng dấu /, thoát dấu : của ổ đĩa, bọc nháy đơn."""
    text = Path(path).as_posix()
    if "'" in text:
        raise ValueError("Đường dẫn thư mục tạm có dấu nháy đơn (') nên không vẽ được chữ lên hình.")
    return "'" + text.replace(":", "\\:") + "'"


def write_text(folder, name, content):
    """Ghi nội dung chữ ra file tạm cho drawtext đọc (tránh mọi rắc rối về ký tự đặc biệt)."""
    file = Path(folder) / name
    file.write_text(content, encoding="utf-8")
    return file


TIME_SOURCES = ["Tên file (mặc định)", "Tự nhập"]


def manual_stamp(parts):
    """Ngày giờ người dùng gõ (ngày, tháng, năm, giờ, phút, giây) -> giây kể từ 1970 theo giờ máy."""
    d, mo, y, h, mi, sec = (int(str(x).strip()) for x in parts)
    if not 1970 <= y <= 2100:
        raise ValueError("năm ngoài khoảng 1970–2100")
    return datetime(y, mo, d, h, mi, sec).timestamp()


def stamp_text(start, fmt):
    """Chữ đồng hồ chạy theo video: giờ bắt đầu quay + thời gian đã phát."""
    return "%{pts:localtime:" + f"{int(start)}:{fmt}" + "}"


def text_filter(src, tag, textfile, font, size, pos, margin, expand=True):
    """Vẽ chữ đọc từ file lên hình, nền đen mờ cho dễ đọc."""
    xy = TEXT_XY[pos].format(m=margin)
    return (f"{src}drawtext=fontfile={fpath(font)}:textfile={fpath(textfile)}"
            f"{'' if expand else ':expansion=none'}:fontsize={size}:fontcolor=white:"
            f"box=1:boxcolor=black@0.55:boxborderw={max(4, size // 4)}:{xy}[{tag}]")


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


def mark_cmd(ffmpeg, src, out, info, o, work, start, q):
    """Chèn giờ quay (chạy theo video), chữ tuỳ ý và logo lên video."""
    w, h = info["w"], info["h"]
    size, margin = max(14, h // 28), max(8, w // 50)
    cmd = base_cmd(ffmpeg) + ["-i", str(src)]
    parts, cur, n = [], "[0:v:0]", 0
    font = find_font() if o["time"] or o["text"] else None
    if o["time"]:
        file = write_text(work, "time.txt", stamp_text(start, TIME_FORMATS[o["time_fmt"]]))
        n += 1
        parts.append(text_filter(cur, f"s{n}", file, font, size, o["time_pos"], margin))
        cur = f"[s{n}]"
    if o["text"]:
        file = write_text(work, "text.txt", o["text"])
        n += 1
        parts.append(text_filter(cur, f"s{n}", file, font, size, o["text_pos"], margin, False))
        cur = f"[s{n}]"
    if o["logo"]:
        cmd += ["-i", str(o["logo"])]
        logo_w = max(16, int(w * o["logo_pct"] / 100) // 2 * 2)
        parts.append(f"[1:v:0]scale={logo_w}:-2,format=rgba,"
                     f"colorchannelmixer=aa={o['logo_alpha'] / 100:g}[lg]")
        n += 1
        parts.append(f"{cur}[lg]overlay={LOGO_XY[o['logo_pos']].format(m=margin)}[s{n}]")
        cur = f"[s{n}]"
    parts.append(f"{cur}format=yuv420p[v]")
    return cmd + ["-filter_complex", ";".join(parts), "-map", "[v]", "-map", "0:a?",
                  *h264(q), str(out)]


def mask_cmd(ffmpeg, src, out, info, regions, style, q):
    """Che các vùng (tỉ lệ so với khung hình) bằng làm mờ, mosaic hoặc phủ đen, suốt cả video."""
    w, h = info["w"], info["h"]
    parts, cur = [], "[0:v:0]"
    for i, (fx, fy, fw, fh) in enumerate(regions):
        x, y = min(int(fx * w) // 2 * 2, w - 4), min(int(fy * h) // 2 * 2, h - 4)
        rw = max(2, min(int(fw * w), w - x) // 2 * 2)
        rh = max(2, min(int(fh * h), h - y) // 2 * 2)
        if style == MASK_STYLES[2]:
            parts.append(f"{cur}drawbox=x={x}:y={y}:w={rw}:h={rh}:color=black:t=fill[m{i}]")
        else:
            if style == MASK_STYLES[0]:
                effect = f"boxblur={max(2, min(rw, rh) // 6)}:3"
            else:  # mosaic: thu nhỏ rồi phóng lại không làm mịn
                block_px = max(4, min(rw, rh) // 6)
                effect = (f"scale={max(2, rw // block_px)}:{max(2, rh // block_px)},"
                          f"scale={rw}:{rh}:flags=neighbor")
            parts.append(f"{cur}split[o{i}][c{i}];[c{i}]crop={rw}:{rh}:{x}:{y},{effect}[p{i}];"
                         f"[o{i}][p{i}]overlay={x}:{y}[m{i}]")
        cur = f"[m{i}]"
    parts.append(f"{cur}format=yuv420p[v]")
    return base_cmd(ffmpeg) + ["-i", str(src), "-filter_complex", ";".join(parts),
                               "-map", "[v]", "-map", "0:a?", *h264(q), str(out)]


def enhance_cmd(ffmpeg, src, out, mode, level, q):
    """Làm sáng video tối hoặc chống rung hình."""
    vf = (BRIGHT if mode == FIX[2] else STAB)[level] + ",scale=trunc(iw/2)*2:trunc(ih/2)*2"
    return base_cmd(ffmpeg) + ["-i", str(src), "-vf", vf, *h264(q), str(out)]


def compress_cmd(ffmpeg, src, out, info, mb):
    """Tính bitrate để file ra xấp xỉ dung lượng mong muốn."""
    audio = 96 if info["audio"] else 0
    video = int(mb * 8192 * 0.92 / info["dur"]) - audio
    if video < 100:
        raise ValueError("Dung lượng quá nhỏ so với độ dài video. Hãy tăng số MB hoặc cắt ngắn.")
    side = 480 if video < 800 else 720 if video < 2000 else 0
    scale = "scale=trunc(iw/2)*2:trunc(ih/2)*2"
    if side:  # hạ cạnh ngắn để hình đỡ vỡ
        scale = (f"scale='if(gt(iw,ih),-2,min({side},trunc(iw/2)*2))':"
                 f"'if(gt(iw,ih),min({side},trunc(ih/2)*2),-2)'")
    return base_cmd(ffmpeg) + [
        "-i", str(src), "-vf", scale, "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-b:v", f"{video}k", "-maxrate", f"{video}k", "-bufsize", f"{video * 2}k",
        "-c:a", "aac", "-b:a", "96k", str(out)]


def shrink_cmd(ffmpeg, src, out, info, mode, speed, sens, q):
    """Rút ngắn video camera: tăng tốc, hoặc bỏ các khung hình gần như không đổi."""
    even = "scale=trunc(iw/2)*2:trunc(ih/2)*2"
    if mode == SHRINK[0]:
        try:
            fps = min(30.0, float(info["fps"]) * speed)
        except ValueError:
            fps = 30.0
        vf = f"setpts=PTS/{speed},fps={fps:g},{even}"
    else:
        hi, lo = SENS[sens]
        vf = f"mpdecimate=hi={hi}:lo={lo}:frac=0.33,setpts=N/FRAME_RATE/TB,{even}"
    return base_cmd(ffmpeg) + ["-i", str(src), "-an", "-vf", vf, *h264(q), str(out)]


AUDIO_EXT = {".mp3", ".m4a", ".wav", ".ogg", ".opus", ".flac", ".aac", ".wma"}
MEDIA_EXT = AUDIO_EXT | {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".ts", ".mts", ".flv",
                         ".wmv", ".mpg", ".mpeg", ".dav", ".h264", ".3gp"}
MERGE_MODES = ["Nối tiếp nhau", "Nhiều camera trên 1 màn hình"]
GRID = ["Lưới đều", "1 hình lớn + các hình nhỏ"]
FIX = ["Sửa file lỗi", "Khử nhiễu hình & tiếng", "Làm sáng video tối", "Chống rung hình"]
REPAIR = ["Nhanh (đóng gói lại)", "Kỹ (nén lại, chậm hơn)"]
VDEN = {"Không": None, "Nhẹ": "hqdn3d=2:1.5:3:3", "Vừa": "hqdn3d=4:3:6:4.5",
        "Mạnh": "hqdn3d=8:6:10:8"}
ADEN = {"Không": None, "Nhẹ": "afftdn=nr=8:nf=-35", "Vừa": "afftdn=nr=15:nf=-30",
        "Mạnh": "afftdn=nr=25:nf=-25"}
LEVELS = ["Nhẹ", "Vừa", "Mạnh"]
BRIGHT = {  # làm sáng video tối; mức Vừa/Mạnh kèm giảm hạt vì kéo sáng làm nhiễu lộ rõ hơn
    "Nhẹ": "eq=brightness=0.04:contrast=1.08:gamma=1.15",
    "Vừa": "eq=brightness=0.06:contrast=1.15:gamma=1.35:saturation=1.1,hqdn3d=2:1.5:3:3",
    "Mạnh": "eq=brightness=0.08:contrast=1.2:gamma=1.7:saturation=1.15,hqdn3d=4:3:6:4.5"}
STAB = {"Nhẹ": "deshake=rx=16:ry=16", "Vừa": "deshake=rx=32:ry=32", "Mạnh": "deshake=rx=64:ry=64"}
LOUDNORM = "loudnorm=I=-16:TP=-1.5:LRA=11"  # chuẩn hoá về mức nghe thoải mái, như YouTube
POSITIONS = ["Trên trái", "Trên phải", "Dưới trái", "Dưới phải", "Giữa"]
TEXT_XY = {"Trên trái": "x={m}:y={m}", "Trên phải": "x=w-text_w-{m}:y={m}",
           "Dưới trái": "x={m}:y=h-text_h-{m}", "Dưới phải": "x=w-text_w-{m}:y=h-text_h-{m}",
           "Giữa": "x=(w-text_w)/2:y=(h-text_h)/2"}
LOGO_XY = {"Trên trái": "{m}:{m}", "Trên phải": "W-w-{m}:{m}", "Dưới trái": "{m}:H-h-{m}",
           "Dưới phải": "W-w-{m}:H-h-{m}", "Giữa": "(W-w)/2:(H-h)/2"}
TIME_FORMATS = {"Ngày và giờ": "%d/%m/%Y %H\\:%M\\:%S", "Chỉ giờ": "%H\\:%M\\:%S"}
LOGO_SIZES = ["5%", "10%", "15%", "20%", "30%"]
LOGO_ALPHAS = ["100%", "80%", "60%", "40%"]
NAME_MODES = ["Không ghi tên", "CAM 1, CAM 2…", "Tên file"]
AUDIO_PICK = ["Không tiếng", "Camera 1", "Camera 2", "Camera 3", "Camera 4", "Camera 5",
              "Trộn tất cả camera"]
MASK_STYLES = ["Làm mờ", "Mosaic (ô vuông)", "Phủ đen"]


def natural_key(path):
    """Xếp tên theo số: file2 đứng trước file10."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", path.name)]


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


def edges(total, parts):
    """Các mốc chia đều `total` thành `parts` phần, mốc nào cũng chẵn và khít, không hở một điểm ảnh."""
    return [round(total * i / parts / 2) * 2 for i in range(parts + 1)]


def grid_plan(n, layout, size, shape, infos):
    """Chọn khung ra và vị trí từng ô (x, y, rộng, cao) cho n camera.

    Tự động: khung được dựng theo tỉ lệ thật của các camera nên ô gần như không phải cắt
    hay thêm viền. Chọn Ngang/Dọc/Vuông thì khung cố định và số cột × hàng được chọn sao
    cho ô vẫn giống tỉ lệ camera nhất. Ô luôn bằng nhau; hàng cuối thiếu camera thì các ô
    của hàng đó giãn ra cho kín, không để lại khoảng đen."""
    clamp = lambda v, lo, hi: min(max(v, lo), hi)
    aspects = [clamp(i["w"] / i["h"], 0.4, 3.0) for i in infos]
    typical = sorted(aspects)[len(aspects) // 2]
    short = {"720p": 720, "480p": 480}.get(size, 1080)
    long_ = short * 16 // 9 // 2 * 2  # cạnh dài, luôn chẵn
    fixed = shape != SHAPES[0]
    bw, bh = {SHAPES[2]: (short, long_), SHAPES[3]: (short, short)}.get(shape, (long_, short))

    def canvas(aspect):  # khung tự động: vừa trong hộp bw×bh, đúng tỉ lệ `aspect`
        if fixed:
            return bw, bh
        w, h = (bw, bw / aspect) if aspect >= bw / bh else (bh * aspect, bh)
        return max(2, round(w / 2) * 2), max(2, round(h / 2) * 2)

    if layout == GRID[1] and n >= 2:  # 1 hình lớn + (n-1) hình nhỏ bằng nhau
        m, first = n - 1, aspects[0]
        rest = sorted(aspects[1:])[m // 2]
        w, h = canvas(first + rest / m)
        if w >= h:  # hình lớn bên trái, các hình nhỏ xếp dọc bên phải
            share = first / (first + rest / m)
            big = round(w * (share if not fixed else clamp(share, 0.5, 0.78)) / 2) * 2
            ys = edges(h, m)
            return w, h, [(0, 0, big, h)] + [(big, ys[k], w - big, ys[k + 1] - ys[k])
                                             for k in range(m)]
        big = round(clamp(w / first, 0.4 * h, 0.7 * h) / 2) * 2  # khung dọc: hình lớn ở trên
        xs = edges(w, m)
        return w, h, [(0, 0, w, big)] + [(xs[k], big, xs[k + 1] - xs[k], h - big)
                                         for k in range(m)]
    target = bw / bh if fixed else 16 / 9
    best = None
    for cols in range(n, 0, -1):  # hoà điểm thì ưu tiên xếp ngang (nhiều cột hơn)
        rows = -(-n // cols)
        last = n - cols * (rows - 1)
        score = abs(math.log(cols * typical / rows / target)) + 0.5 * math.log(cols / last)
        if best is None or score < best[0] - 1e-6:
            best = (score, cols, rows, last)
    _, cols, rows, last = best
    w, h = canvas(cols * typical / rows)
    ys, cells = edges(h, rows), []
    for r in range(rows):
        k = cols if r < rows - 1 else last
        xs = edges(w, k)
        cells += [(xs[c], ys[r], xs[c + 1] - xs[c], ys[r + 1] - ys[r]) for c in range(k)]
    return w, h, cells


def grid_extras(files, infos, names, stamp, align, work):
    """Chuẩn bị nhãn tên ô, đồng hồ giờ quay và độ lệch căn giờ: ghi các file chữ tạm vào `work`."""
    n = len(files)
    starts = [shot_start(f, i["dur"]) for f, i in zip(files, infos)]
    offsets = [0.0] * n
    if align:
        stamps = [name_time(f) for f in files]
        if None in stamps:
            bad = files[stamps.index(None)].name
            raise ValueError(f"Không đọc được giờ quay từ tên file '{bad}'. Tên cần có dạng "
                             "20261215_073121 (ngày rồi giờ) thì mới căn theo giờ quay được.")
        first = min(stamps)
        offsets = [t - first for t in stamps]
        if max(offsets) > 7200:
            raise ValueError("Các camera quay cách nhau hơn 2 giờ, không căn theo giờ quay được.")
        starts = [first] * n  # sau khi căn, mọi camera cùng chạy một đồng hồ
    x = {"offsets": offsets, "labels": [None] * n, "stamps": [None] * n}
    if names != NAME_MODES[0] or stamp:
        x["font"] = find_font()
    for i, f in enumerate(files):
        if names != NAME_MODES[0]:
            x["labels"][i] = write_text(work, f"lab{i}.txt",
                                        f"CAM {i + 1}" if names == NAME_MODES[1] else f.stem)
        if stamp:
            x["stamps"][i] = write_text(work, f"ts{i}.txt",
                                        stamp_text(starts[i], TIME_FORMATS["Ngày và giờ"]))
    return x


def grid_audio(infos, offsets, pick, norm):
    """Filter âm thanh cho ghép nhiều camera: lấy tiếng một camera hoặc trộn tất cả. Rỗng = không tiếng."""
    if pick == AUDIO_PICK[0]:
        return []

    def chain(i):
        ms = round(offsets[i] * 1000)
        delay = f",adelay={ms}|{ms}" if ms > 0 else ""
        return f"[{i}:a:0]aresample=48000,aformat=channel_layouts=stereo{delay}"
    tail = f",{LOUDNORM}" if norm else ""
    if pick == AUDIO_PICK[-1]:
        have = [i for i, info in enumerate(infos) if info["audio"]]
        if not have:
            raise ValueError("Không có camera nào có tiếng.")
        if len(have) == 1:
            return [f"{chain(have[0])}{tail}[aout]"]
        parts = [f"{chain(i)}[m{i}]" for i in have]
        mix = "".join(f"[m{i}]" for i in have)
        parts.append(f"{mix}amix=inputs={len(have)}:duration=longest:normalize=0,"
                     f"alimiter=limit=0.95{tail}[aout]")
        return parts
    k = AUDIO_PICK.index(pick) - 1
    if k >= len(infos):
        raise ValueError(f"Chỉ có {len(infos)} camera, không có Camera {k + 1}.")
    if not infos[k]["audio"]:
        raise ValueError(f"Camera {k + 1} không có tiếng.")
    return [f"{chain(k)}{tail}[aout]"]


def grid_graph(files, infos, layout, size, shape, fit, x=None):
    """Đồ thị filter xếp các camera lên một khung. Trả về (đồ thị, rộng, cao).
    `x` là kết quả grid_extras (tên ô, giờ quay, căn giờ), có thể bỏ trống."""
    w, h, cells = grid_plan(len(files), layout, size, shape, infos)
    try:
        fps = min(30.0, float(infos[0]["fps"]))
    except ValueError:
        fps = 15.0
    parts = []
    for i, (cx, cy, cw, ch) in enumerate(cells):
        src = f"[{i}:v:0]"
        if x and x["offsets"][i] > 0.01:  # camera bật muộn: giữ khung đầu cho tới khi tới giờ
            parts.append(f"{src}tpad=start_duration={x['offsets'][i]:.3f}:start_mode=clone[p{i}]")
            src = f"[p{i}]"
        parts.append(fit_filter(src, cw, ch, fit, f"c{i}"))
        cur, size_px, margin = f"[c{i}]", max(12, ch // 18), max(4, ch // 60)
        if x and x["labels"][i]:
            parts.append(text_filter(cur, f"l{i}", x["labels"][i], x["font"], size_px,
                                     "Trên trái", margin, False))
            cur = f"[l{i}]"
        if x and x["stamps"][i]:
            parts.append(text_filter(cur, f"s{i}", x["stamps"][i], x["font"], size_px,
                                     "Dưới trái", margin))
            cur = f"[s{i}]"
        parts.append(f"{cur}fps={fps:g},format=yuv420p[v{i}]")
    where = "|".join(f"{cx}_{cy}" for cx, cy, _, _ in cells)
    parts.append("".join(f"[v{i}]" for i in range(len(files)))
                 + f"xstack=inputs={len(files)}:layout={where}:fill=black[v]")
    return ";".join(parts), w, h


def grid_cmd(ffmpeg, files, infos, out, layout, size, shape, fit, pick, norm, x, q):
    """Xếp 2–5 camera lên một màn hình, mỗi ô được lấp kín theo cách đã chọn."""
    graph, _, _ = grid_graph(files, infos, layout, size, shape, fit, x)
    audio = grid_audio(infos, x["offsets"] if x else [0.0] * len(files), pick, norm)
    if audio:
        graph += ";" + ";".join(audio)
    cmd = base_cmd(ffmpeg)
    for f in files:
        cmd += ["-i", str(f)]
    cmd += ["-filter_complex", graph, "-map", "[v]"]
    if audio:
        cmd += ["-map", "[aout]"]
    return cmd + [*h264(q), str(out)]


def grid_still_cmd(ffmpeg, files, infos, layout, size, shape, fit, at, max_w, max_h, x=None):
    """Lệnh dựng đúng một khung hình xem thử (PNG ra stdout). Trả về (lệnh, (rộng, cao)).
    Lấy khung ở giây `at` bằng cách bỏ qua phía đầu khi xuất, nên đồng hồ trên hình đúng thật."""
    graph, w, h = grid_graph(files, infos, layout, size, shape, fit, x)
    graph += f";[v]scale={max_w}:{max_h}:force_original_aspect_ratio=decrease[p]"
    cmd = [ffmpeg, "-hide_banner", "-v", "error"]
    for f in files:
        cmd += ["-i", str(f)]
    return cmd + ["-filter_complex", graph, "-map", "[p]", "-ss", f"{at:.2f}", "-frames:v", "1",
                  "-f", "image2pipe", "-vcodec", "png", "-"], (w, h)


def repair_cmd(ffmpeg, src, out, mode, q):
    """Cứu file lỗi: bỏ qua phần hỏng, dựng lại mốc thời gian và chỉ mục để tua được."""
    cmd = base_cmd(ffmpeg) + ["-err_detect", "ignore_err", "-fflags", "+genpts+discardcorrupt",
                              "-i", str(src), "-map", "0:v:0?", "-map", "0:a?"]
    if mode == REPAIR[0]:
        return cmd + ["-c", "copy", "-movflags", "+faststart", str(out)]
    return cmd + ["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", *h264(q), str(out)]


def denoise_cmd(ffmpeg, src, out, info, vlevel, alevel, q):
    vf = ",".join(x for x in (VDEN[vlevel], "scale=trunc(iw/2)*2:trunc(ih/2)*2") if x)
    cmd = base_cmd(ffmpeg) + ["-i", str(src), "-vf", vf]
    if ADEN[alevel] and info["audio"]:
        cmd += ["-af", ADEN[alevel]]
    return cmd + [*h264(q), str(out)]


def parse_cut(tab):
    """Đọc các ô nhập của tab Cắt, trả về dict hoặc báo ValueError."""
    mode = tab.mode.get()
    if mode == CUT_MODES[0]:
        start, end = read_time(tab.start.get()), read_time(tab.end.get())
        if end <= start:
            raise ValueError("Giờ kết thúc phải sau giờ bắt đầu.")
        return {"mode": mode, "spans": [(start, end - start)]}
    if mode == CUT_MODES[1]:
        spans = []
        for piece in re.split(r"[;\n]+|,\s+", tab.ranges.get()):
            piece = piece.strip()
            if not piece:
                continue
            bits = re.split(r"\s*[-–—]\s*", piece)
            if len(bits) != 2:
                raise ValueError(f"Đoạn '{piece}' chưa đúng. "
                                 "Viết dạng 0:10-0:40, các đoạn cách nhau bằng dấu chấm phẩy.")
            start, end = read_time(bits[0]), read_time(bits[1])
            if end <= start:
                raise ValueError(f"Đoạn '{piece}': giờ kết thúc phải sau giờ bắt đầu.")
            spans.append((start, end - start))
        if not spans:
            raise ValueError("Chưa nhập đoạn nào. Viết dạng 0:10-0:40; 1:20-2:00.")
        return {"mode": mode, "spans": spans}
    if mode == CUT_MODES[2]:
        try:
            parts = int(tab.parts.get())
        except ValueError:
            parts = 0
        if not 2 <= parts <= 500:
            raise ValueError("Số phần phải là số nguyên từ 2 đến 500.")
        return {"mode": mode, "parts": parts}
    chunk = read_time(tab.chunk.get())
    if chunk < 1:
        raise ValueError("Mỗi phần phải dài ít nhất 1 giây.")
    return {"mode": mode, "chunk": chunk}


def cut_spans(opt, dur):
    """Danh sách (giây bắt đầu, độ dài) cần cắt cho một video có thời lượng dur."""
    if not dur:
        raise ValueError("Không đọc được độ dài video.")
    if opt["mode"] in CUT_MODES[:2]:
        for start, _ in opt["spans"]:
            if start >= dur:
                raise ValueError(f"Có đoạn bắt đầu từ {fmt_time(start)}, "
                                 f"vượt quá độ dài video ({fmt_time(dur)}).")
        return [(start, min(length, dur - start)) for start, length in opt["spans"]]
    if opt["mode"] == CUT_MODES[2]:
        size = dur / opt["parts"]
        return [(i * size, size) for i in range(opt["parts"])]
    size = opt["chunk"]
    if size >= dur:
        raise ValueError(f"Mỗi phần dài hơn cả video ({fmt_time(dur)}), không cần chia.")
    spans, start = [], 0.0
    while start < dur - 0.1:
        spans.append((start, min(size, dur - start)))
        start += size
    return spans


GPUS = {  # theo thứ tự ưu tiên: tên, chất lượng cố định, khi ép bitrate
    "h264_nvenc": ("NVIDIA", "-preset p5 -rc vbr -cq {q} -b:v 0", "-preset p5 -rc vbr"),
    "h264_qsv": ("Intel", "-preset medium -global_quality {q}", "-preset medium"),
    "h264_amf": ("AMD", "-quality quality -rc cqp -qp_i {lo} -qp_p {hi}",
                 "-quality quality -rc vbr_peak"),
}


def detect_gpus(ffmpeg):
    """Nén thử 1 giây để biết card nào thực sự dùng được trên máy này."""
    found = []
    for enc in GPUS:
        try:
            r = subprocess.run(
                [ffmpeg, "-v", "quiet", "-f", "lavfi", "-i", "testsrc=s=1280x720:d=1",
                 "-pix_fmt", "yuv420p", "-c:v", enc, "-f", "null", "-"],
                stdin=subprocess.DEVNULL, timeout=20, creationflags=NO_WINDOW)
            if r.returncode == 0:
                found.append(enc)
        except (OSError, subprocess.TimeoutExpired):
            pass
    return found


def gpu_cmd(cmd, enc):
    """Đổi lệnh nén CPU (libx264) sang nén bằng card, giữ mức chất lượng đã chọn."""
    cmd = list(cmd)
    _, quality, bitrate = GPUS[enc]
    i = cmd.index("libx264")
    cmd[i] = enc
    if "-crf" in cmd:
        crf = int(cmd[cmd.index("-crf") + 1])
        for flag in ("-crf", "-preset"):
            j = cmd.index(flag)
            del cmd[j:j + 2]
        extra = quality.format(q=crf, lo=crf - 1, hi=crf + 1)
    else:
        extra = bitrate
    cmd[i + 1:i + 1] = extra.split()
    if enc == "h264_qsv":
        cmd[cmd.index("-pix_fmt") + 1] = "nv12"
    if cmd.count("-i") == 1:  # giải mã bằng card khi chỉ có một file vào
        j = cmd.index("-i")
        cmd[j:j] = ["-hwaccel", "auto"]
    return cmd


def plan(cmd, encoders):
    """Các cách sẽ thử lần lượt; CPU luôn là phương án cuối."""
    gpu = [(GPUS[e][0], gpu_cmd(cmd, e)) for e in encoders] if "libx264" in cmd else []
    return gpu + [("CPU", cmd)]


class Pages(ttk.Frame):
    """Thanh chọn chức năng bên trái. Bên phải: danh sách file dùng chung (top) + tuỳ chọn (body)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.side = ttk.Frame(self, style="Side.TFrame", padding=(8, 8))
        self.side.pack(side="left", fill="y")
        right = ttk.Frame(self)
        right.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.body = ttk.Frame(right)  # đóng gói trước: màn nhỏ thì danh sách co lại, tuỳ chọn vẫn hiện
        self.body.pack(side="bottom", fill="x", pady=(10, 0))
        self.top = ttk.Frame(right)
        self.top.pack(fill="both", expand=True)
        self.pages, self.current, self.shown = [], tk.IntVar(value=0), None

    def heading(self, text):
        ttk.Label(self.side, text=text, style="Group.TLabel").pack(anchor="w", padx=8, pady=(8, 1))

    def add(self, widget, text=""):
        self.pages.append(widget)
        ttk.Radiobutton(self.side, text=text.strip(), style="Side.Toolbutton",
                        variable=self.current, value=len(self.pages) - 1,
                        command=self.show).pack(fill="x", pady=1)
        if len(self.pages) == 1:
            self.show()

    def show(self):
        if self.shown is not None:
            self.shown.pack_forget()
        self.shown = self.pages[self.current.get()]
        self.shown.pack(in_=self.body, fill="x")

    def index(self, _which="current"):
        return self.current.get()

    def select(self, which):
        self.current.set(which if isinstance(which, int) else self.pages.index(which))
        self.show()


class TopTabs(ttk.Frame):
    """Giao diện cổ điển: hàng tab ngang phía trên. Dùng như Pages."""

    def __init__(self, parent):
        super().__init__(parent)
        self.strip = ttk.Notebook(self)
        self.strip.pack(fill="x")
        self.body = ttk.Frame(self)
        self.body.pack(side="bottom", fill="x", pady=(8, 0))
        self.top = ttk.Frame(self)
        self.top.pack(fill="both", expand=True, pady=(8, 0))
        self.pages, self.shown = [], None
        self.strip.bind("<<NotebookTabChanged>>", lambda e: self.show())

    def heading(self, text):
        pass

    def add(self, widget, text=""):
        self.pages.append(widget)
        self.strip.add(ttk.Frame(self.strip, height=1), text=text.strip())

    def show(self):
        page = self.pages[self.strip.index("current")]
        if page is not self.shown:
            if self.shown is not None:
                self.shown.pack_forget()
            page.pack(in_=self.body, fill="x")
            self.shown = page

    def index(self, _which="current"):
        return self.strip.index("current")

    def select(self, which):
        self.strip.select(which if isinstance(which, int) else self.pages.index(which))
        self.show()


class FileBox(ttk.Frame):
    """Danh sách file dùng chung cho mọi chức năng. Tick ☑ những file cần xử lý."""

    def __init__(self, app, parent):
        super().__init__(parent)
        self.app = app
        self.files, self.checked = [], set()
        self.info, self.state = {}, {}  # theo đường dẫn file
        self.outputs, self.errors = {}, {}  # file xuất ra / lý do lỗi, để bấm vào cột Trạng thái
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Button(bar, text="+ Thêm file…", command=self.add).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Thêm thư mục…", command=self.add_folder).pack(side="left", padx=(0, 6))
        self.menu_button(bar, "Xoá ▾", [("Xoá dòng đang chọn", self.remove),
                                         ("Xoá các file đã tick", self.remove_checked),
                                         ("Xoá hết", self.clear)])
        for text, step in (("▲", -1), ("▼", 1)):
            ttk.Button(bar, text=text, width=3, command=lambda s=step: self.move(s)).pack(
                side="left", padx=(0, 6))
        self.menu_button(bar, "Sắp xếp ▾", [("Theo tên (1, 2, 10…)", lambda: self.sort("name")),
                                             ("Theo giờ quay (đọc từ tên file)",
                                              lambda: self.sort("time"))])
        self.menu_button(bar, "Tick ▾", [("Tick tất cả", lambda: self.tick("all")),
                                          ("Bỏ tick tất cả", lambda: self.tick("none")),
                                          ("Đảo tick", lambda: self.tick("flip"))])
        self.count = tk.StringVar()
        ttk.Label(bar, textvariable=self.count, style="Hint.TLabel").pack(side="right")
        box = ttk.Frame(self)
        box.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(box, columns=("ok", "name", "info", "state"), show="headings",
                                 height=4 if self.winfo_screenheight() < 800 else 6)
        self.tree.heading("ok", text="☑", command=self.tick_all_or_none)
        self.tree.column("ok", width=34, stretch=False, anchor="center")
        for col, text, width, stretch in (("name", "Tên file", 230, True),
                                          ("info", "Thông tin", 300, True),
                                          ("state", "Trạng thái", 120, False)):
            self.tree.heading(col, text=text, anchor="w")
            self.tree.column(col, width=width, stretch=stretch, anchor="w")
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<Button-1>", self.click)
        self.tree.bind("<space>", self.space)
        self.empty = tk.Label(  # dòng hướng dẫn khi danh sách còn trống
            self.tree, bg="white", fg="#9ca3af", justify="center", cursor="hand2",
            font=(UI_FONT, 11), text=("Kéo thả video vào đây (dùng chung cho mọi chức năng)\n"
                                       "hoặc bấm “+ Thêm file…”" if TkinterDnD
                                       else "Bấm “+ Thêm file…” để chọn file"))
        self.empty.bind("<Button-1>", lambda e: self.add())
        for widget in (self.tree, self.empty):
            if hasattr(widget, "drop_target_register") and TkinterDnD:
                try:
                    widget.drop_target_register(DND_FILES)
                    widget.dnd_bind("<<Drop>>", self.drop)
                except tk.TclError:
                    pass
        self.refresh()

    def menu_button(self, bar, text, items):
        button = ttk.Menubutton(bar, text=text)
        menu = tk.Menu(button, tearoff=False)
        for label, command in items:
            menu.add_command(label=label, command=command)
        button["menu"] = menu
        button.pack(side="left", padx=(0, 6))

    def checked_files(self):
        return [f for f in self.files if f in self.checked]

    def picked(self):
        return sorted(int(i) for i in self.tree.selection())

    def current(self):
        """File để xem trước: dòng đang chọn, nếu không thì file tick đầu tiên."""
        sel = self.picked()
        if sel:
            return self.files[sel[0]]
        ticked = self.checked_files()
        return ticked[0] if ticked else (self.files[0] if self.files else None)

    def box_text(self, f):
        return "☑" if f in self.checked else "☐"

    def update_count(self):
        n = len(self.checked_files())
        self.count.set(f"Đã tick {n}/{len(self.files)} file" if self.files else "")

    def click(self, event):
        if self.tree.identify_region(event.x, event.y) != "cell":
            return
        col, row = self.tree.identify_column(event.x), self.tree.identify_row(event.y)
        if not row:
            return
        if col == "#1":
            self.toggle(int(row))
            return "break"
        if col == "#4":  # Xong ✓ -> nhảy tới file đã xuất; Lỗi ✗ -> xem chi tiết
            f = self.files[int(row)]
            text = self.state.get(f, "")
            if text.startswith("Xong") and f in self.outputs:
                reveal(self.outputs[f])
            elif text.startswith("Lỗi") and f in self.errors:
                messagebox.showerror("Chi tiết lỗi", self.errors[f])

    def space(self, _event):
        for i in self.picked():
            self.toggle(i)
        return "break"

    def toggle(self, i):
        self.checked.symmetric_difference_update({self.files[i]})
        self.redraw_ticks()

    def tick(self, how):
        everyone = set(self.files)
        self.checked = everyone if how == "all" else set() if how == "none" else everyone - self.checked
        self.redraw_ticks()

    def tick_all_or_none(self):
        self.tick("none" if self.files and len(self.checked_files()) == len(self.files) else "all")

    def redraw_ticks(self):
        for i, f in enumerate(self.files):
            self.tree.set(str(i), "ok", self.box_text(f))
        self.update_count()

    def refresh(self, select=None):
        self._refresh(select)
        self.update_count()
        if self.files:
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.55, anchor="center")

    def _refresh(self, select=None):
        keep = self.picked() if select is None else select
        self.tree.delete(*self.tree.get_children())
        for i, f in enumerate(self.files):
            self.tree.insert("", "end", iid=str(i), values=(
                self.box_text(f), f"{i + 1}. {f.name}", self.info.get(f, ""), self.state.get(f, "")))
        self.tree.selection_set([str(i) for i in keep if i < len(self.files)])

    def set_cell(self, path, column, text):
        """Cập nhật cột 'info' hoặc 'state' của file (có thể gọi khi file đang xử lý)."""
        (self.info if column == "info" else self.state)[path] = text
        for i, f in enumerate(self.files):
            if f == path:
                self.tree.set(str(i), column, text)
                if column == "state" and text.startswith("Đang"):
                    self.tree.see(str(i))

    def add(self):
        self.add_files(Path(f) for f in filedialog.askopenfilenames(title="Chọn file"))

    def add_folder(self):
        folder = filedialog.askdirectory(title="Chọn thư mục chứa video")
        if folder:
            found = [p for p in Path(folder).iterdir() if p.suffix.lower() in MEDIA_EXT]
            self.add_files(sorted(found, key=natural_key))

    def sort(self, how):
        self.files.sort(key=natural_key if how == "name" else lambda p: (shot_time(p), natural_key(p)))
        self.refresh(select=[])

    def drop(self, event):
        self.add_files(Path(f) for f in self.tk.splitlist(event.data))

    def add_files(self, paths):
        new = [p for p in paths if p.is_file()]
        fresh = [p for p in dict.fromkeys(new) if p not in self.info]
        for p in fresh:
            self.info[p] = "Đang đọc…"
        self.checked.update(new)  # file mới thêm mặc định được tick
        self.files += new
        self.refresh()
        if fresh:
            self.app.read_info(self, fresh)

    def remove(self):
        for i in reversed(self.picked()):
            del self.files[i]
        self.checked &= set(self.files)
        self.refresh(select=[])

    def remove_checked(self):
        self.files = [f for f in self.files if f not in self.checked]
        self.checked.clear()
        self.refresh(select=[])

    def clear(self):
        self.files.clear()
        self.checked.clear()
        self.refresh(select=[])

    def move(self, step):
        picked = self.picked()
        if not picked or (step < 0 and picked[0] == 0) \
                or (step > 0 and picked[-1] == len(self.files) - 1):
            return
        for i in (picked if step < 0 else reversed(picked)):
            self.files[i], self.files[i + step] = self.files[i + step], self.files[i]
        self.refresh(select=[i + step for i in picked])


class Tab(ttk.Frame):
    """Một chức năng: chỉ chứa mô tả ngắn và các tuỳ chọn riêng. File lấy từ danh sách dùng chung."""

    def __init__(self, app, book, title, kind, hint):
        super().__init__(book)
        book.add(self, text=title)
        self.app, self.kind = app, kind
        self.frozen, self.hidden = None, set()
        short = hint.split(". ")[0].rstrip(".") + "."
        head = ttk.Frame(self)
        head.pack(fill="x")
        self.hint = ttk.Label(head, text=short, style="Hint.TLabel", justify="left", wraplength=560)
        self.hint.pack(side="left", fill="x", expand=True)
        if short != hint:
            ttk.Button(head, text="Chi tiết…",
                       command=lambda: messagebox.showinfo(title.strip(), hint)).pack(side="right")
        self.bind("<Configure>", lambda e: self.hint.config(wraplength=max(260, e.width - 110)))
        self.card = ttk.LabelFrame(self, text="Tuỳ chọn", padding=(10, 6))
        self.card.pack(fill="x", pady=(8, 0))
        self.options = ttk.Frame(self.card)
        self.options.pack(fill="x")
        self.rows = [self.options]

    @property
    def files(self):
        """Các file đang được tick trong danh sách dùng chung, theo thứ tự trong danh sách."""
        return self.app.box.checked_files()

    def set_cell(self, path, column, text):
        self.app.box.set_cell(path, column, text)

    def new_row(self):
        """Mở một hàng tuỳ chọn mới bên dưới; combo() và entry() sau đó đặt vào hàng này."""
        self.options = ttk.Frame(self.card)
        self.options.pack(fill="x", pady=(6, 0))
        self.rows.append(self.options)

    def combo(self, label, values, width=None):
        var = tk.StringVar(value=values[0])
        var.label = ttk.Label(self.options, text=label)
        var.label.pack(side="left")
        box = ttk.Combobox(self.options, textvariable=var, values=values, state="readonly",
                           width=width or max(11, max(len(v) for v in values) + 1))
        box.pack(side="left", padx=(6, 16))
        var.box = box
        return var

    def entry(self, label, value, width=10, gap=16):
        var = tk.StringVar(value=value)
        var.label = ttk.Label(self.options, text=label)
        var.label.pack(side="left")
        box = ttk.Entry(self.options, textvariable=var, width=width)
        box.pack(side="left", padx=(6, gap))
        var.box = box
        return var

    def freeze(self):
        """Ghi nhớ vị trí các ô để ẩn/hiện từng ô mà không làm xô lệch hàng."""
        info = lambda w: {k: v for k, v in w.pack_info().items() if k != "in"}
        self.frozen = [(row, info(row), [(w, info(w)) for w in row.pack_slaves()])
                       for row in self.card.pack_slaves()]
        self.relayout()

    def show_only(self, hidden):
        """Ẩn hẳn các ô (hoặc cả hàng) trong `hidden`, hiện phần còn lại."""
        self.hidden = set(hidden)
        self.relayout()

    def relayout(self):
        if self.frozen is None:
            return
        for row, _, cells in self.frozen:
            row.pack_forget()
            for w, _ in cells:
                w.pack_forget()
        shown = False
        for row, row_info, cells in self.frozen:
            visible = [(w, i) for w, i in cells if w not in self.hidden]
            if row in self.hidden or not visible:
                continue
            row.pack(**row_info)
            for w, i in visible:
                w.pack(**i)
            shown = True
        if shown:  # chức năng không có tuỳ chọn nào thì ẩn luôn khung Tuỳ chọn
            self.card.pack(fill="x", pady=(8, 0))
        else:
            self.card.pack_forget()


class Preview(tk.Toplevel):
    """Xem từng khung hình của video để chọn điểm cắt."""

    W, H = 640, 360

    def __init__(self, app, tab, src, dur):
        super().__init__(app.root)
        self.app, self.tab, self.src, self.dur = app, tab, src, dur
        self.title(f"Xem trước · {src.name}")
        self.transient(app.root)
        self.resizable(False, False)
        self.pos, self.busy, self.dirty = 0.0, False, False
        self.pending, self.photo = None, None
        self.begin = self.guess(tab.start.get(), 0.0)
        self.end = self.guess(tab.end.get(), min(dur, 30.0))
        self.begin_text, self.end_text = tk.StringVar(), tk.StringVar()

        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(body, width=self.W, height=self.H, bg="black",
                                highlightthickness=0)
        self.canvas.pack()
        self.clock = ttk.Label(body, font=("Segoe UI", 12, "bold"))
        self.clock.pack(pady=(8, 0))
        self.scale = ttk.Scale(body, from_=0, to=dur, command=self.slide, takefocus=False)
        self.scale.pack(fill="x", pady=4)
        nudge = ttk.Frame(body)
        nudge.pack()
        for text, step in (("◀◀ 5 giây", -5), ("◀ 1 giây", -1), ("◀ 0,1", -0.1),
                           ("0,1 ▶", 0.1), ("1 giây ▶", 1), ("5 giây ▶▶", 5)):
            ttk.Button(nudge, text=text, width=10,
                       command=lambda s=step: self.go(self.pos + s)).pack(side="left", padx=2)
        ttk.Label(body, text="Mẹo: phím ← → để lùi/tiến 1 giây.").pack(pady=(4, 0))

        for var, text, which in ((self.begin_text, "Đặt làm điểm BẮT ĐẦU", "begin"),
                                 (self.end_text, "Đặt làm điểm KẾT THÚC", "end")):
            row = ttk.Frame(body)
            row.pack(fill="x", pady=(8, 0))
            ttk.Button(row, text=text, width=24,
                       command=lambda w=which: self.set_mark(w)).pack(side="left")
            ttk.Label(row, textvariable=var, width=18).pack(side="left", padx=10)
            ttk.Button(row, text="Đi tới",
                       command=lambda w=which: self.go(getattr(self, w))).pack(side="left")
        self.refresh_marks()

        foot = ttk.Frame(body)
        foot.pack(fill="x", pady=(12, 0))
        ttk.Button(foot, text="➕ Thêm đoạn vào danh sách", command=self.add_span).pack(side="left")
        ttk.Button(foot, text="✔ Dùng cho ô Từ / Đến",
                   command=self.use_fields).pack(side="left", padx=8)
        ttk.Button(foot, text="Đóng", command=self.destroy).pack(side="right")
        self.note = ttk.Label(body, text="")
        self.note.pack(anchor="w", pady=(6, 0))

        self.bind("<Left>", lambda e: self.go(self.pos - 1))
        self.bind("<Right>", lambda e: self.go(self.pos + 1))
        self.focus_set()
        self.go(self.begin)

    def guess(self, text, default):
        try:
            return min(max(to_seconds(text), 0.0), self.dur)
        except ValueError:
            return default

    def go(self, t):
        t = round(min(max(t, 0.0), self.dur), 1)
        self.scale.set(t)
        self.slide(t)

    def slide(self, value):
        self.pos = round(float(value), 1)
        self.clock.config(text=f"{fmt_time(self.pos)} / {fmt_time(self.dur)}")
        if self.pending:
            self.after_cancel(self.pending)
        self.pending = self.after(150, self.request)  # chờ người dùng dừng tay rồi mới lấy hình

    def request(self):
        self.pending = None
        if self.busy:  # đang lấy một khung hình, lấy lại sau khi xong
            self.dirty = True
            return
        self.busy, self.dirty = True, False
        threading.Thread(target=self.grab, args=(self.pos,), daemon=True).start()

    def grab(self, t):
        t = min(t, max(self.dur - 0.1, 0))
        cmd = [self.app.ffmpeg, "-hide_banner", "-v", "error", "-ss", str(t),
               "-i", str(self.src), "-frames:v", "1",
               "-vf", f"scale={self.W}:{self.H}:force_original_aspect_ratio=decrease",
               "-f", "image2pipe", "-vcodec", "png", "-"]
        try:
            data = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL,
                                  timeout=30, creationflags=NO_WINDOW).stdout
        except (OSError, subprocess.TimeoutExpired):
            data = b""
        self.app.events.put(("frame", (self, base64.b64encode(data).decode("ascii"))))

    def show(self, data):
        """Chạy ở luồng chính khi đã có khung hình."""
        self.busy = False
        if not self.winfo_exists():
            return
        self.canvas.delete("all")
        if data:
            self.photo = tk.PhotoImage(data=data)
            self.canvas.create_image(self.W // 2, self.H // 2, image=self.photo)
        else:
            self.canvas.create_text(self.W // 2, self.H // 2, fill="white",
                                    text="Không đọc được khung hình này")
        if self.dirty:
            self.request()

    def refresh_marks(self):
        self.begin_text.set(f"Bắt đầu: {fmt_time(self.begin)}")
        self.end_text.set(f"Kết thúc: {fmt_time(self.end)}")

    def set_mark(self, which):
        setattr(self, which, self.pos)
        self.refresh_marks()

    def valid(self):
        if self.end <= self.begin:
            messagebox.showwarning("Chưa đúng", "Điểm kết thúc phải sau điểm bắt đầu.",
                                   parent=self)
            return False
        return True

    def use_fields(self):
        if self.valid():
            self.tab.start.set(fmt_time(self.begin))
            self.tab.end.set(fmt_time(self.end))
            self.app.cut_mode(CUT_MODES[0])
            self.note.config(text="Đã điền vào ô Từ / Đến.")

    def add_span(self):
        if self.valid():
            piece = f"{fmt_time(self.begin)}-{fmt_time(self.end)}"
            old = self.tab.ranges.get().strip().rstrip(";,")
            self.tab.ranges.set(f"{old}; {piece}" if old else piece)
            self.app.cut_mode(CUT_MODES[1])
            self.note.config(text=f"Đã thêm đoạn {piece}. Chọn tiếp đoạn khác hoặc bấm Đóng.")

    def destroy(self):
        if self.pending:
            self.after_cancel(self.pending)
        super().destroy()


class RegionPicker(tk.Toplevel):
    """Khoanh các vùng cần che (biển số, khuôn mặt…) bằng chuột trên một khung hình."""

    W, H = 760, 430

    def __init__(self, app, tab, src, dur):
        super().__init__(app.root)
        self.app, self.tab, self.src, self.dur = app, tab, src, dur
        self.title(f"Chọn vùng che · {src.name}")
        self.transient(app.root)
        self.resizable(False, False)
        self.regions = list(tab.regions)  # (x, y, rộng, cao) theo tỉ lệ 0–1 của khung hình
        self.photo, self.bounds, self.drag, self.busy, self.dirty = None, (0, 0, self.W, self.H), None, False, False
        body = ttk.Frame(self, padding=10)
        body.pack()
        ttk.Label(body, text="Kéo chuột trên hình để khoanh vùng cần che; có thể khoanh nhiều vùng. "
                  "Kéo thanh trượt để chọn khung hình thấy rõ vùng đó.",
                  wraplength=self.W).pack(anchor="w", pady=(0, 6))
        self.canvas = tk.Canvas(body, width=self.W, height=self.H, bg="#111827",
                                highlightthickness=0, cursor="crosshair")
        self.canvas.pack()
        self.canvas.bind("<ButtonPress-1>", self.press)
        self.canvas.bind("<B1-Motion>", self.move)
        self.canvas.bind("<ButtonRelease-1>", self.release)
        self.clock = ttk.Label(body)
        self.clock.pack(anchor="w", pady=(6, 0))
        self.scale = ttk.Scale(body, from_=0, to=dur, command=self.slide, takefocus=False)
        self.scale.pack(fill="x", pady=4)
        self.scale.bind("<ButtonRelease-1>", lambda e: self.request())
        row = ttk.Frame(body)
        row.pack(fill="x", pady=(6, 0))
        ttk.Button(row, text="Xoá vùng vừa khoanh", command=self.undo).pack(side="left")
        ttk.Button(row, text="Xoá hết", command=self.clear).pack(side="left", padx=8)
        ttk.Button(row, text="Xong", command=self.finish).pack(side="right")
        self.pos = round(dur * 0.1, 1)
        self.scale.set(self.pos)
        self.slide(self.pos)
        self.request()

    def slide(self, value):
        self.pos = round(float(value), 1)
        self.clock.config(text=f"Khung hình ở {fmt_time(self.pos)} / {fmt_time(self.dur)} · "
                               f"đã khoanh {len(self.regions)} vùng")

    def request(self):
        if self.busy:
            self.dirty = True
            return
        self.busy, self.dirty = True, False
        t = min(self.pos, max(self.dur - 0.1, 0))
        threading.Thread(target=lambda: self.app.events.put(
            ("frame", (self, frame_png(self.app.ffmpeg, self.src, t, self.W, self.H)))),
            daemon=True).start()

    def show(self, data):
        """Chạy ở luồng chính khi đã có khung hình."""
        self.busy = False
        if not self.winfo_exists():
            return
        if data:
            self.photo = tk.PhotoImage(data=data)
            iw, ih = self.photo.width(), self.photo.height()
            x0, y0 = (self.W - iw) // 2, (self.H - ih) // 2
            self.bounds = (x0, y0, x0 + iw, y0 + ih)
            self.canvas.delete("frame")
            self.canvas.create_image(self.W // 2, self.H // 2, image=self.photo, tags="frame")
            self.canvas.tag_lower("frame")
            self.redraw()
        if self.dirty:
            self.request()

    def clamp(self, x, y):
        x0, y0, x1, y1 = self.bounds
        return min(max(x, x0), x1), min(max(y, y0), y1)

    def redraw(self):
        x0, y0, x1, y1 = self.bounds
        self.canvas.delete("region")
        for fx, fy, fw, fh in self.regions:
            self.canvas.create_rectangle(
                x0 + fx * (x1 - x0), y0 + fy * (y1 - y0), x0 + (fx + fw) * (x1 - x0),
                y0 + (fy + fh) * (y1 - y0), outline="#ef4444", width=2, fill="#ef4444",
                stipple="gray50", tags="region")
        self.slide(self.pos)

    def press(self, e):
        if self.photo:
            self.drag = self.clamp(e.x, e.y)

    def move(self, e):
        if self.drag:
            x, y = self.clamp(e.x, e.y)
            self.canvas.delete("drag")
            self.canvas.create_rectangle(*self.drag, x, y, outline="#facc15", width=2, tags="drag")

    def release(self, e):
        if not self.drag:
            return
        (ax, ay), (bx, by) = self.drag, self.clamp(e.x, e.y)
        self.drag = None
        self.canvas.delete("drag")
        x0, y0, x1, y1 = self.bounds
        if abs(bx - ax) >= 8 and abs(by - ay) >= 8 and x1 > x0 and y1 > y0:
            left, top = min(ax, bx), min(ay, by)
            self.regions.append(((left - x0) / (x1 - x0), (top - y0) / (y1 - y0),
                                 abs(bx - ax) / (x1 - x0), abs(by - ay) / (y1 - y0)))
            self.redraw()

    def undo(self):
        if self.regions:
            self.regions.pop()
            self.redraw()

    def clear(self):
        self.regions.clear()
        self.redraw()

    def finish(self):
        self.tab.regions[:] = self.regions
        self.tab.count.set(f"Đã chọn {len(self.regions)} vùng" if self.regions
                           else "Chưa chọn vùng nào")
        self.destroy()


class LayoutPreview(tk.Toplevel):
    """Xem thử một khung hình của kết quả ghép nhiều camera trước khi xuất."""

    W, H = 760, 460

    def __init__(self, app, tab):
        super().__init__(app.root)
        self.app, self.tab, self.photo = app, tab, None
        self.busy, self.dirty = False, False
        self.title("Xem thử bố cục nhiều camera")
        self.transient(app.root)
        self.resizable(False, False)
        body = ttk.Frame(self, padding=10)
        body.pack()
        self.canvas = tk.Canvas(body, width=self.W, height=self.H, bg="#111827",
                                highlightthickness=0)
        self.canvas.pack()
        self.caption = tk.StringVar(value="Đang dựng…")
        ttk.Label(body, textvariable=self.caption, wraplength=self.W).pack(anchor="w", pady=(8, 0))
        row = ttk.Frame(body)
        row.pack(fill="x", pady=(8, 0))
        ttk.Button(row, text="Làm mới theo tuỳ chọn hiện tại", command=self.render).pack(side="left")
        ttk.Button(row, text="Đóng", command=self.destroy).pack(side="right")
        self.render()

    def render(self):
        if self.busy:  # đang dựng, dựng lại sau khi xong
            self.dirty = True
            return
        t = self.tab
        job = (list(t.files), t.layout.get(), t.size.get(), t.shape.get(), t.fitm.get(),
               t.names.get(), t.stamp.get(), t.align.get())
        self.busy, self.dirty = True, False
        self.caption.set("Đang dựng…")
        threading.Thread(target=self.grab, args=job, daemon=True).start()

    def grab(self, files, layout, size, shape, fit, names, stamp, align):
        data, caption = b"", ""
        try:
            infos = [probe(self.app.ffmpeg, f) for f in files]
            for f, info in zip(files, infos):
                if not info["video"]:
                    raise ValueError(f"Không đọc được video: {f.name}")
            at = min(2.0, min(i["dur"] for i in infos) * 0.4)
            with tempfile.TemporaryDirectory() as work:
                x = grid_extras(files, infos, names, stamp, align, work)
                cmd, (w, h) = grid_still_cmd(self.app.ffmpeg, files, infos, layout, size, shape,
                                             fit, at, self.W, self.H, x)
                data = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL,
                                      timeout=60, creationflags=NO_WINDOW).stdout
            caption = f"Khung ra {w}x{h} · {len(files)} camera · hình lấy ở giây {at:.1f}"
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            caption = str(e) or "Không dựng được."
        self.app.events.put(("layout", (self, base64.b64encode(data).decode("ascii"), caption)))

    def show(self, data, caption):
        """Chạy ở luồng chính khi đã dựng xong."""
        self.busy = False
        if not self.winfo_exists():
            return
        self.canvas.delete("all")
        if data:
            self.photo = tk.PhotoImage(data=data)
            self.canvas.create_image(self.W // 2, self.H // 2, image=self.photo)
            self.caption.set(caption)
        else:
            self.caption.set(caption or "Không dựng được khung hình này.")
        if self.dirty:
            self.render()


HISTORY = Path.home() / ".lo_video_history.json"
HISTORY_MAX = 50  # đầy thì tự bỏ mục cũ nhất
HISTORY_KEYS = ("t", "kind", "srcs", "outs", "status", "detail", "size_in", "size_out", "engine", "secs")
KIND_NAMES = {"audio": "Âm thanh", "video": "Đổi video", "orient": "Dọc/Ngang", "gif": "GIF",
              "merge": "Ghép video", "cut": "Cắt/chia", "shrink": "Rút gọn", "fix": "Sửa & lọc",
              "mark": "Chữ & logo", "mask": "Che vùng", "zip": "Nén", "edit": "Timeline"}


def load_history():
    try:
        data = json.loads(HISTORY.read_text(encoding="utf-8"))
        ok = [e for e in data if isinstance(e, dict) and all(k in e for k in HISTORY_KEYS)
              and e["status"] in ("ok", "err", "cancel")]
        return ok[-HISTORY_MAX:]
    except (OSError, ValueError, TypeError):
        return []


def save_history(items):
    try:
        HISTORY.write_text(json.dumps([{k: e[k] for k in HISTORY_KEYS} for e in items],
                                      ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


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


def parse_gpu_names(text):
    """Từ danh sách tên card của Windows, lấy tên đầy đủ theo hãng."""
    names = {}
    for line in text.splitlines():
        name = re.sub(r"\s+", " ", re.sub(r"\((R|TM)\)", "", line, flags=re.I)).strip()
        low = name.lower()
        vendor = ("NVIDIA" if "nvidia" in low else "Intel" if "intel" in low
                  else "AMD" if ("amd" in low or "radeon" in low) else None)
        if vendor and vendor not in names:
            names[vendor] = name
    return names


def gpu_names():
    if os.name != "nt":
        return {}
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                              "(Get-CimInstance Win32_VideoController).Name"], capture_output=True,
                             encoding="utf-8", errors="replace", timeout=20,
                             creationflags=NO_WINDOW).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    return parse_gpu_names(out)


def size_text(a, b):
    mb = lambda n: f"{n / 1048576:.0f}" if n >= 10 * 1048576 else f"{n / 1048576:.1f}"
    text = f"{mb(a)} → {mb(b)} MB"
    return text + (f" (−{round((1 - b / a) * 100)}%)" if a and b < a else "")


class HistoryWindow(tk.Toplevel):
    """Lịch sử các lần xuất gần nhất. Bấm đúp một dòng để nhảy tới file đã xuất."""

    ICONS = {"ok": "✓", "err": "✗", "cancel": "⏹"}

    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("Lịch sử xuất file")
        self.geometry("960x460")
        self.minsize(760, 340)
        self.configure(background=BG)
        bar = ttk.Frame(self, padding=(10, 8))
        bar.pack(fill="x")
        for text, command in (("Hiện trong thư mục", self.reveal_selected), ("Mở video", self.open_selected),
                              ("Thử lại", self.retry_selected)):
            ttk.Button(bar, text=text, command=command).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Xoá hết", command=self.clear_all).pack(side="right")
        ttk.Button(bar, text="Xoá mục đã hoàn tất", command=self.clear_done).pack(side="right", padx=6)
        self.info = tk.StringVar(value="Bấm đúp một dòng để mở thư mục chứa file đã xuất.")
        ttk.Label(self, textvariable=self.info, style="Hint.TLabel", wraplength=900,
                  justify="left").pack(side="bottom", fill="x", padx=12, pady=(4, 10))
        box = ttk.Frame(self, padding=(10, 0))
        box.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(box, columns=("st", "time", "kind", "files", "result", "engine"),
                                 show="headings", selectmode="browse")
        for col, text, width, stretch in (("st", "", 34, False), ("time", "Lúc", 90, False),
                                          ("kind", "Chức năng", 100, False), ("files", "File", 290, True),
                                          ("result", "Kết quả", 150, False), ("engine", "Xử lý bằng", 230, True)):
            self.tree.heading(col, text=text, anchor="w")
            self.tree.column(col, width=width, stretch=stretch, anchor="center" if col == "st" else "w")
        self.tree.tag_configure("missing", foreground="#9ca3af")
        self.tree.tag_configure("err", foreground="#b91c1c")
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.reveal_selected())
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show_info())
        self.tree.bind("<Button-3>", self.popup)
        self.menu = tk.Menu(self, tearoff=False)
        for text, command in (("Hiện trong thư mục", self.reveal_selected), ("Mở video", self.open_selected),
                              ("Sao chép đường dẫn", self.copy_path), ("Thử lại", self.retry_selected),
                              ("Xoá khỏi lịch sử", self.delete_selected)):
            self.menu.add_command(label=text, command=command)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()

    def close(self):
        self.app.history_window = None
        self.destroy()

    def refresh(self):
        keep = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for i in reversed(range(len(self.app.history))):
            e = self.app.history[i]
            srcs, outs = e["srcs"], e["outs"]
            files = srcs[0] if len(srcs) == 1 else f"{len(srcs)} file"
            if outs:
                files += " → " + (Path(outs[0]).name if len(outs) == 1 else f"{len(outs)} file")
            result = {"ok": size_text(e["size_in"], e["size_out"]), "err": "Lỗi", "cancel": "Đã huỷ"}[e["status"]]
            tags = ("err",) if e["status"] == "err" else (
                ("missing",) if outs and not Path(outs[0]).exists() else ())
            self.tree.insert("", "end", iid=str(i), tags=tags, values=(
                self.ICONS[e["status"]], datetime.fromtimestamp(e["t"]).strftime("%d/%m %H:%M"), e["kind"],
                files, result, f"{e['engine']} · {fmt_time(round(e['secs']))}" if e["engine"] else
                fmt_time(round(e["secs"]))))
        self.tree.selection_set([i for i in keep if i in self.tree.get_children()])
        self.show_info()

    def entry(self):
        sel = self.tree.selection()
        return self.app.history[int(sel[0])] if sel else None

    def show_info(self):
        e = self.entry()
        if e is None:
            return
        if e["status"] == "ok" and e["outs"]:
            gone = "" if Path(e["outs"][0]).exists() else "  (file đã bị di chuyển hoặc xoá)"
            self.info.set(e["outs"][0] + gone)
        else:
            self.info.set(e["detail"] or "Đã huỷ.")

    def popup(self, event):
        row = self.tree.identify_row(event.y)
        if row:
            self.tree.selection_set([row])
            self.menu.tk_popup(event.x_root, event.y_root)

    def reveal_selected(self):
        e = self.entry()
        if e is None:
            return
        if e["outs"]:
            reveal(e["outs"][0])
        elif e["detail"]:
            messagebox.showerror("Chi tiết lỗi", e["detail"], parent=self)

    def open_selected(self):
        e = self.entry()
        if e and e["outs"] and Path(e["outs"][0]).exists() and os.name == "nt":
            os.startfile(e["outs"][0])
        elif e:
            messagebox.showinfo("Mở video", "Không có file để mở (đã bị di chuyển, xoá hoặc chưa xuất được).",
                                parent=self)

    def copy_path(self):
        e = self.entry()
        if e and e["outs"]:
            self.clipboard_clear()
            self.clipboard_append("\n".join(e["outs"]))

    def retry_selected(self):
        e = self.entry()
        if e is None:
            return
        if e["status"] != "err" or not e.get("retry"):
            messagebox.showinfo("Thử lại", "Chỉ thử lại được các mục lỗi xảy ra trong lần mở app này.",
                                parent=self)
            return
        self.app.retry(e)

    def delete_selected(self):
        e = self.entry()
        if e is not None:
            self.app.history.remove(e)
            self.app.history_changed()

    def clear_done(self):
        self.app.history[:] = [e for e in self.app.history if e["status"] == "err"]
        self.app.history_changed()

    def clear_all(self):
        if self.app.history and messagebox.askyesno("Xoá lịch sử", "Xoá toàn bộ lịch sử?", parent=self):
            self.app.history.clear()
            self.app.history_changed()


class App:
    def __init__(self, root, ffmpeg):
        self.root, self.ffmpeg = root, ffmpeg
        self.cancelled, self.events = False, queue.Queue()
        self.active, self.job, self.engine = None, "", "CPU"
        self.procs, self.tmps, self.lock = set(), set(), threading.Lock()
        self.editor = None  # cửa sổ chỉnh sửa timeline đang mở
        self.pct, self.finished, self.njobs, self.began = {}, 0, 1, 0.0
        root.title(APP_NAME)
        k = max(1.0, root.winfo_fpixels("1i") / 96)  # hệ số phóng to của Windows
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        w, h = min(int(960 * k), sw - 40), min(int(760 * k), sh - 90)
        root.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(0, (sh - h) // 2 - 20)}")
        root.minsize(min(int(800 * k), w), min(int(540 * k), h))
        self.ui = self.built_ui = load_settings()["ui"]
        self.theme()
        self.icon = tk.PhotoImage(width=32, height=32)  # biểu tượng nút phát
        self.icon.put("#2563eb", to=(0, 0, 32, 32))
        for y in range(8, 25):
            self.icon.put("white", to=(11, y, 24 - abs(y - 16) * 13 // 8, y + 1))
        try:  # ưu tiên logo icon.ico nếu có đi kèm, không thì dùng hình vẽ sẵn
            root.iconbitmap(default=str(resource("icon.ico")))
        except tk.TclError:
            root.iconphoto(True, self.icon)
        self.last_folder = self.last_out = None
        self.history, self.history_window, self.card_names = load_history(), None, {}
        root.protocol("WM_DELETE_WINDOW", self.close)
        main = ttk.Frame(root, padding=10)
        main.pack(fill="both", expand=True)
        bottom = ttk.Frame(main)  # đóng gói trước để nút Bắt đầu luôn hiện, kể cả màn nhỏ
        bottom.pack(side="bottom", fill="x")

        self.book = book = TopTabs(main) if self.ui == "classic" else Pages(main)
        book.pack(fill="both", expand=True)
        if self.ui == "modern":
            ttk.Label(book.side, text=f"{APP_NAME} v{VERSION}\n{AUTHOR}", style="Foot.TLabel",
                      justify="left").pack(side="bottom", anchor="w", padx=8)
        self.box = FileBox(self, book.top)  # danh sách file dùng chung cho mọi chức năng
        self.box.pack(fill="both", expand=True)
        book.heading("CHUYỂN ĐỔI")
        a = Tab(self, book, " Âm thanh ", "audio",
                "Đổi định dạng âm thanh, hoặc tách tiếng từ video.")
        a.fmt = a.combo("Đổi sang", list(AUDIO))
        a.norm = tk.BooleanVar()
        ttk.Checkbutton(a.options, variable=a.norm, text="Chuẩn hoá âm lượng").pack(side="left")
        v = Tab(self, book, " Đổi video ", "video", "Đổi định dạng và hạ độ phân giải video.")
        v.fmt = v.combo("Đổi sang", list(VIDEO))
        v.size = v.combo("Độ phân giải", SIZES)
        v.fast, v.norm = tk.BooleanVar(), tk.BooleanVar()
        v.fast_box = ttk.Checkbutton(v.options, variable=v.fast, text="Đổi nhanh (không nén)")
        v.fast_box.pack(side="left")
        v.norm_box = ttk.Checkbutton(v.options, variable=v.norm, text="Chuẩn hoá âm lượng")
        v.norm_box.pack(side="left", padx=(16, 0))
        self.video = v
        v.fast.trace_add("write", lambda *a: self.video_mode())
        self.video_mode()
        o = Tab(self, book, " Dọc/Ngang ", "orient",
                "Đổi khung hình video dọc sang ngang (hoặc ngược lại, hoặc vuông) "
                "để đăng TikTok, YouTube, Facebook…")
        o.preset = o.combo("Mẫu", list(ORIENT_PRESETS))
        o.ratio = o.combo("Chuyển sang", list(RATIOS))
        o.fit = o.combo("Lấp khung", FITS)
        o.side = o.combo("Độ phân giải", ORIENT_SIZES)
        o.preset.box.bind("<<ComboboxSelected>>", lambda e: self.apply_preset(o))
        g = Tab(self, book, " GIF ", "gif", "Cắt một đoạn video thành ảnh GIF.")
        g.start = g.entry("Bắt đầu (giây)", "0")
        g.length = g.entry("Độ dài (giây)", "5")
        book.heading("CHỈNH SỬA")
        ed = Tab(self, book, " Timeline ", "edit",
                 "Chỉnh sửa kiểu timeline: kéo để cắt, chia, xoá, đổi thứ tự clip rồi xuất thành một "
                 "video. Bấm ‘Mở trình chỉnh sửa’; các file đang tick ☑ trong danh sách được đưa vào "
                 "timeline sẵn, có thể thêm clip khác trong cửa sổ chỉnh sửa. Phím tắt: S chia, "
                 "Q/W cắt đầu/đuôi tới đầu đọc, Del xoá, Ctrl+Z hoàn tác, Space phát/dừng, ← → nhích đầu đọc. "
                 "Có file libmpv-2.dll cạnh app thì xem trước phát trực tiếp có tiếng ngay trong cửa sổ.")
        ttk.Button(ed.options, text="Mở trình chỉnh sửa timeline…", command=self.open_editor).pack(
            side="left")
        self.edit_tab = ed
        m = Tab(self, book, " Ghép video ", "merge",
                "Nối tiếp: ghép theo thứ tự từ trên xuống. Nhiều camera: xếp 2–5 camera chạy cùng lúc "
                "trên một màn hình, theo thứ tự trong danh sách; có thể ghi tên camera, hiện giờ quay, căn các "
                "camera theo giờ quay thật (đọc từ tên file) và chọn hoặc trộn tiếng. "
                "Khung ra ‘Tự động’ dựng theo tỉ lệ camera, "
                "‘Lấp ô’ quyết định hình lệch kích thước được phủ kín, làm nền mờ, kéo giãn hay để viền đen. "
                "Bấm ‘Xem thử bố cục’ để xem trước một khung hình.")
        m.mode = m.combo("Kiểu", MERGE_MODES, width=27)
        m.size = m.combo("Độ phân giải", SIZES)
        m.fast = tk.BooleanVar()
        m.fast_box = ttk.Checkbutton(m.options, variable=m.fast, command=self.merge_mode,
                                     text="Ghép nhanh (các file phải cùng thông số)")
        m.fast_box.pack(side="left")
        m.new_row()
        m.layout = m.combo("Bố cục", GRID, width=26)
        m.audio = m.combo("Tiếng", AUDIO_PICK, width=20)
        m.new_row()
        m.shape = m.combo("Khung ra", SHAPES, width=22)
        m.fitm = m.combo("Lấp ô / khung", FIT_MODES, width=22)
        m.view = ttk.Button(m.options, text="Xem thử bố cục…", command=self.preview_layout)
        m.view.pack(side="left")
        m.new_row()
        m.names = m.combo("Ghi tên ô", NAME_MODES, width=16)
        m.stamp, m.align, m.norm = tk.BooleanVar(), tk.BooleanVar(), tk.BooleanVar()
        m.stamp_box = ttk.Checkbutton(m.options, variable=m.stamp, text="Hiện giờ quay")
        m.align_box = ttk.Checkbutton(m.options, variable=m.align, text="Căn theo giờ quay")
        m.norm_box = ttk.Checkbutton(m.options, variable=m.norm, text="Chuẩn hoá âm lượng")
        for box in (m.stamp_box, m.align_box, m.norm_box):
            box.pack(side="left", padx=(0, 14))
        self.merge = m
        m.mode.box.bind("<<ComboboxSelected>>", lambda e: self.merge_mode())
        self.merge_mode()
        c = Tab(self, book, " Cắt / chia ", "cut",
                "Cắt một hay nhiều đoạn, hoặc chia video thành các phần. Thời gian nhập dạng "
                "giây, phút:giây hoặc giờ:phút:giây. Nếu không tick 'Cắt chính xác' thì cắt "
                "rất nhanh và không giảm chất lượng, nhưng điểm cắt có thể lệch vài giây.")
        c.mode = c.combo("Chế độ", CUT_MODES, width=28)
        ttk.Button(c.options, text="Xem trước & chọn điểm cắt…",
                   command=self.preview).pack(side="left", padx=(0, 16))
        c.exact = tk.BooleanVar(value=True)
        ttk.Checkbutton(c.options, variable=c.exact,
                        text="Cắt chính xác (chậm hơn)").pack(side="left")
        c.new_row()
        c.start = c.entry("Từ", "0:00")
        c.end = c.entry("Đến", "0:30")
        c.new_row()
        c.ranges = c.entry("Nhiều đoạn", "", width=46)
        ttk.Label(c.options, text="vd: 0:10-0:40; 1:20-2:00").pack(side="left")
        c.new_row()
        c.parts = c.entry("Chia thành", "3", width=5, gap=6)
        ttk.Label(c.options, text="phần bằng nhau").pack(side="left", padx=(0, 24))
        c.new_row()
        c.chunk = c.entry("Mỗi phần dài", "10:00", width=8, gap=6)
        ttk.Label(c.options, text="(10:00 = 10 phút)").pack(side="left")
        self.cut = c
        c.mode.box.bind("<<ComboboxSelected>>", lambda e: self.cut_mode())
        self.cut_mode()
        r = Tab(self, book, "Rút gọn", "shrink",
                "Rút ngắn video camera: tăng tốc (timelapse) hoặc bỏ các đoạn đứng yên. "
                "Video ra không có tiếng.")
        r.mode = r.combo("Kiểu", SHRINK, width=22)
        r.speed = r.combo("Tốc độ", SPEEDS)
        r.speed.set("8x")
        r.sens = r.combo("Độ nhạy", list(SENS))
        r.sens.set("Vừa")
        self.shrink = r
        r.mode.box.bind("<<ComboboxSelected>>", lambda e: self.shrink_mode())
        self.shrink_mode()
        f = Tab(self, book, " Sửa & lọc ", "fix",
                "Sửa file lỗi: cứu file không tua được hoặc phát giật (không cứu được MP4 bị "
                "ngắt điện làm mất phần cuối). Khử nhiễu: giảm hạt trong video tối, tiếng ù, tiếng rè. "
                "Làm sáng: kéo sáng video tối (camera ban đêm). Chống rung: làm êm hình quay cầm tay.")
        f.mode = f.combo("Kiểu", FIX, width=24)
        f.repair = f.combo("Cách sửa", REPAIR)
        f.new_row()
        f.vden = f.combo("Khử nhiễu hình", list(VDEN))
        f.vden.set("Vừa")
        f.aden = f.combo("Khử ồn tiếng", list(ADEN))
        f.aden.set("Vừa")
        f.new_row()
        f.level = f.combo("Mức làm sáng / chống rung", LEVELS)
        f.level.set("Vừa")
        self.fix = f
        f.mode.box.bind("<<ComboboxSelected>>", lambda e: self.fix_mode())
        self.fix_mode()
        mk = Tab(self, book, " Chữ & logo ", "mark",
                 "Chèn giờ quay (đọc từ tên file hoặc tự nhập, chạy theo video), chữ tuỳ ý hoặc logo lên video. "
                 "Tên file không có giờ quay thì lấy từ giờ sửa file. Tự nhập: giờ bạn gõ là giờ ở "
                 "khung hình đầu tiên của video.")
        mk.use_time = tk.BooleanVar(value=True)
        ttk.Checkbutton(mk.options, variable=mk.use_time, text="Hiện giờ quay").pack(
            side="left", padx=(0, 12))
        mk.time_pos = mk.combo("Vị trí", POSITIONS)
        mk.time_pos.set("Dưới trái")
        mk.time_fmt = mk.combo("Dạng", list(TIME_FORMATS))
        mk.time_src = mk.combo("Giờ lấy từ", TIME_SOURCES, width=19)
        mk.new_row()  # hàng tự nhập ngày giờ (chỉ hiện khi chọn "Tự nhập")
        now = datetime.now()
        mk.t_parts = []
        for label, value, width in (("Ngày", now.day, 3), ("/", now.month, 3), ("/", now.year, 5),
                                    ("  Giờ", now.hour, 3), (":", now.minute, 3), (":", now.second, 3)):
            mk.t_parts.append(mk.entry(label, f"{value:02d}" if width < 5 else str(value),
                                       width=width, gap=3))
        mk.chain = tk.BooleanVar(value=True)
        ttk.Checkbutton(mk.options, variable=mk.chain,
                        text="Các file nối tiếp nhau").pack(side="left", padx=(14, 0))
        mk.new_row()
        mk.use_text = tk.BooleanVar()
        ttk.Checkbutton(mk.options, variable=mk.use_text, text="Chèn chữ").pack(
            side="left", padx=(0, 6))
        mk.text = mk.entry("", "", width=30)
        mk.text_pos = mk.combo("Vị trí", POSITIONS)
        mk.text_pos.set("Dưới phải")
        mk.new_row()
        mk.use_logo, mk.logo = tk.BooleanVar(), tk.StringVar()
        ttk.Checkbutton(mk.options, variable=mk.use_logo, text="Chèn logo").pack(
            side="left", padx=(0, 6))
        mk.logo_btn = ttk.Button(mk.options, text="Chọn ảnh logo…", command=self.pick_logo)
        mk.logo_btn.pack(side="left")
        mk.logo_label = ttk.Label(mk.options, text="  chưa chọn")
        mk.logo_label.pack(side="left")
        mk.new_row()
        mk.logo_pos = mk.combo("Vị trí logo", POSITIONS)
        mk.logo_pos.set("Trên phải")
        mk.logo_size = mk.combo("Cỡ (so với bề ngang)", LOGO_SIZES)
        mk.logo_size.set("10%")
        mk.logo_alpha = mk.combo("Độ đậm", LOGO_ALPHAS)
        self.mark_tab = mk
        for var in (mk.use_time, mk.use_text, mk.use_logo, mk.time_src):
            var.trace_add("write", lambda *a: self.mark_mode())
        self.mark_mode()
        mz = Tab(self, book, " Che vùng ", "mask",
                 "Che biển số, khuôn mặt… bằng cách khoanh vùng trên một khung hình. Vùng được che "
                 "suốt cả video, hợp với camera đặt cố định. Các file trong danh sách dùng chung "
                 "các vùng đã khoanh.")
        mz.style = mz.combo("Kiểu che", MASK_STYLES)
        mz.regions, mz.count = [], tk.StringVar(value="Chưa chọn vùng nào")
        ttk.Button(mz.options, text="Chọn vùng che…", command=self.pick_regions).pack(
            side="left", padx=(0, 12))
        ttk.Label(mz.options, textvariable=mz.count).pack(side="left")
        self.mask = mz
        book.heading("GỬI ĐI")
        z = Tab(self, book, " Nén ", "zip",
                "Giảm dung lượng để gửi Zalo, email. Kết quả xấp xỉ số MB đã nhập.")
        z.preset = z.combo("Mẫu", list(ZIP_PRESETS))
        z.mb = z.entry("Dung lượng mong muốn (MB)", "25")
        z.preset.box.bind("<<ComboboxSelected>>", lambda e: self.apply_preset(z))
        self.tabs = [a, v, o, g, ed, m, c, r, f, mk, mz, z]
        for t in self.tabs:
            t.freeze()

        settings = load_settings()
        book.select(min(settings["tab"], len(self.tabs) - 1))
        out = ttk.Frame(bottom)
        out.pack(fill="x", pady=(10, 0))
        self.folder = tk.StringVar(value=settings["folder"])
        if self.ui == "modern":
            ttk.Label(out, text="Lưu vào (để trống: cùng thư mục file gốc)").pack(side="left")
            ttk.Entry(out, textvariable=self.folder).pack(side="left", fill="x", expand=True, padx=8)
            ttk.Button(out, text="Chọn thư mục…", command=self.pick_folder).pack(side="left")
        else:
            ttk.Button(out, text="Thư mục lưu…", command=self.pick_folder).pack(side="left")
            ttk.Entry(out, textvariable=self.folder).pack(side="left", fill="x", expand=True,
                                                          padx=(8, 0))
            ttk.Label(bottom, text="Để trống: lưu cùng chỗ với file gốc").pack(anchor="w", pady=(4, 0))
        line = ttk.Frame(bottom)
        line.pack(fill="x", pady=(8, 0))
        self.use_gpu, self.encoders = tk.BooleanVar(value=settings["gpu"]), []
        self.gpu_note = tk.StringVar(value="Dùng GPU (đang dò card…)")
        self.gpu_box = ttk.Checkbutton(line, variable=self.use_gpu, command=self.save,
                                       textvariable=self.gpu_note, state="disabled")
        self.gpu_box.pack(side="left")
        threading.Thread(target=self.detect_cards, args=(ffmpeg,), daemon=True).start()
        if self.ui == "classic":  # kiểu cũ: GPU một dòng, chất lượng một dòng
            line = ttk.Frame(bottom)
            line.pack(fill="x", pady=(6, 0))
        ttk.Label(line, text="Chất lượng").pack(side="left", padx=(0 if self.ui == "classic" else 18, 6))
        self.quality = tk.StringVar(value=settings["quality"])
        box = ttk.Combobox(line, textvariable=self.quality, values=list(QUALITY), width=15,
                           state="readonly")
        box.pack(side="left")
        box.bind("<<ComboboxSelected>>", lambda e: self.save())
        ttk.Label(line, text="Chạy cùng lúc").pack(side="left", padx=(18, 6))
        self.parallel = tk.StringVar(value=str(settings["parallel"]))
        pbox = ttk.Combobox(line, textvariable=self.parallel, values=["1", "2"], width=3,
                            state="readonly")
        pbox.pack(side="left")
        pbox.bind("<<ComboboxSelected>>", lambda e: self.save())
        ttk.Label(line, text="file").pack(side="left", padx=4)
        self.sound = tk.BooleanVar(value=settings["sound"])
        ttk.Checkbutton(line, variable=self.sound, command=self.save,
                        text="Báo tiếng khi xong").pack(side="left", padx=(18, 0))
        self.progress = ttk.Progressbar(bottom, maximum=100)
        self.progress.pack(fill="x", pady=(12, 8))
        row = ttk.Frame(bottom)
        row.pack(fill="x")
        more = ttk.Menubutton(row, text="Thêm ▾")
        self.more = tk.Menu(more, tearoff=False)
        self.more.add_command(label="", command=self.sendto)
        self.more.add_command(label="Giới thiệu", command=self.about)
        self.more.add_separator()
        for ui, name in (("modern", "Hiện đại"), ("classic", "Cổ điển")):
            self.more.add_command(label=f"Giao diện: {name}" + (" ✓" if ui == self.ui else ""),
                                  command=lambda u=ui: self.set_ui(u))
        more["menu"] = self.more
        more.pack(side="right")
        self.sendto_text()
        ttk.Button(row, text="Lịch sử", command=self.show_history).pack(side="right", padx=(0, 6))
        self.opener = ttk.Button(row, text="Mở thư mục", command=self.open_folder,
                                 state="disabled")
        self.opener.pack(side="right", padx=6)
        ttk.Button(row, text="Huỷ", command=self.cancel).pack(side="right")
        self.go = ttk.Button(row, text="▶  Bắt đầu", style="Go.TButton", command=self.start)
        self.go.pack(side="right", padx=(0, 8))
        self.status = tk.StringVar(value="Sẵn sàng")
        if self.ui == "modern":
            ttk.Label(row, textvariable=self.status, wraplength=500, justify="left").pack(
                side="left", fill="x", expand=True)
        else:
            ttk.Label(bottom, textvariable=self.status, wraplength=800, justify="left").pack(
                anchor="w", before=row)
            ttk.Label(bottom, text=f"{APP_NAME} v{VERSION} · {AUTHOR}", style="Foot.TLabel").pack(
                anchor="w", pady=(6, 0))
        self.poll()

    def theme_classic(self):
        """Giao diện cổ điển: màu hệ thống Windows, chữ to hơn một chút."""
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
            font.nametofont(name).configure(family=UI_FONT, size=11)
        style = ttk.Style()
        for name in ("vista", "xpnative", "default"):
            if name in style.theme_names():
                style.theme_use(name)
                break
        style.configure("Hint.TLabel", foreground=MUTED)
        style.configure("Foot.TLabel", foreground=MUTED)
        style.configure("Go.TButton", font=(UI_FONT, 12, "bold"), padding=(18, 6))
        style.configure("Treeview", rowheight=int(26 * max(1.0, self.root.winfo_fpixels("1i") / 96)))
        style.configure("Treeview.Heading", font=(UI_FONT, 10, "bold"))
        style.configure("TNotebook.Tab", padding=(6, 4))

    def set_ui(self, ui):
        """Lưu kiểu giao diện; áp dụng sau khi khởi động lại app."""
        self.ui = ui
        self.save()
        if ui == self.built_ui:
            return
        if messagebox.askyesno("Giao diện", "Đổi giao diện cần khởi động lại app. Khởi động lại ngay?\n"
                               "(Việc đang chạy sẽ bị huỷ; danh sách file được mở lại.)"):
            self.restart()
        else:
            messagebox.showinfo("Giao diện", "Giao diện mới sẽ áp dụng ở lần mở app sau.")

    def restart(self):
        files = [str(f) for f in self.box.files[:100]]
        frozen = getattr(sys, "frozen", False)
        cmd = [sys.executable] + ([] if frozen else [str(Path(__file__).resolve())]) + files
        try:
            subprocess.Popen(cmd, env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"),
                             close_fds=True)
        except OSError as e:
            messagebox.showerror("Giao diện", f"Không tự mở lại được ({e}). Hãy đóng và mở lại app.")
            return
        self.close()

    def theme(self):
        """Giao diện phẳng, sáng, một màu nhấn xanh (hoặc cổ điển nếu người dùng chọn)."""
        if self.ui == "classic":
            self.theme_classic()
            return
        root = self.root
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
            font.nametofont(name).configure(family=UI_FONT, size=10)
        style = ttk.Style()
        style.theme_use("clam")
        root.configure(background=BG)
        style.configure(".", background=BG, foreground=TEXT, bordercolor=LINE, troughcolor=LINE)
        for name in ("TFrame", "TLabel", "TCheckbutton", "TRadiobutton", "TLabelframe"):
            style.configure(name, background=BG)
        style.configure("TLabelframe", bordercolor=LINE)
        style.configure("TLabelframe.Label", background=BG, foreground=MUTED,
                        font=(UI_FONT, 9, "bold"))
        style.configure("Hint.TLabel", foreground=MUTED)
        style.configure("Side.TFrame", background="white")
        style.configure("Group.TLabel", background="white", foreground=MUTED,
                        font=(UI_FONT, 8, "bold"))
        style.configure("Foot.TLabel", background="white", foreground=MUTED, font=(UI_FONT, 8))
        style.configure("Side.Toolbutton", background="white", foreground=TEXT, anchor="w",
                        padding=(12, 5), borderwidth=0, relief="flat", font=(UI_FONT, 10))
        style.map("Side.Toolbutton", background=[("selected", "#e8f0fe"), ("active", "#f3f4f6")],
                  foreground=[("selected", ACCENT)])
        for name in ("TButton", "TMenubutton"):
            style.configure(name, background="#e5e7eb", foreground=TEXT, padding=(10, 4),
                            relief="flat", borderwidth=1, bordercolor=LINE, arrowcolor=MUTED)
            style.map(name, background=[("active", "#d1d5db"), ("disabled", BG)],
                      foreground=[("disabled", "#9ca3af")])
        style.configure("Go.TButton", background=ACCENT, foreground="white", bordercolor=ACCENT,
                        font=(UI_FONT, 11, "bold"), padding=(26, 8))
        style.map("Go.TButton", background=[("disabled", "#93c5fd"), ("active", "#1d4ed8")],
                  foreground=[("disabled", "white")], bordercolor=[("disabled", "#93c5fd")])
        style.configure("TCombobox", padding=3, fieldbackground="white", arrowcolor=MUTED)
        style.map("TCombobox", fieldbackground=[("disabled", BG)],
                  foreground=[("disabled", "#9ca3af")])
        style.configure("TEntry", padding=4, fieldbackground="white")
        style.configure("Treeview", background="white", fieldbackground="white",
                        rowheight=int(26 * max(1.0, root.winfo_fpixels("1i") / 96)))
        style.map("Treeview", background=[("selected", "#dbeafe")],
                  foreground=[("selected", TEXT)])
        style.configure("Treeview.Heading", background="#eef0f3", foreground=MUTED, relief="flat",
                        font=(UI_FONT, 9, "bold"), padding=(6, 4))
        style.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor="#e5e7eb",
                        bordercolor=BG, lightcolor=ACCENT, darkcolor=ACCENT, thickness=8)

    def apply_preset(self, tab):
        value = (ORIENT_PRESETS if tab.kind == "orient" else ZIP_PRESETS)[tab.preset.get()]
        if value is None:
            return
        if tab.kind == "orient":
            tab.ratio.set(value[0])
            tab.fit.set(value[1])
            tab.side.set(value[2])
        else:
            tab.mb.set(str(value))

    @staticmethod
    def g(*variables):
        """Các ô (nhãn + hộp) của combo()/entry() để ẩn hoặc hiện cùng nhau."""
        return [w for var in variables for w in (var.label, var.box)]

    def video_mode(self):
        v = self.video
        v.show_only(self.g(v.size) + [v.norm_box] if v.fast.get() else [])

    def mark_mode(self):
        t, hidden = self.mark_tab, []
        if not t.use_time.get():
            hidden += self.g(t.time_pos, t.time_fmt, t.time_src) + [t.rows[1]]
        elif t.time_src.get() != TIME_SOURCES[1]:
            hidden += [t.rows[1]]  # chỉ hiện ô gõ ngày giờ khi chọn "Tự nhập"
        if not t.use_text.get():
            hidden += self.g(t.text, t.text_pos)
        if not t.use_logo.get():
            hidden += [t.logo_btn, t.logo_label] + self.g(t.logo_pos, t.logo_size, t.logo_alpha)
        t.show_only(hidden)

    def shrink_mode(self):
        """Tăng tốc chỉ hiện ô Tốc độ; bỏ đoạn tĩnh chỉ hiện ô Độ nhạy."""
        r = self.shrink
        r.show_only(self.g(r.sens) if r.mode.get() == SHRINK[0] else self.g(r.speed))

    def merge_mode(self):
        m, grid = self.merge, self.merge.mode.get() == MERGE_MODES[1]
        if getattr(m, "was_grid", None) != grid:  # đổi kiểu ghép thì đặt lại cách lấp khung cho hợp
            m.fitm.set(FIT_MODES[0] if grid else FIT_MODES[3])
            m.was_grid = grid
        hidden = []
        if grid:
            hidden += [m.fast_box]
        else:
            hidden += self.g(m.layout, m.audio, m.shape, m.names) + [m.stamp_box, m.align_box, m.view]
            if m.fast.get():
                hidden += self.g(m.size, m.fitm) + [m.norm_box]
        m.show_only(hidden)

    def preview_layout(self):
        m = self.merge
        if not 2 <= len(m.files) <= 5:
            messagebox.showinfo("Xem thử bố cục", "Thêm từ 2 đến 5 video (mỗi camera một file) rồi xem thử.")
            return
        LayoutPreview(self, m)

    def fix_mode(self):
        f, mode = self.fix, self.fix.mode.get()
        hidden = []
        if mode != FIX[0]:
            hidden += self.g(f.repair)
        if mode != FIX[1]:
            hidden += self.g(f.vden, f.aden)
        if mode not in FIX[2:]:
            hidden += self.g(f.level)
        f.show_only(hidden)

    def pick_logo(self):
        chosen = filedialog.askopenfilename(
            title="Chọn ảnh logo", filetypes=[("Ảnh", "*.png *.jpg *.jpeg *.webp *.bmp"),
                                              ("Tất cả", "*.*")])
        if chosen:
            self.mark_tab.logo.set(chosen)
            self.mark_tab.logo_label.config(text="  " + Path(chosen).name)
            self.mark_tab.use_logo.set(True)

    def pick_regions(self):
        t = self.mask
        src = self.box.current()
        if src is None:
            messagebox.showinfo("Thiếu file", "Hãy thêm video vào danh sách (bấm một dòng để chọn video cần xem).")
            return
        try:
            info = probe(self.ffmpeg, src)
        except OSError:
            info = {"video": None, "dur": 0}
        if not info["video"] or not info["dur"]:
            messagebox.showerror("Không xem được", f"Không đọc được video: {src.name}")
            return
        RegionPicker(self, t, src, info["dur"])

    def open_paths(self, paths):
        """File được gửi từ Explorer: đưa vào tab phù hợp."""
        if not paths:
            return
        last = self.book.index("current")
        audio = all(p.suffix.lower() in AUDIO_EXT for p in paths)
        tab = self.tabs[0] if audio else self.tabs[last or 1]
        self.book.select(tab)
        self.box.add_files(paths)

    def sendto_text(self):
        self.more.entryconfig(0, label="Gỡ khỏi menu Gửi tới" if SENDTO.exists()
                              else "Thêm vào menu Gửi tới")

    def sendto(self):
        """Thêm/gỡ lối tắt trong thư mục SendTo của Windows."""
        if os.name != "nt":
            messagebox.showinfo("Gửi tới", "Tính năng này chỉ có trên Windows.")
            return
        try:
            if SENDTO.exists():
                SENDTO.unlink()
                text = "Đã gỡ khỏi menu Gửi tới."
            else:
                exe = Path(sys.executable)
                if getattr(sys, "frozen", False):
                    target, args = exe, ""
                else:
                    pyw = exe.with_name("pythonw.exe")
                    target, args = (pyw if pyw.exists() else exe), f'"{Path(__file__).resolve()}"'
                q = lambda t: str(t).replace("'", "''")
                script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut('%s'); "
                          "$s.TargetPath = '%s'; $s.Arguments = '%s'; $s.WorkingDirectory = '%s'; "
                          "$s.IconLocation = '%s'; $s.Save()"
                          % (q(SENDTO), q(target), q(args), q(target.parent), q(target)))
                code = base64.b64encode(script.encode("utf-16-le")).decode()
                subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                                code], check=True, capture_output=True, timeout=30,
                               creationflags=NO_WINDOW)
                if not SENDTO.exists():
                    raise OSError("không tạo được lối tắt")
                text = ("Đã thêm. Trong Explorer: bấm chuột phải vào file video → Gửi tới → "
                        f"{APP_NAME} (Windows 11: Hiện các tuỳ chọn khác → Gửi tới).")
        except (OSError, subprocess.SubprocessError) as e:
            messagebox.showerror("Gửi tới", f"Không thực hiện được: {e}")
            return
        self.sendto_text()
        messagebox.showinfo("Gửi tới", text)

    def about(self):
        messagebox.showinfo(f"Giới thiệu {APP_NAME}",
                            f"{APP_NAME} · phiên bản {VERSION}\n{AUTHOR}\n\n"
                            "Xử lý hoàn toàn trên máy của bạn, dùng FFmpeg (ffmpeg.org).")

    def save(self):
        # máy không có GPU thì không ghi đè lựa chọn đã lưu
        wanted = self.use_gpu.get() if self.encoders else load_settings()["gpu"]
        save_settings({"folder": self.folder.get(), "gpu": wanted,
                       "quality": self.quality.get(), "sound": self.sound.get(),
                       "parallel": int(self.parallel.get()), "tab": self.book.index("current"),
                       "ui": self.ui})

    def pick_folder(self):
        chosen = filedialog.askdirectory()
        if chosen:
            self.folder.set(chosen)
            self.save()

    def cut_mode(self, name=None):
        """Chỉ hiện các ô nhập thuộc chế độ cắt đang chọn."""
        c = self.cut
        if name:
            c.mode.set(name)
        active = CUT_MODES.index(c.mode.get())
        c.show_only([row for i, row in enumerate(c.rows[1:5]) if i != active])

    def preview(self):
        c = self.cut
        src = self.box.current()
        if src is None:
            messagebox.showinfo("Thiếu file", "Hãy thêm video vào danh sách (bấm một dòng để chọn video cần xem).")
            return
        try:
            info = probe(self.ffmpeg, src)
        except OSError:
            info = {"video": None, "dur": 0}
        if not info["video"] or not info["dur"]:
            messagebox.showerror("Không xem được", f"Không đọc được video: {src.name}")
            return
        Preview(self, c, src, info["dur"])

    def read_info(self, tab, paths):
        """Đọc thông tin các file mới thêm ở luồng riêng (4 file cùng lúc) cho khỏi đơ giao diện."""
        def one(p):
            try:
                text = describe(probe(self.ffmpeg, p), p.stat().st_size)
            except OSError:
                text = "Không đọc được file"
            self.events.put(("info", (tab, p, text)))

        def run():
            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(one, paths))
        threading.Thread(target=run, daemon=True).start()

    def start(self):
        tab = self.tabs[self.book.index("current")]
        if tab.kind == "edit":  # việc xuất nằm trong cửa sổ chỉnh sửa
            self.open_editor()
            return
        need = 2 if tab.kind == "merge" else 1
        grid = tab.kind == "merge" and tab.mode.get() == MERGE_MODES[1]
        if grid and len(tab.files) > 5:
            messagebox.showinfo("Quá nhiều camera", "Chế độ nhiều camera xếp tối đa 5 camera.")
            return
        if len(tab.files) < need:
            messagebox.showinfo("Thiếu file", f"Cần ít nhất {need} file được tick ☑ trong danh sách.")
            return
        opt = {"kind": tab.kind, "folder": self.folder.get(), "fmt": "gif",
               "size": SIZES[0], "start": 0, "length": 5, "q": QUALITY[self.quality.get()]}
        if tab.kind in ("audio", "video"):
            opt["fmt"] = tab.fmt.get()
            opt["norm"] = tab.norm.get()
        if tab.kind in ("video", "merge"):
            opt["size"] = tab.size.get()
        if tab.kind == "merge":
            opt.update(fast=tab.fast.get(), grid=grid, layout=tab.layout.get(),
                       audio=tab.audio.get(), shape=tab.shape.get(), fit=tab.fitm.get(),
                       names=tab.names.get(), stamp=tab.stamp.get(), align=tab.align.get(),
                       norm=tab.norm.get())
        if tab.kind == "video":
            opt["fast"] = tab.fast.get()
        if tab.kind == "orient":
            opt.update(ratio=tab.ratio.get(), fit=tab.fit.get(), side=tab.side.get())
        if tab.kind == "cut":
            opt["exact"] = tab.exact.get()
            try:
                opt.update(parse_cut(tab))
            except ValueError as e:
                messagebox.showerror("Sai thông tin cắt", str(e))
                return
        if tab.kind == "shrink":
            opt.update(mode=tab.mode.get(), speed=int(tab.speed.get()[:-1]), sens=tab.sens.get())
        if tab.kind == "fix":
            opt.update(mode=tab.mode.get(), repair=tab.repair.get(), vden=tab.vden.get(),
                       aden=tab.aden.get(), level=tab.level.get())
            if opt["mode"] == FIX[1] and VDEN[opt["vden"]] is None and ADEN[opt["aden"]] is None:
                messagebox.showerror("Chưa chọn", "Hãy chọn mức khử nhiễu hình hoặc tiếng.")
                return
        if tab.kind == "mark":
            opt.update(time=tab.use_time.get(), time_pos=tab.time_pos.get(),
                       time_fmt=tab.time_fmt.get(),
                       text=tab.text.get().strip() if tab.use_text.get() else "",
                       text_pos=tab.text_pos.get(), logo=tab.logo.get() if tab.use_logo.get() else "",
                       logo_pos=tab.logo_pos.get(), logo_pct=int(tab.logo_size.get()[:-1]),
                       logo_alpha=int(tab.logo_alpha.get()[:-1]))
            opt.update(time_manual=tab.time_src.get() == TIME_SOURCES[1], chain=tab.chain.get())
            if opt["time"] and opt["time_manual"]:
                try:
                    opt["manual_start"] = manual_stamp(v.get() for v in tab.t_parts)
                except (ValueError, OSError) as e:
                    messagebox.showerror("Sai ngày giờ", "Hãy gõ ngày, tháng, năm, giờ, phút, giây "
                                         f"là các số hợp lệ ({e}).")
                    return
            problem = None
            if not (opt["time"] or tab.use_text.get() or tab.use_logo.get()):
                problem = "Hãy tick ít nhất một mục cần chèn: giờ quay, chữ hoặc logo."
            elif tab.use_text.get() and not opt["text"]:
                problem = "Bạn đã tick Chèn chữ nhưng chưa nhập chữ."
            elif tab.use_logo.get() and not Path(opt["logo"] or ".").is_file():
                problem = "Bạn đã tick Chèn logo nhưng chưa chọn ảnh logo."
            if problem:
                messagebox.showerror("Chưa đủ thông tin", problem)
                return
        if tab.kind == "mask":
            if not tab.regions:
                messagebox.showerror("Chưa chọn vùng", "Bấm ‘Chọn vùng che…’ rồi khoanh vùng cần che.")
                return
            opt.update(regions=list(tab.regions), style=tab.style.get())
        if tab.kind == "zip":
            try:
                opt["mb"] = float(tab.mb.get().replace(",", "."))
                if not opt["mb"] > 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Sai dung lượng", "Nhập số MB lớn hơn 0.")
                return
        if tab.kind == "gif":
            try:
                opt["start"] = to_seconds(tab.start.get())
                opt["length"] = to_seconds(tab.length.get())
                if opt["start"] < 0 or opt["length"] <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Sai thời gian", "Nhập số giây hoặc dạng phút:giây.")
                return
        self.launch(tab, list(tab.files), opt)

    def launch(self, tab, files, opt):
        """Bắt đầu xử lý `files` với tuỳ chọn `opt` (dùng chung cho mọi chức năng và cho timeline)."""
        self.save()
        opt["encoders"] = list(self.encoders) if self.use_gpu.get() else []
        opt["parallel"] = int(self.parallel.get())
        self.cancelled = False
        self.active = tab
        for f in files:
            tab.set_cell(f, "state", "Chờ")
        self.go.config(state="disabled")
        threading.Thread(target=self.work, args=(list(files), opt), daemon=True).start()

    def open_editor(self):
        """Mở (hoặc đưa lên trước) cửa sổ chỉnh sửa timeline."""
        if self.editor is not None and self.editor.winfo_exists():
            self.editor.deiconify()
            self.editor.lift()
            return
        tools = SimpleNamespace(
            ffmpeg=self.ffmpeg, probe=probe, probe_opts=PROBE_OPTS, frame=frame_png,
            base_cmd=base_cmd, h264=h264, fit_filter=fit_filter, FIT_MODES=FIT_MODES,
            export=self.export_timeline, ticked=self.box.checked_files)
        self.editor = timeline.TimelineWindow(
            self.root, tools, self.box.checked_files(),
            on_close=lambda: setattr(self, "editor", None))

    def export_timeline(self, clips, shape, side, fit):
        """Nhận timeline từ cửa sổ chỉnh sửa và xuất bằng chung hệ thống xử lý của app
        (tiến độ, card đồ hoạ, lịch sử, huỷ). Trả về (ok, thông báo)."""
        if str(self.go.cget("state")) == "disabled":
            return False, "Đang có việc chạy ở cửa sổ chính. Hãy đợi xong rồi xuất."
        files = list(dict.fromkeys(c.path for c in clips))
        opt = {"kind": "edit", "folder": self.folder.get(), "fmt": "mp4", "size": SIZES[0],
               "start": 0, "length": 5, "q": QUALITY[self.quality.get()],
               "clips": list(clips), "shape": shape, "side": side, "fit": fit}
        self.launch(self.edit_tab, files, opt)
        self.root.deiconify()
        self.root.lift()
        return True, "Đã bắt đầu xuất, theo dõi tiến độ ở cửa sổ chính."

    def mark(self, paths, text):
        self.events.put(("file", (self.active, list(paths), text)))

    def work(self, files, opt):
        groups = [files] if opt["kind"] in ("merge", "edit") else [[f] for f in files]
        if opt["kind"] == "mark" and opt.get("time_manual") and opt["time"]:
            at, opt["starts"] = opt["manual_start"], {}  # giờ bắt đầu của từng file theo thứ tự danh sách
            for f in files:
                opt["starts"][f] = at
                if opt["chain"]:
                    at += probe(self.ffmpeg, f)["dur"]
        self.events.put(("begin", len(groups)))
        with tempfile.TemporaryDirectory() as tmp:
            with ThreadPoolExecutor(max_workers=max(1, min(opt["parallel"], len(groups)))) as pool:
                results = list(pool.map(lambda a: self.job_run(a[0], a[1], opt, tmp),
                                        enumerate(groups)))
        done = sum(1 for r in results if r[0] == "ok")
        errors = [r[1] for r in results if r[0] == "err"]
        used = set().union(*(r[2] for r in results))
        self.events.put(("done", (done, len(groups), errors, used)))

    def job_run(self, jid, group, opt, tmp):
        """Xử lý một việc (một file, hoặc cả nhóm khi ghép). Có thể chạy song song."""
        used, problem, out, src, outs = set(), None, None, group[0], []
        if self.cancelled:
            return "skip", "", used
        began, size_in = time.monotonic(), 0
        for f in group:
            try:
                size_in += f.stat().st_size
            except OSError:
                pass
        self.mark(group, "Đang xử lý…")
        try:
            steps = self.prepare(group, opt, tmp)
            for n, (cmd, out, total) in enumerate(steps, 1):
                part = f" · phần {n}/{len(steps)}" if len(steps) > 1 else ""
                self.mark(group, f"Đang xử lý{part}")
                ok, name, detail = self.encode(cmd, out, total, opt["encoders"], jid)
                if not ok:
                    out.unlink(missing_ok=True)
                    problem = explain_error(detail)
                    break
                used.add(name)
                outs.append(out)
                self.last_folder, self.last_out = out.parent, out
        except (OSError, ValueError) as e:
            problem = str(e)
        self.events.put(("jobend", jid))
        status = "cancel" if self.cancelled else "ok" if problem is None else "err"
        size_out = 0
        for o in outs:
            try:
                size_out += o.stat().st_size
            except OSError:
                pass
        self.events.put(("history", {
            "t": time.time(), "status": status, "detail": problem or "", "srcs": [f.name for f in group],
            "kind": "Nhiều camera" if opt.get("grid") else KIND_NAMES.get(opt["kind"], opt["kind"]),
            "outs": [str(o) for o in outs] if status == "ok" else [], "size_in": size_in,
            "size_out": size_out if status == "ok" else 0, "secs": time.monotonic() - began,
            "engine": ", ".join(sorted(self.card_label(n) for n in used)),
            "retry": (self.active, list(group), opt) if status == "err" else None}))
        if self.cancelled:
            self.mark(group, "Đã huỷ")
            return "cancel", "", used
        if problem is None:
            note = ""
            if opt["kind"] == "shrink":  # cho biết video còn lại bao lâu
                note = f" · còn {fmt_time(round(probe(self.ffmpeg, out)['dur']))}"
            for f in group:
                self.box.outputs[f] = outs[0]
                self.box.errors.pop(f, None)
            self.mark(group, "Xong ✓" + note)
            return "ok", "", used
        self.box.errors[src] = problem
        self.mark(group, "Lỗi ✗")
        return "err", f"{src.name}: {problem}", used

    def encode(self, cmd, out, total, encoders, jid):
        """Ghi ra file tạm .part, chỉ đổi tên khi xong hẳn. Thử card đồ họa trước, CPU cuối."""
        name, code, detail = "CPU", 1, ""
        part = out.with_name(f"{out.stem}.part{out.suffix}")
        part.unlink(missing_ok=True)
        cmd = with_probe(cmd[:-1] + [str(part)])
        with self.lock:
            self.tmps.add(part)
        try:
            for name, attempt in plan(cmd, encoders):
                self.events.put(("engine", self.card_label(name)))
                self.events.put(("progress", (jid, 0)))
                code, detail = self.run(attempt, total, jid)
                if code == 0 or self.cancelled:
                    break
                part.unlink(missing_ok=True)  # thử cách tiếp theo
            ok = code == 0 and not self.cancelled
            if ok:
                os.replace(part, out)
            else:
                part.unlink(missing_ok=True)
        finally:
            with self.lock:
                self.tmps.discard(part)
        return ok, name, detail

    def prepare(self, group, opt, tmp):
        """Trả về danh sách (lệnh, file ra, độ dài để tính tiến độ) cho một việc."""
        src, q, kind = group[0], opt["q"], opt["kind"]
        folder = opt["folder"] or src.parent
        infos = [probe(self.ffmpeg, f) for f in group]
        ext = src.suffix.lstrip(".")
        if kind == "edit":
            out = output_path(folder, src.stem + "_bientap", "mp4")
            canvas = timeline.canvas_size(opt["shape"], opt["side"], opt["clips"][0])
            cmd, total = timeline.export_cmd(
                SimpleNamespace(base_cmd=base_cmd, h264=h264, fit_filter=fit_filter),
                self.ffmpeg, opt["clips"], out, canvas, opt["fit"], q)
            return [(cmd, out, total)]
        if kind == "cut":
            spans = cut_spans(opt, infos[0]["dur"])
            tag = "_cat" if opt["mode"] in CUT_MODES[:2] else "_phan"
            width, steps = len(str(len(spans))), []
            for n, (start, length) in enumerate(spans, 1):
                name = src.stem + (tag if len(spans) == 1 else f"{tag}{n:0{width}d}")
                out = output_path(folder, name, "mp4" if opt["exact"] else ext)
                cmd = (cut_cmd(self.ffmpeg, src, out, start, length, q) if opt["exact"]
                       else copy_cmd(self.ffmpeg, src, out, start, length))
                steps.append((cmd, out, length))
            return steps
        if kind == "shrink":
            if not infos[0]["video"] or not infos[0]["dur"]:
                raise ValueError("Không đọc được video.")
            fast = opt["mode"] == SHRINK[0]
            out = output_path(folder, src.stem + (f"_x{opt['speed']}" if fast else "_chuyendong"), "mp4")
            cmd = shrink_cmd(self.ffmpeg, src, out, infos[0], opt["mode"], opt["speed"],
                             opt["sens"], q)
            return [(cmd, out, infos[0]["dur"] / opt["speed"] if fast else 0)]
        if kind == "zip":
            if not infos[0]["video"] or not infos[0]["dur"]:
                raise ValueError("Không đọc được video.")
            if src.stat().st_size <= opt["mb"] * 1048576:
                raise ValueError("File đã nhỏ hơn dung lượng mong muốn, không cần nén.")
            out = output_path(folder, src.stem + "_nen", "mp4")
            cmd = compress_cmd(self.ffmpeg, src, out, infos[0], opt["mb"])
            return [(cmd, out, infos[0]["dur"])]
        if kind == "orient":
            if not infos[0]["video"] or not infos[0]["dur"]:
                raise ValueError("Không đọc được video.")
            out = output_path(folder, src.stem + RATIOS[opt["ratio"]][2], "mp4")
            cmd = orient_cmd(self.ffmpeg, src, out, opt["ratio"], opt["fit"], opt["side"], q)
            return [(cmd, out, infos[0]["dur"])]
        if kind == "merge" and opt["grid"]:
            for f, info in zip(group, infos):
                if not info["video"]:
                    raise ValueError(f"Không đọc được video: {f.name}")
            out = output_path(folder, src.stem + "_nhieucam", "mp4")
            x = grid_extras(group, infos, opt["names"], opt["stamp"], opt["align"],
                            tempfile.mkdtemp(dir=tmp))
            cmd = grid_cmd(self.ffmpeg, group, infos, out, opt["layout"], opt["size"],
                           opt["shape"], opt["fit"], opt["audio"], opt["norm"], x, q)
            total = max(d + info["dur"] for d, info in zip(x["offsets"], infos))
            return [(cmd, out, total)]
        if kind == "mark":
            if not infos[0]["video"] or not infos[0]["dur"]:
                raise ValueError("Không đọc được video.")
            out = output_path(folder, src.stem + "_chu", "mp4")
            cmd = mark_cmd(self.ffmpeg, src, out, infos[0], opt, tempfile.mkdtemp(dir=tmp),
                           opt["starts"][src] if opt.get("starts") else shot_start(src, infos[0]["dur"]), q)
            return [(cmd, out, infos[0]["dur"])]
        if kind == "mask":
            if not infos[0]["video"] or not infos[0]["dur"]:
                raise ValueError("Không đọc được video.")
            out = output_path(folder, src.stem + "_che", "mp4")
            cmd = mask_cmd(self.ffmpeg, src, out, infos[0], opt["regions"], opt["style"], q)
            return [(cmd, out, infos[0]["dur"])]
        if kind == "fix":
            if opt["mode"] == FIX[0]:
                out = output_path(folder, src.stem + "_sua", "mp4")
                return [(repair_cmd(self.ffmpeg, src, out, opt["repair"], q), out, infos[0]["dur"])]
            if not infos[0]["video"]:
                raise ValueError("Không đọc được video.")
            if opt["mode"] in FIX[2:]:
                bright = opt["mode"] == FIX[2]
                out = output_path(folder, src.stem + ("_sang" if bright else "_chongrung"), "mp4")
                cmd = enhance_cmd(self.ffmpeg, src, out, opt["mode"], opt["level"], q)
                return [(cmd, out, infos[0]["dur"])]
            out = output_path(folder, src.stem + "_khunhieu", "mp4")
            cmd = denoise_cmd(self.ffmpeg, src, out, infos[0], opt["vden"], opt["aden"], q)
            return [(cmd, out, infos[0]["dur"])]
        if kind == "video" and opt["fast"]:
            if opt["norm"]:
                raise ValueError("Đổi nhanh (không nén) không chuẩn hoá được âm lượng. "
                                 "Hãy bỏ tích một trong hai.")
            out = output_path(folder, src.stem, opt["fmt"])
            return [(copy_cmd(self.ffmpeg, src, out), out, infos[0]["dur"])]
        if kind != "merge":
            total = infos[0]["dur"]
            if kind == "gif":
                total = min(opt["length"], max(total - opt["start"], 0)) or opt["length"]
            out = output_path(folder, src.stem, opt["fmt"])
            cmd = convert_cmd(self.ffmpeg, src, out, opt["fmt"], opt["size"],
                              opt["start"], opt["length"], q, opt.get("norm", False))
            return [(cmd, out, total)]
        for f, info in zip(group, infos):
            if not info["video"] or not info["dur"]:
                raise ValueError(f"Không đọc được video: {f.name}")
        total = sum(info["dur"] for info in infos)
        if opt["fast"]:
            if opt["norm"]:
                raise ValueError("Ghép nhanh (không nén) không chuẩn hoá được âm lượng. "
                                 "Hãy bỏ tích một trong hai.")
            if len({(x["video"], x["w"], x["h"], x["fps"], x["audio"]) for x in infos}) > 1:
                raise ValueError("Các file khác thông số. Hãy bỏ tích Ghép nhanh rồi thử lại.")
            out = output_path(folder, src.stem + "_ghep", src.suffix.lstrip("."))
            cmd = fast_merge_cmd(self.ffmpeg, group, Path(tmp) / "list.txt", out)
            return [(cmd, out, total)]
        out = output_path(folder, src.stem + "_ghep", "mp4")
        return [(merge_cmd(self.ffmpeg, group, infos, out, opt["size"], q, opt["fit"], opt["norm"]), out, total)]

    def run(self, cmd, total, jid):
        if self.cancelled:  # đã bấm Huỷ trước khi kịp chạy
            return 1, ""
        with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as log:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log, text=True,
                                    stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            with self.lock:
                self.procs.add(proc)
            try:
                if self.cancelled:
                    proc.kill()
                for line in proc.stdout:
                    key, _, value = line.strip().partition("=")
                    if key == "out_time_us" and not total:
                        self.events.put(("eta", "đang xử lý (chưa ước tính được thời gian)"))
                    if key == "out_time_us" and value.isdigit() and total:
                        self.events.put(("progress", (jid, min(int(value) / 1e4 / total, 100))))
                code = proc.wait()
            finally:
                with self.lock:
                    self.procs.discard(proc)
            log.seek(0)
            return code, log.read().strip()[-300:]

    def beep(self, failed):
        if winsound is None:
            self.root.bell()
            return
        tones = ((440, 300), (330, 500)) if failed else ((784, 150), (988, 150), (1319, 350))

        def play():
            try:
                for freq, ms in tones:
                    winsound.Beep(freq, ms)
            except RuntimeError:
                pass
        threading.Thread(target=play, daemon=True).start()

    def poll(self):
        while not self.events.empty():
            kind, data = self.events.get()
            if kind == "status":
                self.job = data
                self.status.set(data)
            elif kind == "gpu":
                self.encoders = data
                names = ", ".join(self.card_label(GPUS[e][0]) for e in data)
                self.gpu_note.set(f"Dùng GPU ({names})" if data
                                  else "Không có GPU phù hợp, dùng CPU")
                if data:
                    self.gpu_box.config(state="normal")
                else:
                    self.use_gpu.set(False)
            elif kind == "history":
                self.add_history(data)
            elif kind == "begin":
                self.njobs, self.finished, self.pct, self.began = data, 0, {}, time.monotonic()
            elif kind == "engine":
                self.engine = data
            elif kind == "jobend":
                self.finished += 1
                self.pct.pop(data, None)
            elif kind == "eta":
                self.status.set(f"Xong {self.finished}/{self.njobs} · {data}")
            elif kind == "progress":
                jid, percent = data
                self.pct[jid] = percent
                overall = (self.finished + sum(self.pct.values()) / 100) / self.njobs * 100
                self.progress["value"] = overall
                if overall >= 1:
                    left = (time.monotonic() - self.began) * (100 - overall) / overall
                    self.status.set(f"Xong {self.finished}/{self.njobs} · "
                                    f"{eta_text(overall, left)} ({self.engine})")
            elif kind == "info":
                tab, path, text = data
                tab.set_cell(path, "info", text)
            elif kind == "file":
                tab, paths, text = data
                for path in paths:
                    tab.set_cell(path, "state", text)
            elif kind == "frame":
                window, image = data
                window.show(image)
            elif kind == "layout":
                window, image, caption = data
                window.show(image, caption)
            else:  # done
                done, total, errors, used = data
                self.go.config(state="normal")
                if self.last_folder:
                    self.opener.config(state="normal")
                self.progress["value"] = 100 if done == total else 0
                self.status.set(("Đã huỷ. " if self.cancelled else "") + f"Xong {done}/{total}."
                                + (f" Đã xử lý bằng: {', '.join(sorted(self.card_label(u) for u in used))}." if used else ""))
                if self.sound.get() and not self.cancelled:
                    self.beep(bool(errors))
                if errors:
                    messagebox.showerror("Có lỗi", "\n\n".join(errors[:5]))
        self.root.after(100, self.poll)

    def open_folder(self):
        if self.last_out:
            reveal(self.last_out)
        elif os.name == "nt" and self.last_folder:
            os.startfile(self.last_folder)

    def detect_cards(self, ffmpeg):
        self.card_names = gpu_names()  # tên card đầy đủ, ví dụ "NVIDIA GeForce RTX 3050"
        self.events.put(("gpu", detect_gpus(ffmpeg)))

    def card_label(self, vendor):
        return self.card_names.get(vendor, vendor)

    def add_history(self, entry):
        self.history.append(entry)
        del self.history[:-HISTORY_MAX]  # đầy thì bỏ mục cũ nhất
        self.history_changed()

    def history_changed(self):
        save_history(self.history)
        if self.history_window is not None:
            self.history_window.refresh()

    def show_history(self):
        if self.history_window is not None:
            self.history_window.lift()
            return
        self.history_window = HistoryWindow(self)

    def retry(self, entry):
        tab, files, opt = entry["retry"]
        if str(self.go.cget("state")) == "disabled":
            messagebox.showinfo("Đang bận", "Hãy đợi việc đang chạy xong rồi thử lại.")
            return
        files = [f for f in files if f.exists()]
        if not files:
            messagebox.showinfo("Thử lại", "File gốc không còn nên không thử lại được.")
            return
        self.active, self.cancelled = tab, False
        self.go.config(state="disabled")
        threading.Thread(target=self.work, args=(files, opt), daemon=True).start()

    def cancel(self):
        self.cancelled = True
        with self.lock:
            for proc in list(self.procs):
                if proc.poll() is None:
                    proc.kill()

    def close(self):
        if self.editor is not None and self.editor.winfo_exists():
            self.editor.close()  # có thể hỏi lưu dự án; người dùng chọn Huỷ thì không thoát app
            if self.editor is not None:
                return
        self.save()
        self.cancel()
        with self.lock:
            procs = list(self.procs)
        for proc in procs:  # chờ FFmpeg dừng hẳn rồi xoá file tạm, tránh để lại file dở
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
        with self.lock:
            parts = list(self.tmps)
        for part in parts:
            part.unlink(missing_ok=True)
        self.root.destroy()


if __name__ == "__main__":
    if os.name == "nt":  # chữ không bị mờ khi Windows phóng to 125–150%
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    try:
        root = TkinterDnD.Tk() if TkinterDnD else tk.Tk()
    except (RuntimeError, tk.TclError):
        TkinterDnD = None
        root = tk.Tk()
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        root.withdraw()
        messagebox.showerror("Thiếu FFmpeg", "Hãy đặt ffmpeg.exe cùng thư mục với app.")
        sys.exit(1)
    app = App(root, ffmpeg)
    app.open_paths([Path(a) for a in sys.argv[1:] if Path(a).is_file()])
    root.mainloop()
