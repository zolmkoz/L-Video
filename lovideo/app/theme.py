"""Giao diện tối của cửa sổ chính."""

from tkinter import font
from tkinter import ttk

from lovideo.ui.style import ACCENT, BG, HOVER, LINE, MUTED, ON_ACCENT, PANEL, RAISED, TEXT, UI_FONT


class ThemeMixin:
    """Dựng và đổi giao diện ."""

    def theme(self):
        """Giao diện phẳng, tối, một màu nhấn xanh."""
        root = self.root
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
            font.nametofont(name).configure(family=UI_FONT, size=10)
        style = ttk.Style()
        style.theme_use("clam")
        root.configure(background=BG)
        style.configure(".", background=BG, foreground=TEXT, bordercolor=LINE, troughcolor=LINE,
                        lightcolor=BG, darkcolor=BG)
        for name in ("TFrame", "TLabel", "TCheckbutton", "TRadiobutton", "TLabelframe"):
            style.configure(name, background=BG)
        style.configure("TLabelframe", bordercolor=LINE)
        style.configure("TLabelframe.Label", background=BG, foreground=MUTED,
                        font=(UI_FONT, 9, "bold"))
        style.configure("Hint.TLabel", foreground=MUTED)
        style.configure("Side.TFrame", background=PANEL)
        style.configure("Group.TLabel", background=PANEL, foreground=MUTED,
                        font=(UI_FONT, 8, "bold"))
        style.configure("Foot.TLabel", background=PANEL, foreground=MUTED, font=(UI_FONT, 8))
        style.configure("Side.Toolbutton", background=PANEL, foreground=TEXT, anchor="w",
                        padding=(12, 5), borderwidth=0, relief="flat", font=(UI_FONT, 10))
        style.map("Side.Toolbutton", background=[("selected", RAISED), ("active", RAISED)],
                  foreground=[("selected", ACCENT)])
        for name in ("TButton", "TMenubutton"):
            style.configure(name, background=RAISED, foreground=TEXT, padding=(10, 4),
                            relief="flat", borderwidth=1, bordercolor=RAISED, lightcolor=RAISED, darkcolor=RAISED, arrowcolor=MUTED)
            style.map(name, background=[("active", HOVER), ("disabled", BG)],
                      foreground=[("disabled", "#5a5a60")])
        style.configure("Go.TButton", background=ACCENT, foreground=ON_ACCENT, bordercolor=ACCENT,
                        font=(UI_FONT, 11, "bold"), padding=(26, 8))
        style.map("Go.TButton", background=[("disabled", "#1c5c5e"), ("active", "#7af3f5")],
                  foreground=[("disabled", MUTED)], bordercolor=[("disabled", "#1c5c5e")])
        style.configure("TCombobox", padding=3, fieldbackground=PANEL, arrowcolor=MUTED)
        style.map("TCombobox", fieldbackground=[("disabled", BG)],
                  foreground=[("disabled", "#5a5a60")])
        style.configure("TEntry", padding=4, fieldbackground=PANEL)
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL,
                        rowheight=int(26 * max(1.0, root.winfo_fpixels("1i") / 96)))
        style.map("Treeview", background=[("selected", "#0e4f52")],
                  foreground=[("selected", TEXT)])
        style.configure("Treeview.Heading", background=RAISED, foreground=MUTED, relief="flat",
                        font=(UI_FONT, 9, "bold"), padding=(6, 4))
        style.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=RAISED,
                        bordercolor=BG, lightcolor=ACCENT, darkcolor=ACCENT, thickness=8)
        style.configure("TEntry", foreground=TEXT, insertcolor=TEXT, bordercolor=LINE, lightcolor=RAISED, darkcolor=RAISED)
        style.configure("TCombobox", background=RAISED, foreground=TEXT, bordercolor=LINE, lightcolor=RAISED, darkcolor=RAISED)
        style.map("TCombobox", foreground=[("disabled", MUTED), ("readonly", TEXT)])
        for name in ("TCheckbutton", "TRadiobutton"):
            style.configure(name, indicatorbackground=RAISED, indicatorforeground=ACCENT)
            style.map(name, background=[("active", BG)], indicatorbackground=[("selected", RAISED)])
        for name in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
            style.configure(name, background=HOVER, troughcolor=BG, bordercolor=BG, lightcolor=HOVER, darkcolor=HOVER, arrowcolor=MUTED)
        style.configure("Treeview", foreground=TEXT, bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL)
        for name in ("Menu", "Listbox", "TCombobox*Listbox", "Text", "Entry"):
            root.option_add(f"*{name}.background", RAISED)
            root.option_add(f"*{name}.foreground", TEXT)
        for name in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
            style.map(name, background=[("disabled", PANEL), ("active", HOVER)], arrowcolor=[("disabled", PANEL)])
        root.option_add("*Toplevel.background", BG)
        root.option_add("*Canvas.background", PANEL)
