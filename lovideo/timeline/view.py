"""Vẽ timeline, toạ độ, thu phóng, tua, nhảy tới giờ và thông tin clip."""

import math
import tkinter as tk

from lovideo.timeline.constants import (
    FONT_B,
    ACCENT, CLIP_BG, FONT, GRAINS, MAX_PPS, MIN_PPS, MUTED, RULER_BG, TEXT, TICK_STEPS, TRACK_BAND,
)
from lovideo.timeline.model import UPPER_TRACKS, canvas_size, fmt, parse_time


class ViewMixin:
    """Vẽ timeline và điều khiển thu phóng / tua / nhảy tới giờ."""

    def X(self, t):
        return self.PAD * self.k + t * self.pps

    def spans(self, track=0):
        """(x trái, x phải) của từng clip của một đường trên canvas."""
        pr = self.project
        return [(self.X(s), self.X(s + c.dur)) for s, c in zip(pr.lane_starts(track), pr.lane(track))]

    def lane_shown(self, track):
        """V1 luôn hiện; V2, V3 chỉ hiện khi có clip hoặc đang kéo video vào."""
        d = self.drag
        return bool(not track or self.project.lane(track) or self.file_drag
                    or (d and d["kind"] == "move" and d["moved"]))

    def lane_h(self, track):
        return self.TRACK if self.lane_shown(track) else 0

    def track_top(self, track):
        """Toạ độ y của mép trên một đường: V3 trên cùng, V1 dưới cùng. Đường ẩn không chiếm chỗ."""
        above = sum(self.TRACK + self.GAP for t in range(2, track, -1) if self.lane_shown(t))
        return (self.RULER + 6 + above) * self.k

    def track_at(self, y):
        """Đường ứng với toạ độ y (kẹp vào V1…V3)."""
        for track in (2, 1):
            if self.lane_shown(track) and y < self.track_top(track) + (self.TRACK + self.GAP / 2) * self.k:
                return track
        return 0

    def time_at(self, x):
        return (x - self.PAD * self.k) / self.pps

    def later_redraw(self):
        if self.pending_redraw is None:
            self.pending_redraw = self.after_idle(self.redraw)

    def on_xscroll(self, first, last):
        self.hbar.set(first, last)
        if abs(self.tl.canvasx(0) - self.drawn_lo) > 0.5:
            self.later_redraw()

    @staticmethod
    def tick_step(pps, k):
        for step in TICK_STEPS:
            if step * pps >= 70 * k:
                return step
        return TICK_STEPS[-1]

    def grain(self, tile_w):
        """Độ mịn (giây) của ô ảnh thu nhỏ ở mức thu phóng hiện tại, làm tròn tới số 'đẹp'."""
        for step in GRAINS:
            if step * self.pps >= tile_w:
                return step
        return GRAINS[-1]

    def redraw(self):
        self.pending_redraw = None
        if self.closing:
            return
        c, k, pr = self.tl, self.k, self.project
        self.refs = []
        vw, vh = max(c.winfo_width(), 200), max(c.winfo_height(), self.H)
        total = pr.total()
        width = max(vw, int(self.X(total) + 220 * k))
        c.delete("all")
        c.configure(scrollregion=(0, 0, width, vh))
        self.drawn_lo = c.canvasx(0)
        lo, hi = self.drawn_lo, c.canvasx(vw)
        ruler = self.RULER * k
        c.create_rectangle(lo, 0, hi, ruler, fill=RULER_BG, outline="")
        step = self.tick_step(self.pps, k)
        t = max(int(self.time_at(lo) / step) - 1, 0) * step
        while self.X(t) <= hi + 5:
            x = self.X(t)
            c.create_line(x, ruler * 0.45, x, ruler, fill=MUTED)
            label = fmt(t)[:-2] if step >= 1 else fmt(t)
            c.create_text(x + 4, ruler * 0.4, text=label, anchor="w", fill="#b9b9b9", font=FONT)
            t += step
        self.thumbs.begin_frame()
        if pr.empty:
            c.create_text((lo + hi) / 2, (ruler + vh) / 2, fill=TEXT, font=FONT_B,
                          text="Kéo video vào đây, hoặc bấm “Nhập” ở khung Tệp")
        for track in (0, *UPPER_TRACKS):
            top, track_h = self.track_top(track), self.lane_h(track) * k
            if not self.lane_shown(track):
                continue
            c.create_rectangle(lo, top - 1, hi, top + track_h + 1, fill=TRACK_BAND, outline="")
            for i, ((x0, x1), clip) in enumerate(zip(self.spans(track), pr.lane(track))):
                if x1 < lo - 2 or x0 > hi + 2:
                    continue
                self.draw_clip(i, clip, x0, x1, top, track_h, lo, hi)
                self.round_clip(x0, x1, top, track_h)
                if track in pr.hidden:  # đường ẩn: phủ mờ
                    c.create_rectangle(max(x0, lo - 4), top, min(x1, hi + 4), top + track_h,
                                       fill="black", outline="", stipple="gray75")
        self.thumbs.end_frame()
        d = self.drag
        if d and d["kind"] == "move" and d["moved"]:
            gx, top, w = d["gx"], self.track_top(d["to"]), d["x1"] - d["x0"]
            track_h = self.lane_h(d["to"]) * k
            c.create_line(gx, top - 3, gx, top + track_h + 3, fill=ACCENT, width=3)
            gl = gx if d["to"] else d["mx"] - d["grab"]  # V2, V3: bóng nằm đúng chỗ sẽ đặt
            c.create_rectangle(gl, top, gl + w, top + track_h, outline=ACCENT, width=2,
                               fill=ACCENT, stipple="gray25")
        self.sync_lanes()
        self.refresh_media()
        self.draw_title_lane(c)
        self.apply_titles()
        for at, _ in self.sorted_marks():  # cờ vàng: mốc sự việc
            if at is not None and lo - 8 <= self.X(at) <= hi + 8:
                mx = self.X(at)
                c.create_line(mx, ruler * 0.4, mx, vh, fill="#ffc107", dash=(3, 3))
                c.create_polygon(mx, ruler * 0.4, mx + 8 * k, ruler * 0.6, mx, ruler * 0.8, fill="#ffc107")
        if self.drag and self.snap_x is not None:
            c.create_line(self.snap_x, ruler, self.snap_x, vh, fill="#ff4fd8")
        self.draw_ranges(c, lo, hi)
        px = self.X(self.t)
        c.create_line(px, 0, px, vh, fill="white", width=2, tags="ph")
        c.create_polygon(px - 6 * k, 0, px + 6 * k, 0, px, 10 * k, fill="white", outline="", tags="ph")
        self.ph_x = px
        self.set_clock()

    def round_clip(self, x0, x1, y, h):
        """Bo góc clip bằng cách che bốn góc bằng màu nền của đường."""
        r = min(7 * self.k, (x1 - x0) / 2)
        for x, sx in ((x0, 1), (x1, -1)):
            for cy, sy in ((y, 1), (y + h, -1)):
                points = [x - sx, cy - sy, x + sx * r, cy - sy, x + sx * r * 0.45, cy + sy * r * 0.12,
                          x + sx * r * 0.12, cy + sy * r * 0.45, x - sx, cy + sy * r]
                self.tl.create_polygon(points, fill=TRACK_BAND, outline="")

    def sync_lanes(self):
        """Khi V2, V3 hiện / ẩn: xếp lại nhãn bên trái và co timeline vừa nội dung, V1 đứng yên trên màn hình."""
        sig = (self.lane_shown(1), self.lane_shown(2))
        if sig == self.lane_sig:
            return
        old, self.lane_sig = self.lane_sig, sig
        if old is not None and self.drag:  # đang kéo: khung vẽ cao thêm phía trên, dời toạ độ chuột theo
            shift = (sum(sig) - sum(old)) * (self.TRACK + self.GAP) * self.k
            for name in ("y", "py"):
                if name in self.drag:
                    self.drag[name] += shift
        k = self.k
        for track, widget in self.lane_labels.items():
            if self.lane_shown(track):
                widget.place(x=0 if track else 2, y=int(self.track_top(track) + self.TRACK * k / 2), anchor="w")
            else:
                widget.place_forget()
        self.title_label.place_configure(y=int(self.title_top(1) + 7 * k))
        self.after(80 if old is None else 1, self.fit_timeline)

    def fit_timeline(self):
        """Cho timeline cao vừa đủ, phần còn lại dành hết cho khung xem trước."""
        if self.closing:
            return
        self.update_idletasks()
        if self.tl.winfo_height() <= 1:  # cửa sổ chưa hiện xong
            self.after(80, self.fit_timeline)
            return
        chrome = self.low.winfo_height() - self.tl.winfo_height()
        need = int(chrome + self.title_top(0) + 18 * self.k)
        y = self.vsplit.winfo_height() - need - int(self.vsplit.cget("sashwidth"))
        self.vsplit.sash_place(0, 0, max(y, int(260 * self.k)))

    def toggle_look(self):
        if self.look.winfo_ismapped():
            self.look.pack_forget()
            self.look_btn.config(fg=TEXT)
        else:
            self.look.pack(fill="x", padx=12, pady=(2, 6), after=self.bar)
            self.look_btn.config(fg=ACCENT)

    def toggle_props(self):
        if str(self.props) in map(str, self.hsplit.panes()):
            self.hsplit.forget(self.props)
            self.props_btn.config(text="Hiện bảng")
        else:
            self.hsplit.add(self.props, minsize=int(220 * self.k), width=int(240 * self.k), stretch="never")
            self.props_btn.config(text="Ẩn bảng")

    def draw_clip(self, i, clip, x0, x1, y, h, lo, hi):
        c, k, th = self.tl, self.k, self.thumbs
        selected = i == self.sel and clip.track == self.sel_track
        # chỉ vẽ phần đang nhìn thấy: clip dài hàng giờ rộng tới hàng triệu điểm ảnh
        vx0, vx1 = max(x0, lo - 4), min(x1, hi + 4)
        c.create_rectangle(vx0, y, vx1, y + h, fill=CLIP_BG, outline="")
        th.request(clip)
        lazy = th.is_lazy(clip.path)
        first = None if lazy else th.get(clip.path, clip.src_in)
        tw = first.width() if first else th.tile_w
        grain = self.grain(tw) if lazy else None
        pos = x0 + max(int((vx0 - x0) // tw), 0) * tw  # bỏ qua các ô ảnh nằm ngoài màn hình
        while pos < vx1:
            t_src = clip.src_in + (pos - x0 + tw / 2) / self.pps
            img = th.tile(clip.path, clip.src_dur, t_src, grain) if lazy else th.get(clip.path, t_src)
            if img:
                room = int(x1 - pos)
                if room < img.width():  # ô cuối: cắt cho vừa mép clip
                    if room >= 2:
                        crop = tk.PhotoImage()
                        crop.tk.call(crop, "copy", img, "-from", 0, 0, room, img.height(), "-to", 0, 0)
                        self.refs.append(crop)
                        c.create_image(pos, y + 2 * k, image=crop, anchor="nw")
                else:
                    c.create_image(pos, y + 2 * k, image=img, anchor="nw")
            pos += tw
        col, width = ("white", 2) if selected else ("#0a3b3e", 1)
        c.create_line(vx0, y, vx1, y, fill=col, width=width)
        c.create_line(vx0, y + h, vx1, y + h, fill=col, width=width)
        for edge in (x0, x1):
            if lo - 4 <= edge <= hi + 4:
                c.create_line(edge, y, edge, y + h, fill=col, width=width)
        room_chars = int((min(x1, hi) - max(x0, lo) - 12 * k) // (7 * k))
        if room_chars >= 4:
            text = f"{i + 1}. {clip.path.name}  {fmt(clip.dur)}"
            if len(text) > room_chars:
                text = text[:max(room_chars - 1, 1)] + "…"
            item = c.create_text(max(x0, lo) + 5 * k, y + 4 * k, text=text, anchor="nw",
                                 fill="white", font=FONT)
            box = c.bbox(item)
            back = c.create_rectangle(box[0] - 2, box[1] - 1, box[2] + 2, box[3] + 1,
                                      fill="black", outline="", stipple="gray50")
            c.tag_lower(back, item)
        if selected:
            for edge in (x0, x1):
                if lo - 4 <= edge <= hi + 4:
                    c.create_rectangle(edge - 3 * k, y + h * 0.25, edge + 3 * k, y + h * 0.75,
                                       fill="white", outline="")

    def hit(self, x, y):
        """Điểm bấm rơi vào đâu: ('ruler',), ('trim_l', i, track), ('trim_r', i, track), ('clip', i, track)
        hoặc ('empty',)."""
        k = self.k
        if y < self.RULER * k + 3:
            return ("ruler",)
        track = self.track_at(y)
        for i, (x0, x1) in enumerate(self.spans(track)):
            if x0 <= x <= x1:
                edge = min(self.EDGE * k, (x1 - x0) / 3)
                if x - x0 <= edge:
                    return ("trim_l", i, track)
                if x1 - x <= edge:
                    return ("trim_r", i, track)
                return ("clip", i, track)
        return ("empty",)

    def hover(self, e):
        if self.drag:
            return
        kind = self.hit(self.tl.canvasx(e.x), e.y)[0]
        self.tl.config(cursor={"trim_l": "sb_h_double_arrow", "trim_r": "sb_h_double_arrow",
                               "clip": "hand2", "ruler": "hand2"}.get(kind, ""))

    def wheel(self, e, direction=None):
        if getattr(e, "state", 0) & 0x4 and self.over_preview():  # Windows có thể gửi cho ô đang giữ focus
            return self.preview_wheel(e, direction)
        step = direction if direction is not None else (1 if e.delta > 0 else -1)
        if getattr(e, "state", 0) & 0x4:  # Ctrl + cuộn: thu phóng
            self.zoom(1.25 if step > 0 else 0.8)
        else:
            self.tl.xview_scroll(-step * 3, "units")

    def set_time(self, t, seek=True):
        total = self.project.total()
        self.t = min(max(t, 0.0), total)
        if seek:
            self.seek_later()
        self.later_redraw()

    def nudge(self, step):
        if step is None:
            self.set_time(0.0)
        elif step == "end":
            self.set_time(self.project.total())
        else:
            self.set_time(self.t + step)
        self.ensure_visible()

    def ensure_visible(self):
        c = self.tl
        x, lo, hi = self.X(self.t), c.canvasx(0), c.canvasx(c.winfo_width())
        margin = 40 * self.k
        if x < lo + margin or x > hi - margin:
            width = float(c.cget("scrollregion").split()[2]) or 1.0
            c.xview_moveto(max(x - c.winfo_width() / 2, 0) / width)

    def slider_of(self, pps):
        return 100 * math.log(pps / MIN_PPS) / math.log(MAX_PPS / MIN_PPS)

    def set_pps(self, value):
        self.pps = min(max(value, MIN_PPS), MAX_PPS)
        self.zoom_slider.set(self.slider_of(self.pps))

    def rescale(self, pps):
        """Đổi mức thu phóng, giữ đầu đọc đứng yên trên màn hình."""
        c = self.tl
        offset = self.X(self.t) - c.canvasx(0)
        self.set_pps(pps)
        self.redraw()
        width = float(c.cget("scrollregion").split()[2]) or 1.0
        c.xview_moveto(max(self.X(self.t) - offset, 0) / width)

    def zoom(self, factor):
        self.rescale(self.pps * factor)

    def zoom_slider_moved(self, value):
        self.rescale(MIN_PPS * (MAX_PPS / MIN_PPS) ** (value / 100))

    def zoom_fit(self):
        total = self.project.total()
        if total <= 0:
            return
        avail = max(self.tl.winfo_width() - 2 * self.PAD * self.k - 20, 100)
        self.set_pps(avail / total)
        self.tl.xview_moveto(0)
        self.redraw()

    def set_clock(self):
        self.clock_now.config(text=fmt(self.t))
        self.clock_total.config(text=f" / {fmt(self.project.total())}")

    def on_view_resize(self, e):
        """Khung xem trước đổi cỡ: mpv tự co theo; ở chế độ khung hình tĩnh thì xin lại khung đúng cỡ."""
        self.PW, self.PH = max(e.width, 160), max(e.height, 90)
        if not self.player:
            self.seek_later()

    def update_info(self):
        pr = self.project
        c = self.selected_clip()
        if c is not None:
            hidden = " (đang ẩn)" if self.sel_track in pr.hidden else ""
            lines = [f"V{self.sel_track + 1}{hidden} · {self.sel + 1}. {c.path.name}",
                     f"Vào {fmt(c.src_in)} → ra {fmt(c.src_out)}",
                     f"Dài {fmt(c.dur)} · tại {fmt(pr.lane_starts(self.sel_track)[self.sel])}"]
        else:
            lines = ["Bấm vào một clip để chọn."]
        self.info.set("\n".join(lines))
        if not pr.empty:
            first = (pr.clips or pr.upper)[0]
            w, h = canvas_size(self.shape.get(), self.side.get(), first)
            count = len(pr.clips) + len(pr.upper)
            self.proj.set(f"{count} clip · {fmt(pr.total())} · khung ra {w}×{h}")
        else:
            self.proj.set("Chưa có clip nào.")

    def focus_goto(self, event=None):
        self.goto.focus_set()
        self.goto.selection_range(0, "end")

    def goto_time(self, event=None):
        """Ô 'Đi tới': nhập giờ (h:mm:ss, m:ss hoặc số giây) rồi Enter để nhảy tới điểm đó."""
        t = parse_time(self.goto.get())
        total = self.project.total()
        if t is None:
            self.status.set("Nhập giờ dạng h:mm:ss, m:ss hoặc số giây (ví dụ 1:23:45).")
            return
        if t > total:
            self.status.set(f"Timeline chỉ dài {fmt(total)}; đã nhảy tới cuối.")
            t = total
        else:
            self.status.set(f"Đã nhảy tới {fmt(t)}.")
        self.set_time(t)
        self.ensure_visible()
        self.focus_set()
