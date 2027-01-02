"""Cửa sổ chỉnh sửa timeline: khởi tạo, nhận sự kiện từ luồng nền và đóng cửa sổ."""

import os
import queue
import tempfile
import threading
import tkinter as tk
from tkinter import messagebox

from lovideo.player import mpv
from lovideo.timeline.audiofx import DEFAULTS, AudioMixin
from lovideo.timeline.constants import MUTED
from lovideo.timeline.editing import EditMixin
from lovideo.timeline.layout import LayoutMixin
from lovideo.timeline.marks import MarkMixin
from lovideo.timeline.media import MediaMixin
from lovideo.timeline.output import OutputMixin
from lovideo.timeline.model import Clip, MIN_CLIP, Project, fmt
from lovideo.timeline.playback import PlaybackMixin
from lovideo.timeline.projectio import ProjectMixin
from lovideo.timeline.thumbs import Thumbs
from lovideo.timeline.titles import TitleMixin
from lovideo.timeline.view import ViewMixin
from lovideo.timeline.motion import MotionMixin
from lovideo.timeline.detect import DetectMixin
from lovideo.timeline.boxes import BoxMixin
from lovideo.timeline.dock import DockMixin
from lovideo.timeline.clockcut import ClockMixin
from lovideo.timeline.zoomview import ZoomMixin
from lovideo.util import open_file


from lovideo.timeline.feedback import BusyMixin


class TimelineWindow(BusyMixin, MediaMixin, LayoutMixin, ViewMixin, EditMixin, PlaybackMixin, ProjectMixin, MarkMixin, ZoomMixin, AudioMixin, OutputMixin, TitleMixin, MotionMixin, DetectMixin, BoxMixin, DockMixin, ClockMixin,
                     tk.Toplevel):
    """Cửa sổ chỉnh sửa. `tools` do app cung cấp: ffmpeg, probe, probe_opts, frame, base_cmd, h264, fit_filter, FIT_MODES,
    export(clips, shape, side, fit) -> (ok, thông báo), tuỳ chọn open_file."""
    RULER, TRACK, GAP, EDGE, PAD = 26, 56, 6, 7, 12

    def __init__(self, parent, tools, files=(), on_close=None):
        super().__init__(parent)
        self.tools, self.on_close = tools, on_close
        self.title("Chỉnh sửa timeline · Lò Video")
        self.k = k = max(1.0, self.winfo_fpixels("1i") / 96.0)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(int(1280 * k), sw - 40), min(int(860 * k), sh - 90)
        self.geometry(f"{w}x{h}+{max((sw - w) // 2, 0)}+{max((sh - h) // 3, 0)}")
        self.minsize(min(int(960 * k), sw - 40), min(int(620 * k), sh - 90))
        self.PW, self.PH = 640, 360  # cỡ khung xem trước, cập nhật theo cửa sổ
        self.H = int((self.RULER + 3 * self.TRACK + 3 * self.GAP + 61) * k)
        self.project = Project()
        self.sel, self.t, self.pps, self.dirty, self.file = None, 0.0, 30.0, False, None
        self.sel_track, self.filler = 0, None  # đường của clip đang chọn; video đen lấp khoảng trống
        self.q, self.work = queue.Queue(), tempfile.TemporaryDirectory(prefix="lovtl_")
        self.procs, self.closing, self.busy = set(), False, False
        self.drag, self.photo, self.refs = None, None, []
        self.scroll_job = None  # hẹn giờ tự cuộn khi kéo tới sát mép timeline
        self.frame_req, self.frame_evt, self.frame_cache = None, threading.Event(), {}
        self.pending_redraw, self.pending_seek, self.drawn_lo, self.play_no = None, None, -1, 0
        self.thumbs = Thumbs(tools, self.work.name, self.q.put, int((self.TRACK - 4) * k))
        self.player, self.playing, self.resume_after, self.stop_at = None, False, False, None
        self.edl_dirty, self.ph_x, self.tick_job, self.tick_no = True, None, None, 0
        self.rate, self.level, self.jump_clock = 1.0, 0, None  # tốc độ xem; mức giảm tải; mốc tua nhảy
        self.meter = None  # (giờ thật, vị trí) để đo mpv có chạy kịp tốc độ không
        self.use_mpv = (mpv.find_library() is not None and not getattr(tools, "no_mpv", False)
                        and not os.environ.get("LOV_NO_MPV"))  # LOV_NO_MPV=1: tắt mpv để gỡ lỗi
        self.snap_on, self.snap_x = True, None  # hít mép; vạch báo chỗ đang hít
        self.mark_win, self.mark_list, self.marks_busy = None, None, False
        self.before_var, self.after_var = tk.StringVar(self, "10"), tk.StringVar(self, "20")
        self.vzoom, self.vpan, self.pan_from = 1.0, (0.0, 0.0), None
        self.look_on_export = tk.BooleanVar(self, False)
        self.audio_fx, self.audio_win = dict(DEFAULTS), None
        self.file_drag, self.lane_sig = False, None  # V2, V3 chỉ hiện khi cần
        self.clocks = {}  # file → giờ trong ngày tại giây 0
        self.ranges_text, self.range_start, self.range_box = "", None, None
        self.build()
        self.setup_drop()
        self.init_player()
        self.protocol("WM_DELETE_WINDOW", self.close)
        threading.Thread(target=self.frame_loop, daemon=True).start()
        self.after(50, self.pump)
        self.focus_set()
        self.redraw()
        self.update_info()
        if files:
            self.add_files(files, undoable=False)  # nạp ban đầu không phải một bước hoàn tác

    def pump(self):
        if self.closing or not self.winfo_exists():
            return
        added = 0
        while not self.q.empty():
            kind, data = self.q.get()
            if kind == "frame":
                req, image = data
                self.view.delete("all")
                if image:
                    try:
                        self.photo = tk.PhotoImage(data=image)
                        self.view.create_image(self.view.winfo_width() // 2,
                                               self.view.winfo_height() // 2, image=self.photo)
                    except tk.TclError:
                        self.photo = None
                else:
                    self.view.create_text(self.view.winfo_width() // 2, self.view.winfo_height() // 2,
                                          fill=MUTED, text="Không đọc được khung hình này")
            elif kind == "thumbs":
                path, step, files = data
                self.thumbs.sets[path] = (step, files)
                self.later_redraw()
            elif kind == "tile":
                key, file = data
                if self.thumbs.add_tile(key, file):
                    self.later_redraw()
            elif kind == "clip":
                p, info, span, place, undoable = data
                if not info or not info["video"] or not info["dur"]:
                    self.status.set(f"Không đọc được video: {p.name}")
                    continue
                a, b = span if span else (0.0, info["dur"])
                a, b = min(max(a, 0.0), info["dur"]), min(max(b, 0.0), info["dur"])
                if b - a < MIN_CLIP:
                    a, b = 0.0, info["dur"]
                clip = Clip(p, a, b, info["dur"], info["w"], info["h"], str(info["fps"]),
                            bool(info["audio"]))
                if place:  # mở dự án hoặc thả file: đặt vào V2/V3
                    clip.track, clip.start, *dropped = place
                    if dropped:  # kéo thả: ghi vào hoàn tác, tránh đè clip khác
                        self.project.checkpoint()
                        self.dirty = True
                        clip.start = self.project.free_start(clip.track, clip.start, clip.dur)
                    self.project.upper.append(clip)
                elif undoable:
                    self.project.add(clip)
                    self.dirty = True
                else:
                    self.project.clips.append(clip)
                if not place:
                    self.sel, self.sel_track = len(self.project.clips) - 1, 0
                added += 1
            elif kind == "read_done":
                total = self.project.total()
                self.status.set(f"Timeline có {len(self.project.clips) + len(self.project.upper)} clip, dài {fmt(total)}. "
                                "Kéo mép để cắt, kéo thân để đổi chỗ, kéo lên V2/V3 để xếp chồng.")
                self.zoom_fit()
                self.update_info()
                self.refresh_marks()
                self.seek_later()
            elif kind == "ai_boxes":
                self.show_boxes(data)
            elif kind == "busy":
                self.busy_update(*data)
            elif kind == "busy_end":
                self.busy_end(data)
            elif kind == "motion_step":
                self.status.set(data)
            elif kind == "motion_done":
                self.finish_motion(*data)
            elif kind == "marks_done":
                count, failed, folder = data
                self.marks_busy = False
                self.status.set(f"Đã xuất {count} đoạn vào {folder}" + (f" ({failed} lỗi)." if failed else "."))
            elif kind == "progress":
                self.status.set(f"Đang dựng bản phát thử… {data:.0f}%")
            elif kind == "proxy":
                ok, result = data
                self.busy = False
                for button in (self.play_all, self.play_one):
                    button.config(state="normal")
                if ok:
                    self.status.set("Đã dựng xong, đang mở bằng trình phát mặc định.")
                    try:
                        getattr(self.tools, "open_file", open_file)(result)
                    except OSError as err:
                        self.status.set(f"Không mở được trình phát: {err}")
                else:
                    self.status.set(f"Không dựng được bản phát thử: {result}")
        if added:
            self.edl_dirty = True
            self.pause()
            self.title(f"Chỉnh sửa timeline · Lò Video{' *' if self.dirty else ''}")
            self.redraw()
            self.update_info()
        self.autosave_tick()
        if not self.closing:
            self.after(60, self.pump)

    def close(self):
        if not self.project.empty and self.dirty:
            answer = messagebox.askyesnocancel("Đóng trình chỉnh sửa", "Lưu dự án trước khi đóng?",
                                               parent=self)
            if answer is None or (answer and not self.save_project()):
                return
            self.drop_autosave()  # người dùng đã chọn lưu hoặc bỏ
        self.closing = True
        self.frame_evt.set()
        self.thumbs.close()
        if self.tick_job:
            try:
                self.after_cancel(self.tick_job)
            except tk.TclError:
                pass
        player, self.player = self.player, None  # mpv đóng SAU khi cửa sổ bị huỷ (đóng trước gây lỗi X11)
        for proc in list(self.procs):
            if proc.poll() is None:
                proc.kill()
        for job in (self.pending_redraw, self.pending_seek, self.scroll_job):
            if job:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
        try:
            self.work.cleanup()
        except OSError:
            pass
        if self.on_close:
            self.on_close()
        if player:
            mpv.guard_x11()  # libmpv có thể đã đặt lại trình xử lý lỗi X (Linux)
        self.destroy()
        if player:
            player.close()
