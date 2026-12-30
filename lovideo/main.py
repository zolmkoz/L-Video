"""Điểm khởi động: dựng cửa sổ Tk, tìm FFmpeg rồi chạy app."""
import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from lovideo import optional
from lovideo.app.window import App
from lovideo.paths import find_ffmpeg


def main():
    if os.name == "nt":  # chữ không bị mờ khi Windows phóng to 125–150%
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    try:
        root = optional.TkinterDnD.Tk() if optional.TkinterDnD else tk.Tk()
    except (RuntimeError, tk.TclError):
        optional.TkinterDnD = None  # môi trường không hỗ trợ kéo thả: chạy không có kéo thả
        root = tk.Tk()
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        root.withdraw()
        messagebox.showerror("Thiếu FFmpeg", "Hãy đặt ffmpeg.exe cùng thư mục với app.")
        sys.exit(1)
    app = App(root, ffmpeg)
    app.open_paths([Path(a) for a in sys.argv[1:] if Path(a).is_file()])
    root.mainloop()
