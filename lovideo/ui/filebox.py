"""Danh sách file dùng chung cho mọi chức năng: tick chọn, thêm, sắp xếp, kéo thả, trạng thái."""

import tkinter as tk
from pathlib import Path
from tkinter import filedialog
from tkinter import messagebox
from tkinter import ttk

from lovideo import optional
from lovideo.choices import MEDIA_EXT
from lovideo.ffmpeg.shottime import shot_time
from lovideo.ui.style import UI_FONT
from lovideo.util import natural_key, reveal


class FileBox(ttk.Frame):
    """Danh sách file dùng chung cho mọi chức năng. Tick ☑ những file cần xử lý."""

    def __init__(self, app, parent):
        super().__init__(parent)
        self.app = app
        self.files, self.checked = [], set()
        self.info, self.state = {}, {}  # theo đường dẫn file
        self.outputs, self.errors = {}, {}  # file xuất ra / lý do lỗi, để bấm vào cột Trạng thái
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 6))
        ttk.Button(bar, text="+ Thêm file…", command=self.add).pack(side="left", padx=(0, 6))
        ttk.Button(bar, text="Thêm thư mục…", command=self.add_folder).pack(side="left", padx=(0, 6))
        self.menu_button(bar, "Xoá ▾", [("Xoá dòng đang chọn", self.remove),
                                         ("Xoá các file đã tick", self.remove_checked),
                                         ("Xoá hết", self.clear)])
        for text, step in (("▲", -1), ("▼", 1)):
            ttk.Button(bar, text=text, width=3, command=lambda s=step: self.move(s)).pack(
                side="left", padx=(0, 6))
        self.menu_button(bar, "Sắp xếp ▾", [("Theo tên (1, 2, 10…)", lambda: self.sort("name")),
                                             ("Theo giờ quay (đọc từ tên file)",
                                              lambda: self.sort("time"))])
        self.menu_button(bar, "Tick ▾", [("Tick tất cả", lambda: self.tick("all")),
                                          ("Bỏ tick tất cả", lambda: self.tick("none")),
                                          ("Đảo tick", lambda: self.tick("flip"))])
        self.count = tk.StringVar()
        ttk.Label(bar, textvariable=self.count, style="Hint.TLabel").pack(side="right")
        box = ttk.Frame(self)
        box.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(box, columns=("ok", "name", "info", "state"), show="headings",
                                 height=4 if self.winfo_screenheight() < 800 else 6)
        self.tree.heading("ok", text="☑", command=self.tick_all_or_none)
        self.tree.column("ok", width=34, stretch=False, anchor="center")
        for col, text, width, stretch in (("name", "Tên file", 230, True),
                                          ("info", "Thông tin", 300, True),
                                          ("state", "Trạng thái", 120, False)):
            self.tree.heading(col, text=text, anchor="w")
            self.tree.column(col, width=width, stretch=stretch, anchor="w")
        scroll = ttk.Scrollbar(box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<Button-1>", self.click)
        self.tree.bind("<space>", self.space)
        self.empty = tk.Label(  # dòng hướng dẫn khi danh sách còn trống
            self.tree, bg="#1a1a1d", fg="#8b8b92", justify="center", cursor="hand2",
            font=(UI_FONT, 11), text=("Kéo thả video vào đây (dùng chung cho mọi chức năng)\n"
                                       "hoặc bấm “+ Thêm file…”" if optional.TkinterDnD
                                       else "Bấm “+ Thêm file…” để chọn file"))
        self.empty.bind("<Button-1>", lambda e: self.add())
        for widget in (self.tree, self.empty):
            if hasattr(widget, "drop_target_register") and optional.TkinterDnD:
                try:
                    widget.drop_target_register(optional.DND_FILES)
                    widget.dnd_bind("<<Drop>>", self.drop)
                except tk.TclError:
                    pass
        self.refresh()

    def menu_button(self, bar, text, items):
        button = ttk.Menubutton(bar, text=text)
        menu = tk.Menu(button, tearoff=False)
        for label, command in items:
            menu.add_command(label=label, command=command)
        button["menu"] = menu
        button.pack(side="left", padx=(0, 6))

    def checked_files(self):
        return [f for f in self.files if f in self.checked]

    def picked(self):
        return sorted(int(i) for i in self.tree.selection())

    def current(self):
        """File để xem trước: dòng đang chọn, nếu không thì file tick đầu tiên."""
        sel = self.picked()
        if sel:
            return self.files[sel[0]]
        ticked = self.checked_files()
        return ticked[0] if ticked else (self.files[0] if self.files else None)

    def box_text(self, f):
        return "☑" if f in self.checked else "☐"

    def update_count(self):
        n = len(self.checked_files())
        self.count.set(f"Đã tick {n}/{len(self.files)} file" if self.files else "")

    def click(self, event):
        if self.tree.identify_region(event.x, event.y) != "cell":
            return
        col, row = self.tree.identify_column(event.x), self.tree.identify_row(event.y)
        if not row:
            return
        if col == "#1":
            self.toggle(int(row))
            return "break"
        if col == "#4":  # Xong ✓ -> nhảy tới file đã xuất; Lỗi ✗ -> xem chi tiết
            f = self.files[int(row)]
            text = self.state.get(f, "")
            if text.startswith("Xong") and f in self.outputs:
                reveal(self.outputs[f])
            elif text.startswith("Lỗi") and f in self.errors:
                messagebox.showerror("Chi tiết lỗi", self.errors[f])

    def space(self, _event):
        for i in self.picked():
            self.toggle(i)
        return "break"

    def toggle(self, i):
        self.checked.symmetric_difference_update({self.files[i]})
        self.redraw_ticks()

    def tick(self, how):
        everyone = set(self.files)
        self.checked = everyone if how == "all" else set() if how == "none" else everyone - self.checked
        self.redraw_ticks()

    def tick_all_or_none(self):
        self.tick("none" if self.files and len(self.checked_files()) == len(self.files) else "all")

    def redraw_ticks(self):
        for i, f in enumerate(self.files):
            self.tree.set(str(i), "ok", self.box_text(f))
        self.update_count()

    def refresh(self, select=None):
        self._refresh(select)
        self.update_count()
        if self.files:
            self.empty.place_forget()
        else:
            self.empty.place(relx=0.5, rely=0.55, anchor="center")

    def _refresh(self, select=None):
        keep = self.picked() if select is None else select
        self.tree.delete(*self.tree.get_children())
        for i, f in enumerate(self.files):
            self.tree.insert("", "end", iid=str(i), values=(
                self.box_text(f), f"{i + 1}. {f.name}", self.info.get(f, ""), self.state.get(f, "")))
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

    def add_folder(self):
        folder = filedialog.askdirectory(title="Chọn thư mục chứa video")
        if folder:
            found = [p for p in Path(folder).iterdir() if p.suffix.lower() in MEDIA_EXT]
            self.add_files(sorted(found, key=natural_key))

    def sort(self, how):
        self.files.sort(key=natural_key if how == "name" else lambda p: (shot_time(p), natural_key(p)))
        self.refresh(select=[])

    def drop(self, event):
        self.add_files(Path(f) for f in self.tk.splitlist(event.data))

    def add_files(self, paths):
        new = [p for p in paths if p.is_file()]
        fresh = [p for p in dict.fromkeys(new) if p not in self.info]
        for p in fresh:
            self.info[p] = "Đang đọc…"
        self.checked.update(new)  # file mới thêm mặc định được tick
        self.files += new
        self.refresh()
        if fresh:
            self.app.read_info(self, fresh)

    def remove(self):
        for i in reversed(self.picked()):
            del self.files[i]
        self.checked &= set(self.files)
        self.refresh(select=[])

    def remove_checked(self):
        self.files = [f for f in self.files if f not in self.checked]
        self.checked.clear()
        self.refresh(select=[])

    def clear(self):
        self.files.clear()
        self.checked.clear()
        self.refresh(select=[])

    def move(self, step):
        picked = self.picked()
        if not picked or (step < 0 and picked[0] == 0) \
                or (step > 0 and picked[-1] == len(self.files) - 1):
            return
        for i in (picked if step < 0 else reversed(picked)):
            self.files[i], self.files[i + step] = self.files[i + step], self.files[i]
        self.refresh(select=[i + step for i in picked])
