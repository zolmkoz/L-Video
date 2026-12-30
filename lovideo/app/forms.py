"""Đọc các ô nhập của tab để thành tuỳ chọn có kiểm tra lỗi."""

import re

from lovideo.choices import CUT_MODES
from lovideo.util import read_time


def parse_cut(tab):
    """Đọc các ô nhập của tab Cắt, trả về dict hoặc báo ValueError."""
    mode = tab.mode.get()
    if mode == CUT_MODES[0]:
        start, end = read_time(tab.start.get()), read_time(tab.end.get())
        if end <= start:
            raise ValueError("Giờ kết thúc phải sau giờ bắt đầu.")
        return {"mode": mode, "spans": [(start, end - start)]}
    if mode == CUT_MODES[1]:
        spans = []
        for piece in re.split(r"[;\n]+|,\s+", tab.ranges.get()):
            piece = piece.strip()
            if not piece:
                continue
            bits = re.split(r"\s*[-–—]\s*", piece)
            if len(bits) != 2:
                raise ValueError(f"Đoạn '{piece}' chưa đúng. "
                                 "Viết dạng 0:10-0:40, các đoạn cách nhau bằng dấu chấm phẩy.")
            start, end = read_time(bits[0]), read_time(bits[1])
            if end <= start:
                raise ValueError(f"Đoạn '{piece}': giờ kết thúc phải sau giờ bắt đầu.")
            spans.append((start, end - start))
        if not spans:
            raise ValueError("Chưa nhập đoạn nào. Viết dạng 0:10-0:40; 1:20-2:00.")
        return {"mode": mode, "spans": spans}
    if mode == CUT_MODES[2]:
        try:
            parts = int(tab.parts.get())
        except ValueError:
            parts = 0
        if not 2 <= parts <= 500:
            raise ValueError("Số phần phải là số nguyên từ 2 đến 500.")
        return {"mode": mode, "parts": parts}
    chunk = read_time(tab.chunk.get())
    if chunk < 1:
        raise ValueError("Mỗi phần phải dài ít nhất 1 giây.")
    return {"mode": mode, "chunk": chunk}
