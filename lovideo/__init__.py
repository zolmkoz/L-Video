"""Lò Video: chuyển đổi, cắt, ghép, chỉnh sửa timeline cho video và âm thanh, dùng FFmpeg.

Bố cục gói:
  config, choices, util, paths, optional  nền: cài đặt, danh sách lựa chọn, tiện ích, đường dẫn, thư viện tuỳ chọn
  ffmpeg/   dựng lệnh FFmpeg và đọc thông tin file (thuần Python, không đụng giao diện)
  ui/       widget dùng chung của cửa sổ chính (danh sách file, tab, điều hướng, cửa sổ xem trước nhỏ)
  app/      cửa sổ chính: window.py ghép các nhóm việc (theme, tab, jobs, prepare, history, system, editor)
  timeline/ trình chỉnh sửa timeline (mô hình, vẽ, sửa, phát, dự án)
  player/   trình phát mpv nhúng cho xem trước
Xem README.md mục "Cấu trúc mã nguồn".
"""
