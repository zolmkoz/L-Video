"""Dò chuyển động: so hai khung hình liên tiếp, đoạn nào có đủ điểm ảnh đổi thì tính là một sự việc."""

import subprocess
import threading

from lovideo.config import NO_WINDOW
from lovideo.timeline.extras import Mark

LEVELS = {"Nhạy cao": 0.003, "Vừa": 0.012, "Ít nhạy": 0.04}  # tỉ lệ điểm ảnh thay đổi tối thiểu
FILTER = ("fps=4,scale=160:90,format=gray,tblend=all_mode=difference,lut=y='if(gt(val,25),255,0)',"
          "signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-")


def events(lines, ratio, gap=5.0):
    """Đọc kết quả của FFmpeg, trả về giây bắt đầu mỗi sự việc (cách lần động trước hơn `gap` giây)."""
    out, t, last = [], 0.0, None
    for line in lines:
        if "pts_time:" in line:
            t = float(line.split("pts_time:")[1].split()[0])
        elif "YAVG=" in line and float(line.split("=")[1]) / 255 >= ratio:
            if last is None or t - last > gap:
                out.append(t)
            last = t
    return out


class MotionMixin:
    motion_busy = False

    def scan_motion(self, level):
        clips = [*self.project.clips, *self.project.upper]
        if self.motion_busy or not clips:
            self.status.set("Đang dò rồi, đợi chút." if self.motion_busy else "Timeline chưa có clip để dò.")
            return
        self.motion_busy, self.motion_stop = True, threading.Event()
        self.busy_start("motion", "Đang dò chuyển động", self.stop_motion)
        args = (self.project, [(c.path, c.src_in, c.dur) for c in clips], LEVELS[level])
        threading.Thread(target=self.run_motion, args=args, daemon=True).start()

    def stop_motion(self):
        self.motion_stop.set()
        for proc in list(self.procs):
            if getattr(proc, "motion", False) and proc.poll() is None:
                proc.kill()

    def run_motion(self, project, spans, ratio):
        found, failed = [], 0
        for n, (path, start, dur) in enumerate(spans, 1):
            if self.closing:
                return
            if self.motion_stop.is_set():
                break
            self.q.put(("busy", ("motion", (n - 1) / len(spans))))
            self.q.put(("motion_step", f"Đang dò chuyển động {n}/{len(spans)}: {path.name}…"))
            cmd = [self.tools.ffmpeg, "-v", "error", *self.tools.probe_opts, "-ss", f"{start:.3f}",
                   "-t", f"{dur:.3f}", "-i", str(path), "-an", "-vf", FILTER, "-f", "null", "-"]
            try:
                proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, text=True, creationflags=NO_WINDOW)
                proc.motion = True
                self.procs.add(proc)
                found += [(path, start + t) for t in events(proc.stdout, ratio)]
                proc.stdout.close()
                failed += proc.wait() != 0
                self.procs.discard(proc)
            except (OSError, ValueError):
                failed += 1
        self.q.put(("busy_end", "motion"))
        self.q.put(("motion_done", (project, found, failed)))

    def finish_motion(self, project, found, failed):
        self.motion_busy = False
        if project is not self.project:  # đã mở dự án khác trong lúc dò
            return
        new = []
        for p, t, *note in found:
            text = note[0] if note else "Chuyển động"
            if not any(m.path == p and m.note == text and abs(m.t - t) < 2 for m in project.marks):
                new.append(Mark(p, t, text))
        message = f"Ghim thêm {len(new)} mốc." + (f" {failed} clip bị lỗi." if failed else "")
        if not new:
            self.status.set(message)
            return
        project.checkpoint()
        project.marks += new
        self.marks_changed(message)
        self.open_marks()
