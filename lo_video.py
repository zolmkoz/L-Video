"""Chuyển đổi, cắt, ghép âm thanh và video bằng FFmpeg, chạy hoàn toàn trên máy."""
import base64
import json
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
from pathlib import Path
from tkinter import filedialog, font, messagebox, ttk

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
VERSION = "1.0"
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


def probe(ffmpeg, path):
    """Đọc thời lượng, hình và tiếng của một file."""
    text = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True,
                          encoding="utf-8", errors="replace", creationflags=NO_WINDOW).stderr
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
    return info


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


def convert_cmd(ffmpeg, src, out, fmt, size, start, length, q):
    cmd = base_cmd(ffmpeg)
    if fmt == "gif":
        cmd += ["-ss", str(start), "-t", str(length)]
    cmd += ["-i", str(src)]
    if fmt in AUDIO:
        cmd += ["-vn", *audio_args(fmt, q)]
    elif fmt == "gif":
        cmd += ["-filter_complex",
                "fps=12,scale='min(480,iw)':-1:flags=lanczos,"
                "split[a][b];[a]palettegen[p];[b][p]paletteuse", "-loop", "0"]
    else:
        h = "ih" if size == SIZES[0] else f"min({size[:-1]},ih)"
        cmd += ["-vf", f"scale=-2:'trunc({h}/2)*2'", *video_args(fmt, q)]
    return cmd + [str(out)]


def merge_cmd(ffmpeg, files, infos, out, size, q):
    """Ghép có nén lại: đưa mọi video về cùng khung hình, video lệch tỉ lệ được thêm viền đen."""
    w, h = infos[0]["w"], infos[0]["h"]
    if size != SIZES[0]:
        target = int(size[:-1])
        ratio = target / min(w, h)
        w, h = w * ratio, h * ratio
    w, h = int(w) // 2 * 2, int(h) // 2 * 2
    cmd, parts, labels = base_cmd(ffmpeg), [], ""
    for i, (src, info) in enumerate(zip(files, infos)):
        cmd += ["-i", str(src)]
        parts.append(f"[{i}:v:0]scale={w}:{h}:force_original_aspect_ratio=decrease,"
                     f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={infos[0]['fps']},"
                     f"format=yuv420p[v{i}]")
        source = (f"[{i}:a:0]aresample=48000,aformat=channel_layouts=stereo,apad"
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


class Tab(ttk.Frame):
    """Một tab: danh sách file (kèm thông tin, trạng thái) và các tuỳ chọn riêng."""

    def __init__(self, app, book, title, kind, hint):
        super().__init__(book, padding=10)
        book.add(self, text=title)
        self.app, self.kind, self.files = app, kind, []
        self.info, self.state = {}, {}  # theo đường dẫn file
        ttk.Label(self, text=hint, wraplength=840, justify="left").pack(anchor="w")
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=6)
        buttons = [("Thêm file…", self.add), ("Bỏ file chọn", self.remove),
                   ("Xoá danh sách", self.clear),
                   ("▲ Lên", lambda: self.move(-1)), ("▼ Xuống", lambda: self.move(1))]
        for text, action in buttons:
            ttk.Button(bar, text=text, command=action).pack(side="left", padx=(0, 6))
        box = ttk.Frame(self)
        box.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(box, columns=("name", "info", "state"),
                                 show="headings", height=7)
        for col, text, width, stretch in (("name", "Tên file", 250, True),
                                          ("info", "Thông tin", 340, True),
                                          ("state", "Trạng thái", 130, False)):
            self.tree.heading(col, text=text, anchor="w")
            self.tree.column(col, width=width, stretch=stretch, anchor="w")
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        if hasattr(self.tree, "drop_target_register") and TkinterDnD:
            try:
                self.tree.drop_target_register(DND_FILES)
                self.tree.dnd_bind("<<Drop>>", self.drop)
            except tk.TclError:
                pass
        self.options = ttk.Frame(self)
        self.options.pack(fill="x", pady=(8, 0))

    def new_row(self):
        """Mở một hàng tuỳ chọn mới bên dưới; combo() và entry() sau đó đặt vào hàng này."""
        self.options = ttk.Frame(self)
        self.options.pack(fill="x", pady=(6, 0))

    def combo(self, label, values, width=None):
        var = tk.StringVar(value=values[0])
        ttk.Label(self.options, text=label).pack(side="left")
        box = ttk.Combobox(self.options, textvariable=var, values=values, state="readonly",
                           width=width or max(11, max(len(v) for v in values) + 1))
        box.pack(side="left", padx=(6, 16))
        var.box = box
        return var

    def entry(self, label, value, width=10, gap=16):
        var = tk.StringVar(value=value)
        ttk.Label(self.options, text=label).pack(side="left")
        box = ttk.Entry(self.options, textvariable=var, width=width)
        box.pack(side="left", padx=(6, gap))
        var.box = box
        return var

    def picked(self):
        return sorted(int(i) for i in self.tk.splitlist(self.tree.selection()))

    def refresh(self, select=None):
        keep = self.picked() if select is None else select
        self.tree.delete(*self.tree.get_children())
        for i, f in enumerate(self.files):
            self.tree.insert("", "end", iid=str(i), values=(
                f"{i + 1}. {f.name}", self.info.get(f, ""), self.state.get(f, "")))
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

    def drop(self, event):
        self.add_files(Path(f) for f in self.tk.splitlist(event.data))

    def add_files(self, paths):
        new = [p for p in paths if p.is_file()]
        fresh = [p for p in dict.fromkeys(new) if p not in self.info]
        for p in fresh:
            self.info[p] = "Đang đọc…"
        self.files += new
        self.refresh()
        if fresh:
            self.app.read_info(self, fresh)

    def remove(self):
        for i in reversed(self.picked()):
            del self.files[i]
        self.refresh(select=[])

    def clear(self):
        self.files.clear()
        self.refresh(select=[])

    def move(self, step):
        picked = self.picked()
        if not picked or (step < 0 and picked[0] == 0) \
                or (step > 0 and picked[-1] == len(self.files) - 1):
            return
        for i in (picked if step < 0 else reversed(picked)):
            self.files[i], self.files[i + step] = self.files[i + step], self.files[i]
        self.refresh(select=[i + step for i in picked])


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


class App:
    def __init__(self, root, ffmpeg):
        self.root, self.ffmpeg = root, ffmpeg
        self.proc, self.cancelled, self.events = None, False, queue.Queue()
        self.active, self.job = None, ""
        root.title(APP_NAME)
        root.minsize(900, 780)
        for name in ("TkDefaultFont", "TkTextFont"):
            font.nametofont(name).configure(size=11)
        style = ttk.Style()
        style.configure("Go.TButton", font=("Segoe UI", 12, "bold"), padding=(18, 6))
        style.configure("TNotebook.Tab", padding=(10, 5))
        style.configure("Treeview", rowheight=26)
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))
        self.icon = tk.PhotoImage(width=32, height=32)  # biểu tượng nút phát
        self.icon.put("#2563eb", to=(0, 0, 32, 32))
        for y in range(8, 25):
            self.icon.put("white", to=(11, y, 24 - abs(y - 16) * 13 // 8, y + 1))
        try:  # ưu tiên logo icon.ico nếu có đi kèm, không thì dùng hình vẽ sẵn
            root.iconbitmap(default=str(resource("icon.ico")))
        except tk.TclError:
            root.iconphoto(True, self.icon)
        self.last_folder = None
        root.protocol("WM_DELETE_WINDOW", self.close)
        main = ttk.Frame(root, padding=10)
        main.pack(fill="both", expand=True)

        self.book = book = ttk.Notebook(main)
        book.pack(fill="both", expand=True)
        a = Tab(self, book, "  Âm thanh  ", "audio",
                "Đổi định dạng âm thanh, hoặc tách tiếng từ video.")
        a.fmt = a.combo("Đổi sang", list(AUDIO))
        v = Tab(self, book, "  Đổi video  ", "video", "Đổi định dạng và hạ độ phân giải video.")
        v.fmt = v.combo("Đổi sang", list(VIDEO))
        v.size = v.combo("Độ phân giải", SIZES)
        v.fast = tk.BooleanVar()
        ttk.Checkbutton(v.options, variable=v.fast, text="Đổi nhanh (không nén)").pack(side="left")
        o = Tab(self, book, "  Dọc ↔ Ngang  ", "orient",
                "Đổi khung hình video dọc sang ngang (hoặc ngược lại, hoặc vuông) "
                "để đăng TikTok, YouTube, Facebook…")
        o.ratio = o.combo("Chuyển sang", list(RATIOS))
        o.fit = o.combo("Lấp khung", FITS)
        o.side = o.combo("Độ phân giải", ORIENT_SIZES)
        g = Tab(self, book, "  Tạo GIF  ", "gif", "Cắt một đoạn video thành ảnh GIF.")
        g.start = g.entry("Bắt đầu (giây)", "0")
        g.length = g.entry("Độ dài (giây)", "5")
        m = Tab(self, book, "  Ghép video  ", "merge",
                "Video được ghép theo thứ tự từ trên xuống.")
        m.size = m.combo("Độ phân giải", SIZES)
        m.fast = tk.BooleanVar()
        ttk.Checkbutton(m.options, variable=m.fast,
                        text="Ghép nhanh (các file phải cùng thông số)").pack(side="left")
        c = Tab(self, book, "  Cắt / chia  ", "cut",
                "Cắt một hay nhiều đoạn, hoặc chia video thành các phần. Thời gian nhập dạng "
                "giây, phút:giây hoặc giờ:phút:giây. Nếu không tick 'Cắt chính xác' thì cắt "
                "rất nhanh và không giảm chất lượng, nhưng điểm cắt có thể lệch vài giây.")
        c.mode = c.combo("Chế độ", CUT_MODES, width=28)
        ttk.Button(c.options, text="Xem trước & chọn điểm cắt…",
                   command=self.preview).pack(side="left", padx=(0, 16))
        c.exact = tk.BooleanVar()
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
        c.chunk = c.entry("Mỗi phần dài", "10:00", width=8, gap=6)
        ttk.Label(c.options, text="(10:00 = 10 phút)").pack(side="left")
        self.cut = c
        c.mode.box.bind("<<ComboboxSelected>>", lambda e: self.cut_mode())
        self.cut_mode()
        z = Tab(self, book, "  Nén video  ", "zip",
                "Giảm dung lượng để gửi Zalo, email. Kết quả xấp xỉ số MB đã nhập.")
        z.mb = z.entry("Dung lượng mong muốn (MB)", "25")
        self.tabs = [a, v, o, g, m, c, z]

        settings = load_settings()
        out = ttk.Frame(main)
        out.pack(fill="x", pady=(10, 0))
        self.folder = tk.StringVar(value=settings["folder"])
        ttk.Button(out, text="Thư mục lưu…", command=self.pick_folder).pack(side="left")
        ttk.Entry(out, textvariable=self.folder).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Label(main, text="Để trống: lưu cùng chỗ với file gốc").pack(anchor="w")
        line = ttk.Frame(main)
        line.pack(fill="x", pady=(6, 0))
        self.use_gpu, self.encoders = tk.BooleanVar(value=settings["gpu"]), []
        self.gpu_box = ttk.Checkbutton(line, variable=self.use_gpu, command=self.save,
                                       text="Dùng card đồ họa (GPU)", state="disabled")
        self.gpu_box.pack(side="left")
        self.gpu_note = tk.StringVar(value="Đang dò card…")
        ttk.Label(line, textvariable=self.gpu_note).pack(side="left", padx=10)
        threading.Thread(target=lambda: self.events.put(("gpu", detect_gpus(ffmpeg))),
                         daemon=True).start()
        line2 = ttk.Frame(main)
        line2.pack(fill="x", pady=(6, 0))
        ttk.Label(line2, text="Chất lượng").pack(side="left")
        self.quality = tk.StringVar(value=settings["quality"])
        box = ttk.Combobox(line2, textvariable=self.quality, values=list(QUALITY),
                           width=16, state="readonly")
        box.pack(side="left", padx=(6, 4))
        box.bind("<<ComboboxSelected>>", lambda e: self.save())
        ttk.Label(line2, text="(đổi video, ghép, cắt chính xác, dọc ↔ ngang, âm thanh)"
                  ).pack(side="left", padx=(0, 16))
        self.sound = tk.BooleanVar(value=settings["sound"])
        ttk.Checkbutton(line2, variable=self.sound, command=self.save,
                        text="Phát tiếng báo khi xong").pack(side="left")
        self.progress = ttk.Progressbar(main, maximum=100)
        self.progress.pack(fill="x", pady=8)
        self.status = tk.StringVar(value="Sẵn sàng")
        ttk.Label(main, textvariable=self.status, wraplength=800).pack(anchor="w")
        row = ttk.Frame(main)
        row.pack(anchor="e")
        self.go = ttk.Button(row, text="▶  Bắt đầu", style="Go.TButton", command=self.start)
        self.go.pack(side="left", padx=6)
        ttk.Button(row, text="Huỷ", command=self.cancel).pack(side="left")
        self.opener = ttk.Button(row, text="Mở thư mục", command=self.open_folder,
                                 state="disabled")
        self.opener.pack(side="left", padx=6)
        ttk.Button(row, text="Giới thiệu", command=self.about).pack(side="left")
        if not TkinterDnD:
            ttk.Label(row, text="(chưa bật kéo thả)").pack(side="left")
        ttk.Label(main, text=f"{APP_NAME} v{VERSION} · {AUTHOR}",
                  foreground="#6b7280").pack(anchor="w", pady=(8, 0))
        self.poll()

    def about(self):
        messagebox.showinfo(f"Giới thiệu {APP_NAME}",
                            f"{APP_NAME} · phiên bản {VERSION}\n{AUTHOR}\n\n"
                            "Xử lý hoàn toàn trên máy của bạn, dùng FFmpeg (ffmpeg.org).")

    def save(self):
        # máy không có GPU thì không ghi đè lựa chọn đã lưu
        wanted = self.use_gpu.get() if self.encoders else load_settings()["gpu"]
        save_settings({"folder": self.folder.get(), "gpu": wanted,
                       "quality": self.quality.get(), "sound": self.sound.get()})

    def pick_folder(self):
        chosen = filedialog.askdirectory()
        if chosen:
            self.folder.set(chosen)
            self.save()

    def cut_mode(self, name=None):
        """Chỉ bật các ô nhập thuộc chế độ cắt đang chọn."""
        c = self.cut
        if name:
            c.mode.set(name)
        active = CUT_MODES.index(c.mode.get())
        for var, which in ((c.start, 0), (c.end, 0), (c.ranges, 1), (c.parts, 2), (c.chunk, 3)):
            var.box.config(state="normal" if active == which else "disabled")

    def preview(self):
        c = self.cut
        if not c.files:
            messagebox.showinfo("Thiếu file", "Hãy thêm video vào danh sách trước.")
            return
        picked = c.picked()
        src = c.files[picked[0] if picked else 0]
        try:
            info = probe(self.ffmpeg, src)
        except OSError:
            info = {"video": None, "dur": 0}
        if not info["video"] or not info["dur"]:
            messagebox.showerror("Không xem được", f"Không đọc được video: {src.name}")
            return
        Preview(self, c, src, info["dur"])

    def read_info(self, tab, paths):
        """Đọc thông tin các file mới thêm ở luồng riêng cho khỏi đơ giao diện."""
        def run():
            for p in paths:
                try:
                    text = describe(probe(self.ffmpeg, p), p.stat().st_size)
                except OSError:
                    text = "Không đọc được file"
                self.events.put(("info", (tab, p, text)))
        threading.Thread(target=run, daemon=True).start()

    def start(self):
        tab = self.tabs[self.book.index("current")]
        need = 2 if tab.kind == "merge" else 1
        if len(tab.files) < need:
            messagebox.showinfo("Thiếu file", f"Cần thêm ít nhất {need} file.")
            return
        opt = {"kind": tab.kind, "folder": self.folder.get(), "fmt": "gif",
               "size": SIZES[0], "start": 0, "length": 5, "q": QUALITY[self.quality.get()]}
        if tab.kind in ("audio", "video"):
            opt["fmt"] = tab.fmt.get()
        if tab.kind in ("video", "merge"):
            opt["size"] = tab.size.get()
        if tab.kind == "merge":
            opt["fast"] = tab.fast.get()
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
        self.save()
        opt["encoders"] = list(self.encoders) if self.use_gpu.get() else []
        self.cancelled = False
        self.active = tab
        for f in tab.files:
            tab.set_cell(f, "state", "Chờ")
        self.go.config(state="disabled")
        threading.Thread(target=self.work, args=(list(tab.files), opt), daemon=True).start()

    def mark(self, paths, text):
        self.events.put(("file", (self.active, list(paths), text)))

    def work(self, files, opt):
        done, errors, used = 0, [], set()
        groups = [files] if opt["kind"] == "merge" else [[f] for f in files]
        with tempfile.TemporaryDirectory() as tmp:
            for i, group in enumerate(groups, 1):
                if self.cancelled:
                    break
                src = group[0]
                label = f"Đang xử lý {i}/{len(groups)}"
                self.events.put(("status", label))
                self.events.put(("progress", 0))
                self.mark(group, "Đang xử lý…")
                problem = None
                try:
                    steps = self.prepare(group, opt, tmp)
                    for n, (cmd, out, total) in enumerate(steps, 1):
                        part = f" · phần {n}/{len(steps)}" if len(steps) > 1 else ""
                        self.mark(group, f"Đang xử lý{part}")
                        ok, name, detail = self.encode(label + part, cmd, out, total,
                                                       opt["encoders"])
                        if not ok:
                            out.unlink(missing_ok=True)
                            problem = detail or "FFmpeg báo lỗi không rõ nguyên nhân."
                            break
                        used.add(name)
                        self.last_folder = out.parent
                except (OSError, ValueError) as e:
                    problem = str(e)
                if self.cancelled:
                    self.mark(group, "Đã huỷ")
                elif problem is None:
                    done += 1
                    self.mark(group, "Xong ✓")
                else:
                    errors.append(f"{src.name}: {problem}")
                    self.mark(group, "Lỗi ✗")
        self.events.put(("done", (done, len(groups), errors, used)))

    def encode(self, label, cmd, out, total, encoders):
        """Thử lần lượt từng cách nén (card đồ họa trước, CPU cuối) cho tới khi được."""
        name, code, detail = "CPU", 1, ""
        for name, attempt in plan(cmd, encoders):
            self.events.put(("status", f"{label} ({name})"))
            self.events.put(("progress", 0))
            code, detail = self.run(attempt, total)
            if code == 0 or self.cancelled:
                break
            out.unlink(missing_ok=True)  # thử cách tiếp theo
        return code == 0 and not self.cancelled, name, detail

    def prepare(self, group, opt, tmp):
        """Trả về danh sách (lệnh, file ra, độ dài để tính tiến độ) cho một việc."""
        src, q, kind = group[0], opt["q"], opt["kind"]
        folder = opt["folder"] or src.parent
        infos = [probe(self.ffmpeg, f) for f in group]
        ext = src.suffix.lstrip(".")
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
        if kind == "video" and opt["fast"]:
            out = output_path(folder, src.stem, opt["fmt"])
            return [(copy_cmd(self.ffmpeg, src, out), out, infos[0]["dur"])]
        if kind != "merge":
            total = infos[0]["dur"]
            if kind == "gif":
                total = min(opt["length"], max(total - opt["start"], 0)) or opt["length"]
            out = output_path(folder, src.stem, opt["fmt"])
            cmd = convert_cmd(self.ffmpeg, src, out, opt["fmt"], opt["size"],
                              opt["start"], opt["length"], q)
            return [(cmd, out, total)]
        for f, info in zip(group, infos):
            if not info["video"] or not info["dur"]:
                raise ValueError(f"Không đọc được video: {f.name}")
        total = sum(info["dur"] for info in infos)
        if opt["fast"]:
            if len({(x["video"], x["w"], x["h"], x["fps"], x["audio"]) for x in infos}) > 1:
                raise ValueError("Các file khác thông số. Hãy bỏ tích Ghép nhanh rồi thử lại.")
            out = output_path(folder, src.stem + "_ghep", src.suffix.lstrip("."))
            cmd = fast_merge_cmd(self.ffmpeg, group, Path(tmp) / "list.txt", out)
            return [(cmd, out, total)]
        out = output_path(folder, src.stem + "_ghep", "mp4")
        return [(merge_cmd(self.ffmpeg, group, infos, out, opt["size"], q), out, total)]

    def run(self, cmd, total):
        with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as log:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log, text=True,
                                         stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            began = time.monotonic()
            for line in self.proc.stdout:
                key, _, value = line.strip().partition("=")
                if key == "out_time_us" and value.isdigit() and total:
                    percent = min(int(value) / 1e4 / total, 100)
                    self.events.put(("progress", percent))
                    if percent >= 1:
                        left = (time.monotonic() - began) * (100 - percent) / percent
                        self.events.put(("eta", eta_text(percent, left)))
            code = self.proc.wait()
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
                names = ", ".join(GPUS[e][0] for e in data)
                self.gpu_note.set(f"Dùng được: {names}" if data
                                  else "Máy này không dùng được GPU, app chạy bằng CPU")
                if data:
                    self.gpu_box.config(state="normal")
                else:
                    self.use_gpu.set(False)
            elif kind == "eta":
                self.status.set(f"{self.job} · {data}")
            elif kind == "progress":
                self.progress["value"] = data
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
            else:  # done
                done, total, errors, used = data
                self.go.config(state="normal")
                if self.last_folder:
                    self.opener.config(state="normal")
                self.progress["value"] = 100 if done == total else 0
                self.status.set(("Đã huỷ. " if self.cancelled else "") + f"Xong {done}/{total}."
                                + (f" Đã xử lý bằng: {', '.join(sorted(used))}." if used else ""))
                if self.sound.get() and not self.cancelled:
                    self.beep(bool(errors))
                if errors:
                    messagebox.showerror("Có lỗi", "\n\n".join(errors[:5]))
        self.root.after(100, self.poll)

    def open_folder(self):
        if os.name == "nt":
            os.startfile(self.last_folder)

    def cancel(self):
        self.cancelled = True
        if self.proc and self.proc.poll() is None:
            self.proc.kill()

    def close(self):
        self.save()
        self.cancel()
        self.root.destroy()


if __name__ == "__main__":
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
    App(root, ffmpeg)
    root.mainloop()
