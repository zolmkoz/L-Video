"""Sửa timeline: kéo chuột, chia, cắt, xoá, hoàn tác, thêm clip và phím tắt."""

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

from lovideo.timeline.constants import ACCENT, MUTED
from lovideo.timeline.extras import SNAP_PX, snap


class EditMixin:
    """Thao tác sửa timeline và phím tắt."""

    def press(self, e):
        self.tl.focus_set()
        x, y = self.tl.canvasx(e.x), e.y
        kind = self.hit(x, y)
        pr = self.project
        if self.title_press(e):
            return
        before = self.t
        self.resume_after = self.playing and kind[0] in ("ruler", "empty")
        if self.playing:
            self.pause()  # kéo tua hoặc sửa thì dừng phát; tua xong sẽ phát tiếp nếu đang phát
        if kind[0] in ("ruler", "empty"):
            if kind[0] == "empty":
                self.sel = None
            self.drag = {"kind": "scrub", "ex0": e.x, "ex": e.x}
            self.set_time(self.snapped(self.time_at(x), self.snap_points()))
            self.update_info()
            self.redraw()
            return
        _, i, track = kind
        self.sel, self.sel_track = i, track
        x0, x1 = self.spans(track)[i]
        clip = pr.lane(track)[i]
        if kind[0] == "clip":
            self.set_time(self.time_at(x), seek=True)
        self.drag = {"kind": kind[0].replace("clip", "move"), "i": i, "track": track, "to": track,
                     "ph": before, "px": x, "x0": x0, "x1": x1, "in": clip.src_in, "out": clip.src_out, "moved": False,
                     "mx": x, "py": y, "grab": x - x0, "gx": x0, "started": False, "ex0": e.x, "ex": e.x}
        self.update_info()
        self.redraw()

    def motion(self, e):
        if self.title_drag:
            return self.title_motion(e)
        d = self.drag
        if not d:
            return
        d["y"] = e.y
        d["ex"] = e.x  # vị trí chuột trong khung nhìn, dùng tiếp khi timeline tự cuộn
        self.drag_to(e.x)
        if self.scroll_job is None and abs(e.x - d["ex0"]) > 4 and self.edge_speed(e.x):
            self.scroll_job = self.after(30, self.auto_scroll)

    def edge_speed(self, ex):
        """Số điểm ảnh cần cuộn mỗi nhịp: 0 nếu chuột ở giữa; càng sát hoặc vượt mép càng nhanh."""
        width, margin = self.tl.winfo_width(), 48 * self.k
        over = ex - (width - margin) if ex > width - margin else min(ex - margin, 0)
        return max(-3.0, min(over / margin, 3.0)) * 24 * self.k

    def auto_scroll(self):
        """Giữ chuột ở mép thì timeline tiếp tục cuộn, kể cả khi chuột đứng yên."""
        self.scroll_job = None
        d, c = self.drag, self.tl
        if not d:
            return
        step = self.edge_speed(d["ex"])
        if not step:
            return
        width = float(c.cget("scrollregion").split()[2]) or 1.0
        before = c.canvasx(0)
        c.xview_moveto(max(before + step, 0) / width)
        if abs(c.canvasx(0) - before) < 0.5:  # đã hết đầu hoặc cuối timeline
            return
        self.drag_to(d["ex"])
        self.redraw()  # vẽ ngay để vùng cuộn dài ra theo clip đang kéo
        self.scroll_job = self.after(30, self.auto_scroll)

    def drag_to(self, ex):
        d = self.drag
        x = self.tl.canvasx(ex)
        pr = self.project
        self.snap_x = None
        if d["kind"] == "scrub":
            self.set_time(self.snapped(self.time_at(x), self.snap_points()))
        elif d["kind"] in ("trim_l", "trim_r"):
            if not d["started"]:
                if abs(x - d["px"]) < 2:
                    return
                pr.checkpoint()
                d["started"] = True
            dt = (x - d["px"]) / self.pps
            i, tr = d["i"], d["track"]
            # mép đang đi: đầu clip ở V2/V3 khi kéo trái; còn lại là đuôi clip
            edge = self.time_at(d["x0"] if tr and d["kind"] == "trim_l" else d["x1"])
            sign = -1 if d["kind"] == "trim_l" and not tr else 1
            points = self.snap_points(skip=(tr, i), playhead=d["ph"])
            dt = sign * (self.snapped(edge + sign * dt, points) - edge)
            if d["kind"] == "trim_l":
                pr.set_in(i, d["in"] + dt, tr)
                start = pr.lane_starts(tr)[i]
                self.t = min(max(self.t, start), start + pr.lane(tr)[i].dur)
            else:
                pr.set_out(i, d["out"] + dt, tr)
                self.t = pr.lane_starts(tr)[i] + pr.lane(tr)[i].dur  # cho xem khung cuối mới
            self.dirty = True
            if not self.player:  # có mpv thì chỉ cập nhật khi thả chuột
                self.seek_later()
        elif d["kind"] == "move":
            y = d.get("y", d["py"])
            to = self.track_at(y)
            if abs(x - d["px"]) > 6 * self.k or abs(y - d["py"]) > 6 * self.k or to != d["track"]:
                d["moved"] = True
            d["mx"], d["to"] = x, to
            if d["moved"]:
                if to:
                    clip = pr.lane(d["track"])[d["i"]]
                    start = self.snap_move(self.time_at(x - d["grab"]), clip.dur,
                                           self.snap_points(skip=(d["track"], d["i"]), playhead=d["ph"]))
                    start = pr.free_start(to, start, clip.dur, ignore=clip)
                    d["start"], d["gx"] = start, self.X(start)
                else:
                    d["gap"], d["gx"] = self.nearest_gap(d, x - d["grab"] + (d["x1"] - d["x0"]) / 2)
        self.later_redraw()

    def snap_points(self, skip=None, playhead=None):
        """Các giây có thể hít vào: mốc 0, mép mọi clip, mốc sự việc, đầu đọc. `skip` = (track, i) đang kéo:
        bỏ clip đó; ở đường chính bỏ cả các clip sau nó vì chúng dời theo."""
        pr, points = self.project, [0.0]
        for track in (0, 1, 2):
            for n, (s, c) in enumerate(zip(pr.lane_starts(track), pr.lane(track))):
                if skip and track == skip[0] and (n == skip[1] or (track == 0 and n > skip[1])):
                    continue
                points += [s, s + c.dur]
        points += [at for at, _ in self.sorted_marks() if at is not None and not skip]
        if playhead is not None:
            points.append(playhead)
        return points

    def snapped(self, t, points):
        hit = snap(t, points, SNAP_PX * self.k / self.pps) if self.snap_on else None
        if hit is None:
            return t
        self.snap_x = self.X(hit)
        return hit

    def snap_move(self, start, dur, points):
        """Hít đầu hoặc đuôi clip đang kéo, bên nào gần hơn."""
        if not self.snap_on:
            return start
        limit = SNAP_PX * self.k / self.pps
        found = [(abs(hit - edge), hit - edge, hit) for edge in (start, start + dur)
                 for hit in [snap(edge, points, limit)] if hit is not None]
        if not found:
            return start
        _, shift, hit = min(found)
        self.snap_x = self.X(hit)
        return start + shift

    def toggle_snap(self):
        self.snap_on = not self.snap_on
        self.snap_btn.config(text=f"Hít mép: {'Bật' if self.snap_on else 'Tắt'}",
                             fg=ACCENT if self.snap_on else MUTED)

    def nearest_gap(self, d, center):
        """Khe giữa các clip đường chính (trừ clip đang kéo) gần tâm clip nhất: (chỉ số chèn, x)."""
        others = [c for j, c in enumerate(self.project.clips) if d["track"] or j != d["i"]]
        best, at = None, 0.0
        for g in range(len(others) + 1):
            x = self.X(at)
            if best is None or abs(x - center) < abs(best[1] - center):
                best = (g, x)
            if g < len(others):
                at += others[g].dur
        return best

    def release(self, e):
        if self.title_drag:
            return self.title_release()
        d, self.drag = self.drag, None
        self.snap_x = None
        if self.scroll_job:
            self.after_cancel(self.scroll_job)
            self.scroll_job = None
        if not d:
            return
        pr = self.project
        if d["kind"] == "scrub" and self.resume_after:
            self.resume_after = False
            self.start_play()
            return
        if d["kind"] == "move" and d["moved"]:
            self.drop(d)
            return
        if d["kind"] in ("trim_l", "trim_r") and d["started"]:
            self.changed("Đã cắt clip.")
            return
        self.redraw()

    def drop(self, d):
        """Thả clip đang kéo: đổi thứ tự trên đường chính, hoặc chuyển chỗ / chuyển đường."""
        pr, i, track, to = self.project, d["i"], d["track"], d["to"]
        if not track and not to:
            if pr.move(i, d["gap"]):
                self.sel = d["gap"]
                self.changed("Đã đổi thứ tự clip.")
            else:
                self.redraw()
            return
        self.sel = pr.place(track, i, to, start=d.get("start", 0.0), gap=d.get("gap", 0))
        self.sel_track = to
        hidden = " (đường này đang ẩn)" if to in pr.hidden else ""
        self.changed(f"Đã đặt clip vào V{to + 1}{hidden}.")

    def toggle_track(self, track):
        """Ẩn / hiện V2 hoặc V3. Đường ẩn không lên xem trước và không vào file xuất."""
        self.project.hidden ^= {track}
        self.update_eyes()
        self.changed(f"Đã {'ẩn' if track in self.project.hidden else 'hiện'} V{track + 1}.")

    def update_eyes(self):
        for track, button in self.eyes.items():
            hidden = track in self.project.hidden
            button.config(text=f"V{track + 1} {'Ẩn' if hidden else 'Hiện'}", fg=MUTED if hidden else ACCENT)

    def selected_clip(self):
        lane = self.project.lane(self.sel_track)
        return lane[self.sel] if self.sel is not None and self.sel < len(lane) else None

    def target_track(self):
        """Đường mà lệnh Chia / Cắt tác động: đường của clip đang chọn nếu đầu đọc nằm trong clip đó,
        còn không thì đường chính."""
        c = self.selected_clip()
        if c is None or not self.sel_track:
            return 0
        return self.sel_track if c.start <= self.t < c.end else 0

    def changed(self, message=""):
        self.dirty = True
        self.pause()
        self.edl_dirty = True  # timeline đổi: lần tua/phát tới sẽ nạp lại cho mpv
        pr = self.project
        lane = pr.lane(self.sel_track)
        if self.sel is not None and self.sel >= len(lane):
            self.sel = len(lane) - 1 if lane else None
        self.t = min(self.t, pr.total())
        self.title(f"Chỉnh sửa timeline · Lò Video{' *' if self.dirty else ''}")
        if message:
            self.status.set(message)
        self.redraw()
        self.update_info()
        self.refresh_marks()
        self.seek_later()

    def op_split(self):
        track = self.target_track()
        i = self.project.split(self.t, track)
        if i is None:
            self.status.set("Đặt đầu đọc vào giữa một clip (cách mép ít nhất 0,1 giây) rồi bấm Chia.")
            return
        self.sel, self.sel_track = i, track
        self.changed("Đã chia clip tại đầu đọc.")

    def op_delete(self):
        if self.title_sel is not None and self.title_sel < len(self.titles):
            return self.delete_title()
        if self.selected_clip() is None:
            self.status.set("Bấm chọn một clip trên timeline trước khi xoá.")
            return
        self.project.delete(self.sel, self.sel_track)
        if self.sel_track:
            self.sel = None
            self.changed("Đã xoá clip.")
        else:
            self.changed("Đã xoá clip, các clip sau dồn lên.")

    def op_trim(self, side):
        track = self.target_track()
        trim = self.project.trim_left_to if side == "left" else self.project.trim_right_to
        i = trim(self.t, track)
        if i is None:
            self.status.set("Đặt đầu đọc vào giữa clip (cách mép ít nhất 0,1 giây) rồi cắt.")
            return
        self.sel, self.sel_track = i, track
        if side == "left":  # đầu đọc nhảy về đầu khúc còn lại
            self.t = self.project.lane_starts(track)[i]
        self.changed("Đã cắt bỏ phần đầu clip tới đầu đọc." if side == "left"
                     else "Đã cắt bỏ phần đuôi clip từ đầu đọc.")
        self.ensure_visible()

    def op_undo(self):
        if self.project.undo():
            self.changed("Đã hoàn tác.")
        else:
            self.status.set("Không còn gì để hoàn tác.")

    def op_redo(self):
        if self.project.redo():
            self.changed("Đã làm lại.")
        else:
            self.status.set("Không còn gì để làm lại.")

    def add_dialog(self):
        chosen = filedialog.askopenfilenames(parent=self, title="Chọn video để thêm vào timeline")
        if chosen:
            self.add_files(chosen)

    def add_ticked(self):
        files = self.tools.ticked() if hasattr(self.tools, "ticked") else []
        if not files:
            self.status.set("Chưa có file nào được tick ☑ trong danh sách của cửa sổ chính.")
            return
        self.add_files(files)

    def add_files(self, paths, undoable=True):
        paths = [Path(p) for p in paths]
        self.status.set(f"Đang đọc {len(paths)} file…")
        threading.Thread(target=self.read_many, args=([(p, None, None) for p in paths], undoable),
                         daemon=True).start()

    def read_many(self, items, undoable):
        """items: (đường dẫn, (vào, ra) hoặc None để lấy cả file, (track, giây bắt đầu) hoặc None)."""
        for p, span, place in items:
            try:
                info = self.tools.probe(self.tools.ffmpeg, p)
            except OSError:
                info = None
            self.q.put(("clip", (p, info, span, place, undoable)))
        self.q.put(("read_done", len(items)))

    def hotkey(self, event, action):
        if isinstance(event.widget, (tk.Entry, tk.Listbox, tk.Text)):  # đang gõ ở ô "Đi tới" thì không coi là phím tắt
            return
        action()
