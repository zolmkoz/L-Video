"""Lệnh ghép, cắt và đổi khung hình: lấp khung, ghép nối tiếp/nhanh, cắt, dọc ↔ ngang."""

from pathlib import Path

from lovideo.choices import FITS, FIT_MODES, LOUDNORM, RATIOS, SIZES
from lovideo.ffmpeg.core import base_cmd, h264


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
