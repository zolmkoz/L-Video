"""Dựng lệnh FFmpeg xuất timeline: nối đường chính bằng concat rồi chồng V2, V3 lên trên."""

from lovideo.timeline.extras import look_filter
from lovideo.timeline.output import apply_output
from lovideo.timeline.titles import draw_titles
from lovideo.timeline.model import MAX_EXPORT_CLIPS, merged


def export_cmd(tools, ffmpeg, clips, out, canvas, fit, q, upper=(), look=None, sound_fx="", output=None):
    """Lệnh FFmpeg xuất timeline: mỗi clip là một đầu vào (-ss/-t), đường chính nối bằng concat.
    `upper` là các clip V2, V3 đang hiện (đường thấp trước): hình được thu vừa khung, giữ tỉ lệ, phần
    ngoài hình trong suốt; tiếng được trộn chung. Trả về (lệnh, tổng thời lượng)."""
    clips, upper = merged(clips), list(upper)
    count = len(clips) + len(upper)
    if not count:
        raise ValueError("Timeline chưa có clip nào đang hiện.")
    if count > MAX_EXPORT_CLIPS:
        raise ValueError(f"Timeline có {count} đoạn, nhiều hơn mức {MAX_EXPORT_CLIPS} đoạn "
                         "xuất được một lần. Hãy xoá bớt hoặc xuất làm nhiều lần.")
    w, h = canvas
    try:
        fps = min(30.0, float((clips or upper)[0].fps))
    except ValueError:
        fps = 30.0
    base = sum(c.dur for c in clips)
    total = max([base, *(c.end for c in upper)])
    cmd, parts, labels = tools.base_cmd(ffmpeg), [], ""
    for c in clips + upper:
        cmd += ["-ss", f"{c.src_in:.3f}", "-t", f"{c.dur:.3f}", "-i", str(c.path)]

    def sound(i, c):
        source = (f"[{i}:a:0]aresample=48000,aformat=channel_layouts=stereo,apad"
                  if c.audio else "anullsrc=r=48000:cl=stereo")
        return f"{source},atrim=duration={c.dur:.3f}"

    for i, c in enumerate(clips):
        parts.append(tools.fit_filter(f"[{i}:v:0]", w, h, fit, f"f{i}"))
        parts.append(f"[f{i}]fps={fps:g},format=yuv420p[v{i}]")
        parts.append(f"{sound(i, c)}[a{i}]")
        labels += f"[v{i}][a{i}]"
    video, audio = ("[base_v]", "[base_a]") if upper else ("[v]", "[a]")
    if clips:
        parts.append(f"{labels}concat=n={len(clips)}:v=1:a=1{video}{audio}")
        if total - base > 0.001:  # V2, V3 dài hơn đường chính: nối thêm nền đen và im lặng
            parts.append(f"{video}tpad=stop_mode=add:stop_duration={total - base:.3f}:color=black[long_v]")
            parts.append(f"{audio}apad,atrim=duration={total:.3f}[long_a]")
            video, audio = "[long_v]", "[long_a]"
    else:
        parts.append(f"color=c=black:s={w}x{h}:r={fps:g}:d={total:.3f},format=yuv420p{video}")
        parts.append(f"anullsrc=r=48000:cl=stereo,atrim=duration={total:.3f}{audio}")
    mix = audio
    for k, c in enumerate(upper):
        i = len(clips) + k
        parts.append(f"[{i}:v:0]scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                     f"setsar=1,fps={fps:g},format=yuv420p,setpts=PTS-STARTPTS+{c.start:.3f}/TB[o{k}]")
        label = "[v]" if k == len(upper) - 1 else f"[m{k}]"
        parts.append(f"{video}[o{k}]overlay=(W-w)/2:(H-h)/2:eof_action=pass:"
                     f"enable='between(t,{c.start:.3f},{c.end:.3f})'{label}")
        video = label
        parts.append(f"{sound(i, c)},adelay={round(c.start * 1000)}:all=1[u{k}]")
        mix += f"[u{k}]"
    if upper:
        parts.append(f"{mix}amix=inputs={len(upper) + 1}:duration=first:normalize=0,"
                     "alimiter=limit=0.95:level=disabled[a]")
    final = "[v]"
    if look:  # sáng / gamma đã chọn ở khung xem trước
        parts.append(f"[v]{look_filter(look)}[lv]")
        final = "[lv]"
    heard = "[a]"
    if sound_fx:  # khử ồn / chuẩn âm lượng trên tiếng đã trộn
        parts.append(f"[a]{sound_fx}[fa]")
        heard = "[fa]"
    final = draw_titles(parts, final, (output or {}).get("titles"), w, h)
    tail = apply_output(parts, final, heard, total, q, tools.h264, output or {"fmt": "mp4"})
    cmd += ["-filter_complex", ";".join(parts), *tail, str(out)]
    return cmd, total
