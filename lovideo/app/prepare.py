"""Dựng lệnh FFmpeg cho từng loại việc (mỗi loại có thể gồm nhiều bước)."""

import tempfile
from pathlib import Path
from types import SimpleNamespace

from lovideo import timeline
from lovideo.choices import CUT_MODES, FIX, RATIOS, SHRINK
from lovideo.ffmpeg.compose import cut_cmd, fast_merge_cmd, fit_filter, merge_cmd, orient_cmd
from lovideo.ffmpeg.convert import compress_cmd, convert_cmd, copy_cmd
from lovideo.ffmpeg.core import base_cmd, h264
from lovideo.ffmpeg.cutting import cut_spans
from lovideo.ffmpeg.fixes import denoise_cmd, enhance_cmd, repair_cmd, shrink_cmd
from lovideo.ffmpeg.grid import grid_cmd, grid_extras
from lovideo.ffmpeg.overlay import mark_cmd, mask_cmd
from lovideo.ffmpeg.probe import probe
from lovideo.ffmpeg.shottime import shot_start
from lovideo.util import output_path


class PrepareMixin:
    """Chuẩn bị lệnh cho một việc theo loại của nó."""

    def prepare(self, group, opt, tmp):
        """Trả về danh sách (lệnh, file ra, độ dài để tính tiến độ) cho một việc."""
        src, q, kind = group[0], opt["q"], opt["kind"]
        folder = opt["folder"] or src.parent
        infos = [probe(self.ffmpeg, f) for f in group]
        ext = src.suffix.lstrip(".")
        if kind == "edit":
            out = output_path(folder, src.stem + "_bientap", opt["output"]["fmt"])
            canvas = timeline.canvas_size(opt["shape"], opt["side"], (opt["clips"] or opt["upper"])[0])
            cmd, total = timeline.export_cmd(
                SimpleNamespace(base_cmd=base_cmd, h264=h264, fit_filter=fit_filter),
                self.ffmpeg, opt["clips"], out, canvas, opt["fit"], q, opt["upper"], opt["look"], opt["sound_fx"], opt["output"])
            return [(cmd, out, total)]
        if kind == "cut":
            spans = cut_spans(opt, infos[0]["dur"])
            tag = "_cat" if opt["mode"] in CUT_MODES[:2] else "_phan"
            width, steps = len(str(len(spans))), []
            for n, (start, length) in enumerate(spans, 1):
                name = src.stem + (tag if len(spans) == 1 else f"{tag}{n:0{width}d}")
                out = output_path(folder, name, "mp4" if opt["exact"] else ext)
                cmd = (cut_cmd(self.ffmpeg, src, out, start, length, q) if opt["exact"]
                       else copy_cmd(self.ffmpeg, src, out, start, length))
                steps.append((cmd, out, length))
            return steps
        if kind == "shrink":
            if not infos[0]["video"] or not infos[0]["dur"]:
                raise ValueError("Không đọc được video.")
            fast = opt["mode"] == SHRINK[0]
            out = output_path(folder, src.stem + (f"_x{opt['speed']}" if fast else "_chuyendong"), "mp4")
            cmd = shrink_cmd(self.ffmpeg, src, out, infos[0], opt["mode"], opt["speed"],
                             opt["sens"], q)
            return [(cmd, out, infos[0]["dur"] / opt["speed"] if fast else 0)]
        if kind == "zip":
            if not infos[0]["video"] or not infos[0]["dur"]:
                raise ValueError("Không đọc được video.")
            if src.stat().st_size <= opt["mb"] * 1048576:
                raise ValueError("File đã nhỏ hơn dung lượng mong muốn, không cần nén.")
            out = output_path(folder, src.stem + "_nen", "mp4")
            cmd = compress_cmd(self.ffmpeg, src, out, infos[0], opt["mb"])
            return [(cmd, out, infos[0]["dur"])]
        if kind == "orient":
            if not infos[0]["video"] or not infos[0]["dur"]:
                raise ValueError("Không đọc được video.")
            out = output_path(folder, src.stem + RATIOS[opt["ratio"]][2], "mp4")
            cmd = orient_cmd(self.ffmpeg, src, out, opt["ratio"], opt["fit"], opt["side"], q)
            return [(cmd, out, infos[0]["dur"])]
        if kind == "merge" and opt["grid"]:
            for f, info in zip(group, infos):
                if not info["video"]:
                    raise ValueError(f"Không đọc được video: {f.name}")
            out = output_path(folder, src.stem + "_nhieucam", "mp4")
            x = grid_extras(group, infos, opt["names"], opt["stamp"], opt["align"],
                            tempfile.mkdtemp(dir=tmp))
            cmd = grid_cmd(self.ffmpeg, group, infos, out, opt["layout"], opt["size"],
                           opt["shape"], opt["fit"], opt["audio"], opt["norm"], x, q)
            total = max(d + info["dur"] for d, info in zip(x["offsets"], infos))
            return [(cmd, out, total)]
        if kind == "mark":
            if not infos[0]["video"] or not infos[0]["dur"]:
                raise ValueError("Không đọc được video.")
            out = output_path(folder, src.stem + "_chu", "mp4")
            cmd = mark_cmd(self.ffmpeg, src, out, infos[0], opt, tempfile.mkdtemp(dir=tmp),
                           opt["starts"][src] if opt.get("starts") else shot_start(src, infos[0]["dur"]), q)
            return [(cmd, out, infos[0]["dur"])]
        if kind == "mask":
            if not infos[0]["video"] or not infos[0]["dur"]:
                raise ValueError("Không đọc được video.")
            out = output_path(folder, src.stem + "_che", "mp4")
            cmd = mask_cmd(self.ffmpeg, src, out, infos[0], opt["regions"], opt["style"], q)
            return [(cmd, out, infos[0]["dur"])]
        if kind == "fix":
            if opt["mode"] == FIX[0]:
                out = output_path(folder, src.stem + "_sua", "mp4")
                return [(repair_cmd(self.ffmpeg, src, out, opt["repair"], q), out, infos[0]["dur"])]
            if not infos[0]["video"]:
                raise ValueError("Không đọc được video.")
            if opt["mode"] in FIX[2:]:
                bright = opt["mode"] == FIX[2]
                out = output_path(folder, src.stem + ("_sang" if bright else "_chongrung"), "mp4")
                cmd = enhance_cmd(self.ffmpeg, src, out, opt["mode"], opt["level"], q)
                return [(cmd, out, infos[0]["dur"])]
            out = output_path(folder, src.stem + "_khunhieu", "mp4")
            cmd = denoise_cmd(self.ffmpeg, src, out, infos[0], opt["vden"], opt["aden"], q)
            return [(cmd, out, infos[0]["dur"])]
        if kind == "video" and opt["fast"]:
            if opt["norm"]:
                raise ValueError("Đổi nhanh (không nén) không chuẩn hoá được âm lượng. "
                                 "Hãy bỏ tích một trong hai.")
            out = output_path(folder, src.stem, opt["fmt"])
            return [(copy_cmd(self.ffmpeg, src, out), out, infos[0]["dur"])]
        if kind != "merge":
            total = infos[0]["dur"]
            if kind == "gif":
                total = min(opt["length"], max(total - opt["start"], 0)) or opt["length"]
            out = output_path(folder, src.stem, opt["fmt"])
            cmd = convert_cmd(self.ffmpeg, src, out, opt["fmt"], opt["size"],
                              opt["start"], opt["length"], q, opt.get("norm", False))
            return [(cmd, out, total)]
        for f, info in zip(group, infos):
            if not info["video"] or not info["dur"]:
                raise ValueError(f"Không đọc được video: {f.name}")
        total = sum(info["dur"] for info in infos)
        if opt["fast"]:
            if opt["norm"]:
                raise ValueError("Ghép nhanh (không nén) không chuẩn hoá được âm lượng. "
                                 "Hãy bỏ tích một trong hai.")
            if len({(x["video"], x["w"], x["h"], x["fps"], x["audio"]) for x in infos}) > 1:
                raise ValueError("Các file khác thông số. Hãy bỏ tích Ghép nhanh rồi thử lại.")
            out = output_path(folder, src.stem + "_ghep", src.suffix.lstrip("."))
            cmd = fast_merge_cmd(self.ffmpeg, group, Path(tmp) / "list.txt", out)
            return [(cmd, out, total)]
        out = output_path(folder, src.stem + "_ghep", "mp4")
        return [(merge_cmd(self.ffmpeg, group, infos, out, opt["size"], q, opt["fit"], opt["norm"]), out, total)]
