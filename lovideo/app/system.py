"""Việc hệ thống của cửa sổ chính: mở file từ ngoài, Gửi tới, cài đặt, đọc thông tin file, dò card, thoát."""

import base64
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import filedialog
from tkinter import messagebox

from lovideo.choices import AUDIO_EXT
from lovideo.config import (
    APP_NAME, AUTHOR, NO_WINDOW, SENDTO, VERSION, load_settings, save_settings,
)
from lovideo.ffmpeg.gpu import detect_gpus, gpu_names
from lovideo.ffmpeg.probe import describe, probe
from lovideo.paths import ENTRY
from lovideo.util import reveal


class SystemMixin:
    """Các thao tác hệ thống của cửa sổ chính."""

    def open_paths(self, paths):
        """File được gửi từ Explorer: đưa vào tab phù hợp."""
        if not paths:
            return
        last = self.book.index("current")
        audio = all(p.suffix.lower() in AUDIO_EXT for p in paths)
        tab = self.tabs[0] if audio else self.tabs[last or 1]
        self.book.select(tab)
        self.box.add_files(paths)

    def sendto_text(self):
        self.more.entryconfig(0, label="Gỡ khỏi menu Gửi tới" if SENDTO.exists()
                              else "Thêm vào menu Gửi tới")

    def sendto(self):
        """Thêm/gỡ lối tắt trong thư mục SendTo của Windows."""
        if os.name != "nt":
            messagebox.showinfo("Gửi tới", "Tính năng này chỉ có trên Windows.")
            return
        try:
            if SENDTO.exists():
                SENDTO.unlink()
                text = "Đã gỡ khỏi menu Gửi tới."
            else:
                exe = Path(sys.executable)
                if getattr(sys, "frozen", False):
                    target, args = exe, ""
                else:
                    pyw = exe.with_name("pythonw.exe")
                    target, args = (pyw if pyw.exists() else exe), f'"{ENTRY}"'
                q = lambda t: str(t).replace("'", "''")
                script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut('%s'); "
                          "$s.TargetPath = '%s'; $s.Arguments = '%s'; $s.WorkingDirectory = '%s'; "
                          "$s.IconLocation = '%s'; $s.Save()"
                          % (q(SENDTO), q(target), q(args), q(target.parent), q(target)))
                code = base64.b64encode(script.encode("utf-16-le")).decode()
                subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                                code], check=True, capture_output=True, timeout=30,
                               creationflags=NO_WINDOW)
                if not SENDTO.exists():
                    raise OSError("không tạo được lối tắt")
                text = ("Đã thêm. Trong Explorer: bấm chuột phải vào file video → Gửi tới → "
                        f"{APP_NAME} (Windows 11: Hiện các tuỳ chọn khác → Gửi tới).")
        except (OSError, subprocess.SubprocessError) as e:
            messagebox.showerror("Gửi tới", f"Không thực hiện được: {e}")
            return
        self.sendto_text()
        messagebox.showinfo("Gửi tới", text)

    def about(self):
        messagebox.showinfo(f"Giới thiệu {APP_NAME}",
                            f"{APP_NAME} · phiên bản {VERSION}\n{AUTHOR}\n\n"
                            "Xử lý hoàn toàn trên máy của bạn, dùng FFmpeg (ffmpeg.org).")

    def save(self):
        # máy không có GPU thì không ghi đè lựa chọn đã lưu
        wanted = self.use_gpu.get() if self.encoders else load_settings()["gpu"]
        save_settings({"folder": self.folder.get(), "gpu": wanted,
                       "quality": self.quality.get(), "sound": self.sound.get(),
                       "parallel": int(self.parallel.get()), "tab": self.book.index("current"),
                       "ui": self.ui})

    def pick_folder(self):
        chosen = filedialog.askdirectory()
        if chosen:
            self.folder.set(chosen)
            self.save()

    def read_info(self, tab, paths):
        """Đọc thông tin các file mới thêm ở luồng riêng (4 file cùng lúc) cho khỏi đơ giao diện."""
        def one(p):
            try:
                text = describe(probe(self.ffmpeg, p), p.stat().st_size)
            except OSError:
                text = "Không đọc được file"
            self.events.put(("info", (tab, p, text)))

        def run():
            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(one, paths))
        threading.Thread(target=run, daemon=True).start()

    def open_folder(self):
        if self.last_out:
            reveal(self.last_out)
        elif os.name == "nt" and self.last_folder:
            os.startfile(self.last_folder)

    def detect_cards(self, ffmpeg):
        self.card_names = gpu_names()  # tên card đầy đủ, ví dụ "NVIDIA GeForce RTX 3050"
        self.events.put(("gpu", detect_gpus(ffmpeg)))

    def card_label(self, vendor):
        return self.card_names.get(vendor, vendor)

    def close(self):
        if self.editor is not None and self.editor.winfo_exists():
            self.editor.close()  # có thể hỏi lưu dự án; người dùng chọn Huỷ thì không thoát app
            if self.editor is not None:
                return
        self.save()
        self.cancel()
        with self.lock:
            procs = list(self.procs)
        for proc in procs:  # chờ FFmpeg dừng hẳn rồi xoá file tạm, tránh để lại file dở
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
        with self.lock:
            parts = list(self.tmps)
        for part in parts:
            part.unlink(missing_ok=True)
        self.root.destroy()
