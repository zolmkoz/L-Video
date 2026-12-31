"""Xem trước: phát bằng mpv (đầu đọc chạy theo), khung hình tĩnh dự phòng và bản dựng thử."""

import subprocess
import tempfile
import threading
import time
import tkinter as tk
from dataclasses import replace
from pathlib import Path

from lovideo.player import mpv
from lovideo.config import NO_WINDOW
from lovideo.timeline.audiofx import audio_filters, find_model
from lovideo.timeline.constants import (FAST_ABOVE, KEYFRAME_ABOVE, FILLER_SECONDS, LIVE_PROXY_SECONDS, MUTED,
                                        PROXY_Q)
from lovideo.timeline.export import export_cmd
from lovideo.timeline.model import OUT_SIDES, canvas_size, flatten, window_clips, window_upper


class PlaybackMixin:
    """Phát và tua trong trình chỉnh sửa."""

    def seek_later(self):
        if self.pending_seek is None:
            self.pending_seek = self.after(20 if self.player else 110, self.seek)

    def seek(self):
        self.pending_seek = None
        if self.player:
            self.meter = None  # tua tay thì đo tốc độ lại
            if self.sync_player():
                self.player.seek(self.t)
            return
        parts = flatten(self.project)
        self.view.delete("all")
        if not parts:
            self.photo = None
            self.view.create_text(self.view.winfo_width() // 2, self.view.winfo_height() // 2,
                                  fill=MUTED, text="Chưa có clip nào")
            return
        at = 0.0
        for n, (c, src, length) in enumerate(parts):
            if self.t < at + length or n == len(parts) - 1:
                break
            at += length
        if c is None:  # khoảng trống
            self.frame_req = self.photo = None
            return
        off = min(max(self.t - at, 0.0), length) + src - c.src_in
        src_t = round(min(c.src_in + off, max(c.src_out - 0.04, c.src_in)), 2)
        self.frame_req = (c.path, src_t, min(self.PW, 1280), min(self.PH, 720))
        self.frame_evt.set()

    def frame_loop(self):
        while True:
            self.frame_evt.wait()
            self.frame_evt.clear()
            if self.closing:
                return
            req = self.frame_req
            if req is None:
                continue
            data = self.frame_cache.get(req)
            if data is None:
                data = self.tools.frame(self.tools.ffmpeg, req[0], req[1], req[2], req[3])
                if data:
                    self.frame_cache[req] = data
                    if len(self.frame_cache) > 80:
                        self.frame_cache.pop(next(iter(self.frame_cache)))
            self.q.put(("frame", (req, data)))

    def init_player(self):
        if not self.use_mpv:
            return
        try:
            self.update_idletasks()
            self.player = mpv.MpvPlayer(self.mpv_frame.winfo_id(),
                                              getattr(self.tools, "mpv_options", None))
        except (mpv.MpvError, tk.TclError) as err:
            self.player, self.use_mpv = None, False
            self.mpv_frame.destroy()
            self.mpv_frame = None
            for widget in (self.play_btn, self.speed, self.vol):
                widget.config(state="disabled")
            self.status.set(f"Không dùng được libmpv ({err}). Xem trước bằng khung hình tĩnh.")
            return
        self.apply_volume(self.vol.get())
        self.tick_job = self.after(40, self.tick)

    def edl(self):
        """Địa chỉ cho mpv: đoạn nhìn thấy trên cùng ở mỗi thời điểm, khoảng trống là video đen."""
        segments = []
        for clip, src, length in flatten(self.project):
            if clip:
                segments.append((clip.path, src, length))
                continue
            black = self.black_file()
            while length > 0.001:
                piece = min(length, FILLER_SECONDS)
                segments.append((black, 0.0, piece))
                length -= piece
        return mpv.edl_url(segments)

    def black_file(self):
        """Video đen không tiếng, tạo một lần trong thư mục tạm của cửa sổ."""
        if self.filler is None:
            out = Path(self.work.name) / "black.mp4"
            subprocess.run([self.tools.ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i",
                            f"color=c=black:s=320x180:r=10:d={FILLER_SECONDS}", "-c:v", "libx264",
                            "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(out)],
                           stdin=subprocess.DEVNULL, creationflags=NO_WINDOW, check=False)
            self.filler = out
        return self.filler

    def sync_player(self):
        """Bảo đảm mpv đang giữ đúng timeline hiện tại; trả về False nếu timeline trống."""
        if not flatten(self.project):  # trống: chỉ ẩn khung hình (không stop, tránh mpv tự đóng cửa sổ hình)
            self.player.pause()
            self.mpv_frame.place_forget()
            self.edl_dirty = True
            return False
        if not self.mpv_frame.winfo_ismapped():
            self.mpv_frame.place(x=0, y=0, relwidth=1, relheight=1)  # theo khung chứa, không dùng cỡ cố định
        if self.edl_dirty:
            self.player.set_sync(len({bool(c and c.audio) for c, _, _ in flatten(self.project)}) > 1)
            self.player.load(self.edl(), start=self.t, paused=not self.playing or self.level == 2)
            self.edl_dirty = False
        return True

    def toggle_play(self):
        if self.player:
            self.pause() if self.playing else self.start_play()

    def start_play(self, stop_at=None):
        if not self.player:
            return
        if self.project.empty:
            self.status.set("Timeline chưa có clip nào để phát.")
            return
        if self.pending_seek:
            self.after_cancel(self.pending_seek)
            self.pending_seek = None
        if self.t >= self.project.total() - 0.05:
            self.t = 0.0
            self.later_redraw()
        self.stop_at, self.playing = stop_at, True
        fresh = self.edl_dirty
        self.sync_player()
        if not fresh:
            self.player.seek(self.t)
        self.set_level(1 if self.rate > KEYFRAME_ABOVE else 0)
        self.play_btn.config(text="❚❚ Dừng")

    def set_level(self, level):
        """Cách phát theo tốc độ. 0: mpv phát bình thường (trên 4x thì tắt tiếng, được bỏ khung);
        1: chỉ giải mã khung then chốt; 2: máy vẫn không kịp thì tua nhảy theo đồng hồ."""
        p, fast = self.player, self.rate > FAST_ABOVE
        self.level, self.jump_clock, self.meter = level, None, None
        p.set("aid", "no" if fast else "auto")
        p.set("framedrop", "decoder+vo" if fast else "vo")
        skip = "nonkey" if level == 1 else "default"
        if p.get("vd-lavc-skipframe") != skip:
            p.set("vd-lavc-skipframe", skip)
            hwdec = p.get("hwdec") or "no"  # đổi qua lại hwdec để mpv mở lại bộ giải mã, nhận tuỳ chọn mới
            p.set("hwdec", "auto-copy" if hwdec == "no" else "no")
            p.set("hwdec", hwdec)
            if p.ready:
                p.seek(self.t)
        p.set_speed(self.rate if level < 2 else 1.0)
        if level == 2:
            p.pause()
        else:
            p.play()

    def pause(self):
        was_playing = self.playing
        self.playing, self.stop_at = False, None
        if self.player:
            self.player.pause()
            if was_playing and self.rate > FAST_ABOVE:  # trả về giải mã đủ khung để xem và cắt chính xác
                self.set_level(0)
                self.player.pause()
                if not self.edl_dirty:
                    self.player.seek(self.t)
            self.play_btn.config(text="▶ Phát")

    def play_selected(self):
        c = self.selected_clip()
        if c is None:
            self.status.set("Bấm chọn một clip trên timeline trước.")
            return
        self.pause()
        start = self.project.lane_starts(self.sel_track)[self.sel]
        self.t = start
        self.later_redraw()
        self.start_play(stop_at=start + c.dur)

    def apply_speed(self):
        if not self.player:
            return
        resume, stop_at = self.playing, self.stop_at
        if resume:
            self.pause()
        self.rate = float(self.speed.get().rstrip("x"))
        if resume:
            self.start_play(stop_at)

    def watch_speed(self):
        """Đo tốc độ thật; chậm hơn hẳn tốc độ đã chọn thì chuyển sang cách nhẹ hơn."""
        if self.level == 2 or self.rate <= FAST_ABOVE:
            return
        now = time.monotonic()
        if self.meter is None:
            self.meter = (now + 0.5, None)  # chờ 0,5 giây cho ổn định rồi mới đo
        elif now < self.meter[0]:
            return
        elif self.meter[1] is None:
            self.meter = (now, self.t)
        elif now - self.meter[0] >= 1.0:
            if (self.t - self.meter[1]) / (now - self.meter[0]) < 0.8 * self.rate:
                self.set_level(self.level + 1)
            else:
                self.meter = (now, self.t)

    def jump(self, total):
        """Phương án cuối: đầu đọc chạy theo đồng hồ thật, mpv nhảy tới khung then chốt gần đó."""
        now = time.monotonic()
        if self.jump_clock is not None:
            self.t = min(self.t + (now - self.jump_clock) * self.rate, total)
        self.jump_clock = now
        if self.player.get("seeking") != "yes":
            self.player.command("seek", f"{min(self.t, max(total - 0.04, 0.0)):.3f}", "absolute+keyframes")

    def apply_volume(self, value):
        if self.player:
            self.player.set_volume(float(value))

    def tick(self):
        """Mỗi 40 ms: đọc vị trí từ mpv, đưa đầu đọc chạy theo, dừng khi tới cuối."""
        self.tick_job = None
        if self.closing or not self.player:
            return
        st = self.player.poll()
        self.tick_no += 1
        if st["ready"] and self.tick_no % 5 == 0:  # ~5 lần/giây: giữ cửa sổ hình của mpv đúng cỡ khung chứa
            self.player.fit_window(self.holder.winfo_width(), self.holder.winfo_height())
        if st["error"]:
            self.status.set(f"mpv không phát được: {st['error']}")
            self.player.error = None
            self.pause()
        elif self.playing and st["ready"] and st["pos"] is not None:
            total = self.project.total()
            if self.level == 2:
                self.jump(total)
            else:
                self.t = min(max(st["pos"], 0.0), total)
                self.watch_speed()
            if self.stop_at is not None and self.t >= self.stop_at - 0.03:
                end = min(self.stop_at, total)
                self.pause()
                self.player.seek(max(end - 0.04, 0.0))  # hiện khung cuối của clip, không phải khung đầu clip kế
                self.t = end
            elif (st["eof"] and self.level < 2) or self.t >= total - 0.02:
                self.t = total
                self.pause()
            self.move_playhead()
        self.tick_job = self.after(40, self.tick)

    def move_playhead(self):
        """Dời đầu đọc mà không vẽ lại cả timeline; cuộn theo khi đầu đọc ra khỏi màn hình."""
        c, k = self.tl, self.k
        px = self.X(self.t)
        self.set_clock()
        if self.ph_x is None:
            self.later_redraw()
            return
        c.move("ph", px - self.ph_x, 0)
        self.ph_x = px
        lo, hi = c.canvasx(0), c.canvasx(c.winfo_width())
        if px > hi - 30 * k or px < lo:
            width = float(c.cget("scrollregion").split()[2]) or 1.0
            c.xview_moveto(max(px - 0.15 * c.winfo_width(), 0) / width)

    def play(self, only_selected):
        pr = self.project
        note = ""
        picked, upper = self.selected_clip(), []
        if only_selected and picked is not None:
            clips = [replace(picked, track=0, start=0.0)]
            start = pr.lane_starts(self.sel_track)[self.sel]
            t0 = self.t - start if start <= self.t < start + picked.dur else 0.0
            length = picked.dur
        else:
            clips, t0, upper = list(pr.clips), self.t, pr.visible_upper()
            length = max([pr.base_total(), *(c.end for c in upper)])
        if length > LIVE_PROXY_SECONDS * 2:  # rất dài: chỉ dựng đoạn từ đầu đọc
            clips = window_clips(clips, t0, LIVE_PROXY_SECONDS)
            upper = window_upper(upper, t0, LIVE_PROXY_SECONDS)
            note = f" (chỉ {LIVE_PROXY_SECONDS // 60} phút từ đầu đọc vì timeline dài)"
        if not clips and not upper:
            self.status.set("Timeline chưa có clip nào để phát thử.")
            return
        if self.busy:
            self.status.set("Đang dựng bản phát thử, hãy đợi một chút.")
            return
        try:
            canvas = canvas_size(self.shape.get(), OUT_SIDES[3], (clips or upper)[0])
            self.play_no += 1
            out = Path(self.work.name) / f"play_{self.play_no}.mp4"
            cmd, total = export_cmd(self.tools, self.tools.ffmpeg, clips, out, canvas,
                                    self.fit.get(), PROXY_Q, upper,
                                    sound_fx=audio_filters(self.audio_fx, find_model()),
                                    output={"fmt": "mp4", "titles": list(self.titles)})
        except ValueError as err:
            self.status.set(str(err))
            return
        for i in reversed([i for i, x in enumerate(cmd) if x == "-i"]):
            cmd[i:i] = self.tools.probe_opts
        self.busy = True
        for button in (self.play_all, self.play_one):
            button.config(state="disabled")
        self.status.set("Đang dựng bản phát thử (480p, nhanh)…" + note)
        threading.Thread(target=self.render, args=(cmd, total, out), daemon=True).start()

    def render(self, cmd, total, out):
        with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as log:
            try:
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log, text=True,
                                        stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            except OSError as err:
                self.q.put(("proxy", (False, str(err))))
                return
            self.procs.add(proc)
            for line in proc.stdout:
                key, _, value = line.strip().partition("=")
                if key == "out_time_us" and value.isdigit() and total:
                    self.q.put(("progress", min(int(value) / 1e4 / total, 100)))
            code = proc.wait()
            self.procs.discard(proc)
            log.seek(0)
            detail = log.read().strip()[-300:]
        if self.closing:
            return
        self.q.put(("proxy", (code == 0, out if code == 0 else detail)))
