"""Sửa file lỗi, khử nhiễu, làm sáng, chống rung và rút gọn (tăng tốc / bỏ đoạn tĩnh)."""

from lovideo.choices import ADEN, BRIGHT, FIX, REPAIR, SENS, SHRINK, STAB, VDEN
from lovideo.ffmpeg.core import base_cmd, h264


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


def enhance_cmd(ffmpeg, src, out, mode, level, q):
    """Làm sáng video tối hoặc chống rung hình."""
    vf = (BRIGHT if mode == FIX[2] else STAB)[level] + ",scale=trunc(iw/2)*2:trunc(ih/2)*2"
    return base_cmd(ffmpeg) + ["-i", str(src), "-vf", vf, *h264(q), str(out)]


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
