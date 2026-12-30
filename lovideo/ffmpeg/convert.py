"""Lệnh đổi định dạng, đổi nhanh không nén, và nén theo dung lượng mong muốn."""

from lovideo.choices import AUDIO, LOUDNORM, SIZES
from lovideo.ffmpeg.core import audio_args, base_cmd, video_args


GIF_STEPS = [  # (bề ngang tối đa, khung hình/giây, số màu): từ đẹp nhất tới nhẹ nhất
    (480, 12, 256), (480, 10, 160), (420, 10, 128), (360, 10, 128), (320, 10, 96),
    (320, 8, 80), (280, 8, 64), (240, 8, 64), (200, 6, 48), (160, 6, 32),
]


def gif_next_step(step, size, limit):
    """Bước GIF thử tiếp theo khi file còn quá lớn; None nếu đã hết bước.
    Dung lượng gần tỉ lệ với số điểm ảnh × số khung, nên bỏ qua các bước chắc chắn chưa đủ."""
    def cost(i):
        width, fps, _ = GIF_STEPS[i]
        return width * width * fps

    want = cost(step) * limit / size * 1.15
    for i in range(step + 1, len(GIF_STEPS)):
        if cost(i) <= want:
            return i
    return len(GIF_STEPS) - 1 if step < len(GIF_STEPS) - 1 else None


def convert_cmd(ffmpeg, src, out, fmt, size, start, length, q, norm=False, step=0):
    cmd = base_cmd(ffmpeg)
    if fmt == "gif":
        cmd += ["-ss", str(start), "-t", str(length)]
    cmd += ["-i", str(src)]
    if fmt in AUDIO:
        cmd += ["-vn", *(["-af", LOUDNORM] if norm else []), *audio_args(fmt, q)]
    elif fmt == "gif":
        width, fps, colors = GIF_STEPS[step]
        use = "paletteuse" if step == 0 else "paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle"
        cmd += ["-filter_complex",
                f"fps={fps},scale='min({width},iw)':-1:flags=lanczos,"
                f"split[a][b];[a]palettegen=max_colors={colors}[p];[b][p]{use}", "-loop", "0"]
    else:
        h = "ih" if size == SIZES[0] else f"min({size[:-1]},ih)"
        cmd += ["-vf", f"scale=-2:'trunc({h}/2)*2'", *(["-af", LOUDNORM] if norm else []),
                *video_args(fmt, q)]
    return cmd + [str(out)]


def copy_cmd(ffmpeg, src, out, start=0, length=None):
    """Đổi định dạng hoặc cắt mà không nén lại."""
    cmd = base_cmd(ffmpeg) + (["-ss", str(start)] if start else []) + ["-i", str(src)]
    if length:
        cmd += ["-t", str(length)]
    return cmd + ["-map", "0:v:0", "-map", "0:a?", "-c", "copy",
                  "-avoid_negative_ts", "make_zero", str(out)]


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
