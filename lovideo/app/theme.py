"""Giao diện hiện đại / cổ điển của cửa sổ chính."""

import os
import subprocess
import sys
from tkinter import font
from tkinter import messagebox
from tkinter import ttk

from lovideo.paths import ENTRY
from lovideo.ui.style import ACCENT, BG, LINE, MUTED, TEXT, UI_FONT


class ThemeMixin:
    """Dựng và đổi giao diện (hiện đại / cổ điển)."""

    def theme_classic(self):
        """Giao diện cổ điển: màu hệ thống Windows, chữ to hơn một chút."""
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
            font.nametofont(name).configure(family=UI_FONT, size=11)
        style = ttk.Style()
        for name in ("vista", "xpnative", "default"):
            if name in style.theme_names():
                style.theme_use(name)
                break
        style.configure("Hint.TLabel", foreground=MUTED)
        style.configure("Foot.TLabel", foreground=MUTED)
        style.configure("Go.TButton", font=(UI_FONT, 12, "bold"), padding=(18, 6))
        style.configure("Treeview", rowheight=int(26 * max(1.0, self.root.winfo_fpixels("1i") / 96)))
        style.configure("Treeview.Heading", font=(UI_FONT, 10, "bold"))
        style.configure("TNotebook.Tab", padding=(6, 4))

    def set_ui(self, ui):
        """Lưu kiểu giao diện; áp dụng sau khi khởi động lại app."""
        self.ui = ui
        self.save()
        if ui == self.built_ui:
            return
        if messagebox.askyesno("Giao diện", "Đổi giao diện cần khởi động lại app. Khởi động lại ngay?\n"
                               "(Việc đang chạy sẽ bị huỷ; danh sách file được mở lại.)"):
            self.restart()
        else:
            messagebox.showinfo("Giao diện", "Giao diện mới sẽ áp dụng ở lần mở app sau.")

    def restart(self):
        files = [str(f) for f in self.box.files[:100]]
        frozen = getattr(sys, "frozen", False)
        cmd = [sys.executable] + ([] if frozen else [str(ENTRY)]) + files
        try:
            subprocess.Popen(cmd, env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"),
                             close_fds=True)
        except OSError as e:
            messagebox.showerror("Giao diện", f"Không tự mở lại được ({e}). Hãy đóng và mở lại app.")
            return
        self.close()

    def theme(self):
        """Giao diện phẳng, sáng, một màu nhấn xanh (hoặc cổ điển nếu người dùng chọn)."""
        if self.ui == "classic":
            self.theme_classic()
            return
        root = self.root
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
            font.nametofont(name).configure(family=UI_FONT, size=10)
        style = ttk.Style()
        style.theme_use("clam")
        root.configure(background=BG)
        style.configure(".", background=BG, foreground=TEXT, bordercolor=LINE, troughcolor=LINE)
        for name in ("TFrame", "TLabel", "TCheckbutton", "TRadiobutton", "TLabelframe"):
            style.configure(name, background=BG)
        style.configure("TLabelframe", bordercolor=LINE)
        style.configure("TLabelframe.Label", background=BG, foreground=MUTED,
                        font=(UI_FONT, 9, "bold"))
        style.configure("Hint.TLabel", foreground=MUTED)
        style.configure("Side.TFrame", background="white")
        style.configure("Group.TLabel", background="white", foreground=MUTED,
                        font=(UI_FONT, 8, "bold"))
        style.configure("Foot.TLabel", background="white", foreground=MUTED, font=(UI_FONT, 8))
        style.configure("Side.Toolbutton", background="white", foreground=TEXT, anchor="w",
                        padding=(12, 5), borderwidth=0, relief="flat", font=(UI_FONT, 10))
        style.map("Side.Toolbutton", background=[("selected", "#e8f0fe"), ("active", "#f3f4f6")],
                  foreground=[("selected", ACCENT)])
        for name in ("TButton", "TMenubutton"):
            style.configure(name, background="#e5e7eb", foreground=TEXT, padding=(10, 4),
                            relief="flat", borderwidth=1, bordercolor=LINE, arrowcolor=MUTED)
            style.map(name, background=[("active", "#d1d5db"), ("disabled", BG)],
                      foreground=[("disabled", "#9ca3af")])
        style.configure("Go.TButton", background=ACCENT, foreground="white", bordercolor=ACCENT,
                        font=(UI_FONT, 11, "bold"), padding=(26, 8))
        style.map("Go.TButton", background=[("disabled", "#93c5fd"), ("active", "#1d4ed8")],
                  foreground=[("disabled", "white")], bordercolor=[("disabled", "#93c5fd")])
        style.configure("TCombobox", padding=3, fieldbackground="white", arrowcolor=MUTED)
        style.map("TCombobox", fieldbackground=[("disabled", BG)],
                  foreground=[("disabled", "#9ca3af")])
        style.configure("TEntry", padding=4, fieldbackground="white")
        style.configure("Treeview", background="white", fieldbackground="white",
                        rowheight=int(26 * max(1.0, root.winfo_fpixels("1i") / 96)))
        style.map("Treeview", background=[("selected", "#dbeafe")],
                  foreground=[("selected", TEXT)])
        style.configure("Treeview.Heading", background="#eef0f3", foreground=MUTED, relief="flat",
                        font=(UI_FONT, 9, "bold"), padding=(6, 4))
        style.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor="#e5e7eb",
                        bordercolor=BG, lightcolor=ACCENT, darkcolor=ACCENT, thickness=8)
