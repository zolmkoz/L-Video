"""Lịch sử xuất file: lưu/đọc, cửa sổ Lịch sử và thao tác thử lại."""

import json
import os
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import messagebox
from tkinter import ttk

from lovideo.ui.style import BG
from lovideo.util import fmt_time, reveal, size_text


HISTORY = Path.home() / ".lo_video_history.json"

HISTORY_MAX = 50  # đầy thì tự bỏ mục cũ nhất

HISTORY_KEYS = ("t", "kind", "srcs", "outs", "status", "detail", "size_in", "size_out", "engine", "secs")

KIND_NAMES = {"audio": "Âm thanh", "video": "Đổi video", "orient": "Dọc/Ngang", "gif": "GIF",
              "merge": "Ghép video", "cut": "Cắt/chia", "shrink": "Rút gọn", "fix": "Sửa & lọc",
              "mark": "Chữ & logo", "mask": "Che vùng", "zip": "Nén", "edit": "Timeline"}


def load_history():
    try:
        data = json.loads(HISTORY.read_text(encoding="utf-8"))
        ok = [e for e in data if isinstance(e, dict) and all(k in e for k in HISTORY_KEYS)
              and e["status"] in ("ok", "err", "cancel")]
        return ok[-HISTORY_MAX:]
    except (OSError, ValueError, TypeError):
        return []


def save_history(items):
    try:
        HISTORY.write_text(json.dumps([{k: e[k] for k in HISTORY_KEYS} for e in items],
                                      ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


class HistoryWindow(tk.Toplevel):
    """Lịch sử các lần xuất gần nhất. Bấm đúp một dòng để nhảy tới file đã xuất."""

    ICONS = {"ok": "✓", "err": "✗", "cancel": "⏹"}

    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("Lịch sử xuất file")
        self.geometry("960x460")
        self.minsize(760, 340)
        self.configure(background=BG)
        bar = ttk.Frame(self, padding=(10, 8))
        bar.pack(fill="x")
        for text, command in (("Hiện trong thư mục", self.reveal_selected), ("Mở video", self.open_selected),
                              ("Thử lại", self.retry_selected)):
            ttk.Button(bar, text=text, command=command).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Xoá hết", command=self.clear_all).pack(side="right")
        ttk.Button(bar, text="Xoá mục đã hoàn tất", command=self.clear_done).pack(side="right", padx=6)
        self.info = tk.StringVar(value="Bấm đúp một dòng để mở thư mục chứa file đã xuất.")
        ttk.Label(self, textvariable=self.info, style="Hint.TLabel", wraplength=900,
                  justify="left").pack(side="bottom", fill="x", padx=12, pady=(4, 10))
        box = ttk.Frame(self, padding=(10, 0))
        box.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(box, columns=("st", "time", "kind", "files", "result", "engine"),
                                 show="headings", selectmode="browse")
        for col, text, width, stretch in (("st", "", 34, False), ("time", "Lúc", 90, False),
                                          ("kind", "Chức năng", 100, False), ("files", "File", 290, True),
                                          ("result", "Kết quả", 150, False), ("engine", "Xử lý bằng", 230, True)):
            self.tree.heading(col, text=text, anchor="w")
            self.tree.column(col, width=width, stretch=stretch, anchor="center" if col == "st" else "w")
        self.tree.tag_configure("missing", foreground="#9ca3af")
        self.tree.tag_configure("err", foreground="#b91c1c")
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda e: self.reveal_selected())
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show_info())
        self.tree.bind("<Button-3>", self.popup)
        self.menu = tk.Menu(self, tearoff=False)
        for text, command in (("Hiện trong thư mục", self.reveal_selected), ("Mở video", self.open_selected),
                              ("Sao chép đường dẫn", self.copy_path), ("Thử lại", self.retry_selected),
                              ("Xoá khỏi lịch sử", self.delete_selected)):
            self.menu.add_command(label=text, command=command)
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()

    def close(self):
        self.app.history_window = None
        self.destroy()

    def refresh(self):
        keep = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for i in reversed(range(len(self.app.history))):
            e = self.app.history[i]
            srcs, outs = e["srcs"], e["outs"]
            files = srcs[0] if len(srcs) == 1 else f"{len(srcs)} file"
            if outs:
                files += " → " + (Path(outs[0]).name if len(outs) == 1 else f"{len(outs)} file")
            result = {"ok": size_text(e["size_in"], e["size_out"]), "err": "Lỗi", "cancel": "Đã huỷ"}[e["status"]]
            tags = ("err",) if e["status"] == "err" else (
                ("missing",) if outs and not Path(outs[0]).exists() else ())
            self.tree.insert("", "end", iid=str(i), tags=tags, values=(
                self.ICONS[e["status"]], datetime.fromtimestamp(e["t"]).strftime("%d/%m %H:%M"), e["kind"],
                files, result, f"{e['engine']} · {fmt_time(round(e['secs']))}" if e["engine"] else
                fmt_time(round(e["secs"]))))
        self.tree.selection_set([i for i in keep if i in self.tree.get_children()])
        self.show_info()

    def entry(self):
        sel = self.tree.selection()
        return self.app.history[int(sel[0])] if sel else None

    def show_info(self):
        e = self.entry()
        if e is None:
            return
        if e["status"] == "ok" and e["outs"]:
            gone = "" if Path(e["outs"][0]).exists() else "  (file đã bị di chuyển hoặc xoá)"
            self.info.set(e["outs"][0] + gone)
        else:
            self.info.set(e["detail"] or "Đã huỷ.")

    def popup(self, event):
        row = self.tree.identify_row(event.y)
        if row:
            self.tree.selection_set([row])
            self.menu.tk_popup(event.x_root, event.y_root)

    def reveal_selected(self):
        e = self.entry()
        if e is None:
            return
        if e["outs"]:
            reveal(e["outs"][0])
        elif e["detail"]:
            messagebox.showerror("Chi tiết lỗi", e["detail"], parent=self)

    def open_selected(self):
        e = self.entry()
        if e and e["outs"] and Path(e["outs"][0]).exists() and os.name == "nt":
            os.startfile(e["outs"][0])
        elif e:
            messagebox.showinfo("Mở video", "Không có file để mở (đã bị di chuyển, xoá hoặc chưa xuất được).",
                                parent=self)

    def copy_path(self):
        e = self.entry()
        if e and e["outs"]:
            self.clipboard_clear()
            self.clipboard_append("\n".join(e["outs"]))

    def retry_selected(self):
        e = self.entry()
        if e is None:
            return
        if e["status"] != "err" or not e.get("retry"):
            messagebox.showinfo("Thử lại", "Chỉ thử lại được các mục lỗi xảy ra trong lần mở app này.",
                                parent=self)
            return
        self.app.retry(e)

    def delete_selected(self):
        e = self.entry()
        if e is not None:
            self.app.history.remove(e)
            self.app.history_changed()

    def clear_done(self):
        self.app.history[:] = [e for e in self.app.history if e["status"] == "err"]
        self.app.history_changed()

    def clear_all(self):
        if self.app.history and messagebox.askyesno("Xoá lịch sử", "Xoá toàn bộ lịch sử?", parent=self):
            self.app.history.clear()
            self.app.history_changed()


class HistoryMixin:
    """Phần lịch sử xuất file của cửa sổ chính."""

    def add_history(self, entry):
        self.history.append(entry)
        del self.history[:-HISTORY_MAX]  # đầy thì bỏ mục cũ nhất
        self.history_changed()

    def history_changed(self):
        save_history(self.history)
        if self.history_window is not None:
            self.history_window.refresh()

    def show_history(self):
        if self.history_window is not None:
            self.history_window.lift()
            return
        self.history_window = HistoryWindow(self)

    def retry(self, entry):
        tab, files, opt = entry["retry"]
        if str(self.go.cget("state")) == "disabled":
            messagebox.showinfo("Đang bận", "Hãy đợi việc đang chạy xong rồi thử lại.")
            return
        files = [f for f in files if f.exists()]
        if not files:
            messagebox.showinfo("Thử lại", "File gốc không còn nên không thử lại được.")
            return
        self.active, self.cancelled = tab, False
        self.go.config(state="disabled")
        threading.Thread(target=self.work, args=(files, opt), daemon=True).start()
