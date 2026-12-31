"""Âm thanh timeline: khử ồn AI (mạng nơ-ron RNNoise qua bộ lọc arnndn) và chuẩn âm lượng."""

import tkinter as tk

from lovideo.ffmpeg.overlay import fpath
from lovideo.paths import search_dirs
from lovideo.timeline.constants import ACCENT, BG, FONT, FONT_B, MUTED, PANEL2, TEXT
from lovideo.timeline.widgets import Slider, flat_button

MODEL = "rnnoise.rnnn"
TARGETS = (("Broadcast", -23), ("Podcast", -16), ("Social", -14), ("Loud", -11))
DEFAULTS = {"denoise": False, "strength": 100, "norm": False, "lufs": -14}


def find_model():
    """File mô hình: trong exe, cạnh exe hoặc trong assets/. None nếu thiếu."""
    for folder in search_dirs():
        if (folder / MODEL).is_file():
            return folder / MODEL
    return None


def clean_fx(data):
    """Đưa thiết lập đọc từ file dự án về đúng kiểu và phạm vi."""
    data = data if isinstance(data, dict) else {}
    try:
        return {"denoise": bool(data.get("denoise", False)), "norm": bool(data.get("norm", False)),
                "strength": min(max(int(data.get("strength", 100)), 0), 100),
                "lufs": min(max(int(data.get("lufs", -14)), -30), -8)}
    except (TypeError, ValueError):
        return dict(DEFAULTS)


def audio_filters(fx, model):
    """Chuỗi bộ lọc tiếng cho FFmpeg và mpv; rỗng nếu không bật gì. Khử ồn chạy trước chuẩn âm lượng."""
    chain = []
    if fx and fx["denoise"] and model:
        chain.append(f"aresample=48000,arnndn=m={fpath(model)}:mix={fx['strength'] / 100:.2f}")
    if fx and fx["norm"]:
        chain.append(f"loudnorm=I={fx['lufs']}:TP=-1.5:LRA=11,aresample=48000")
    return ",".join(chain)


class AudioMixin:
    """Bảng Âm thanh và áp bộ lọc vào phần xem trước."""

    def apply_audio(self):
        """Nghe thử ngay trong mpv."""
        if not self.player:
            return
        graph = audio_filters(self.audio_fx, find_model())
        value = f"lavfi=graph=%{len(graph.encode('utf-8'))}%{graph}" if graph else ""
        if not self.player.set("af", value):
            self.status.set("mpv không nhận bộ lọc âm thanh; file xuất vẫn được áp.")

    def audio_changed(self):
        fx = self.audio_fx
        on = fx["denoise"] or fx["norm"]
        self.audio_btn.config(text="Âm thanh ●" if on else "Âm thanh", fg=ACCENT if on else TEXT)
        self.apply_audio()

    def set_audio(self, **values):
        self.audio_fx.update(values)
        self.dirty = True
        self.audio_changed()
        self.refresh_audio()

    def open_audio(self):
        if self.audio_win is not None and self.audio_win.winfo_exists():
            self.audio_win.lift()
            return
        win = self.audio_win = tk.Toplevel(self, bg=BG)
        win.title("Âm thanh")
        win.transient(self)
        win.resizable(False, False)
        self.denoise_var, self.norm_var = tk.BooleanVar(win), tk.BooleanVar(win)

        def check(text, var, key):
            tk.Checkbutton(win, text=text, variable=var, command=lambda: self.set_audio(**{key: var.get()}),
                           bg=BG, fg=TEXT, selectcolor=PANEL2, activebackground=BG, activeforeground=TEXT,
                           font=FONT_B, bd=0, highlightthickness=0, anchor="w").pack(fill="x", padx=12, pady=(10, 2))

        def slider(lo, hi, key):
            label = tk.Label(win, bg=BG, fg=MUTED, font=FONT, anchor="w")
            label.pack(fill="x", padx=14)
            bar = Slider(win, lo, hi, command=lambda v: self.set_audio(**{key: int(round(v))}), width=320)
            bar.pack(padx=10)
            return label, bar

        check("Khử ồn AI", self.denoise_var, "denoise")
        self.strength_label, self.strength_bar = slider(0, 100, "strength")
        check("Chuẩn âm lượng", self.norm_var, "norm")
        self.lufs_label, self.lufs_bar = slider(-30, -8, "lufs")
        row = tk.Frame(win, bg=BG)
        row.pack(fill="x", padx=10, pady=10)
        self.target_btns = {}
        for name, value in TARGETS:  # bấm mẫu thì bật luôn chuẩn âm lượng
            button = flat_button(row, name, lambda v=value: self.set_audio(lufs=v, norm=True))
            button.pack(side="left", padx=3)
            self.target_btns[value] = button
        if find_model() is None:
            tk.Label(win, text=f"Thiếu file assets/{MODEL} nên khử ồn không chạy.", bg=BG, fg="#ff7b72",
                     font=FONT).pack(padx=12, pady=(0, 10))
        self.refresh_audio()

    def refresh_audio(self):
        if self.audio_win is None or not self.audio_win.winfo_exists():
            return
        fx = self.audio_fx
        self.denoise_var.set(fx["denoise"])
        self.norm_var.set(fx["norm"])
        self.strength_bar.set(fx["strength"])
        self.lufs_bar.set(fx["lufs"])
        self.strength_label.config(text=f"Độ mạnh: {fx['strength']}%")
        self.lufs_label.config(text=f"Mức đích: {fx['lufs']} LUFS")
        for value, button in self.target_btns.items():
            button.config(fg=ACCENT if value == fx["lufs"] else TEXT)
