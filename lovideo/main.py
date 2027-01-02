"""Điểm khởi động: dựng cửa sổ Tk, tìm FFmpeg rồi chạy app."""
import os
import sys
import threading
import traceback
from datetime import datetime
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from lovideo import optional
from lovideo.app.window import App
from lovideo.config import VERSION
from lovideo.paths import find_ffmpeg


def log_error(kind, value, trace):
    """Bản đóng gói không có cửa sổ dòng lệnh: ghi lỗi ra file để còn biết vì sao."""
    try:
        with open(Path.home() / "lo_video_loi.log", "a", encoding="utf-8") as file:
            file.write(f"\n--- {datetime.now():%Y-%m-%d %H:%M:%S} · {VERSION}\n")
            traceback.print_exception(kind, value, trace, file=file)
    except OSError:
        pass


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
    root.report_callback_exception = lambda *e: log_error(*e)
    sys.excepthook = log_error
    threading.excepthook = lambda a: log_error(a.exc_type, a.exc_value, a.exc_traceback)
    ffmpeg = find_ffmpeg()
    if not ffmpeg:
        root.withdraw()
        messagebox.showerror("Thiếu FFmpeg", "Hãy đặt ffmpeg.exe cùng thư mục với app.")
        sys.exit(1)
    app = App(root, ffmpeg)
    app.open_paths([Path(a) for a in sys.argv[1:] if Path(a).is_file()])
    root.mainloop()
