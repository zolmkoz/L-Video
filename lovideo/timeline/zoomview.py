"""Khung xem trước: Ctrl + lăn chuột để phóng to, kéo để dời, chỉnh độ sáng và gamma khi xem."""

import math

from lovideo.timeline.extras import clamp_pan, zoom_pan


class ZoomMixin:
    """Chỉ đổi cách hiển thị của mpv, không đụng file gốc."""

    def over_preview(self):
        x, y = self.winfo_pointerx() - self.holder.winfo_rootx(), self.winfo_pointery() - self.holder.winfo_rooty()
        inside = 0 <= x < self.holder.winfo_width() and 0 <= y < self.holder.winfo_height()
        return (x, y) if inside else None

    def preview_wheel(self, e, direction=None):
        point = self.over_preview()
        if point is None or not self.player:
            return None
        step = direction if direction is not None else (1 if e.delta > 0 else -1)
        self.zoom_preview(1.25 if step > 0 else 0.8, point)
        return "break"

    def video_size(self):
        w, h = self.player.number("dwidth"), self.player.number("dheight")
        return (w, h) if w and h else (16, 9)

    def view_size(self):
        return max(self.holder.winfo_width(), 1), max(self.holder.winfo_height(), 1)

    def zoom_preview(self, factor, point=None):
        view = self.view_size()
        point = point or (view[0] / 2, view[1] / 2)
        self.vzoom, self.vpan = zoom_pan(self.vzoom, self.vpan, factor, point, view, self.video_size())
        self.apply_zoom()

    def apply_zoom(self):
        if not self.player:
            return
        self.player.set("video-zoom", f"{math.log2(self.vzoom):.4f}")
        self.player.set("video-pan-x", f"{self.vpan[0]:.4f}")
        self.player.set("video-pan-y", f"{self.vpan[1]:.4f}")
        self.zoom_label.config(text=f"{self.vzoom * 100:.0f}%")

    def pan_press(self, e=None):
        self.pan_from = self.over_preview()

    def pan_motion(self, e=None):
        point = self.over_preview()
        if not self.player or self.pan_from is None or point is None or self.vzoom <= 1:
            return
        view, video = self.view_size(), self.video_size()
        fit = min(view[0] / video[0], view[1] / video[1])
        self.vpan = tuple(
            clamp_pan(self.vpan[a] + (point[a] - self.pan_from[a]) / (video[a] * fit * self.vzoom),
                      video[a] * fit * self.vzoom, view[a]) for a in (0, 1))
        self.pan_from = point
        self.apply_zoom()

    def apply_look(self, value=None):
        if self.player:
            self.player.set("brightness", int(round(self.bright.get())))
            self.player.set("gamma", int(round(self.gamma.get())))

    def reset_look(self):
        self.vzoom, self.vpan = 1.0, (0.0, 0.0)
        self.bright.set(0)
        self.gamma.set(0)
        self.apply_zoom()
        self.apply_look()

    def export_look(self):
        """(độ sáng, gamma) để đưa vào file xuất, hoặc None."""
        if not self.player or not self.look_on_export.get():
            return None
        look = (round(self.bright.get()), round(self.gamma.get()))
        return look if any(look) else None
