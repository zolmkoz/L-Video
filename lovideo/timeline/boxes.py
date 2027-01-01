"""Khung AI trên xem trước: chụp khung mpv đang hiện, nhận dạng, vẽ ô lên OSD. Không ảnh hưởng file xuất."""

import subprocess
import tempfile
import threading
from pathlib import Path

from lovideo.config import NO_WINDOW
from lovideo.timeline.constants import ACCENT, TEXT
from lovideo.timeline.detect import LABELS, SIZE, Detector, find_model

COLORS = {"Người": "50FF50", "Xe máy": "00D7FF", "Ô tô": "E6E22D", "Xe buýt / tải": "D84FFF"}  # BGR


def ass_events(found, aspect, rect):
    """found: [(tên, điểm, khung trên ảnh SIZE×SIZE)]; aspect = rộng/cao video; rect = vùng video trên cửa sổ."""
    fw, fh = SIZE * min(aspect, 1), SIZE * min(1 / aspect, 1)
    left, top, right, bottom = rect
    lines = []
    for name, score, box in found:
        x0, x1 = (round(left + min(max(v / fw, 0), 1) * (right - left)) for v in (box[0], box[2]))
        y0, y1 = (round(top + min(max(v / fh, 0), 1) * (bottom - top)) for v in (box[1], box[3]))
        color = COLORS[name]
        lines.append(f"{{\\an7\\pos(0,0)\\bord2\\shad0\\1a&HFF&\\3c&H{color}&\\p1}}"
                     f"m {x0} {y0} l {x1} {y0} {x1} {y1} {x0} {y1}{{\\p0}}")
        lines.append(f"{{\\an1\\pos({x0},{y0 - 2})\\fs16\\bord2\\shad0\\1c&H{color}&\\3c&H000000&}}"
                     f"{name} {score:.0%}")
    return "\n".join(lines)


class BoxMixin:
    boxes_on = False
    boxes_busy = False
    boxes_key = None
    box_detector = None

    def toggle_boxes(self):
        if not self.boxes_on and (not self.player or find_model() is None):
            self.status.set("Khung AI cần libmpv và file mô hình trong assets.")
            return
        self.boxes_on, self.boxes_key = not self.boxes_on, None
        self.boxes_btn.config(fg=ACCENT if self.boxes_on else TEXT)
        if self.boxes_on:
            self.status.set("Đang bật khung AI…")
            self.boxes_tick()
        else:
            self.player.overlay("")

    def boxes_tick(self):
        """Chạy trên luồng giao diện: chỉ chụp khi hình đã đổi và lượt trước đã xong."""
        if self.closing or not self.boxes_on:
            return
        p = self.player
        key = tuple(p.get(n) for n in ("time-pos", "video-zoom", "video-pan-x", "video-pan-y",
                                       "osd-dimensions/w", "osd-dimensions/h", "path"))
        if p.ready and not self.boxes_busy and key != self.boxes_key:
            shot = Path(tempfile.gettempdir()) / f"lovideo_ai_{id(self)}.jpg"
            if p.command("screenshot-to-file", shot, "video"):
                self.boxes_busy, self.boxes_key = True, key
                threading.Thread(target=self.find_boxes, args=(shot,), daemon=True).start()
        self.after(150, self.boxes_tick)

    def find_boxes(self, shot):
        try:
            if self.box_detector is None:
                self.box_detector = Detector(find_model())
            np = self.box_detector.np
            fit = (f"scale={SIZE}:{SIZE}:force_original_aspect_ratio=decrease,"
                   f"pad={SIZE}:{SIZE}:0:0:color=0x727272,format=bgr24")
            data = subprocess.run([self.tools.ffmpeg, "-v", "error", "-i", str(shot), "-vf", fit, "-f", "rawvideo",
                                   "-"], capture_output=True, creationflags=NO_WINDOW, check=True).stdout
            frame = np.frombuffer(data, np.uint8).reshape(SIZE, SIZE, 3)
            self.q.put(("ai_boxes", self.box_detector.find(frame, list(LABELS))))
        except Exception as e:  # thiếu thư viện hoặc chụp khung lỗi
            self.q.put(("ai_boxes", str(e)))
        finally:
            shot.unlink(missing_ok=True)

    def show_boxes(self, found):
        self.boxes_busy = False
        if not self.boxes_on:
            return
        if isinstance(found, str):
            self.toggle_boxes()
            self.status.set(f"Không chạy được khung AI: {found}")
            return
        p = self.player
        w, h, ml, mt, mr, mb = (p.number(f"osd-dimensions/{n}") or 0 for n in ("w", "h", "ml", "mt", "mr", "mb"))
        dw, dh = self.video_size()
        p.overlay(ass_events(found, dw / dh, (ml, mt, w - mr, h - mb)), w, h)
        self.status.set(f"Khung AI ({self.box_detector.device}): thấy {len(found)} đối tượng.")
