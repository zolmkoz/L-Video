"""Bo góc cho nút và khung: đè bốn mảnh góc nhỏ lên widget, tự đổi màu theo nền."""

import sys
import tkinter as tk
from tkinter import ttk

BUTTONS = (tk.Button, tk.Menubutton, ttk.Button, ttk.Radiobutton, ttk.Menubutton)
CORNERS = (("nw", 0, 0), ("ne", 1, 0), ("sw", 0, 1), ("se", 1, 1))


def install(root):
    style, cache = ttk.Style(root), {}
    r = max(5, int(root.winfo_fpixels("1i") / 18))

    def color(w):
        try:
            return str(w.cget("bg"))
        except tk.TclError:
            name = str(w.cget("style")) or w.winfo_class()
            state = w.state() if isinstance(w, ttk.Widget) else ()
            return str(style.lookup(name, "background", state) or style.lookup(".", "background"))

    def corner(out, inside, name):
        key = (out, inside, name)
        if key not in cache:
            a, b = ([v / 257 for v in root.winfo_rgb(c)] for c in (out, inside))
            rows = []
            for y in range(r):
                row = []
                for x in range(r):
                    dx = r - x - 0.5 if "w" in name else x + 0.5
                    dy = r - y - 0.5 if "n" in name else y + 0.5
                    t = min(max(r + 0.5 - (dx * dx + dy * dy) ** 0.5, 0), 1)  # khử răng cưa
                    row.append("#%02x%02x%02x" % tuple(int(p + (q - p) * t) for p, q in zip(a, b)))
                rows.append("{" + " ".join(row) + "}")
            cache[key] = tk.PhotoImage(master=root, width=r, height=r)
            cache[key].put(" ".join(rows))
        return cache[key]

    def paint(w):
        try:
            colors = (color(w.master), color(w))
            if isinstance(w, tk.Button) and str(w.cget("image")) and not w.cget("text"):
                w.config(padx=9, pady=7)  # nút chỉ có icon: chừa chỗ cho góc bo, không lẹm icon
            if not hasattr(w, "_corners"):
                w._corners, w._colors = [], None
                for name, x, y in CORNERS:
                    piece = tk.Label(w, bd=0, padx=0, pady=0, highlightthickness=0)
                    piece.place(relx=x, rely=y, anchor=name, bordermode="outside")
                    if isinstance(w, BUTTONS) and not isinstance(w, (tk.Menubutton, ttk.Menubutton)):
                        piece.bind("<ButtonRelease-1>", lambda e, w=w: w.invoke())
                    w._corners.append((name, piece))
                for event in ("<Enter>", "<Leave>"):
                    w.bind(event, lambda e, w=w: w.after(1, paint, w), add="+")
            if colors != w._colors and colors[0] and colors[1]:
                w._colors = colors
                for name, piece in w._corners:
                    piece.config(image=corner(*colors, name))
            for _, piece in w._corners:
                piece.lift()
        except tk.TclError:
            pass

    def dark_title(win):
        if sys.platform == "win32" and not getattr(win, "_dark", False):
            win._dark = True
            import ctypes
            value = ctypes.c_int(1)
            hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), 4)

    def walk(w):
        for child in w.winfo_children():
            if isinstance(child, BUTTONS) or getattr(child, "rounded", False):
                paint(child)
            if isinstance(child, tk.Toplevel) and not child.overrideredirect():
                dark_title(child)
            walk(child)

    def tick():
        dark_title(root)
        walk(root)
        root.after(250, tick)

    tick()
