"""Chữ, logo và giờ quay trên timeline, mỗi mục hiện từ giây này tới giây kia."""

import tempfile
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog

from lovideo.choices import LOGO_XY, TEXT_XY
from lovideo.ffmpeg.overlay import find_font, fpath, stamp_text, text_filter, write_text
from lovideo.timeline.constants import BG, FONT, MUTED, PANEL2, TEXT
from lovideo.timeline.widgets import Choice, flat_button

KINDS = ("Chữ", "Logo", "Giờ quay")
WHEN = "%d/%m/%Y %H:%M:%S"


def clean_titles(data):
    """Bỏ mục hỏng khi đọc từ file dự án."""
    out = []
    for t in data if isinstance(data, list) else []:
        try:
            kind, a, b = t["kind"], float(t["start"]), float(t["end"])
            pos, value = t["pos"], str(t["value"])
            if kind == KINDS[2]:
                datetime.strptime(value, WHEN)
            if kind in KINDS and b > a >= 0 and pos in (LOGO_XY if kind == "Logo" else TEXT_XY):
                out.append({"kind": kind, "start": a, "end": b, "pos": pos, "value": value,
                            "layer": min(max(int(t.get("layer", 0)), 0), 2)})
        except (KeyError, TypeError, ValueError):
            continue
    return out


def draw_titles(parts, video, titles, w, h):
    """Thêm bộ lọc vẽ các mục lên nhãn `video`; trả về nhãn hình mới."""
    size, margin = max(14, h // 28), max(8, w // 50)
    work, font = None, None
    for n, t in enumerate(sorted(titles or [], key=lambda t: t.get("layer", 0))):
        tag, enable = f"t{n}", f"enable='between(t,{t['start']:.3f},{t['end']:.3f})'"
        if t["kind"] == "Logo":
            if not Path(t["value"]).is_file():
                raise ValueError(f"Không tìm thấy logo: {t['value']}")
            logo_w = max(16, int(w * 0.15) // 2 * 2)
            parts.append(f"movie={fpath(t['value'])},scale={logo_w}:-2,format=rgba[g{n}]")
            parts.append(f"{video}[g{n}]overlay={LOGO_XY[t['pos']].format(m=margin)}:{enable}[{tag}]")
        else:
            work = work or tempfile.mkdtemp(prefix="lov_chu_")
            font = font or find_font()
            text, clock = t["value"], t["kind"] == KINDS[2]
            if clock:  # giờ đã nhập là giờ tại lúc mục bắt đầu hiện
                text = stamp_text(datetime.strptime(text, WHEN).timestamp() - t["start"], "%d/%m/%Y %T")
            file = write_text(work, f"{n}.txt", text)
            drawn = text_filter(video, tag, file, font, size, t["pos"], margin, clock)
            parts.append(drawn[:-len(f"[{tag}]")] + f":{enable}[{tag}]")
        video = f"[{tag}]"
    return video


def preview_graph(titles, w, h):
    """Bộ lọc `vf` cho mpv: cùng cách vẽ với file xuất, nhãn vào [in], nhãn ra [out]."""
    if not titles:
        return ""
    parts = []
    last = draw_titles(parts, "[in]", titles, w, h)
    graph = ";".join(parts)
    head, _, tail = graph.rpartition(last)
    return f"{head}[out]{tail}"


class TitleMixin:
    """Cửa sổ quản lý chữ, logo, giờ quay."""

    title_sel, title_drag, title_win = None, None, None
    shown_titles = None

    def apply_titles(self):
        """Cho chữ hiện trên khung xem trước; chỉ đặt lại bộ lọc khi nội dung hoặc cỡ hình đổi."""
        if not self.player or self.title_drag:
            return
        w, h = self.video_size()
        key = (repr(self.titles), w, h)
        if key == self.shown_titles:
            return
        self.shown_titles = key
        try:
            graph = preview_graph(self.titles, int(w), int(h))
        except ValueError as e:  # thiếu logo hoặc phông chữ
            self.status.set(str(e))
            return
        value = f"lavfi=graph=%{len(graph.encode('utf-8'))}%{graph}" if graph else ""
        # bộ lọc vẽ chữ cần khung hình nằm ở bộ nhớ thường
        self.player.set("hwdec", "auto-copy-safe" if graph else "auto-safe")
        if not self.player.set("vf", value):
            self.status.set("mpv không vẽ được chữ; dùng Dựng bản xem thử để xem.")

    @property
    def titles(self):
        return self.project.titles

    @titles.setter
    def titles(self, value):
        self.project.titles = list(value)

    def title_top(self, layer):
        """Mép trên của một layer chữ; layer 2 nằm trên cùng, đè lên layer dưới."""
        return self.track_top(0) + (self.TRACK + self.GAP + (2 - layer) * 17) * self.k

    def draw_title_lane(self, c):
        for layer in (0, 1, 2):
            y = self.title_top(layer)
            c.create_rectangle(c.canvasx(0), y, c.canvasx(c.winfo_width()), y + 15 * self.k, fill="#1d1d22", outline="")
        for i, t in enumerate(self.titles):
            x0, x1, y = self.X(t["start"]), self.X(t["end"]), self.title_top(t["layer"])
            c.create_rectangle(x0, y, x1, y + 15 * self.k, fill="#6c4fd0",
                               outline="white" if i == self.title_sel else "#8f76e8")
            name = Path(t["value"]).name if t["kind"] == "Logo" else t["value"]
            c.create_text(x0 + 4, y + 7 * self.k, anchor="w", fill="white", font=FONT,
                          text=f"{t['kind']}: {name}"[:max(int((x1 - x0) / (7 * self.k)), 0)])

    def title_at(self, e):
        """(chỉ số, 'l' | 'r' | 'move') của mục chữ dưới chuột, hoặc None."""
        x = self.tl.canvasx(e.x)
        for i, t in reversed(list(enumerate(self.titles))):
            x0, x1, y = self.X(t["start"]), self.X(t["end"]), self.title_top(t["layer"])
            if x0 <= x <= x1 and y <= e.y <= y + 16 * self.k:
                edge = min(self.EDGE * self.k, (x1 - x0) / 3)
                return i, "l" if x - x0 <= edge else "r" if x1 - x <= edge else "move"

    def title_press(self, e):
        hit = self.title_at(e)
        self.title_sel = hit[0] if hit else None
        if not hit:
            return False
        self.pause()
        self.tl.focus_set()
        self.sel = None
        self.title_drag = (*hit, self.tl.canvasx(e.x), dict(self.titles[hit[0]]), [False])
        self.redraw()
        return True

    def title_motion(self, e):
        i, mode, px, old, started = self.title_drag
        dt = (self.tl.canvasx(e.x) - px) / self.pps
        new, length = dict(old), old["end"] - old["start"]
        others = [p for n, t in enumerate(self.titles) if n != i for p in (t["start"], t["end"])]
        points = [0.0, self.t, *others, *(p for s, c in zip(self.project.starts(), self.project.clips)
                                          for p in (s, s + c.dur))]
        if mode == "l":
            new["start"] = min(max(self.snapped(old["start"] + dt, points), 0.0), old["end"] - 0.1)
        elif mode == "r":
            new["end"] = max(self.snapped(old["end"] + dt, points), old["start"] + 0.1)
        else:
            new["start"] = max(self.snap_move(old["start"] + dt, length, points), 0.0)
            new["end"] = new["start"] + length
            row = round((e.y - self.title_top(2)) / (17 * self.k) - 0.5)
            new["layer"] = 2 - min(max(row, 0), 2)
        if new != self.titles[i]:
            if not started[0]:
                self.project.checkpoint()
                started[0] = True
            self.titles[i] = new
            self.dirty = True
        self.redraw()

    def title_release(self):
        self.title_drag, self.snap_x = None, None
        self.redraw()

    def title_double(self, e):
        hit = self.title_at(e)
        if hit:
            self.title_drag = None
            self.open_titles(hit[0])

    def delete_title(self):
        self.project.checkpoint()
        del self.titles[self.title_sel]
        self.title_sel, self.dirty = None, True
        self.redraw()

    def open_titles(self, index=None):
        if self.title_win is not None and self.title_win.winfo_exists():
            self.title_win.destroy()
        win = self.title_win = tk.Toplevel(self, bg=BG)
        win.title("Chữ · Logo · Giờ quay")
        win.transient(self)
        box = tk.Listbox(win, width=60, height=8, bg=PANEL2, fg=TEXT, font=FONT, relief="flat")
        box.grid(row=0, column=0, columnspan=2, padx=12, pady=(12, 6))
        value, start, end = tk.StringVar(win), tk.StringVar(win), tk.StringVar(win)
        start.set(f"{self.t:.1f}")
        end.set(f"{max(self.project.total(), self.t + 5):.1f}")
        pos = Choice(win, list(TEXT_XY), width=18)

        def kind_changed():
            values = list(LOGO_XY if kind.get() == "Logo" else TEXT_XY)
            pos.set_values(values)
            pos.set(values[0])
            value.set("")
            if kind.get() == "Giờ quay":
                value.set(datetime.now().strftime(WHEN))
            elif kind.get() == "Logo":
                value.set(filedialog.askopenfilename(parent=win, filetypes=[("Ảnh", "*.png *.jpg *.jpeg")]))

        kind = Choice(win, KINDS, command=kind_changed, width=18)

        def entry(var):
            return tk.Entry(win, textvariable=var, width=34, bg=PANEL2, fg=TEXT, insertbackground=TEXT,
                            relief="flat")

        rows = (("Loại", kind), ("Nội dung / giờ / file logo", entry(value)), ("Hiện từ giây", entry(start)),
                ("Tới giây", entry(end)), ("Vị trí", pos))
        for r, (label, widget) in enumerate(rows, 1):
            tk.Label(win, text=label, bg=BG, fg=MUTED, font=FONT).grid(row=r, column=0, sticky="w", padx=12)
            widget.grid(row=r, column=1, sticky="w", padx=12, pady=3)

        def refresh():
            box.delete(0, "end")
            for t in self.titles:
                box.insert("end", f"{t['start']:g}–{t['end']:g}s · {t['kind']} · {Path(t['value']).name if t['kind'] == 'Logo' else t['value']}")

        def changed():
            self.dirty = True
            refresh()
            self.redraw()

        def load(i):
            t = self.titles[i]
            kind.set(t["kind"])
            pos.set_values(list(LOGO_XY if t["kind"] == "Logo" else TEXT_XY))
            pos.set(t["pos"])
            value.set(t["value"])
            start.set(f"{t['start']:.2f}")
            end.set(f"{t['end']:.2f}")
            self.title_sel = i
            self.redraw()

        def save():
            if not box.curselection() and index is None:
                self.status.set("Chọn một mục trong danh sách để lưu thay đổi.")
                return
            i = self.title_sel
            if i is not None and i < len(self.titles):
                add(i)

        box.bind("<<ListboxSelect>>", lambda e: box.curselection() and load(box.curselection()[0]))

        def add(at=None):
            new = clean_titles([{"kind": kind.get(), "value": value.get().strip(), "pos": pos.get(),
                                 "start": start.get().replace(",", "."), "end": end.get().replace(",", ".")}])
            if not new or not new[0]["value"]:
                self.status.set("Kiểm tra lại nội dung, giờ (ngày/tháng/năm giờ:phút:giây) và số giây.")
                return
            self.project.checkpoint()
            if at is None:
                self.titles.append(new[0])
            else:
                self.titles[at] = {**new[0], "layer": self.titles[at]["layer"]}
            changed()

        def remove():
            if box.curselection():
                self.project.checkpoint()
                del self.titles[box.curselection()[0]]
                self.title_sel = None
                changed()

        flat_button(win, "Xoá mục chọn", remove).grid(row=6, column=0, sticky="w", padx=12, pady=10)
        flat_button(win, "Thêm", add, accent=True, padx=20).grid(row=6, column=1, sticky="e", padx=12, pady=10)
        refresh()
        flat_button(win, "Lưu thay đổi", save).grid(row=7, column=1, sticky="e", padx=12, pady=(0, 10))
        if index is not None:
            load(index)
