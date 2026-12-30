"""Kiểm thử tự động của Lò Video. Chạy từ thư mục gốc dự án:

    python -m unittest discover -s tests -t .

Cần `ffmpeg` trong PATH (test tự tạo video mẫu bằng bộ nguồn lavfi). Test giao diện cần màn hình; trên
máy chủ không màn hình hãy chạy bằng `xvfb-run -a python -m unittest discover -s tests -t .`. Thiếu ffmpeg,
màn hình hay libmpv thì các test tương ứng tự bỏ qua."""
