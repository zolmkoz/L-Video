"""Widget phẳng kiểu CapCut: nút, ô chọn thả xuống, thanh trượt, thanh cuộn."""

import tkinter as tk

from lovideo.timeline.constants import ACCENT, ACCENT_D, EDGE, FONT, FONT_B, HOVER, PANEL2, TEXT


def flat_button(parent, text, command, accent=False, padx=10, pady=4):
    """Nút phẳng, đổi màu khi rê chuột; accent=True là nút chính màu xanh ngọc."""
    base, fg = (ACCENT, "#00181a") if accent else (PANEL2, TEXT)
    over = "#7af3f5" if accent else HOVER
    button = tk.Button(parent, text=text, command=command, bg=base, fg=fg, activebackground=over,
                       activeforeground=fg, disabledforeground="#5a5a5a", relief="flat", bd=0,
                       highlightthickness=0, padx=padx, pady=pady, cursor="hand2",
                       font=FONT_B if accent else FONT)
    button.bind("<Enter>", lambda e: button.config(bg=over) if str(button["state"]) == "normal" else None)
    button.bind("<Leave>", lambda e: button.config(bg=base))
    return button


class Choice:
    """Ô chọn dạng danh sách thả xuống, phẳng (thay Combobox để hợp giao diện tối)."""

    def __init__(self, parent, values, command=None, width=16):
        self.values, self.command = list(values), command
        self.var = tk.StringVar(value=self.values[0])
        self.widget = tk.Menubutton(parent, bg=PANEL2, fg=TEXT, activebackground=HOVER,
                                    activeforeground=TEXT, disabledforeground="#5a5a5a", relief="flat",
                                    bd=0, highlightthickness=1, highlightbackground=EDGE,
                                    highlightcolor=ACCENT, anchor="w", padx=8, pady=3, font=FONT,
                                    width=width, cursor="hand2")
        menu = tk.Menu(self.widget, tearoff=0, bg=PANEL2, fg=TEXT, activebackground=ACCENT_D,
                       activeforeground="white", bd=0, relief="flat", font=FONT)
        self.menu = menu
        self.set_values(self.values)
        self.widget.config(menu=menu)
        self.var.trace_add("write", lambda *a: self.show())
        self.show()

    def set_values(self, values):
        """Thay danh sách lựa chọn trong menu."""
        self.values = list(values)
        self.menu.delete(0, "end")
        for value in self.values:
            self.menu.add_command(label=value, command=lambda v=value: self.pick(v))

    def show(self):
        self.widget.config(text=f"{self.var.get()}  ▾")

    def get(self):
        return self.var.get()

    def set(self, value):
        self.var.set(value)

    def pick(self, value):
        self.var.set(value)
        if self.command:
            self.command()

    def grid(self, **kw):
        self.widget.grid(**kw)

    def pack(self, **kw):
        self.widget.pack(**kw)

    def config(self, **kw):
        self.widget.config(**kw)


class Slider(tk.Canvas):
    """Thanh trượt phẳng. command(giá trị) được gọi khi kéo; set() không gọi command."""

    PAD = 8

    def __init__(self, parent, lo, hi, command=None, width=100, height=18):
        super().__init__(parent, width=width, height=height, bg=parent["bg"], highlightthickness=0,
                         cursor="hand2")
        self.lo, self.hi, self.command, self.value = lo, hi, command, lo
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<ButtonPress-1>", self.drag)
        self.bind("<B1-Motion>", self.drag)
        self.draw()

    def get(self):
        return self.value

    def set(self, value):
        self.value = min(max(value, self.lo), self.hi)
        self.draw()

    def draw(self):
        self.delete("all")
        w, h = max(self.winfo_width(), 30), max(self.winfo_height(), 10)
        x = self.PAD + (self.value - self.lo) / ((self.hi - self.lo) or 1) * (w - 2 * self.PAD)
        self.create_line(self.PAD, h / 2, w - self.PAD, h / 2, fill=EDGE, width=3)
        self.create_line(self.PAD, h / 2, x, h / 2, fill=ACCENT, width=3)
        self.create_oval(x - 6, h / 2 - 6, x + 6, h / 2 + 6, fill="white", outline="")

    def drag(self, e):
        w = max(self.winfo_width(), 30)
        frac = min(max((e.x - self.PAD) / ((w - 2 * self.PAD) or 1), 0.0), 1.0)
        self.value = self.lo + frac * (self.hi - self.lo)
        self.draw()
        if self.command:
            self.command(self.value)


class DarkScroll(tk.Canvas):
    """Thanh cuộn ngang mảnh. command nhận ('moveto', phần) giống xview của Canvas."""

    def __init__(self, parent, command, height=12):
        super().__init__(parent, height=height, bg=PANEL2, highlightthickness=0, cursor="hand2")
        self.command, self.first, self.last, self.grab = command, 0.0, 1.0, 0
        self.bind("<Configure>", lambda e: self.draw())
        self.bind("<ButtonPress-1>", self.press)
        self.bind("<B1-Motion>", self.move)

    def set(self, first, last):
        self.first, self.last = float(first), float(last)
        self.draw()

    def thumb(self):
        w = max(self.winfo_width(), 1)
        x0 = self.first * w
        return x0, max(self.last * w, x0 + 24)

    def draw(self):
        self.delete("all")
        x0, x1 = self.thumb()
        h = int(self["height"])
        self.create_rectangle(x0, 2, x1, h - 2, fill="#4d4d4d", outline="")

    def press(self, e):
        x0, x1 = self.thumb()
        self.grab = e.x - x0 if x0 <= e.x <= x1 else (x1 - x0) / 2
        self.move(e)

    def move(self, e):
        w = max(self.winfo_width(), 1)
        span = self.last - self.first
        self.command("moveto", min(max((e.x - self.grab) / w, 0.0), max(1.0 - span, 0.0)))
