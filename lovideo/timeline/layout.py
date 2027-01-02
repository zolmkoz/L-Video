"""Bố cục giao diện của cửa sổ chỉnh sửa: thanh trên, khung xem trước, bảng thông tin và timeline."""

import tkinter as tk

from lovideo.timeline.motion import LEVELS
from lovideo.timeline.constants import (PLAY_SPEEDS, 
    ACCENT, BG, CANVAS_BG, EDGE, FONT, FONT_B, FONT_BIG, MUTED, PANEL, PANEL2, TEXT,
)
from lovideo.timeline.model import OUT_SHAPES, OUT_SIDES
from lovideo.timeline.widgets import Choice, DarkScroll, Slider, flat_button


from lovideo.timeline.feedback import TIPS, add_tip


class LayoutMixin:
    """Dựng các widget của cửa sổ chỉnh sửa."""

    def build(self):
        """Bố cục: thanh trên cùng; giữa là khung xem trước rộng + bảng thông tin hẹp (kéo thanh chia
        để đổi); dưới là timeline với hàng công cụ. Dùng widget tk phẳng để có nền tối."""
        k = self.k
        self.configure(bg=BG)
        shell = tk.Frame(self, bg=BG)
        shell.pack(fill="both", expand=True)
        self.status = tk.StringVar(value="Thêm clip để bắt đầu: bấm ‘+ Thêm clip…’ hoặc ‘Thêm file đã tick’.")
        tk.Label(shell, textvariable=self.status, bg=BG, fg=MUTED, font=FONT, anchor="w", justify="left",
                 wraplength=int(1100 * k)).pack(side="bottom", fill="x", padx=10, pady=(3, 5))

        self.build_busy(shell)

        # ---- thanh trên cùng
        top = tk.Frame(shell, bg=PANEL, height=int(54 * k))
        top.pack(side="top", fill="x", padx=6, pady=(6, 0))
        top.rounded = True
        top.pack_propagate(False)
        for text, command in (("Tệp", self.toggle_media), ("Âm thanh", self.open_audio),
                              ("Chữ & logo", self.open_titles),
                              ("Nhận dạng AI", self.open_detect),
                              ("Cắt theo giờ", self.open_clock)):
            tab = flat_button(top, text, command, pady=2)
            tab.config(bg=PANEL)
            tab.icon_top = True
            tab.pack(side="left", padx=(8, 0), pady=3)
            if text == "Âm thanh":
                self.audio_btn = tab
        self.export_btn = flat_button(top, "Xuất…", self.open_export, accent=True, padx=20)
        self.export_btn.pack(side="right", padx=10, pady=6)
        self.props_btn = flat_button(top, "Ẩn bảng", self.toggle_props)
        self.props_btn.pack(side="right", pady=7)
        for text, command in (("Lưu dự án", self.save_project), ("Mở dự án", self.open_project)):
            button = flat_button(top, text, command)
            button.icon_only = True
        if text in TIPS:
            add_tip(button, TIPS[text])
            button.pack(side="right", padx=(0, 6), pady=7)

        # ---- vùng giữa: xem trước (rộng) | thông tin (hẹp); và timeline bên dưới
        self.vsplit = tk.PanedWindow(shell, orient="vertical", sashwidth=6, sashrelief="flat", bd=0,
                                     bg=BG, opaqueresize=True)
        self.vsplit.pack(padx=6, pady=6, fill="both", expand=True)
        self.hsplit = tk.PanedWindow(self.vsplit, orient="horizontal", sashwidth=6, sashrelief="flat",
                                     bd=0, bg=BG, opaqueresize=True)
        self.vsplit.add(self.hsplit, minsize=int(260 * k), stretch="always")
        player = tk.Frame(self.hsplit, bg=PANEL)
        props = self.props = tk.Frame(self.hsplit, bg=PANEL)
        self.media = self.build_media(self.hsplit)
        self.media.rounded = player.rounded = props.rounded = True
        self.hsplit.add(self.media, minsize=int(200 * k), width=int(200 * k), stretch="never")
        self.hsplit.add(player, minsize=int(420 * k), stretch="always")
        self.hsplit.add(props, minsize=int(220 * k), width=int(240 * k), stretch="never")

        # ---- khung xem trước + thanh điều khiển
        self.holder = tk.Frame(player, bg="black")
        self.holder.pack(fill="both", expand=True, padx=4, pady=(4, 0))
        self.view = tk.Canvas(self.holder, bg="black", highlightthickness=0)  # dự phòng: khung hình tĩnh
        self.view.place(x=0, y=0, relwidth=1, relheight=1)
        self.mpv_frame = None
        if self.use_mpv:  # mpv vẽ trực tiếp vào khung này
            self.mpv_frame = tk.Frame(self.holder, bg="black")
            self.mpv_frame.place(x=0, y=0, relwidth=1, relheight=1)
        self.holder.bind("<Configure>", self.on_view_resize)

        bar = self.bar = tk.Frame(player, bg=PANEL)
        bar.pack(fill="x", padx=12, pady=(4, 4))
        clock = tk.Frame(bar, bg=PANEL)
        clock.pack(side="left")
        self.clock_now = tk.Label(clock, text="0:00.0", bg=PANEL, fg=ACCENT, font=FONT_BIG)
        self.clock_now.pack(side="left")
        self.clock_total = tk.Label(clock, text=" / 0:00.0", bg=PANEL, fg=MUTED, font=FONT_BIG)
        self.clock_total.pack(side="left")
        right = tk.Frame(bar, bg=PANEL)
        right.pack(side="right")
        center = tk.Frame(bar, bg=PANEL)
        center.pack(side="left", expand=True)
        self.play_btn = self.speed = self.vol = None
        for text, step in (("|◀", None), ("◀ 0,1", -0.1)):
            self.icon_button(center, text, lambda s=step: self.nudge(s))
        if self.use_mpv:
            self.play_btn = flat_button(center, "▶ Phát", self.toggle_play, accent=True, padx=14)
            self.play_btn.config(width=9)
            self.play_btn.pack(side="left", padx=6)
        for text, step in (("0,1 ▶", 0.1), ("▶|", "end")):
            self.icon_button(center, text, lambda s=step: self.nudge(s))
        tk.Label(right, text="Đi tới", bg=PANEL, fg=MUTED, font=FONT).pack(side="left", padx=(0, 4))
        self.goto = tk.Entry(right, width=10, bg=PANEL2, fg=TEXT, insertbackground=TEXT, relief="flat",
                             highlightthickness=1, highlightbackground=EDGE, highlightcolor=ACCENT, font=FONT)
        self.goto.pack(side="left", padx=(0, 10), ipady=3)
        self.goto.bind("<Return>", self.goto_time)
        if self.use_mpv:
            tk.Label(right, text="Tốc độ", bg=PANEL, fg=MUTED, font=FONT).pack(side="left", padx=(0, 4))
            self.speed = Choice(right, PLAY_SPEEDS, command=self.apply_speed, width=6)
            self.speed.set("1x")
            self.speed.pack(side="left", padx=(0, 10))
            tk.Label(right, text="Âm lượng", bg=PANEL, fg=MUTED, font=FONT).pack(side="left", padx=(0, 2))
            self.vol = Slider(right, 0, 100, command=self.apply_volume, width=int(80 * k))
            self.vol.set(80)
            self.vol.pack(side="left")
        look = self.look = tk.Frame(player, bg=PANEL)  # ẩn sẵn, mở bằng nút 'Chỉnh hình'
        if self.use_mpv:
            self.look_btn = flat_button(right, "Chỉnh hình", self.toggle_look, padx=8)
            self.look_btn.pack(side="left", padx=(10, 0))
            self.boxes_btn = flat_button(right, "Khung AI", self.toggle_boxes, padx=8)
            self.boxes_btn.pack(side="left", padx=(6, 0))
        self.bright = self.gamma = self.zoom_label = None
        if self.use_mpv:
            for text, name in (("Độ sáng", "bright"), ("Gamma", "gamma")):
                tk.Label(look, text=text, bg=PANEL, fg=MUTED, font=FONT).pack(side="left", padx=(0, 2))
                slider = Slider(look, -100, 100, command=self.apply_look, width=int(100 * k))
                slider.set(0)
                slider.pack(side="left", padx=(0, 10))
                setattr(self, name, slider)
            tk.Checkbutton(look, text="Áp vào file xuất", variable=self.look_on_export, bg=PANEL, fg=MUTED,
                           selectcolor=PANEL2, activebackground=PANEL, activeforeground=TEXT, font=FONT,
                           bd=0, highlightthickness=0).pack(side="left")
            flat_button(look, "Đặt lại", self.reset_look, padx=8, pady=1).pack(side="right")
            flat_button(look, "＋", lambda: self.zoom_preview(1.25), padx=8, pady=1).pack(side="right", padx=(0, 6))
            self.zoom_label = tk.Label(look, text="100%", bg=PANEL, fg=TEXT, font=FONT, width=6)
            self.zoom_label.pack(side="right")
            flat_button(look, "－", lambda: self.zoom_preview(0.8), padx=8, pady=1).pack(side="right")
            tk.Label(look, text="Phóng to", bg=PANEL, fg=MUTED, font=FONT).pack(side="right", padx=(0, 4))
        tip = ("Xem trực tiếp chỉ hiện hình và tiếng của đường trên cùng; muốn xem đúng bản ghép, bấm ‘Dựng bản xem thử’."
               if self.use_mpv else
               "Mẹo: đặt libmpv-2.dll cạnh app để xem trước chạy trực tiếp có tiếng (xem README).")
        self.hint = tk.Label(player, text=tip, bg=PANEL, fg=MUTED, font=FONT, anchor="w", justify="left",
                             wraplength=int(760 * k))
        if not self.use_mpv:  # chỉ hiện khi cần hướng dẫn cài mpv
            self.hint.pack(fill="x", padx=12, pady=(0, 6))

        # ---- bảng thông tin (hẹp)
        def section(text):
            tk.Label(props, text=text, bg=PANEL, fg=MUTED, font=FONT_B, anchor="w").pack(
                fill="x", padx=12, pady=(12, 4))
        section("CLIP ĐANG CHỌN")
        self.info = tk.StringVar()
        tk.Label(props, textvariable=self.info, bg=PANEL, fg=TEXT, font=FONT, justify="left", anchor="nw",
                 wraplength=int(240 * k)).pack(fill="x", padx=12)
        section("XUẤT VIDEO")
        form = tk.Frame(props, bg=PANEL)
        form.pack(fill="x", padx=12)
        form.columnconfigure(1, weight=1)
        self.shape = self.field(form, "Khung ra", OUT_SHAPES, 0)
        self.side = self.field(form, "Độ phân giải", OUT_SIDES, 1)
        self.fit = self.field(form, "Lấp khung", self.tools.FIT_MODES, 2)
        self.fit.set(self.tools.FIT_MODES[1])
        self.proj = tk.StringVar()
        tk.Label(props, textvariable=self.proj, bg=PANEL, fg=MUTED, font=FONT, anchor="w",
                 wraplength=int(240 * k), justify="left").pack(fill="x", padx=12, pady=(6, 0))
        section("XEM THỬ")
        if self.use_mpv:
            self.play_one = flat_button(props, "▶ Phát clip chọn", self.play_selected)
            self.play_all = flat_button(props, "Dựng bản xem thử", lambda: self.play(False))
            first, second = self.play_one, self.play_all
        else:
            self.play_all = flat_button(props, "▶ Phát thử toàn bộ", lambda: self.play(False))
            self.play_one = flat_button(props, "▶ Phát clip chọn", lambda: self.play(True))
            first, second = self.play_all, self.play_one
        first.pack(fill="x", padx=12, pady=(0, 6))
        second.pack(fill="x", padx=12)

        # ---- timeline: hàng công cụ, thước + đường video, thanh cuộn
        low = self.low = tk.Frame(self.vsplit, bg=PANEL2)
        low.rounded = True
        self.vsplit.add(low, minsize=int(150 * k), height=int(315 * k), stretch="never")
        tools = tk.Frame(low, bg=PANEL2)
        tools.pack(fill="x", padx=8, pady=(6, 4))
        for text, command in (("Chia (S)", self.op_split), ("Cắt trái (Q)", lambda: self.op_trim("left")),
                              ("Cắt phải (W)", lambda: self.op_trim("right")), ("Xoá (Del)", self.op_delete)):
            self.icon_button(tools, text, command)
        tk.Frame(tools, bg=EDGE, width=1).pack(side="left", fill="y", padx=6, pady=4)
        for text, command in (("↶", self.op_undo), ("↷", self.op_redo)):
            button = flat_button(tools, text, command, padx=9)
            button.pack(side="left", padx=(0, 5))
            add_tip(button, TIPS[text])
        tk.Frame(tools, bg=EDGE, width=1).pack(side="left", fill="y", padx=6, pady=4)
        self.snap_btn = flat_button(tools, "Hít mép: Bật", self.toggle_snap)
        self.snap_btn.config(fg=ACCENT)
        add_tip(self.snap_btn, TIPS["snap"])
        self.snap_btn.pack(side="left", padx=(0, 5))
        self.icon_button(tools, "Ghim (M)", self.add_mark)
        self.icon_button(tools, "Danh sách mốc", self.open_marks)
        level = Choice(tools, list(LEVELS), width=10, command=lambda: self.scan_motion(level.get()))
        level.set("Dò động ▸")
        level.pack(side="left", padx=5)
        fit = flat_button(tools, "Vừa khít", self.zoom_fit)
        fit.pack(side="right")
        add_tip(fit, TIPS["fit"])
        flat_button(tools, "＋", lambda: self.zoom(1.5), padx=9).pack(side="right", padx=(4, 6))
        self.zoom_slider = Slider(tools, 0, 100, command=self.zoom_slider_moved, width=int(120 * k))
        self.zoom_slider.set(self.slider_of(self.pps))
        self.zoom_slider.pack(side="right")
        flat_button(tools, "－", lambda: self.zoom(1 / 1.5), padx=9).pack(side="right", padx=(6, 4))
        tk.Label(tools, text="Thu phóng", bg=PANEL2, fg=MUTED, font=FONT).pack(side="right", padx=(0, 4))

        body = tk.Frame(low, bg=PANEL2)
        body.pack(fill="both", expand=True, padx=8)
        gutter = tk.Frame(body, bg=PANEL2, width=int(78 * k))
        gutter.pack(side="left", fill="y")
        gutter.pack_propagate(False)
        self.eyes, self.lane_labels = {}, {}
        self.title_label = tk.Label(gutter, text="Chữ", bg=PANEL2, fg=MUTED, font=FONT)
        self.title_label.place(x=2, y=int(self.title_top(1) + 7 * k), anchor="w")
        for track in (2, 1, 0):
            y = int(self.track_top(track) + self.lane_h(track) * k / 2)
            if track:  # V2, V3: nút ẩn / hiện
                button = flat_button(gutter, f"V{track + 1} Hiện", lambda t=track: self.toggle_track(t), padx=3, pady=0)
                button.config(fg=ACCENT)
                button.place(x=0, y=y, anchor="w")
                self.eyes[track] = self.lane_labels[track] = button
            else:
                label = self.lane_labels[0] = tk.Label(gutter, text="V1 chính", bg=PANEL2, fg=MUTED, font=FONT)
                label.place(x=2, y=y, anchor="w")
        self.tl = tk.Canvas(body, bg=CANVAS_BG, highlightthickness=0, xscrollcommand=self.on_xscroll)
        self.tl.pack(side="left", fill="both", expand=True)
        self.hbar = DarkScroll(low, command=self.tl.xview)
        self.hbar.pack(fill="x", padx=(8 + int(78 * k), 8), pady=(2, 6))

        t = self.tl
        t.bind("<ButtonPress-1>", self.press)
        t.bind("<B1-Motion>", self.motion)
        t.bind("<ButtonRelease-1>", self.release)
        t.bind("<Motion>", self.hover)
        t.bind("<Configure>", lambda e: self.later_redraw())
        t.bind("<MouseWheel>", self.wheel)
        t.bind("<Button-4>", lambda e: self.wheel(e, 1))
        t.bind("<Button-5>", lambda e: self.wheel(e, -1))
        keys = ((("s", "S"), self.op_split), (("Delete", "BackSpace"), self.op_delete),
                (("q", "Q"), lambda: self.op_trim("left")), (("w", "W"), lambda: self.op_trim("right")),
                (("Home",), lambda: self.nudge(None)), (("End",), lambda: self.nudge("end")),
                (("plus", "equal"), lambda: self.zoom(1.5)), (("minus",), lambda: self.zoom(1 / 1.5)),
                (("space",), self.toggle_play), (("m", "M"), self.add_mark),
                (("i", "I"), self.range_in), (("o", "O"), self.range_out))
        for names, action in keys:
            for name in names:
                self.bind(f"<Key-{name}>", lambda e, a=action: self.hotkey(e, a))
        for seq, step in (("<Left>", -0.1), ("<Right>", 0.1), ("<Shift-Left>", -1), ("<Shift-Right>", 1),
                          ("<Control-Left>", -5), ("<Control-Right>", 5)):
            self.bind(seq, lambda e, s=step: self.hotkey(e, lambda: self.nudge(s)))
        self.bind("<Control-z>", lambda e: self.op_undo())
        self.bind("<Control-y>", lambda e: self.op_redo())
        self.bind("<Control-s>", lambda e: self.save_project())
        self.bind("<Control-g>", self.focus_goto)
        self.tl.bind("<Double-Button-1>", self.title_double)
        self.bind("<Control-MouseWheel>", self.preview_wheel)
        self.bind("<Control-Button-4>", lambda e: self.preview_wheel(e, 1))
        self.bind("<Control-Button-5>", lambda e: self.preview_wheel(e, -1))
        for widget in (self.holder, self.view, self.mpv_frame):
            if widget is not None:
                widget.bind("<ButtonPress-1>", self.pan_press)
                widget.bind("<B1-Motion>", self.pan_motion)

    def icon_button(self, parent, text, command):
        button = flat_button(parent, text, command, padx=7)
        button.icon_only = True
        button.pack(side="left", padx=2)

    def toggle_media(self):
        if str(self.media) in map(str, self.hsplit.panes()):
            self.hsplit.forget(self.media)
        else:
            self.hsplit.add(self.media, before=self.hsplit.panes()[0], minsize=int(200 * self.k),
                            width=int(200 * self.k), stretch="never")

    def field(self, parent, label, values, row):
        tk.Label(parent, text=label, bg=PANEL, fg=MUTED, font=FONT, anchor="w").grid(
            row=row, column=0, sticky="w", pady=3)
        box = Choice(parent, values, command=self.update_info, width=16)
        box.grid(row=row, column=1, sticky="we", padx=(8, 0), pady=3)
        return box
