"""Chèn lên hình: chữ, giờ quay chạy theo video, logo, và che vùng."""

import os
from datetime import datetime
from pathlib import Path

from lovideo.choices import LOGO_XY, MASK_STYLES, TEXT_XY, TIME_FORMATS
from lovideo.ffmpeg.core import base_cmd, h264
from lovideo.paths import resource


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
