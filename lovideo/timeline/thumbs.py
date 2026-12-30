"""Ảnh thu nhỏ trên timeline: file ngắn trích cả bộ, file dài (nhiều giờ) trích theo nhu cầu."""

import collections
import os
import queue
import subprocess
import threading
import tkinter as tk
from pathlib import Path

from lovideo.config import NO_WINDOW
from lovideo.timeline.constants import LAZY_THUMB_LIMIT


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
