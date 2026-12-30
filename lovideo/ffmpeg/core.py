"""Mảnh ghép cấp thấp của lệnh FFmpeg: tham số mã hoá hình/tiếng và phần đầu lệnh."""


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


def base_cmd(ffmpeg):
    return [ffmpeg, "-hide_banner", "-v", "error", "-nostats", "-progress", "pipe:1", "-n"]
