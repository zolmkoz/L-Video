"""Trình chỉnh sửa timeline của Lò Video (giai đoạn 1).

Một đường video: kéo mép clip để cắt đầu/đuôi, chia, xoá, kéo clip để đổi thứ tự, xem từng khung
hình, phát thử rồi xuất thành một video. File này độc lập với lo_video.py: mọi thứ cần từ app
(đường dẫn FFmpeg, đọc thông tin file, bộ lọc lấp khung, mức chất lượng, hàm xuất) được truyền
vào qua đối tượng `tools`.
"""
import base64
import collections
import json
import math
import os
import queue
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from dataclasses import dataclass, replace
from pathlib import Path
from tkinter import filedialog, messagebox

import mpvplayer  # bộ phát nhúng libmpv (dùng được khi có libmpv-2.dll)

MIN_CLIP = 0.1  # clip ngắn nhất (giây)
MAX_EXPORT_CLIPS = 80  # mỗi đoạn là một đầu vào của FFmpeg, nhiều quá sẽ nặng máy
SHAPES = ["Theo clip đầu tiên", "Ngang 16:9", "Dọc 9:16", "Vuông 1:1"]
SIDES = ["Giữ nguyên", "1080p", "720p", "480p"]
PROJECT_EXT = ".lovproj"
PROXY_Q = {"crf": 30, "preset": "ultrafast", "vabr": "96k"}  # bản phát thử: nhẹ và nhanh
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
FONT, FONT_B, FONT_BIG = ("Segoe UI", 9), ("Segoe UI", 9, "bold"), ("Segoe UI", 12, "bold")

# Bảng màu giao diện tối (tham khảo CapCut)
BG, PANEL, PANEL2, EDGE = "#141414", "#1c1c1c", "#262626", "#343434"
TEXT, MUTED, ACCENT, ACCENT_D, HOVER = "#e9e9e9", "#8d8d8d", "#2de2e6", "#0e6f73", "#333333"
CLIP_BG, RULER_BG, TRACK_BAND, CANVAS_BG = "#0f5f63", "#1b1b1b", "#171717", "#121212"

MIN_PPS, MAX_PPS = 0.005, 800.0  # điểm ảnh trên giây: 0,005 vẫn vừa video 24 giờ trong một màn hình
LAZY_THUMB_LIMIT = 1200.0  # file dài hơn (giây) thì ảnh thu nhỏ trích theo nhu cầu, chỉ ô đang thấy
TICK_STEPS = (0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200,
              14400, 21600, 43200, 86400)
GRAINS = (0.5, 1, 2, 5, 10, 30, 60, 120, 300, 600, 1800, 3600, 7200, 14400, 43200, 86400)
LIVE_PROXY_SECONDS = 180  # bản dựng thử của timeline dài chỉ lấy từng này giây tính từ đầu đọc


def fmt(t):
    """Giây → 'p:gg.d' hoặc 'g:pp:gg.d'."""
    t = max(float(t), 0.0)
    whole = int(t)
    tenth = min(int((t - whole) * 10 + 1e-6), 9)
    hours, rest = divmod(whole, 3600)
    minutes, seconds = divmod(rest, 60)
    base = f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"
    return f"{base}.{tenth}"


def parse_time(text):
    """'1:23:45', '83:45', '5025.5', '1:02:03,5' → giây; None nếu không hiểu."""
    text = text.strip().replace(",", ".")
    if not text:
        return None
    try:
        total = 0.0
        for part in text.split(":"):
            total = total * 60 + float(part)
    except ValueError:
        return None
    return total if total >= 0 else None


# ------------------------------------------------------------------ dữ liệu


@dataclass
class Clip:
    """Một đoạn của một file nguồn, từ src_in tới src_out (giây trong file gốc)."""
    path: Path
    src_in: float
    src_out: float
    src_dur: float
    w: int = 0
    h: int = 0
    fps: str = "30"
    audio: bool = False

    @property
    def dur(self):
        return self.src_out - self.src_in


class Project:
    """Các clip nối tiếp nhau trên một đường video, có hoàn tác / làm lại."""

    def __init__(self, clips=None):
        self.clips = list(clips or [])
        self.undo_stack, self.redo_stack = [], []

    def total(self):
        return sum(c.dur for c in self.clips)

    def starts(self):
        """Giây bắt đầu của từng clip trên timeline."""
        out, at = [], 0.0
        for c in self.clips:
            out.append(at)
            at += c.dur
        return out

    def locate(self, t):
        """Giây t của timeline nằm ở clip nào: (chỉ số, vị trí trong clip). Ngoài phạm vi thì kẹp lại."""
        if not self.clips:
            return None
        at = 0.0
        for i, c in enumerate(self.clips):
            if t < at + c.dur - 1e-9 or i == len(self.clips) - 1:
                return i, min(max(t - at, 0.0), c.dur)
            at += c.dur

    def checkpoint(self):
        """Ghi lại trạng thái hiện tại để hoàn tác được. Gọi một lần trước khi bắt đầu sửa."""
        self.undo_stack.append([replace(c) for c in self.clips])
        del self.undo_stack[:-100]
        self.redo_stack.clear()

    def undo(self):
        if not self.undo_stack:
            return False
        self.redo_stack.append([replace(c) for c in self.clips])
        self.clips = self.undo_stack.pop()
        return True

    def redo(self):
        if not self.redo_stack:
            return False
        self.undo_stack.append([replace(c) for c in self.clips])
        self.clips = self.redo_stack.pop()
        return True

    def add(self, clip):
        self.checkpoint()
        self.clips.append(clip)

    def split(self, t):
        """Chia clip tại giây t. Trả về chỉ số clip bên phải, hoặc None nếu t quá sát mép clip."""
        loc = self.locate(t)
        if loc is None:
            return None
        i, off = loc
        c = self.clips[i]
        if off < MIN_CLIP or c.dur - off < MIN_CLIP:
            return None
        self.checkpoint()
        cut = c.src_in + off
        self.clips[i:i + 1] = [replace(c, src_out=cut), replace(c, src_in=cut)]
        return i + 1

    def delete(self, i):
        """Xoá clip, các clip sau dồn lên."""
        self.checkpoint()
        del self.clips[i]

    def move(self, i, j):
        """Đưa clip i tới vị trí j (tính sau khi đã bỏ clip i ra)."""
        if i == j:
            return False
        self.checkpoint()
        self.clips.insert(j, self.clips.pop(i))
        return True

    def set_in(self, i, value):
        """Đặt điểm vào của clip (không ghi hoàn tác: dùng khi đang kéo mép)."""
        c = self.clips[i]
        c.src_in = min(max(value, 0.0), c.src_out - MIN_CLIP)

    def set_out(self, i, value):
        c = self.clips[i]
        c.src_out = max(min(value, c.src_dur), c.src_in + MIN_CLIP)

    def trim_left_to(self, t):
        """Cắt bỏ phần đầu clip tới giây t. Trả về chỉ số clip, hoặc None."""
        loc = self.locate(t)
        if loc is None:
            return None
        i, off = loc
        c = self.clips[i]
        if off <= 0.001 or c.dur - off < MIN_CLIP:
            return None
        self.checkpoint()
        c.src_in += off
        return i

    def trim_right_to(self, t):
        """Cắt bỏ phần đuôi clip từ giây t."""
        loc = self.locate(t)
        if loc is None:
            return None
        i, off = loc
        c = self.clips[i]
        if off < MIN_CLIP or c.dur - off <= 0.001:
            return None
        self.checkpoint()
        c.src_out = c.src_in + off
        return i

    def to_json(self, options):
        return {"app": "Lò Video", "version": 1, "options": options,
                "clips": [{"path": str(c.path), "in": round(c.src_in, 3), "out": round(c.src_out, 3)}
                          for c in self.clips]}


def merged(clips):
    """Gộp các clip liền kề cắt từ cùng một file mà không bỏ phần nào, để xuất ít đầu vào hơn."""
    out = []
    for c in clips:
        if out and out[-1].path == c.path and abs(out[-1].src_out - c.src_in) < 0.002:
            out[-1] = replace(out[-1], src_out=c.src_out)
        else:
            out.append(replace(c))
    return out


def window_clips(clips, t0, length):
    """Cắt timeline lấy khoảng [t0, t0 + length): các clip được cắt lại cho vừa khoảng đó.
    Dùng để dựng bản xem thử của timeline rất dài mà không phải dựng cả nhiều giờ."""
    out, at, end = [], 0.0, t0 + length
    for c in clips:
        a, b = at, at + c.dur
        at = b
        if b <= t0 or a >= end:
            continue
        lo, hi = max(a, t0), min(b, end)
        if hi - lo >= 0.02:
            out.append(replace(c, src_in=c.src_in + (lo - a), src_out=c.src_in + (hi - a)))
    return out


def canvas_size(shape, side, first):
    """Khung hình ra (rộng, cao), luôn là số chẵn."""
    short = None if side == SIDES[0] else int(side[:-1])
    if shape == SHAPES[0]:
        w, h = first.w or 1920, first.h or 1080
        if short:
            scale = short / min(w, h)
            w, h = w * scale, h * scale
    else:
        s = short or 1080
        long_ = s * 16 // 9
        w, h = {SHAPES[1]: (long_, s), SHAPES[2]: (s, long_), SHAPES[3]: (s, s)}[shape]
    return max(2, int(w) // 2 * 2), max(2, int(h) // 2 * 2)


def export_cmd(tools, ffmpeg, clips, out, canvas, fit, q):
    """Lệnh FFmpeg nối các clip theo thứ tự: mỗi clip là một đầu vào (-ss/-t) rồi nối bằng concat.
    Trả về (lệnh, tổng thời lượng)."""
    clips = merged(clips)
    if not clips:
        raise ValueError("Timeline chưa có clip nào.")
    if len(clips) > MAX_EXPORT_CLIPS:
        raise ValueError(f"Timeline có {len(clips)} đoạn, nhiều hơn mức {MAX_EXPORT_CLIPS} đoạn "
                         "xuất được một lần. Hãy xoá bớt hoặc xuất làm nhiều lần.")
    w, h = canvas
    try:
        fps = min(30.0, float(clips[0].fps))
    except ValueError:
        fps = 30.0
    cmd, parts, labels = tools.base_cmd(ffmpeg), [], ""
    for i, c in enumerate(clips):
        cmd += ["-ss", f"{c.src_in:.3f}", "-t", f"{c.dur:.3f}", "-i", str(c.path)]
        parts.append(tools.fit_filter(f"[{i}:v:0]", w, h, fit, f"f{i}"))
        parts.append(f"[f{i}]fps={fps:g},format=yuv420p[v{i}]")
        source = (f"[{i}:a:0]aresample=48000,aformat=channel_layouts=stereo,apad"
                  if c.audio else "anullsrc=r=48000:cl=stereo")
        parts.append(f"{source},atrim=duration={c.dur:.3f}[a{i}]")
        labels += f"[v{i}][a{i}]"
    parts.append(f"{labels}concat=n={len(clips)}:v=1:a=1[v][a]")
    cmd += ["-filter_complex", ";".join(parts), "-map", "[v]", "-map", "[a]",
            *tools.h264(q), str(out)]
    return cmd, sum(c.dur for c in clips)


def open_file(path):
    """Mở file bằng chương trình mặc định của hệ điều hành."""
    if os.name == "nt":
        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


# ------------------------------------------------------------------ widget giao diện tối


def flat_button(parent, text, command, accent=False, padx=10, pady=4):
    """Nút phẳng, đổi màu khi rê chuột; accent=True là nút chính màu xanh ngọc."""
    base, fg = (ACCENT, "#00181a") if accent else (PANEL2, TEXT)
    over = "#7af3f5" if accent else HOVER
    button = tk.Button(parent, text=text, command=command, bg=base, fg=fg, activebackground=over,
                       activeforeground=fg, disabledforeground="#5a5a5a", relief="flat", bd=0,
                       highlightthickness=0, padx=padx, pady=pady, cursor="hand2",
                       font=FONT_B if accent else FONT)
    button.bind("<Enter>", lambda e: button.config(bg=over) if str(button["state"]) == "normal" else None)
    button.bind("<Leave>", lambda e: button.config(bg=base))
    return button


class Choice:
    """Ô chọn dạng danh sách thả xuống, phẳng (thay Combobox để hợp giao diện tối)."""

    def __init__(self, parent, values, command=None, width=16):
        self.values, self.command = list(values), command
        self.var = tk.StringVar(value=self.values[0])
        self.widget = tk.Menubutton(parent, bg=PANEL2, fg=TEXT, activebackground=HOVER,
                                    activeforeground=TEXT, disabledforeground="#5a5a5a", relief="flat",
                                    bd=0, highlightthickness=1, highlightbackground=EDGE,
                                    highlightcolor=ACCENT, anchor="w", padx=8, pady=3, font=FONT,
                                    width=width, cursor="hand2")
        menu = tk.Menu(self.widget, tearoff=0, bg=PANEL2, fg=TEXT, activebackground=ACCENT_D,
                       activeforeground="white", bd=0, relief="flat", font=FONT)
        for value in self.values:
            menu.add_command(label=value, command=lambda v=value: self.pick(v))
        self.widget.config(menu=menu)
        self.var.trace_add("write", lambda *a: self.show())
        self.show()

    def show(self):
        self.widget.config(text=f"{self.var.get()}  ▾")

    def get(self):
        return self.var.get()

    def set(self, value):
        self.var.set(value)

    def pick(self, value):
        self.var.set(value)
        if self.command:
            self.command()

    def grid(self, **kw):
        self.widget.grid(**kw)

    def pack(self, **kw):
        self.widget.pack(**kw)

    def config(self, **kw):
        self.widget.config(**kw)


class Slider(tk.Canvas):
    """Thanh trượt phẳng. command(giá trị) được gọi khi kéo; set() không gọi command."""

    PAD = 8

    def __init__(self, parent, lo, hi, command=None, width=100, height=18):
        super().__init__(parent, width=width, height=height, bg=parent["bg"], highlightthickness=0,
                         cursor="hand2")
        self.lo, self.hi, self.command, self.value = lo, hi, command, lo
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<ButtonPress-1>", self.drag)
        self.bind("<B1-Motion>", self.drag)
        self.draw()

    def get(self):
        return self.value

    def set(self, value):
        self.value = min(max(value, self.lo), self.hi)
        self.draw()

    def draw(self):
        self.delete("all")
        w, h = max(self.winfo_width(), 30), max(self.winfo_height(), 10)
        x = self.PAD + (self.value - self.lo) / ((self.hi - self.lo) or 1) * (w - 2 * self.PAD)
        self.create_line(self.PAD, h / 2, w - self.PAD, h / 2, fill=EDGE, width=3)
        self.create_line(self.PAD, h / 2, x, h / 2, fill=ACCENT, width=3)
        self.create_oval(x - 6, h / 2 - 6, x + 6, h / 2 + 6, fill="white", outline="")

    def drag(self, e):
        w = max(self.winfo_width(), 30)
        frac = min(max((e.x - self.PAD) / ((w - 2 * self.PAD) or 1), 0.0), 1.0)
        self.value = self.lo + frac * (self.hi - self.lo)
        self.draw()
        if self.command:
            self.command(self.value)


class DarkScroll(tk.Canvas):
    """Thanh cuộn ngang mảnh. command nhận ('moveto', phần) giống xview của Canvas."""

    def __init__(self, parent, command, height=12):
        super().__init__(parent, height=height, bg=PANEL2, highlightthickness=0, cursor="hand2")
        self.command, self.first, self.last, self.grab = command, 0.0, 1.0, 0
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<ButtonPress-1>", self.press)
        self.bind("<B1-Motion>", self.move)

    def set(self, first, last):
        self.first, self.last = float(first), float(last)
        self.draw()

    def thumb(self):
        w = max(self.winfo_width(), 1)
        x0 = self.first * w
        return x0, max(self.last * w, x0 + 24)

    def draw(self):
        self.delete("all")
        x0, x1 = self.thumb()
        h = int(self["height"])
        self.create_rectangle(x0, 2, x1, h - 2, fill="#4d4d4d", outline="")

    def press(self, e):
        x0, x1 = self.thumb()
        self.grab = e.x - x0 if x0 <= e.x <= x1 else (x1 - x0) / 2
        self.move(e)

    def move(self, e):
        w = max(self.winfo_width(), 1)
        span = self.last - self.first
        self.command("moveto", min(max((e.x - self.grab) / w, 0.0), max(1.0 - span, 0.0)))


# ------------------------------------------------------------------ ảnh thu nhỏ


class Thumbs:
    """Ảnh thu nhỏ của các file nguồn.
    - File tới 20 phút: trích một lần cả bộ ở luồng riêng, chỉ giải mã khung then chốt nên nhanh.
    - File dài hơn (video nhiều giờ, kể cả hơn 24 giờ): trích theo nhu cầu, chỉ những ô đang nhìn
      thấy, mỗi ô một lần tua nhanh; ô nào cuộn ra khỏi màn hình thì bỏ.
    Chỉ dùng từ luồng chính, trừ loop() và lazy_loop()."""

    def __init__(self, tools, work, post, height):
        self.tools, self.work, self.post, self.h = tools, Path(work), post, height
        self.sets, self.images = {}, {}  # file ngắn: path -> (bước giây, [file ảnh]); (path, số) -> ảnh
        self.asked, self.jobs, self.stop, self.proc = set(), queue.Queue(), False, None
        self.lazy_paths, self.durations = set(), {}
        self.tile_w = int(height * 16 / 9)
        self.tiles = collections.OrderedDict()  # file dài: (path, độ mịn, số thứ tự) -> ảnh
        self.seen, self.want, self.visible, self.inflight, self.failed = set(), [], set(), set(), set()
        self.lazy_evt, self.lock = threading.Event(), threading.Lock()
        threading.Thread(target=self.loop, daemon=True).start()
        for _ in range(2):
            threading.Thread(target=self.lazy_loop, daemon=True).start()

    def request(self, clip):
        self.durations[clip.path] = clip.src_dur
        if clip.src_dur > LAZY_THUMB_LIMIT:
            self.lazy_paths.add(clip.path)
            return
        if clip.path not in self.asked:
            self.asked.add(clip.path)
            self.jobs.put(clip)

    def is_lazy(self, path):
        return path in self.lazy_paths

    # ---- file ngắn: trích cả bộ một lần
    def loop(self):
        while True:
            clip = self.jobs.get()
            if clip is None or self.stop:
                return
            step = min(max(clip.src_dur / 80, 0.5), 30.0)
            folder = self.work / f"th{len(self.asked)}_{abs(hash(str(clip.path))) % 10 ** 6}"
            folder.mkdir(parents=True, exist_ok=True)
            files = []
            for fast in (["-skip_frame", "nokey"], []):  # chỉ giải mã khung then chốt; lỗi thì thử lại đủ khung
                cmd = [self.tools.ffmpeg, "-hide_banner", "-v", "error", *fast,
                       *self.tools.probe_opts, "-i", str(clip.path), "-an", "-sn",
                       "-vf", f"fps=1/{step:.3f},scale=-2:{self.h}",
                       "-frames:v", str(int(clip.src_dur / step) + 1), str(folder / "t_%04d.png")]
                try:
                    self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                                 stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
                    self.proc.wait(timeout=240)
                except (OSError, subprocess.TimeoutExpired):
                    if self.proc and self.proc.poll() is None:
                        self.proc.kill()
                files = sorted(folder.glob("t_*.png"))
                if files or self.stop:
                    break
            if files and not self.stop:
                self.post(("thumbs", (clip.path, step, [str(f) for f in files])))

    def get(self, path, t):
        """Ảnh thu nhỏ gần giây t của file ngắn, hoặc None nếu chưa có."""
        got = self.sets.get(path)
        if not got:
            return None
        step, files = got
        idx = min(max(int(t / step + 0.5), 0), len(files) - 1)
        if (path, idx) not in self.images:
            try:
                self.images[(path, idx)] = tk.PhotoImage(file=files[idx])
            except tk.TclError:
                self.images[(path, idx)] = None
        return self.images[(path, idx)]

    # ---- file dài: trích từng ô theo nhu cầu
    def begin_frame(self):
        self.seen = set()

    def tile(self, path, dur, t, grain):
        """Ô ảnh ở giây t (làm tròn theo `grain`); chưa có thì xin trích và trả về None."""
        key = (path, grain, int(min(max(t, 0.0), dur) / grain + 0.5))
        img = self.tiles.get(key)
        if img is not None:
            self.tiles.move_to_end(key)
        elif key not in self.failed:
            self.seen.add(key)
        return img

    def end_frame(self):
        """Sau mỗi lần vẽ: chốt danh sách ô đang nhìn thấy, ô nào chưa có thì cho luồng nền trích."""
        with self.lock:
            self.visible = set(self.seen)
            self.want = [k for k in self.seen if k not in self.inflight]
        if self.want:
            self.lazy_evt.set()

    def lazy_loop(self):
        while not self.stop:
            self.lazy_evt.wait()
            self.lazy_evt.clear()
            while not self.stop:
                with self.lock:
                    key = next((k for k in self.want if k in self.visible and k not in self.inflight), None)
                    if key is None:
                        break
                    self.want.remove(key)
                    self.inflight.add(key)
                path, grain, slot = key
                t = min(slot * grain, max(self.durations.get(path, 0.0) - 1.0, 0.0))
                out = self.work / f"lz{abs(hash(key)) % 10 ** 9}.png"
                cmd = [self.tools.ffmpeg, "-hide_banner", "-v", "error", "-ss", f"{t:.2f}",
                       *self.tools.probe_opts, "-i", str(path), "-frames:v", "1", "-an", "-sn",
                       "-vf", f"scale=-2:{self.h}", "-y", str(out)]
                try:
                    subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, timeout=60, creationflags=NO_WINDOW)
                except (OSError, subprocess.TimeoutExpired):
                    pass
                with self.lock:
                    self.inflight.discard(key)
                if not self.stop:
                    self.post(("tile", (key, str(out) if out.exists() else None)))

    def add_tile(self, key, file):
        """Nhận một ô vừa trích xong (chạy ở luồng chính). Trả về True nếu có ảnh mới."""
        img = None
        if file:
            try:
                img = tk.PhotoImage(file=file)
            except tk.TclError:
                img = None
            try:
                os.remove(file)
            except OSError:
                pass
        if img is None:
            self.failed.add(key)
            return False
        self.tiles[key] = img
        self.tile_w = img.width()
        while len(self.tiles) > 800:
            self.tiles.popitem(last=False)
        return True

    def close(self):
        self.stop = True
        self.jobs.put(None)
        self.lazy_evt.set()
        if self.proc and self.proc.poll() is None:
            self.proc.kill()


# ------------------------------------------------------------------ cửa sổ chỉnh sửa


class TimelineWindow(tk.Toplevel):
    """Cửa sổ chỉnh sửa. `tools` do app cung cấp: ffmpeg, probe, probe_opts, frame, base_cmd, h264,
    fit_filter, FIT_MODES, export(clips, shape, side, fit) -> (ok, thông báo), tuỳ chọn open_file."""

    RULER, TRACK, EDGE, PAD = 22, 64, 7, 12

    def __init__(self, parent, tools, files=(), on_close=None):
        super().__init__(parent)
        self.tools, self.on_close = tools, on_close
        self.title("Chỉnh sửa timeline · Lò Video")
        self.k = k = max(1.0, self.winfo_fpixels("1i") / 96.0)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(int(1280 * k), sw - 40), min(int(820 * k), sh - 90)
        self.geometry(f"{w}x{h}+{max((sw - w) // 2, 0)}+{max((sh - h) // 3, 0)}")
        self.minsize(min(int(960 * k), sw - 40), min(int(620 * k), sh - 90))
        self.PW, self.PH = 640, 360  # cỡ khung xem trước, cập nhật theo cửa sổ
        self.H = int((self.RULER + self.TRACK + 16) * k)
        self.project = Project()
        self.sel, self.t, self.pps, self.dirty, self.file = None, 0.0, 30.0, False, None
        self.q, self.work = queue.Queue(), tempfile.TemporaryDirectory(prefix="lovtl_")
        self.procs, self.closing, self.busy = set(), False, False
        self.drag, self.photo, self.refs = None, None, []
        self.frame_req, self.frame_evt, self.frame_cache = None, threading.Event(), {}
        self.pending_redraw, self.pending_seek, self.drawn_lo, self.play_no = None, None, -1, 0
        self.thumbs = Thumbs(tools, self.work.name, self.q.put, int(54 * k))
        self.player, self.playing, self.resume_after, self.stop_at = None, False, False, None
        self.edl_dirty, self.ph_x, self.tick_job, self.tick_no = True, None, None, 0
        self.use_mpv = (mpvplayer.find_library() is not None and not getattr(tools, "no_mpv", False)
                        and not os.environ.get("LOV_NO_MPV"))  # LOV_NO_MPV=1: tắt mpv để gỡ lỗi
        self.build()
        self.init_player()
        self.protocol("WM_DELETE_WINDOW", self.close)
        threading.Thread(target=self.frame_loop, daemon=True).start()
        self.after(50, self.pump)
        self.focus_set()
        self.redraw()
        self.update_info()
        if files:
            self.add_files(files, undoable=False)  # nạp ban đầu không phải một bước hoàn tác

    # ---- giao diện
    def build(self):
        """Bố cục: thanh trên cùng; giữa là khung xem trước rộng + bảng thông tin hẹp (kéo thanh chia
        để đổi); dưới là timeline với hàng công cụ. Dùng widget tk phẳng để có nền tối."""
        k = self.k
        self.configure(bg=BG)
        shell = tk.Frame(self, bg=BG)
        shell.pack(fill="both", expand=True)
        self.status = tk.StringVar(value="Thêm clip để bắt đầu: bấm ‘+ Thêm clip…’ hoặc ‘Thêm file đã tick’.")
        tk.Label(shell, textvariable=self.status, bg=BG, fg=MUTED, font=FONT, anchor="w", justify="left",
                 wraplength=int(1100 * k)).pack(side="bottom", fill="x", padx=10, pady=(3, 5))

        # ---- thanh trên cùng
        top = tk.Frame(shell, bg=PANEL, height=int(42 * k))
        top.pack(side="top", fill="x")
        top.pack_propagate(False)
        for text, command in (("+ Thêm clip…", self.add_dialog), ("Thêm file đã tick", self.add_ticked)):
            flat_button(top, text, command).pack(side="left", padx=(8, 0), pady=7)
        tk.Frame(top, bg=EDGE, width=1).pack(side="left", fill="y", padx=12, pady=10)
        for text, command in (("Mở dự án…", self.open_project), ("Lưu dự án…", self.save_project)):
            flat_button(top, text, command).pack(side="left", padx=(0, 6), pady=7)
        self.export_btn = flat_button(top, "Xuất video…", self.export, accent=True, padx=20)
        self.export_btn.pack(side="right", padx=10, pady=6)

        # ---- vùng giữa: xem trước (rộng) | thông tin (hẹp); và timeline bên dưới
        self.vsplit = tk.PanedWindow(shell, orient="vertical", sashwidth=5, sashrelief="flat", bd=0,
                                     bg=BG, opaqueresize=True)
        self.vsplit.pack(fill="both", expand=True)
        self.hsplit = tk.PanedWindow(self.vsplit, orient="horizontal", sashwidth=5, sashrelief="flat",
                                     bd=0, bg=BG, opaqueresize=True)
        self.vsplit.add(self.hsplit, minsize=int(280 * k), stretch="always")
        player = tk.Frame(self.hsplit, bg=PANEL)
        props = tk.Frame(self.hsplit, bg=PANEL)
        self.hsplit.add(player, minsize=int(420 * k), stretch="always")
        self.hsplit.add(props, minsize=int(220 * k), width=int(270 * k), stretch="never")

        # ---- khung xem trước + thanh điều khiển
        tk.Label(player, text="Trình xem trước", bg=PANEL, fg=MUTED, font=FONT_B, anchor="w").pack(
            fill="x", padx=12, pady=(8, 4))
        self.holder = tk.Frame(player, bg="black")
        self.holder.pack(fill="both", expand=True, padx=12)
        self.view = tk.Canvas(self.holder, bg="black", highlightthickness=0)  # dự phòng: khung hình tĩnh
        self.view.place(x=0, y=0, relwidth=1, relheight=1)
        self.mpv_frame = None
        if self.use_mpv:  # mpv vẽ trực tiếp vào khung này
            self.mpv_frame = tk.Frame(self.holder, bg="black")
            self.mpv_frame.place(x=0, y=0, relwidth=1, relheight=1)
        self.holder.bind("<Configure>", self.on_view_resize)

        bar = tk.Frame(player, bg=PANEL)
        bar.pack(fill="x", padx=12, pady=(8, 2))
        clock = tk.Frame(bar, bg=PANEL)
        clock.pack(side="left")
        self.clock_now = tk.Label(clock, text="0:00.0", bg=PANEL, fg=ACCENT, font=FONT_BIG)
        self.clock_now.pack(side="left")
        self.clock_total = tk.Label(clock, text=" / 0:00.0", bg=PANEL, fg=MUTED, font=FONT_BIG)
        self.clock_total.pack(side="left")
        right = tk.Frame(bar, bg=PANEL)
        right.pack(side="right")
        center = tk.Frame(bar, bg=PANEL)
        center.pack(side="left", expand=True)
        self.play_btn = self.speed = self.vol = None
        for text, step in (("|◀", None), ("◀ 1s", -1), ("◀ 0,1", -0.1)):
            flat_button(center, text, lambda s=step: self.nudge(s), padx=8).pack(side="left", padx=2)
        if self.use_mpv:
            self.play_btn = flat_button(center, "▶ Phát", self.toggle_play, accent=True, padx=14)
            self.play_btn.config(width=9)
            self.play_btn.pack(side="left", padx=6)
        for text, step in (("0,1 ▶", 0.1), ("1s ▶", 1), ("▶|", "end")):
            flat_button(center, text, lambda s=step: self.nudge(s), padx=8).pack(side="left", padx=2)
        tk.Label(right, text="Đi tới", bg=PANEL, fg=MUTED, font=FONT).pack(side="left", padx=(0, 4))
        self.goto = tk.Entry(right, width=10, bg=PANEL2, fg=TEXT, insertbackground=TEXT, relief="flat",
                             highlightthickness=1, highlightbackground=EDGE, highlightcolor=ACCENT, font=FONT)
        self.goto.pack(side="left", padx=(0, 10), ipady=3)
        self.goto.bind("<Return>", self.goto_time)
        if self.use_mpv:
            tk.Label(right, text="Tốc độ", bg=PANEL, fg=MUTED, font=FONT).pack(side="left", padx=(0, 4))
            self.speed = Choice(right, ["0.5x", "1x", "1.5x", "2x"], command=self.apply_speed, width=5)
            self.speed.set("1x")
            self.speed.pack(side="left", padx=(0, 10))
            tk.Label(right, text="Âm lượng", bg=PANEL, fg=MUTED, font=FONT).pack(side="left", padx=(0, 2))
            self.vol = Slider(right, 0, 100, command=self.apply_volume, width=int(80 * k))
            self.vol.set(80)
            self.vol.pack(side="left")
        tip = ("Xem trước hiện khung gốc của từng clip; file xuất dùng Khung ra và Lấp khung bạn chọn."
               if self.use_mpv else
               "Mẹo: đặt libmpv-2.dll cạnh app để xem trước chạy trực tiếp có tiếng (xem README).")
        self.hint = tk.Label(player, text=tip, bg=PANEL, fg=MUTED, font=FONT, anchor="w", justify="left",
                             wraplength=int(760 * k))
        self.hint.pack(fill="x", padx=12, pady=(0, 8))

        # ---- bảng thông tin (hẹp)
        def section(text):
            tk.Label(props, text=text, bg=PANEL, fg=MUTED, font=FONT_B, anchor="w").pack(
                fill="x", padx=12, pady=(12, 4))
        section("CLIP ĐANG CHỌN")
        self.info = tk.StringVar()
        tk.Label(props, textvariable=self.info, bg=PANEL, fg=TEXT, font=FONT, justify="left", anchor="nw",
                 wraplength=int(240 * k)).pack(fill="x", padx=12)
        section("XUẤT VIDEO")
        form = tk.Frame(props, bg=PANEL)
        form.pack(fill="x", padx=12)
        form.columnconfigure(1, weight=1)
        self.shape = self.field(form, "Khung ra", SHAPES, 0)
        self.side = self.field(form, "Độ phân giải", SIDES, 1)
        self.fit = self.field(form, "Lấp khung", self.tools.FIT_MODES, 2)
        self.fit.set(self.tools.FIT_MODES[1])
        self.proj = tk.StringVar()
        tk.Label(props, textvariable=self.proj, bg=PANEL, fg=MUTED, font=FONT, anchor="w",
                 wraplength=int(240 * k), justify="left").pack(fill="x", padx=12, pady=(6, 0))
        section("XEM THỬ")
        if self.use_mpv:
            self.play_one = flat_button(props, "▶ Phát clip chọn", self.play_selected)
            self.play_all = flat_button(props, "Dựng bản xem thử", lambda: self.play(False))
            first, second = self.play_one, self.play_all
        else:
            self.play_all = flat_button(props, "▶ Phát thử toàn bộ", lambda: self.play(False))
            self.play_one = flat_button(props, "▶ Phát clip chọn", lambda: self.play(True))
            first, second = self.play_all, self.play_one
        first.pack(fill="x", padx=12, pady=(0, 6))
        second.pack(fill="x", padx=12)

        # ---- timeline: hàng công cụ, thước + đường video, thanh cuộn
        low = tk.Frame(self.vsplit, bg=PANEL2)
        self.vsplit.add(low, minsize=int(170 * k), height=int(215 * k), stretch="never")
        tools = tk.Frame(low, bg=PANEL2)
        tools.pack(fill="x", padx=8, pady=(6, 4))
        for text, command in (("✂ Chia (S)", self.op_split), ("Cắt trái (Q)", lambda: self.op_trim("left")),
                              ("Cắt phải (W)", lambda: self.op_trim("right")), ("Xoá (Del)", self.op_delete)):
            flat_button(tools, text, command).pack(side="left", padx=(0, 5))
        tk.Frame(tools, bg=EDGE, width=1).pack(side="left", fill="y", padx=6, pady=4)
        flat_button(tools, "↶", self.op_undo, padx=9).pack(side="left", padx=(0, 5))
        flat_button(tools, "↷", self.op_redo, padx=9).pack(side="left")
        flat_button(tools, "Vừa khít", self.zoom_fit).pack(side="right")
        flat_button(tools, "＋", lambda: self.zoom(1.5), padx=9).pack(side="right", padx=(4, 6))
        self.zoom_slider = Slider(tools, 0, 100, command=self.zoom_slider_moved, width=int(120 * k))
        self.zoom_slider.set(self.slider_of(self.pps))
        self.zoom_slider.pack(side="right")
        flat_button(tools, "－", lambda: self.zoom(1 / 1.5), padx=9).pack(side="right", padx=(6, 4))
        tk.Label(tools, text="Thu phóng", bg=PANEL2, fg=MUTED, font=FONT).pack(side="right", padx=(0, 4))

        body = tk.Frame(low, bg=PANEL2)
        body.pack(fill="both", expand=True, padx=8)
        gutter = tk.Frame(body, bg=PANEL2, width=int(50 * k))
        gutter.pack(side="left", fill="y")
        gutter.pack_propagate(False)
        tk.Label(gutter, text="Video", bg=PANEL2, fg=MUTED, font=FONT).place(
            x=2, y=int((self.RULER + 6 + 24) * k))
        self.tl = tk.Canvas(body, bg=CANVAS_BG, highlightthickness=0, xscrollcommand=self.on_xscroll)
        self.tl.pack(side="left", fill="both", expand=True)
        self.hbar = DarkScroll(low, command=self.tl.xview)
        self.hbar.pack(fill="x", padx=(8 + int(50 * k), 8), pady=(2, 6))

        t = self.tl
        t.bind("<ButtonPress-1>", self.press)
        t.bind("<B1-Motion>", self.motion)
        t.bind("<ButtonRelease-1>", self.release)
        t.bind("<Motion>", self.hover)
        t.bind("<Configure>", lambda e: self.later_redraw())
        t.bind("<MouseWheel>", self.wheel)
        t.bind("<Button-4>", lambda e: self.wheel(e, 1))
        t.bind("<Button-5>", lambda e: self.wheel(e, -1))
        keys = ((("s", "S"), self.op_split), (("Delete", "BackSpace"), self.op_delete),
                (("q", "Q"), lambda: self.op_trim("left")), (("w", "W"), lambda: self.op_trim("right")),
                (("Home",), lambda: self.nudge(None)), (("End",), lambda: self.nudge("end")),
                (("plus", "equal"), lambda: self.zoom(1.5)), (("minus",), lambda: self.zoom(1 / 1.5)),
                (("space",), self.toggle_play))
        for names, action in keys:
            for name in names:
                self.bind(f"<Key-{name}>", lambda e, a=action: self.hotkey(e, a))
        for seq, step in (("<Left>", -0.1), ("<Right>", 0.1), ("<Shift-Left>", -1), ("<Shift-Right>", 1),
                          ("<Control-Left>", -5), ("<Control-Right>", 5)):
            self.bind(seq, lambda e, s=step: self.hotkey(e, lambda: self.nudge(s)))
        self.bind("<Control-z>", lambda e: self.op_undo())
        self.bind("<Control-y>", lambda e: self.op_redo())
        self.bind("<Control-s>", lambda e: self.save_project())
        self.bind("<Control-g>", self.focus_goto)

    def field(self, parent, label, values, row):
        tk.Label(parent, text=label, bg=PANEL, fg=MUTED, font=FONT, anchor="w").grid(
            row=row, column=0, sticky="w", pady=3)
        box = Choice(parent, values, command=self.update_info, width=16)
        box.grid(row=row, column=1, sticky="we", padx=(8, 0), pady=3)
        return box

    def hotkey(self, event, action):
        if isinstance(event.widget, tk.Entry):  # đang gõ ở ô "Đi tới" thì không coi là phím tắt
            return
        action()

    def focus_goto(self, event=None):
        self.goto.focus_set()
        self.goto.selection_range(0, "end")

    def goto_time(self, event=None):
        """Ô 'Đi tới': nhập giờ (h:mm:ss, m:ss hoặc số giây) rồi Enter để nhảy tới điểm đó."""
        t = parse_time(self.goto.get())
        total = self.project.total()
        if t is None:
            self.status.set("Nhập giờ dạng h:mm:ss, m:ss hoặc số giây (ví dụ 1:23:45).")
            return
        if t > total:
            self.status.set(f"Timeline chỉ dài {fmt(total)}; đã nhảy tới cuối.")
            t = total
        else:
            self.status.set(f"Đã nhảy tới {fmt(t)}.")
        self.set_time(t)
        self.ensure_visible()
        self.focus_set()

    def on_view_resize(self, e):
        """Khung xem trước đổi cỡ: mpv tự co theo; ở chế độ khung hình tĩnh thì xin lại khung đúng cỡ."""
        self.PW, self.PH = max(e.width, 160), max(e.height, 90)
        if not self.player:
            self.seek_later()

    def set_clock(self):
        self.clock_now.config(text=fmt(self.t))
        self.clock_total.config(text=f" / {fmt(self.project.total())}")

    # ---- toạ độ
    def X(self, t):
        return self.PAD * self.k + t * self.pps

    def spans(self):
        """(x trái, x phải) của từng clip trên canvas."""
        return [(self.X(s), self.X(s + c.dur)) for s, c in zip(self.project.starts(), self.project.clips)]

    def time_at(self, x):
        return (x - self.PAD * self.k) / self.pps

    # ---- vẽ
    def later_redraw(self):
        if self.pending_redraw is None:
            self.pending_redraw = self.after_idle(self.redraw)

    def on_xscroll(self, first, last):
        self.hbar.set(first, last)
        if abs(self.tl.canvasx(0) - self.drawn_lo) > 0.5:
            self.later_redraw()

    @staticmethod
    def tick_step(pps, k):
        for step in TICK_STEPS:
            if step * pps >= 70 * k:
                return step
        return TICK_STEPS[-1]

    def grain(self, tile_w):
        """Độ mịn (giây) của ô ảnh thu nhỏ ở mức thu phóng hiện tại, làm tròn tới số 'đẹp'."""
        for step in GRAINS:
            if step * self.pps >= tile_w:
                return step
        return GRAINS[-1]

    def redraw(self):
        self.pending_redraw = None
        if self.closing:
            return
        c, k, pr = self.tl, self.k, self.project
        self.refs = []
        vw, vh = max(c.winfo_width(), 200), max(c.winfo_height(), self.H)
        total = pr.total()
        width = max(vw, int(self.X(total) + 220 * k))
        c.delete("all")
        c.configure(scrollregion=(0, 0, width, vh))
        self.drawn_lo = c.canvasx(0)
        lo, hi = self.drawn_lo, c.canvasx(vw)
        ruler, track_y, track_h = self.RULER * k, (self.RULER + 6) * k, self.TRACK * k
        c.create_rectangle(lo, 0, hi, ruler, fill=RULER_BG, outline="")
        step = self.tick_step(self.pps, k)
        t = max(int(self.time_at(lo) / step) - 1, 0) * step
        while self.X(t) <= hi + 5:
            x = self.X(t)
            c.create_line(x, ruler * 0.45, x, ruler, fill=MUTED)
            label = fmt(t)[:-2] if step >= 1 else fmt(t)
            c.create_text(x + 4, ruler * 0.4, text=label, anchor="w", fill="#b9b9b9", font=FONT)
            t += step
        c.create_rectangle(lo, track_y - 5 * k, hi, track_y + track_h + 5 * k, fill=TRACK_BAND, outline="")
        self.thumbs.begin_frame()
        for i, ((x0, x1), clip) in enumerate(zip(self.spans(), pr.clips)):
            if x1 < lo - 2 or x0 > hi + 2:
                continue
            self.draw_clip(i, clip, x0, x1, track_y, track_h, lo, hi)
        self.thumbs.end_frame()
        d = self.drag
        if d and d["kind"] == "move" and d["moved"]:
            gx = d["gx"]
            c.create_line(gx, track_y - 6, gx, track_y + track_h + 6, fill=ACCENT, width=3)
            w = d["x1"] - d["x0"]
            gl = d["mx"] - d["grab"]
            c.create_rectangle(gl, track_y, gl + w, track_y + track_h, outline=ACCENT, width=2,
                               fill=ACCENT, stipple="gray25")
        px = self.X(self.t)
        c.create_line(px, 0, px, vh, fill="white", width=2, tags="ph")
        c.create_polygon(px - 6 * k, 0, px + 6 * k, 0, px, 10 * k, fill="white", outline="", tags="ph")
        self.ph_x = px
        self.set_clock()

    def draw_clip(self, i, clip, x0, x1, y, h, lo, hi):
        c, k, th = self.tl, self.k, self.thumbs
        selected = i == self.sel
        # chỉ vẽ phần đang nhìn thấy: clip dài hàng giờ rộng tới hàng triệu điểm ảnh
        vx0, vx1 = max(x0, lo - 4), min(x1, hi + 4)
        c.create_rectangle(vx0, y, vx1, y + h, fill=CLIP_BG, outline="")
        th.request(clip)
        lazy = th.is_lazy(clip.path)
        first = None if lazy else th.get(clip.path, clip.src_in)
        tw = first.width() if first else th.tile_w
        grain = self.grain(tw) if lazy else None
        pos = x0 + max(int((vx0 - x0) // tw), 0) * tw  # bỏ qua các ô ảnh nằm ngoài màn hình
        while pos < vx1:
            t_src = clip.src_in + (pos - x0 + tw / 2) / self.pps
            img = th.tile(clip.path, clip.src_dur, t_src, grain) if lazy else th.get(clip.path, t_src)
            if img:
                room = int(x1 - pos)
                if room < img.width():  # ô cuối: cắt cho vừa mép clip
                    if room >= 2:
                        crop = tk.PhotoImage()
                        crop.tk.call(crop, "copy", img, "-from", 0, 0, room, img.height(), "-to", 0, 0)
                        self.refs.append(crop)
                        c.create_image(pos, y + 2 * k, image=crop, anchor="nw")
                else:
                    c.create_image(pos, y + 2 * k, image=img, anchor="nw")
            pos += tw
        col, width = ("white", 2) if selected else ("#0a3b3e", 1)
        c.create_line(vx0, y, vx1, y, fill=col, width=width)
        c.create_line(vx0, y + h, vx1, y + h, fill=col, width=width)
        for edge in (x0, x1):
            if lo - 4 <= edge <= hi + 4:
                c.create_line(edge, y, edge, y + h, fill=col, width=width)
        room_chars = int((min(x1, hi) - max(x0, lo) - 12 * k) // (7 * k))
        if room_chars >= 4:
            text = f"{i + 1}. {clip.path.name}  {fmt(clip.dur)}"
            if len(text) > room_chars:
                text = text[:max(room_chars - 1, 1)] + "…"
            item = c.create_text(max(x0, lo) + 5 * k, y + 4 * k, text=text, anchor="nw",
                                 fill="white", font=FONT)
            box = c.bbox(item)
            back = c.create_rectangle(box[0] - 2, box[1] - 1, box[2] + 2, box[3] + 1,
                                      fill="black", outline="", stipple="gray50")
            c.tag_lower(back, item)
        if selected:
            for edge in (x0, x1):
                if lo - 4 <= edge <= hi + 4:
                    c.create_rectangle(edge - 3 * k, y + h * 0.25, edge + 3 * k, y + h * 0.75,
                                       fill="white", outline="")

    # ---- chọn, kéo
    def hit(self, x, y):
        """Điểm bấm rơi vào đâu: ('ruler',), ('trim_l', i), ('trim_r', i), ('clip', i) hoặc ('empty',)."""
        k = self.k
        if y < self.RULER * k + 3:
            return ("ruler",)
        for i, (x0, x1) in enumerate(self.spans()):
            if x0 <= x <= x1:
                edge = min(self.EDGE * k, (x1 - x0) / 3)
                if x - x0 <= edge:
                    return ("trim_l", i)
                if x1 - x <= edge:
                    return ("trim_r", i)
                return ("clip", i)
        return ("empty",)

    def press(self, e):
        self.tl.focus_set()
        x, y = self.tl.canvasx(e.x), e.y
        kind = self.hit(x, y)
        pr = self.project
        self.resume_after = self.playing and kind[0] in ("ruler", "empty")
        if self.playing:
            self.pause()  # kéo tua hoặc sửa thì dừng phát; tua xong sẽ phát tiếp nếu đang phát
        if kind[0] in ("ruler", "empty"):
            if kind[0] == "empty":
                self.sel = None
            self.drag = {"kind": "scrub"}
            self.set_time(self.time_at(x))
            self.update_info()
            self.redraw()
            return
        i = kind[1]
        self.sel = i
        x0, x1 = self.spans()[i]
        clip = pr.clips[i]
        if kind[0] == "clip":
            self.set_time(self.time_at(x), seek=True)
        self.drag = {"kind": kind[0].replace("clip", "move"), "i": i, "px": x, "x0": x0, "x1": x1,
                     "in": clip.src_in, "out": clip.src_out, "moved": False, "mx": x,
                     "grab": x - x0, "gx": x0, "started": False}
        self.update_info()
        self.redraw()

    def motion(self, e):
        d = self.drag
        if not d:
            return
        x = self.tl.canvasx(e.x)
        pr = self.project
        if d["kind"] == "scrub":
            self.set_time(self.time_at(x))
        elif d["kind"] in ("trim_l", "trim_r"):
            if not d["started"]:
                if abs(x - d["px"]) < 2:
                    return
                pr.checkpoint()
                d["started"] = True
            dt = (x - d["px"]) / self.pps
            if d["kind"] == "trim_l":
                pr.set_in(d["i"], d["in"] + dt)
                self.t = min(max(self.t, pr.starts()[d["i"]]), pr.starts()[d["i"]] + pr.clips[d["i"]].dur)
            else:
                pr.set_out(d["i"], d["out"] + dt)
                self.t = pr.starts()[d["i"]] + pr.clips[d["i"]].dur  # cho xem khung cuối mới
            self.dirty = True
            if not self.player:  # có mpv thì chỉ cập nhật khi thả chuột
                self.seek_later()
        elif d["kind"] == "move":
            if abs(x - d["px"]) > 6 * self.k:
                d["moved"] = True
            d["mx"] = x
            if d["moved"]:
                d["gap"], d["gx"] = self.nearest_gap(d["i"], x - d["grab"] + (d["x1"] - d["x0"]) / 2)
        self.later_redraw()

    def nearest_gap(self, i, center):
        """Khe giữa các clip còn lại gần tâm clip đang kéo nhất: (chỉ số chèn, x)."""
        others = [c for j, c in enumerate(self.project.clips) if j != i]
        best, at = None, 0.0
        for g in range(len(others) + 1):
            x = self.X(at)
            if best is None or abs(x - center) < abs(best[1] - center):
                best = (g, x)
            if g < len(others):
                at += others[g].dur
        return best

    def release(self, e):
        d, self.drag = self.drag, None
        if not d:
            return
        pr = self.project
        if d["kind"] == "scrub" and self.resume_after:
            self.resume_after = False
            self.start_play()
            return
        if d["kind"] == "move" and d["moved"]:
            if pr.move(d["i"], d["gap"]):
                self.sel = d["gap"]
                self.changed("Đã đổi thứ tự clip.")
                return
        if d["kind"] in ("trim_l", "trim_r") and d["started"]:
            self.changed("Đã cắt clip.")
            return
        self.redraw()

    def hover(self, e):
        if self.drag:
            return
        kind = self.hit(self.tl.canvasx(e.x), e.y)[0]
        self.tl.config(cursor={"trim_l": "sb_h_double_arrow", "trim_r": "sb_h_double_arrow",
                               "clip": "hand2", "ruler": "hand2"}.get(kind, ""))

    def wheel(self, e, direction=None):
        step = direction if direction is not None else (1 if e.delta > 0 else -1)
        if getattr(e, "state", 0) & 0x4:  # Ctrl + cuộn: thu phóng
            self.zoom(1.25 if step > 0 else 0.8)
        else:
            self.tl.xview_scroll(-step * 3, "units")

    # ---- thời gian, thu phóng
    def set_time(self, t, seek=True):
        total = self.project.total()
        self.t = min(max(t, 0.0), total)
        if seek:
            self.seek_later()
        self.later_redraw()

    def nudge(self, step):
        if step is None:
            self.set_time(0.0)
        elif step == "end":
            self.set_time(self.project.total())
        else:
            self.set_time(self.t + step)
        self.ensure_visible()

    def ensure_visible(self):
        c = self.tl
        x, lo, hi = self.X(self.t), c.canvasx(0), c.canvasx(c.winfo_width())
        margin = 40 * self.k
        if x < lo + margin or x > hi - margin:
            width = float(c.cget("scrollregion").split()[2]) or 1.0
            c.xview_moveto(max(x - c.winfo_width() / 2, 0) / width)

    def slider_of(self, pps):
        return 100 * math.log(pps / MIN_PPS) / math.log(MAX_PPS / MIN_PPS)

    def set_pps(self, value):
        self.pps = min(max(value, MIN_PPS), MAX_PPS)
        self.zoom_slider.set(self.slider_of(self.pps))

    def rescale(self, pps):
        """Đổi mức thu phóng, giữ đầu đọc đứng yên trên màn hình."""
        c = self.tl
        offset = self.X(self.t) - c.canvasx(0)
        self.set_pps(pps)
        self.redraw()
        width = float(c.cget("scrollregion").split()[2]) or 1.0
        c.xview_moveto(max(self.X(self.t) - offset, 0) / width)

    def zoom(self, factor):
        self.rescale(self.pps * factor)

    def zoom_slider_moved(self, value):
        self.rescale(MIN_PPS * (MAX_PPS / MIN_PPS) ** (value / 100))

    def zoom_fit(self):
        total = self.project.total()
        if total <= 0:
            return
        avail = max(self.tl.winfo_width() - 2 * self.PAD * self.k - 20, 100)
        self.set_pps(avail / total)
        self.tl.xview_moveto(0)
        self.redraw()

    # ---- thao tác sửa
    def changed(self, message=""):
        self.dirty = True
        self.pause()
        self.edl_dirty = True  # timeline đổi: lần tua/phát tới sẽ nạp lại cho mpv
        pr = self.project
        if self.sel is not None and self.sel >= len(pr.clips):
            self.sel = len(pr.clips) - 1 if pr.clips else None
        self.t = min(self.t, pr.total())
        self.title(f"Chỉnh sửa timeline · Lò Video{' *' if self.dirty else ''}")
        if message:
            self.status.set(message)
        self.redraw()
        self.update_info()
        self.seek_later()

    def op_split(self):
        i = self.project.split(self.t)
        if i is None:
            self.status.set("Đặt đầu đọc vào giữa một clip (cách mép ít nhất 0,1 giây) rồi bấm Chia.")
            return
        self.sel = i
        self.changed("Đã chia clip tại đầu đọc.")

    def op_delete(self):
        if self.sel is None or self.sel >= len(self.project.clips):
            self.status.set("Bấm chọn một clip trên timeline trước khi xoá.")
            return
        self.project.delete(self.sel)
        self.changed("Đã xoá clip, các clip sau dồn lên.")

    def op_trim(self, side):
        i = (self.project.trim_left_to if side == "left" else self.project.trim_right_to)(self.t)
        if i is None:
            self.status.set("Đặt đầu đọc vào giữa clip (cách mép ít nhất 0,1 giây) rồi cắt.")
            return
        self.sel = i
        self.changed("Đã cắt bỏ phần đầu clip tới đầu đọc." if side == "left"
                     else "Đã cắt bỏ phần đuôi clip từ đầu đọc.")

    def op_undo(self):
        if self.project.undo():
            self.changed("Đã hoàn tác.")
        else:
            self.status.set("Không còn gì để hoàn tác.")

    def op_redo(self):
        if self.project.redo():
            self.changed("Đã làm lại.")
        else:
            self.status.set("Không còn gì để làm lại.")

    # ---- thêm clip
    def add_dialog(self):
        chosen = filedialog.askopenfilenames(parent=self, title="Chọn video để thêm vào timeline")
        if chosen:
            self.add_files(chosen)

    def add_ticked(self):
        files = self.tools.ticked() if hasattr(self.tools, "ticked") else []
        if not files:
            self.status.set("Chưa có file nào được tick ☑ trong danh sách của cửa sổ chính.")
            return
        self.add_files(files)

    def add_files(self, paths, undoable=True):
        paths = [Path(p) for p in paths]
        self.status.set(f"Đang đọc {len(paths)} file…")
        threading.Thread(target=self.read_many, args=([(p, None) for p in paths], undoable),
                         daemon=True).start()

    def read_many(self, items, undoable):
        """items: (đường dẫn, (vào, ra) hoặc None để lấy cả file)."""
        for p, span in items:
            try:
                info = self.tools.probe(self.tools.ffmpeg, p)
            except OSError:
                info = None
            self.q.put(("clip", (p, info, span, undoable)))
        self.q.put(("read_done", len(items)))

    # ---- xem trước một khung hình
    def seek_later(self):
        if self.pending_seek is None:
            self.pending_seek = self.after(20 if self.player else 110, self.seek)

    def seek(self):
        self.pending_seek = None
        if self.player:
            if self.sync_player():
                self.player.seek(self.t)
            return
        loc = self.project.locate(self.t)
        self.view.delete("all")
        if loc is None:
            self.photo = None
            self.view.create_text(self.view.winfo_width() // 2, self.view.winfo_height() // 2,
                                  fill=MUTED, text="Chưa có clip nào")
            return
        i, off = loc
        c = self.project.clips[i]
        src_t = round(min(c.src_in + off, max(c.src_out - 0.04, c.src_in)), 2)
        self.frame_req = (c.path, src_t, min(self.PW, 1280), min(self.PH, 720))
        self.frame_evt.set()

    def frame_loop(self):
        while True:
            self.frame_evt.wait()
            self.frame_evt.clear()
            if self.closing:
                return
            req = self.frame_req
            if req is None:
                continue
            data = self.frame_cache.get(req)
            if data is None:
                data = self.tools.frame(self.tools.ffmpeg, req[0], req[1], req[2], req[3])
                if data:
                    self.frame_cache[req] = data
                    if len(self.frame_cache) > 80:
                        self.frame_cache.pop(next(iter(self.frame_cache)))
            self.q.put(("frame", (req, data)))

    # ---- phát trực tiếp bằng mpv
    def init_player(self):
        if not self.use_mpv:
            return
        try:
            self.update_idletasks()
            self.player = mpvplayer.MpvPlayer(self.mpv_frame.winfo_id(),
                                              getattr(self.tools, "mpv_options", None))
        except (mpvplayer.MpvError, tk.TclError) as err:
            self.player, self.use_mpv = None, False
            self.mpv_frame.destroy()
            self.mpv_frame = None
            for widget in (self.play_btn, self.speed, self.vol):
                widget.config(state="disabled")
            self.hint.config(text=f"Không dùng được libmpv ({err}). Xem trước bằng khung hình tĩnh.")
            return
        self.apply_volume(self.vol.get())
        self.tick_job = self.after(40, self.tick)

    def edl(self):
        return mpvplayer.edl_url([(c.path, c.src_in, c.dur) for c in merged(self.project.clips)])

    def sync_player(self):
        """Bảo đảm mpv đang giữ đúng timeline hiện tại; trả về False nếu timeline trống."""
        if not self.project.clips:  # trống: chỉ ẩn khung hình (không stop, tránh mpv tự đóng cửa sổ hình)
            self.player.pause()
            self.mpv_frame.place_forget()
            self.edl_dirty = True
            return False
        if not self.mpv_frame.winfo_ismapped():
            self.mpv_frame.place(x=0, y=0, width=self.PW, height=self.PH)
        if self.edl_dirty:
            self.player.set_sync(len({c.audio for c in self.project.clips}) > 1)
            self.player.load(self.edl(), start=self.t, paused=not self.playing)
            self.edl_dirty = False
        return True

    def toggle_play(self):
        if self.player:
            self.pause() if self.playing else self.start_play()

    def start_play(self, stop_at=None):
        if not self.player:
            return
        if not self.project.clips:
            self.status.set("Timeline chưa có clip nào để phát.")
            return
        if self.pending_seek:
            self.after_cancel(self.pending_seek)
            self.pending_seek = None
        if self.t >= self.project.total() - 0.05:
            self.t = 0.0
            self.later_redraw()
        self.stop_at, self.playing = stop_at, True
        fresh = self.edl_dirty
        self.sync_player()
        if not fresh:
            self.player.seek(self.t)
        self.player.play()
        self.play_btn.config(text="❚❚ Dừng")

    def pause(self):
        self.playing, self.stop_at = False, None
        if self.player:
            self.player.pause()
            self.play_btn.config(text="▶ Phát")

    def play_selected(self):
        pr = self.project
        if self.sel is None or self.sel >= len(pr.clips):
            self.status.set("Bấm chọn một clip trên timeline trước.")
            return
        self.pause()
        start = pr.starts()[self.sel]
        self.t = start
        self.later_redraw()
        self.start_play(stop_at=start + pr.clips[self.sel].dur)

    def apply_speed(self):
        if self.player:
            self.player.set_speed(float(self.speed.get().rstrip("x")))

    def apply_volume(self, value):
        if self.player:
            self.player.set_volume(float(value))

    def tick(self):
        """Mỗi 40 ms: đọc vị trí từ mpv, đưa đầu đọc chạy theo, dừng khi tới cuối."""
        self.tick_job = None
        if self.closing or not self.player:
            return
        st = self.player.poll()
        self.tick_no += 1
        if st["ready"] and self.tick_no % 5 == 0:  # ~5 lần/giây: giữ cửa sổ hình của mpv đúng cỡ khung chứa
            self.player.fit_window(self.holder.winfo_width(), self.holder.winfo_height())
        if st["error"]:
            self.status.set(f"mpv không phát được: {st['error']}")
            self.player.error = None
            self.pause()
        elif self.playing and st["ready"] and st["pos"] is not None:
            total = self.project.total()
            self.t = min(max(st["pos"], 0.0), total)
            if self.stop_at is not None and self.t >= self.stop_at - 0.03:
                end = min(self.stop_at, total)
                self.pause()
                self.player.seek(max(end - 0.04, 0.0))  # hiện khung cuối của clip, không phải khung đầu clip kế
                self.t = end
            elif st["eof"] or self.t >= total - 0.02:
                self.t = total
                self.pause()
            self.move_playhead()
        self.tick_job = self.after(40, self.tick)

    def move_playhead(self):
        """Dời đầu đọc mà không vẽ lại cả timeline; cuộn theo khi đầu đọc ra khỏi màn hình."""
        c, k = self.tl, self.k
        px = self.X(self.t)
        self.set_clock()
        if self.ph_x is None:
            self.later_redraw()
            return
        c.move("ph", px - self.ph_x, 0)
        self.ph_x = px
        lo, hi = c.canvasx(0), c.canvasx(c.winfo_width())
        if px > hi - 30 * k or px < lo:
            width = float(c.cget("scrollregion").split()[2]) or 1.0
            c.xview_moveto(max(px - 0.15 * c.winfo_width(), 0) / width)

    # ---- phát thử
    def play(self, only_selected):
        pr = self.project
        note = ""
        if only_selected and self.sel is not None:
            clips = [pr.clips[self.sel]]
            start = pr.starts()[self.sel]
            t0 = self.t - start if start <= self.t < start + clips[0].dur else 0.0
        else:
            clips, t0 = list(pr.clips), self.t
        if clips and sum(c.dur for c in clips) > LIVE_PROXY_SECONDS * 2:  # rất dài: chỉ dựng đoạn từ đầu đọc
            clips = window_clips(clips, t0, LIVE_PROXY_SECONDS)
            note = f" (chỉ {LIVE_PROXY_SECONDS // 60} phút từ đầu đọc vì timeline dài)"
        if not clips:
            self.status.set("Timeline chưa có clip nào để phát thử.")
            return
        if self.busy:
            self.status.set("Đang dựng bản phát thử, hãy đợi một chút.")
            return
        try:
            canvas = canvas_size(self.shape.get(), SIDES[3], clips[0])
            self.play_no += 1
            out = Path(self.work.name) / f"play_{self.play_no}.mp4"
            cmd, total = export_cmd(self.tools, self.tools.ffmpeg, clips, out, canvas,
                                    self.fit.get(), PROXY_Q)
        except ValueError as err:
            self.status.set(str(err))
            return
        for i in reversed([i for i, x in enumerate(cmd) if x == "-i"]):
            cmd[i:i] = self.tools.probe_opts
        self.busy = True
        for button in (self.play_all, self.play_one):
            button.config(state="disabled")
        self.status.set("Đang dựng bản phát thử (480p, nhanh)…" + note)
        threading.Thread(target=self.render, args=(cmd, total, out), daemon=True).start()

    def render(self, cmd, total, out):
        with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as log:
            try:
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log, text=True,
                                        stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            except OSError as err:
                self.q.put(("proxy", (False, str(err))))
                return
            self.procs.add(proc)
            for line in proc.stdout:
                key, _, value = line.strip().partition("=")
                if key == "out_time_us" and value.isdigit() and total:
                    self.q.put(("progress", min(int(value) / 1e4 / total, 100)))
            code = proc.wait()
            self.procs.discard(proc)
            log.seek(0)
            detail = log.read().strip()[-300:]
        if self.closing:
            return
        self.q.put(("proxy", (code == 0, out if code == 0 else detail)))

    # ---- xuất
    def export(self):
        pr = self.project
        if not pr.clips:
            self.status.set("Timeline chưa có clip nào để xuất.")
            return
        clips = merged(pr.clips)
        if len(clips) > MAX_EXPORT_CLIPS:
            messagebox.showerror("Quá nhiều đoạn", f"Timeline có {len(clips)} đoạn, nhiều hơn mức "
                                 f"{MAX_EXPORT_CLIPS} đoạn xuất được một lần.", parent=self)
            return
        ok, message = self.tools.export(clips, self.shape.get(), self.side.get(), self.fit.get())
        self.status.set(message)
        if not ok:
            messagebox.showinfo("Chưa xuất được", message, parent=self)

    # ---- dự án
    def options(self):
        return {"shape": self.shape.get(), "side": self.side.get(), "fit": self.fit.get()}

    def save_project(self):
        if not self.project.clips:
            self.status.set("Timeline đang trống, chưa có gì để lưu.")
            return False
        path = filedialog.asksaveasfilename(parent=self, defaultextension=PROJECT_EXT,
                                            initialfile=Path(self.file).name if self.file else "du_an",
                                            filetypes=[("Dự án Lò Video", f"*{PROJECT_EXT}")])
        if not path:
            return False
        try:
            Path(path).write_text(json.dumps(self.project.to_json(self.options()),
                                             ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError as err:
            messagebox.showerror("Không lưu được", str(err), parent=self)
            return False
        self.file, self.dirty = path, False
        self.title("Chỉnh sửa timeline · Lò Video")
        self.status.set(f"Đã lưu dự án: {Path(path).name}")
        return True

    def open_project(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("Dự án Lò Video", f"*{PROJECT_EXT}")])
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            items = data["clips"]
        except (OSError, ValueError, KeyError, TypeError):
            messagebox.showerror("Không mở được", "File dự án không đọc được hoặc không đúng định dạng.",
                                 parent=self)
            return
        if self.project.clips and self.dirty and not messagebox.askyesno(
                "Mở dự án", "Dự án hiện tại chưa lưu sẽ bị thay thế. Tiếp tục?", parent=self):
            return
        for var, key in ((self.shape, "shape"), (self.side, "side"), (self.fit, "fit")):
            value = (data.get("options") or {}).get(key)
            if value in var.values:
                var.set(value)
        self.project = Project()
        self.pause()
        self.edl_dirty = True
        self.sel, self.t, self.file = None, 0.0, path
        todo, missing = [], []
        for item in items:
            try:
                p = Path(item["path"])
                (todo if p.is_file() else missing).append((p, float(item["in"]), float(item["out"])))
            except (KeyError, TypeError, ValueError):
                continue
        missing = [p.name for p, _, _ in missing]
        threading.Thread(target=self.read_many, args=([(p, (a, b)) for p, a, b in todo], False),
                         daemon=True).start()
        self.dirty = False
        self.redraw()
        self.status.set("Đang mở dự án…" + (f" Không thấy {len(missing)} file: {', '.join(missing[:3])}"
                                            if missing else ""))

    # ---- thông tin, hàng đợi sự kiện
    def update_info(self):
        pr = self.project
        if self.sel is not None and self.sel < len(pr.clips):
            c = pr.clips[self.sel]
            lines = [f"{self.sel + 1}. {c.path.name}", f"Vào {fmt(c.src_in)} → ra {fmt(c.src_out)}",
                     f"Dài {fmt(c.dur)} · tại {fmt(pr.starts()[self.sel])}"]
        else:
            lines = ["Bấm vào một clip để chọn."]
        self.info.set("\n".join(lines))
        if pr.clips:
            w, h = canvas_size(self.shape.get(), self.side.get(), pr.clips[0])
            self.proj.set(f"{len(pr.clips)} clip · {fmt(pr.total())} · khung ra {w}×{h}")
        else:
            self.proj.set("Chưa có clip nào.")

    def pump(self):
        if self.closing or not self.winfo_exists():
            return
        added = 0
        while not self.q.empty():
            kind, data = self.q.get()
            if kind == "frame":
                req, image = data
                self.view.delete("all")
                if image:
                    try:
                        self.photo = tk.PhotoImage(data=image)
                        self.view.create_image(self.view.winfo_width() // 2,
                                               self.view.winfo_height() // 2, image=self.photo)
                    except tk.TclError:
                        self.photo = None
                else:
                    self.view.create_text(self.view.winfo_width() // 2, self.view.winfo_height() // 2,
                                          fill=MUTED, text="Không đọc được khung hình này")
            elif kind == "thumbs":
                path, step, files = data
                self.thumbs.sets[path] = (step, files)
                self.later_redraw()
            elif kind == "tile":
                key, file = data
                if self.thumbs.add_tile(key, file):
                    self.later_redraw()
            elif kind == "clip":
                p, info, span, undoable = data
                if not info or not info["video"] or not info["dur"]:
                    self.status.set(f"Không đọc được video: {p.name}")
                    continue
                a, b = span if span else (0.0, info["dur"])
                a, b = min(max(a, 0.0), info["dur"]), min(max(b, 0.0), info["dur"])
                if b - a < MIN_CLIP:
                    a, b = 0.0, info["dur"]
                clip = Clip(p, a, b, info["dur"], info["w"], info["h"], str(info["fps"]),
                            bool(info["audio"]))
                if undoable:
                    self.project.add(clip)
                    self.dirty = True
                else:
                    self.project.clips.append(clip)
                self.sel = len(self.project.clips) - 1
                added += 1
            elif kind == "read_done":
                total = self.project.total()
                self.status.set(f"Timeline có {len(self.project.clips)} clip, dài {fmt(total)}. "
                                "Bấm vào clip để chọn, kéo mép để cắt, kéo thân để đổi thứ tự.")
                self.zoom_fit()
                self.update_info()
                self.seek_later()
            elif kind == "progress":
                self.status.set(f"Đang dựng bản phát thử… {data:.0f}%")
            elif kind == "proxy":
                ok, result = data
                self.busy = False
                for button in (self.play_all, self.play_one):
                    button.config(state="normal")
                if ok:
                    self.status.set("Đã dựng xong, đang mở bằng trình phát mặc định.")
                    try:
                        getattr(self.tools, "open_file", open_file)(result)
                    except OSError as err:
                        self.status.set(f"Không mở được trình phát: {err}")
                else:
                    self.status.set(f"Không dựng được bản phát thử: {result}")
        if added:
            self.edl_dirty = True
            self.pause()
            self.title(f"Chỉnh sửa timeline · Lò Video{' *' if self.dirty else ''}")
            self.redraw()
            self.update_info()
        self.after(60, self.pump)

    # ---- đóng
    def close(self):
        if self.project.clips and self.dirty:
            answer = messagebox.askyesnocancel("Đóng trình chỉnh sửa", "Lưu dự án trước khi đóng?",
                                               parent=self)
            if answer is None or (answer and not self.save_project()):
                return
        self.closing = True
        self.frame_evt.set()
        self.thumbs.close()
        if self.tick_job:
            try:
                self.after_cancel(self.tick_job)
            except tk.TclError:
                pass
        player, self.player = self.player, None  # mpv đóng SAU khi cửa sổ bị huỷ (đóng trước gây lỗi X11)
        for proc in list(self.procs):
            if proc.poll() is None:
                proc.kill()
        for job in (self.pending_redraw, self.pending_seek):
            if job:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
        try:
            self.work.cleanup()
        except OSError:
            pass
        if self.on_close:
            self.on_close()
        if player:
            mpvplayer.guard_x11()  # libmpv có thể đã đặt lại trình xử lý lỗi X (Linux)
        self.destroy()
        if player:
            player.close()
