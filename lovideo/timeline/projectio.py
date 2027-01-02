"""Xuất video và lưu / mở dự án timeline."""

import json
import threading
import time
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog
from tkinter import messagebox

from lovideo.timeline.audiofx import audio_filters, clean_fx, find_model
from lovideo.timeline.extras import Mark
from lovideo.timeline.titles import clean_titles
from lovideo.timeline.model import MAX_EXPORT_CLIPS, PROJECT_EXT, UPPER_TRACKS, Project, merged


AUTOSAVE = Path.home() / f".lo_video_tu_luu{PROJECT_EXT}"


class ProjectMixin:
    """Xuất video và lưu / mở dự án."""

    autosaved_at, restore_offered = 0.0, False

    def autosave_tick(self):
        """Gọi đều đặn từ pump: hỏi khôi phục một lần, rồi mỗi 30 giây lưu tạm nếu có thay đổi."""
        if not self.restore_offered:
            self.restore_offered, self.autosaved_at = True, time.monotonic()
            if AUTOSAVE.is_file():
                if messagebox.askyesno("Khôi phục", "Có dự án chưa lưu từ lần trước. Mở lại?", parent=self):
                    self.load_project(AUTOSAVE)
                    self.file, self.dirty = None, True
                else:
                    self.drop_autosave()
        elif self.dirty and not self.project.empty and time.monotonic() - self.autosaved_at >= 30:
            self.autosaved_at = time.monotonic()
            temp = AUTOSAVE.with_suffix(".tmp")
            try:  # ghi file tạm rồi đổi tên: mất điện giữa chừng không hỏng bản trước
                temp.write_text(json.dumps(self.project.to_json(self.options()), ensure_ascii=False),
                                encoding="utf-8")
                temp.replace(AUTOSAVE)
            except OSError:
                pass

    def drop_autosave(self):
        try:
            AUTOSAVE.unlink()
        except OSError:
            pass

    def export(self, output=None):
        pr = self.project
        upper = [replace(c) for c in pr.visible_upper()]
        if not pr.clips and not upper:
            self.status.set("Timeline chưa có clip nào đang hiện để xuất.")
            return
        clips = merged(pr.clips)
        count = len(clips) + len(upper)
        if count > MAX_EXPORT_CLIPS:
            messagebox.showerror("Quá nhiều đoạn", f"Timeline có {count} đoạn, nhiều hơn mức "
                                 f"{MAX_EXPORT_CLIPS} đoạn xuất được một lần.", parent=self)
            return
        ok, message = self.tools.export(clips, self.shape.get(), self.side.get(), self.fit.get(), upper, self.export_look(),
                                        audio_filters(self.audio_fx, find_model()),
                                        {**(output or {"fmt": "mp4"}), "titles": list(self.titles)})
        self.status.set(message)
        if not ok:
            messagebox.showinfo("Chưa xuất được", message, parent=self)

    def options(self):
        return {"shape": self.shape.get(), "side": self.side.get(), "fit": self.fit.get(), "audio": dict(self.audio_fx), "titles": list(self.titles)}

    def save_project(self):
        if self.project.empty:
            self.status.set("Timeline đang trống, chưa có gì để lưu.")
            return False
        path = filedialog.asksaveasfilename(parent=self, defaultextension=PROJECT_EXT,
                                            initialfile=Path(self.file).name if self.file else "du_an",
                                            filetypes=[("Dự án Lò Video", f"*{PROJECT_EXT}")])
        if not path:
            return False
        try:
            Path(path).write_text(json.dumps(self.project.to_json(self.options()),
                                             ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError as err:
            messagebox.showerror("Không lưu được", str(err), parent=self)
            return False
        self.file, self.dirty = path, False
        self.drop_autosave()
        self.title("Chỉnh sửa timeline · Lò Video")
        self.status.set(f"Đã lưu dự án: {Path(path).name}")
        return True

    def open_project(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("Dự án Lò Video", f"*{PROJECT_EXT}")])
        if path:
            self.load_project(path)

    def load_project(self, path):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            items = data["clips"] + data.get("upper", [])
            marks = [Mark(Path(m["path"]), float(m["t"]), str(m.get("note", ""))) for m in data.get("marks", [])]
            hidden = {int(t) for t in data.get("hidden", [])} & set(UPPER_TRACKS)
        except (OSError, ValueError, KeyError, TypeError):
            messagebox.showerror("Không mở được", "File dự án không đọc được hoặc không đúng định dạng.",
                                 parent=self)
            return
        if not self.project.empty and self.dirty and not messagebox.askyesno(
                "Mở dự án", "Dự án hiện tại chưa lưu sẽ bị thay thế. Tiếp tục?", parent=self):
            return
        for var, key in ((self.shape, "shape"), (self.side, "side"), (self.fit, "fit")):
            value = (data.get("options") or {}).get(key)
            if value in var.values:
                var.set(value)
        self.audio_fx = clean_fx((data.get("options") or {}).get("audio"))
        self.audio_changed()
        self.refresh_audio()
        self.project = Project()
        self.project.hidden = hidden
        self.project.marks = marks
        self.project.titles = clean_titles((data.get("options") or {}).get("titles"))
        self.title_sel = None
        self.refresh_marks()
        self.update_eyes()
        self.pause()
        self.edl_dirty = True
        self.sel, self.sel_track, self.t, self.file = None, 0, 0.0, path
        todo, missing = [], []
        for item in items:
            try:
                p, span = Path(item["path"]), (float(item["in"]), float(item["out"]))
                track = int(item.get("track", 0))
                place = (track, float(item["start"])) if track in UPPER_TRACKS else None
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
            if p.is_file():
                todo.append((p, span, place))
            else:
                missing.append(p.name)
        threading.Thread(target=self.read_many, args=(todo, False), daemon=True).start()
        self.dirty = False
        self.redraw()
        self.status.set("Đang mở dự án…" + (f" Không thấy {len(missing)} file: {', '.join(missing[:3])}"
                                            if missing else ""))
