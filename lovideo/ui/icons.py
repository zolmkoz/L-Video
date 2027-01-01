"""Gắn icon cho mọi nút và thanh chọn chức năng theo nhãn; nút chỉ có ký hiệu thì thêm chú thích khi rê chuột."""

import tkinter as tk
from tkinter import ttk

from lovideo.ui.icon_data import PNG, RULES, SYMBOL


def install(root):
    """Quét định kỳ để cửa sổ mở sau và nút đổi nhãn (Phát/Dừng, Ẩn/Hiện) cũng có đúng icon."""
    cache, seen = {}, {}
    size = 24 if root.winfo_fpixels("1i") >= 130 else 16

    def image(name, tone):
        key = f"{name}/{tone}/{size}"
        if key not in cache:
            cache[key] = tk.PhotoImage(master=root, data=PNG[key])
        return cache[key]

    def tone(widget, color):
        r, g, b = widget.winfo_rgb(color or "black")
        return "light" if r * 3 + g * 6 + b > 10 * 32768 else "dark"

    def read(w):
        value = w.cget("text")  # Windows có lúc trả về tuple cho chữ có khoảng trắng
        return " ".join(map(str, value)) if isinstance(value, tuple) else str(value)

    def decorate(w):
        text = read(w)
        if seen.get(str(w)) == text:
            return
        seen[str(w)] = text
        label = text.strip()
        if label in SYMBOL:
            name, tip = SYMBOL[label]
            label = ""
            add_tip(w, tip)
        elif label.startswith("◀ ") or label.endswith(" ▶"):
            name = "rewind" if label.startswith("◀") else "fast-forward"
            label = label.strip("◀▶ ")
        else:
            name = next((n for key, n in RULES if key in label.lower() + " "), None)
            label = label.lstrip("✂⚑▶❚■➕✔+ ")
        if not name:
            return
        if getattr(w, "icon_only", False) and label:
            if not getattr(w, "tipped", False):
                add_tip(w, label)
                w.tipped = True
            label = ""
        if isinstance(w, tk.Button):
            w.config(image=image(name, tone(w, str(w.cget("fg")))), width=0)
        else:
            style = str(w.cget("style")) or w.winfo_class()
            look = ttk.Style(root)
            normal = tone(w, str(look.lookup(style, "foreground")))
            picked = tone(w, str(look.lookup(style, "foreground", ["selected"])))
            w.config(image=(image(name, normal), "selected", image(name, picked)))
        w.config(text=f" {label}" if label else "", compound="top" if getattr(w, "icon_top", False) else "left")
        seen[str(w)] = read(w)

    def walk(w):
        for child in w.winfo_children():
            if getattr(child, "no_icons", False):
                continue
            if isinstance(child, (tk.Button, ttk.Button, ttk.Radiobutton, ttk.Menubutton)):
                try:
                    decorate(child)
                except tk.TclError:
                    pass
            walk(child)

    def tick():
        walk(root)
        root.after(250, tick)

    tick()


def add_tip(widget, text):
    box = []

    def show(_):
        tip = tk.Toplevel(widget)
        tip.overrideredirect(True)
        tip.geometry(f"+{widget.winfo_rootx()}+{widget.winfo_rooty() + widget.winfo_height() + 4}")
        tk.Label(tip, text=text, bg="#333333", fg="#e9e9e9", padx=8, pady=3).pack()
        box.append(tip)

    def hide(_):
        while box:
            box.pop().destroy()

    widget.bind("<Enter>", show, add="+")
    widget.bind("<Leave>", hide, add="+")
    widget.bind("<Destroy>", hide, add="+")
