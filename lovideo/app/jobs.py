"""Chạy việc: bắt đầu, hàng đợi, thử GPU rồi CPU, tiến độ, huỷ, tiếng báo và vòng lặp sự kiện giao diện."""

import os
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import messagebox

from lovideo import optional
from lovideo.app.forms import parse_cut
from lovideo.app.history import KIND_NAMES
from lovideo.choices import ADEN, FIX, MERGE_MODES, SIZES, TIME_SOURCES, VDEN
from lovideo.config import NO_WINDOW, QUALITY
from lovideo.ffmpeg.convert import GIF_STEPS, convert_cmd, gif_next_step
from lovideo.ffmpeg.gpu import GPUS, plan
from lovideo.ffmpeg.overlay import manual_stamp
from lovideo.ffmpeg.probe import explain_error, probe, with_probe
from lovideo.util import eta_text, fmt_time, to_seconds


class JobsMixin:
    """Bắt đầu và theo dõi các việc xử lý."""

    def start(self):
        tab = self.tabs[self.book.index("current")]
        if tab.kind == "edit":  # việc xuất nằm trong cửa sổ chỉnh sửa
            self.open_editor()
            return
        need = 2 if tab.kind == "merge" else 1
        grid = tab.kind == "merge" and tab.mode.get() == MERGE_MODES[1]
        if grid and len(tab.files) > 5:
            messagebox.showinfo("Quá nhiều camera", "Chế độ nhiều camera xếp tối đa 5 camera.")
            return
        if len(tab.files) < need:
            messagebox.showinfo("Thiếu file", f"Cần ít nhất {need} file được tick ☑ trong danh sách.")
            return
        opt = {"kind": tab.kind, "folder": self.folder.get(), "fmt": "gif",
               "size": SIZES[0], "start": 0, "length": 5, "q": QUALITY[self.quality.get()]}
        if tab.kind in ("audio", "video"):
            opt["fmt"] = tab.fmt.get()
            opt["norm"] = tab.norm.get()
        if tab.kind in ("video", "merge"):
            opt["size"] = tab.size.get()
        if tab.kind == "merge":
            opt.update(fast=tab.fast.get(), grid=grid, layout=tab.layout.get(),
                       audio=tab.audio.get(), shape=tab.shape.get(), fit=tab.fitm.get(),
                       names=tab.names.get(), stamp=tab.stamp.get(), align=tab.align.get(),
                       norm=tab.norm.get())
        if tab.kind == "video":
            opt["fast"] = tab.fast.get()
        if tab.kind == "orient":
            opt.update(ratio=tab.ratio.get(), fit=tab.fit.get(), side=tab.side.get())
        if tab.kind == "cut":
            opt["exact"] = tab.exact.get()
            try:
                opt.update(parse_cut(tab))
            except ValueError as e:
                messagebox.showerror("Sai thông tin cắt", str(e))
                return
        if tab.kind == "shrink":
            opt.update(mode=tab.mode.get(), speed=int(tab.speed.get()[:-1]), sens=tab.sens.get())
        if tab.kind == "fix":
            opt.update(mode=tab.mode.get(), repair=tab.repair.get(), vden=tab.vden.get(),
                       aden=tab.aden.get(), level=tab.level.get())
            if opt["mode"] == FIX[1] and VDEN[opt["vden"]] is None and ADEN[opt["aden"]] is None:
                messagebox.showerror("Chưa chọn", "Hãy chọn mức khử nhiễu hình hoặc tiếng.")
                return
        if tab.kind == "mark":
            opt.update(time=tab.use_time.get(), time_pos=tab.time_pos.get(),
                       time_fmt=tab.time_fmt.get(),
                       text=tab.text.get().strip() if tab.use_text.get() else "",
                       text_pos=tab.text_pos.get(), logo=tab.logo.get() if tab.use_logo.get() else "",
                       logo_pos=tab.logo_pos.get(), logo_pct=int(tab.logo_size.get()[:-1]),
                       logo_alpha=int(tab.logo_alpha.get()[:-1]))
            opt.update(time_manual=tab.time_src.get() == TIME_SOURCES[1], chain=tab.chain.get())
            if opt["time"] and opt["time_manual"]:
                try:
                    opt["manual_start"] = manual_stamp(v.get() for v in tab.t_parts)
                except (ValueError, OSError) as e:
                    messagebox.showerror("Sai ngày giờ", "Hãy gõ ngày, tháng, năm, giờ, phút, giây "
                                         f"là các số hợp lệ ({e}).")
                    return
            problem = None
            if not (opt["time"] or tab.use_text.get() or tab.use_logo.get()):
                problem = "Hãy tick ít nhất một mục cần chèn: giờ quay, chữ hoặc logo."
            elif tab.use_text.get() and not opt["text"]:
                problem = "Bạn đã tick Chèn chữ nhưng chưa nhập chữ."
            elif tab.use_logo.get() and not Path(opt["logo"] or ".").is_file():
                problem = "Bạn đã tick Chèn logo nhưng chưa chọn ảnh logo."
            if problem:
                messagebox.showerror("Chưa đủ thông tin", problem)
                return
        if tab.kind == "mask":
            if not tab.regions:
                messagebox.showerror("Chưa chọn vùng", "Bấm ‘Chọn vùng che…’ rồi khoanh vùng cần che.")
                return
            opt.update(regions=list(tab.regions), style=tab.style.get())
        if tab.kind == "zip":
            try:
                opt["mb"] = float(tab.mb.get().replace(",", "."))
                if not opt["mb"] > 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Sai dung lượng", "Nhập số MB lớn hơn 0.")
                return
        if tab.kind == "gif":
            try:
                opt["start"] = to_seconds(tab.start.get())
                opt["length"] = to_seconds(tab.length.get())
                if opt["start"] < 0 or opt["length"] <= 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Sai thời gian", "Nhập số giây hoặc dạng phút:giây.")
                return
            try:
                opt["gif_mb"] = float(tab.mb.get().strip().replace(",", ".") or 0)
                if not opt["gif_mb"] >= 0:
                    raise ValueError
            except ValueError:
                messagebox.showerror("Sai dung lượng", "Nhập số MB, hoặc 0 nếu không giới hạn.")
                return
        self.launch(tab, list(tab.files), opt)

    def launch(self, tab, files, opt):
        """Bắt đầu xử lý `files` với tuỳ chọn `opt` (dùng chung cho mọi chức năng và cho timeline)."""
        self.save()
        opt["encoders"] = list(self.encoders) if self.use_gpu.get() else []
        opt["parallel"] = int(self.parallel.get())
        self.cancelled = False
        self.active = tab
        for f in files:
            tab.set_cell(f, "state", "Chờ")
        self.go.config(state="disabled")
        threading.Thread(target=self.work, args=(list(files), opt), daemon=True).start()

    def mark(self, paths, text):
        self.events.put(("file", (self.active, list(paths), text)))

    def work(self, files, opt):
        groups = [files] if opt["kind"] in ("merge", "edit") else [[f] for f in files]
        if opt["kind"] == "mark" and opt.get("time_manual") and opt["time"]:
            at, opt["starts"] = opt["manual_start"], {}  # giờ bắt đầu của từng file theo thứ tự danh sách
            for f in files:
                opt["starts"][f] = at
                if opt["chain"]:
                    at += probe(self.ffmpeg, f)["dur"]
        self.events.put(("begin", len(groups)))
        with tempfile.TemporaryDirectory() as tmp:
            with ThreadPoolExecutor(max_workers=max(1, min(opt["parallel"], len(groups)))) as pool:
                results = list(pool.map(lambda a: self.job_run(a[0], a[1], opt, tmp),
                                        enumerate(groups)))
        done = sum(1 for r in results if r[0] == "ok")
        errors = [r[1] for r in results if r[0] == "err"]
        used = set().union(*(r[2] for r in results))
        self.events.put(("done", (done, len(groups), errors, used)))

    def job_run(self, jid, group, opt, tmp):
        """Xử lý một việc (một file, hoặc cả nhóm khi ghép). Có thể chạy song song."""
        used, problem, out, src, outs = set(), None, None, group[0], []
        extra = ""  # ghi chú thêm ở cột Trạng thái
        if self.cancelled:
            return "skip", "", used
        began, size_in = time.monotonic(), 0
        for f in group:
            try:
                size_in += f.stat().st_size
            except OSError:
                pass
        self.mark(group, "Đang xử lý…")
        try:
            steps = self.prepare(group, opt, tmp)
            for n, (cmd, out, total) in enumerate(steps, 1):
                part = f" · phần {n}/{len(steps)}" if len(steps) > 1 else ""
                self.mark(group, f"Đang xử lý{part}")
                ok, name, detail = self.encode(cmd, out, total, opt["encoders"], jid)
                if not ok:
                    out.unlink(missing_ok=True)
                    problem = explain_error(detail)
                    break
                if opt["kind"] == "gif" and opt.get("gif_mb"):
                    extra, problem = self.shrink_gif(src, out, total, opt, jid)
                    if problem or self.cancelled:
                        out.unlink(missing_ok=True)
                        break
                used.add(name)
                outs.append(out)
                self.last_folder, self.last_out = out.parent, out
        except (OSError, ValueError) as e:
            problem = str(e)
        self.events.put(("jobend", jid))
        status = "cancel" if self.cancelled else "ok" if problem is None else "err"
        size_out = 0
        for o in outs:
            try:
                size_out += o.stat().st_size
            except OSError:
                pass
        self.events.put(("history", {
            "t": time.time(), "status": status, "detail": problem or "", "srcs": [f.name for f in group],
            "kind": "Nhiều camera" if opt.get("grid") else KIND_NAMES.get(opt["kind"], opt["kind"]),
            "outs": [str(o) for o in outs] if status == "ok" else [], "size_in": size_in,
            "size_out": size_out if status == "ok" else 0, "secs": time.monotonic() - began,
            "engine": ", ".join(sorted(self.card_label(n) for n in used)),
            "retry": (self.active, list(group), opt) if status == "err" else None}))
        if self.cancelled:
            self.mark(group, "Đã huỷ")
            return "cancel", "", used
        if problem is None:
            note = extra
            if opt["kind"] == "shrink":  # cho biết video còn lại bao lâu
                note = f" · còn {fmt_time(round(probe(self.ffmpeg, out)['dur']))}"
            for f in group:
                self.box.outputs[f] = outs[0]
                self.box.errors.pop(f, None)
            self.mark(group, "Xong ✓" + note)
            return "ok", "", used
        self.box.errors[src] = problem
        self.mark(group, "Lỗi ✗")
        return "err", f"{src.name}: {problem}", used

    def shrink_gif(self, src, out, total, opt, jid):
        """Làm lại GIF với cỡ/khung hình/số màu thấp dần tới khi không quá mức MB đã chọn.
        Trả về (ghi chú, lỗi)."""
        limit, step = opt["gif_mb"] * 1_000_000, 0  # 1 MB = 1.000.000 byte: dưới mức theo mọi cách tính
        while not self.cancelled:
            size = out.stat().st_size
            if size <= limit:
                width, fps, _ = GIF_STEPS[step]
                return f" · {size / 1e6:.2f} MB" + (f" (≤{width}px, {fps} fps)" if step else ""), None
            step = gif_next_step(step, size, limit)
            if step is None:
                return "", (f"GIF vẫn lớn hơn {opt['gif_mb']:g} MB dù đã hạ hết mức. "
                            "Hãy giảm Độ dài.")
            cmd = convert_cmd(self.ffmpeg, src, out, "gif", opt["size"], opt["start"],
                              opt["length"], opt["q"], step=step)
            ok, _, detail = self.encode(cmd, out, total, [], jid)
            if not ok:
                return "", None if self.cancelled else explain_error(detail)
        return "", None

    def encode(self, cmd, out, total, encoders, jid):
        """Ghi ra file tạm .part, chỉ đổi tên khi xong hẳn. Thử card đồ họa trước, CPU cuối."""
        name, code, detail = "CPU", 1, ""
        part = out.with_name(f"{out.stem}.part{out.suffix}")
        part.unlink(missing_ok=True)
        cmd = with_probe(cmd[:-1] + [str(part)])
        with self.lock:
            self.tmps.add(part)
        try:
            for name, attempt in plan(cmd, encoders):
                self.events.put(("engine", self.card_label(name)))
                self.events.put(("progress", (jid, 0)))
                code, detail = self.run(attempt, total, jid)
                if code == 0 or self.cancelled:
                    break
                part.unlink(missing_ok=True)  # thử cách tiếp theo
            ok = code == 0 and not self.cancelled
            if ok:
                os.replace(part, out)
            else:
                part.unlink(missing_ok=True)
        finally:
            with self.lock:
                self.tmps.discard(part)
        return ok, name, detail

    def run(self, cmd, total, jid):
        if self.cancelled:  # đã bấm Huỷ trước khi kịp chạy
            return 1, ""
        with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as log:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log, text=True,
                                    stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
            with self.lock:
                self.procs.add(proc)
            try:
                if self.cancelled:
                    proc.kill()
                for line in proc.stdout:
                    key, _, value = line.strip().partition("=")
                    if key == "out_time_us" and not total:
                        self.events.put(("eta", "đang xử lý (chưa ước tính được thời gian)"))
                    if key == "out_time_us" and value.isdigit() and total:
                        self.events.put(("progress", (jid, min(int(value) / 1e4 / total, 100))))
                code = proc.wait()
            finally:
                with self.lock:
                    self.procs.discard(proc)
                proc.stdout.close()  # đóng ống đọc tiến độ ngay, không đợi bộ dọn rác
            log.seek(0)
            return code, log.read().strip()[-300:]

    def beep(self, failed):
        if optional.winsound is None:
            self.root.bell()
            return
        tones = ((440, 300), (330, 500)) if failed else ((784, 150), (988, 150), (1319, 350))

        def play():
            try:
                for freq, ms in tones:
                    optional.winsound.Beep(freq, ms)
            except RuntimeError:
                pass
        threading.Thread(target=play, daemon=True).start()

    def poll(self):
        while not self.events.empty():
            kind, data = self.events.get()
            if kind == "status":
                self.job = data
                self.status.set(data)
            elif kind == "gpu":
                self.encoders = data
                names = ", ".join(self.card_label(GPUS[e][0]) for e in data)
                self.gpu_note.set(f"Dùng GPU ({names})" if data
                                  else "Không có GPU phù hợp, dùng CPU")
                if data:
                    self.gpu_box.config(state="normal")
                else:
                    self.use_gpu.set(False)
            elif kind == "history":
                self.add_history(data)
            elif kind == "begin":
                self.njobs, self.finished, self.pct, self.began = data, 0, {}, time.monotonic()
            elif kind == "engine":
                self.engine = data
            elif kind == "jobend":
                self.finished += 1
                self.pct.pop(data, None)
            elif kind == "eta":
                self.status.set(f"Xong {self.finished}/{self.njobs} · {data}")
            elif kind == "progress":
                jid, percent = data
                self.pct[jid] = percent
                overall = (self.finished + sum(self.pct.values()) / 100) / self.njobs * 100
                self.progress["value"] = overall
                if overall >= 1:
                    left = (time.monotonic() - self.began) * (100 - overall) / overall
                    self.status.set(f"Xong {self.finished}/{self.njobs} · "
                                    f"{eta_text(overall, left)} ({self.engine})")
            elif kind == "info":
                tab, path, text = data
                tab.set_cell(path, "info", text)
            elif kind == "file":
                tab, paths, text = data
                for path in paths:
                    tab.set_cell(path, "state", text)
            elif kind == "frame":
                window, image = data
                window.show(image)
            elif kind == "layout":
                window, image, caption = data
                window.show(image, caption)
            else:  # done
                done, total, errors, used = data
                self.go.config(state="normal")
                if self.last_folder:
                    self.opener.config(state="normal")
                self.progress["value"] = 100 if done == total else 0
                self.status.set(("Đã huỷ. " if self.cancelled else "") + f"Xong {done}/{total}."
                                + (f" Đã xử lý bằng: {', '.join(sorted(self.card_label(u) for u in used))}." if used else ""))
                if self.sound.get() and not self.cancelled:
                    self.beep(bool(errors))
                if errors:
                    messagebox.showerror("Có lỗi", "\n\n".join(errors[:5]))
        self.root.after(100, self.poll)

    def cancel(self):
        self.cancelled = True
        with self.lock:
            for proc in list(self.procs):
                if proc.poll() is None:
                    proc.kill()
