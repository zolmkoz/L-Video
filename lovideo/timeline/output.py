"""Bảng Xuất: video (mp4…), chỉ tiếng, GIF, hoặc nén theo dung lượng."""

import tkinter as tk

from lovideo.ffmpeg.core import audio_args, video_args
from lovideo.timeline.constants import BG, FONT, MUTED, PANEL2, TEXT
from lovideo.timeline.widgets import Choice, flat_button

KINDS = {"Video": ["mp4", "mkv", "mov", "webm"], "Chỉ tiếng": ["mp3", "m4a", "wav"], "GIF": ["gif"]}


def apply_output(parts, video, audio, total, q, h264_args, output):
    """Phần cuối lệnh xuất theo kiểu đã chọn. `parts` là filtergraph, được thêm bộ lọc nếu cần."""
    fmt, mb = output["fmt"], output.get("mb")
    if fmt in KINDS["Chỉ tiếng"]:
        parts.append(f"{video}nullsink")
        return ["-map", audio, *audio_args(fmt, q)]
    if fmt == "gif":
        parts.append(f"{audio}anullsink")
        parts.append(f"{video}fps=12,scale=480:-2:flags=lanczos,split[ga][gb];[ga]palettegen[gp];"
                     "[gb][gp]paletteuse[gif]")
        return ["-map", "[gif]", "-loop", "0"]
    codec = video_args(fmt, q) if fmt == "webm" else list(h264_args(q))
    if mb:  # nén theo dung lượng: đổi mức chất lượng (crf) thành bitrate
        rate = int(mb * 8192 * 0.92 / total) - 96
        if rate < 50:
            raise ValueError(f"{mb:g} MB quá nhỏ cho video dài {total:.0f} giây.")
        i = codec.index("-crf")
        codec[i:i + 2] = ["-b:v", f"{rate}k", "-maxrate", f"{rate}k", "-bufsize", f"{rate * 2}k"]
        if fmt == "webm":
            del codec[codec.index("-b:v", i + 6):][:2]
        codec += ["-b:a", "96k"]
    return ["-map", video, "-map", audio, *codec]


class OutputMixin:
    """Cửa sổ chọn kiểu xuất."""

    def open_export(self):
        if self.project.empty:
            self.status.set("Timeline chưa có clip nào để xuất.")
            return
        win = tk.Toplevel(self, bg=BG)
        win.title("Xuất")
        win.transient(self)
        win.resizable(False, False)
        mb = tk.StringVar(win)

        def row(label, widget):
            tk.Label(win, text=label, bg=BG, fg=MUTED, font=FONT).grid(row=widget[1], column=0, sticky="w",
                                                                       padx=12, pady=6)
            widget[0].grid(row=widget[1], column=1, sticky="we", padx=12, pady=6)

        fmt = Choice(win, KINDS["Video"], width=12)
        kind = Choice(win, list(KINDS), width=12,
                      command=lambda: (fmt.set_values(KINDS[kind.get()]), fmt.set(KINDS[kind.get()][0])))
        kind.set("Video")
        fmt.set("mp4")
        row("Kiểu", (kind, 0))
        row("Định dạng", (fmt, 1))
        row("Nén còn (MB, trống = không)", (tk.Entry(win, textvariable=mb, width=10, bg=PANEL2, fg=TEXT,
                                                    insertbackground=TEXT, relief="flat"), 2))

        def go():
            text = mb.get().strip().replace(",", ".")
            try:
                size = float(text) if text and kind.get() == "Video" else None
                if size is not None and not size > 0:
                    raise ValueError
            except ValueError:
                self.status.set("Dung lượng MB phải là số lớn hơn 0.")
                return
            win.destroy()
            self.export({"fmt": fmt.get(), "mb": size})

        flat_button(win, "Xuất", go, accent=True, padx=24).grid(row=3, column=1, sticky="e", padx=12, pady=10)
