"""Đánh dấu sự việc: ghim mốc (M), danh sách mốc và xuất các đoạn đã ghim không nén lại."""

import csv
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog

from lovideo.config import NO_WINDOW
from lovideo.ffmpeg.convert import copy_cmd
from lovideo.timeline.constants import ACCENT, BG, EDGE, FONT, MUTED, PANEL2, TEXT
from lovideo.timeline.extras import Mark, mark_time
from lovideo.timeline.model import flatten, fmt
from lovideo.timeline.widgets import flat_button
from lovideo.util import output_path


class MarkMixin:
    """Mốc sự việc trên timeline."""

    def add_mark(self):
        self.pause()
        at, found = 0.0, None
        for clip, src, length in flatten(self.project):
            if clip and at <= self.t < at + length + 1e-6:
                found = (clip.path, src + min(self.t - at, max(length - 0.001, 0.0)))
                break
            at += length
        if found is None:
            self.status.set("Đặt đầu đọc vào một clip đang hiện rồi mới ghim mốc.")
            return
        note = simpledialog.askstring("Ghim mốc", "Ghi chú sự việc (có thể để trống):", parent=self)
        if note is None:
            return
        self.project.checkpoint()
        self.project.marks.append(Mark(found[0], found[1], note.strip()))
        self.marks_changed("Đã ghim mốc.")

    def marks_changed(self, message):
        self.dirty = True
        self.title("Chỉnh sửa timeline · Lò Video *")
        self.status.set(message)
        self.refresh_marks()
        self.later_redraw()

    def sorted_marks(self):
        """[(giây trên timeline hoặc None, mốc)], mốc không còn trên timeline xếp cuối."""
        pairs = [(mark_time(self.project, m), m) for m in self.project.marks]
        return sorted(pairs, key=lambda p: (p[0] is None, p[0] or 0.0))

    def open_marks(self):
        if self.mark_win is not None and self.mark_win.winfo_exists():
            self.mark_win.lift()
            return
        win = self.mark_win = self.dock()
        win.title("Danh sách mốc sự việc")
        win.transient(self)
        self.mark_list = tk.Listbox(win, width=30, height=16, bg=PANEL2, fg=TEXT, font=FONT, relief="flat",
                                    highlightthickness=1, highlightbackground=EDGE, selectbackground=ACCENT,
                                    selectforeground="#00181a", activestyle="none")
        self.mark_list.pack(fill="both", expand=True, padx=10, pady=(10, 6))
        self.mark_list.bind("<<ListboxSelect>>", lambda e: self.go_mark())
        row = tk.Frame(win, bg=BG)
        row.pack(fill="x", padx=10)
        flat_button(row, "Sửa ghi chú", self.edit_mark).pack(side="left")
        flat_button(row, "Xoá mốc", self.delete_mark).pack(side="left", padx=6)
        row = tk.Frame(win, bg=BG)
        row.pack(fill="x", padx=10, pady=10)
        for label, var in (("Lấy trước (giây)", self.before_var), ("sau (giây)", self.after_var)):
            tk.Label(row, text=label, bg=BG, fg=MUTED, font=FONT).pack(side="left", padx=(0, 4))
            tk.Entry(row, textvariable=var, width=5, bg=PANEL2, fg=TEXT, insertbackground=TEXT,
                     relief="flat").pack(side="left", padx=(0, 10))
        flat_button(win, "Xuất đoạn đã ghim…", self.export_marks, accent=True).pack(fill="x", padx=10, pady=(0, 10))
        self.refresh_marks()

    def refresh_marks(self):
        if self.mark_win is None or not self.mark_win.winfo_exists():
            return
        self.mark_list.delete(0, "end")
        for at, m in self.sorted_marks():
            when = fmt(at) if at is not None else "(đã cắt)"
            self.mark_list.insert("end", f"{when}  ·  {m.path.name} @ {fmt(m.t)}  ·  {m.note}")

    def picked_mark(self):
        chosen = self.mark_list.curselection()
        return self.sorted_marks()[chosen[0]] if chosen else (None, None)

    def go_mark(self):
        at, mark = self.picked_mark()
        if mark is not None and at is not None:
            self.pause()
            self.set_time(at)
            self.ensure_visible()

    def edit_mark(self):
        _, mark = self.picked_mark()
        if mark is None:
            return
        note = simpledialog.askstring("Sửa ghi chú", "Ghi chú:", initialvalue=mark.note, parent=self.mark_win)
        if note is not None:
            self.project.checkpoint()
            # checkpoint đã sao chép danh sách; thay bằng đối tượng mới để hoàn tác giữ ghi chú cũ
            self.project.marks[self.project.marks.index(mark)] = Mark(mark.path, mark.t, note.strip())
            self.marks_changed("Đã sửa ghi chú.")

    def delete_mark(self):
        _, mark = self.picked_mark()
        if mark is not None:
            self.project.checkpoint()
            self.project.marks.remove(mark)
            self.marks_changed("Đã xoá mốc.")

    def export_marks(self):
        if not self.project.marks:
            self.status.set("Chưa có mốc nào. Bấm M để ghim mốc tại đầu đọc.")
            return
        if self.marks_busy:
            self.status.set("Đang xuất các đoạn đã ghim, hãy đợi một chút.")
            return
        try:
            before = max(float(self.before_var.get().replace(",", ".")), 0.0)
            after = max(float(self.after_var.get().replace(",", ".")), 0.0)
        except ValueError:
            before = after = -1.0
        if before + after <= 0:
            messagebox.showerror("Sai số giây", "Nhập số giây lấy trước và sau mốc.", parent=self)
            return
        folder = filedialog.askdirectory(parent=self, title="Chọn thư mục lưu các đoạn đã ghim")
        if not folder:
            return
        self.marks_busy = True
        self.status.set("Đang xuất các đoạn đã ghim…")
        items = [m for _, m in self.sorted_marks()]
        threading.Thread(target=self.cut_marks, args=(items, before, after, Path(folder)), daemon=True).start()

    def cut_marks(self, marks, before, after, folder):
        """Cắt từ file GỐC, không nén lại (điểm đầu có thể lệch tới khung then chốt gần nhất)."""
        rows, failed = [], 0
        for n, m in enumerate(marks, 1):
            if self.closing:
                return
            try:
                start = max(m.t - before, 0.0)
                stamp = fmt(m.t)[:-2].replace(":", "-")
                out = output_path(folder, f"moc{n:02d}_{m.path.stem}_{stamp}", m.path.suffix.lstrip("."))
                cmd = copy_cmd(self.tools.ffmpeg, m.path, out, start, m.t + after - start)
                i = cmd.index("-i")
                cmd[i:i] = self.tools.probe_opts
                proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
                self.procs.add(proc)
                ok = proc.wait() == 0
                self.procs.discard(proc)
            except OSError:
                ok = False
            failed += not ok
            rows.append([n, str(m.path), fmt(m.t), m.note, out.name if ok else "LỖI"])
        try:
            sheet = output_path(folder, "danh_sach_moc", "csv")
            with open(sheet, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow(["STT", "File gốc", "Giây trong file gốc", "Ghi chú", "File đã xuất"])
                writer.writerows(rows)
        except OSError:
            failed += 1
        self.q.put(("marks_done", (len(marks), failed, folder)))
