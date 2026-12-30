"""Tính các đoạn cần cắt (một đoạn, nhiều đoạn, chia đều, chia theo độ dài)."""

from lovideo.choices import CUT_MODES
from lovideo.util import fmt_time


def cut_spans(opt, dur):
    """Danh sách (giây bắt đầu, độ dài) cần cắt cho một video có thời lượng dur."""
    if not dur:
        raise ValueError("Không đọc được độ dài video.")
    if opt["mode"] in CUT_MODES[:2]:
        for start, _ in opt["spans"]:
            if start >= dur:
                raise ValueError(f"Có đoạn bắt đầu từ {fmt_time(start)}, "
                                 f"vượt quá độ dài video ({fmt_time(dur)}).")
        return [(start, min(length, dur - start)) for start, length in opt["spans"]]
    if opt["mode"] == CUT_MODES[2]:
        size = dur / opt["parts"]
        return [(i * size, size) for i in range(opt["parts"])]
    size = opt["chunk"]
    if size >= dur:
        raise ValueError(f"Mỗi phần dài hơn cả video ({fmt_time(dur)}), không cần chia.")
    spans, start = [], 0.0
    while start < dur - 0.1:
        spans.append((start, min(size, dur - start)))
        start += size
    return spans
