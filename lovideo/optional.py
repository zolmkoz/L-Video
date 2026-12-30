"""Thư viện tuỳ chọn: thiếu thì app vẫn chạy, chỉ mất tính năng tương ứng.

Các module khác truy cập qua `optional.TkinterDnD` (không import thẳng tên) vì main() có thể đặt lại
TkinterDnD = None khi môi trường không hỗ trợ kéo thả."""
try:  # kéo thả file
    from tkinterdnd2 import DND_FILES, TkinterDnD
except ImportError:
    DND_FILES = TkinterDnD = None
try:  # tiếng báo khi xong việc (chỉ có trên Windows)
    import winsound
except ImportError:
    winsound = None
