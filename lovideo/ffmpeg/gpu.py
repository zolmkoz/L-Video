"""Dò card đồ hoạ dùng được, đổi lệnh nén CPU sang GPU và lập thứ tự thử."""

import os
import re
import subprocess

from lovideo.config import NO_WINDOW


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
