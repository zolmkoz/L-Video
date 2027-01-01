"""Hằng số, bảng màu tối và cỡ chữ của trình chỉnh sửa timeline."""


FONT, FONT_B, FONT_BIG = ("Segoe UI", 9), ("Segoe UI", 9, "bold"), ("Segoe UI", 12, "bold")

# Bảng màu giao diện tối (tham khảo CapCut)
BG, PANEL, PANEL2, EDGE = "#0e0e10", "#1a1a1d", "#26262a", "#333338"

TEXT, MUTED, ACCENT, ACCENT_D, HOVER = "#e9e9e9", "#8d8d8d", "#2de2e6", "#0e6f73", "#333333"

CLIP_BG, RULER_BG, TRACK_BAND, CANVAS_BG = "#0f5f63", "#1a1a1d", "#202024", "#141416"

MIN_PPS, MAX_PPS = 0.005, 800.0  # điểm ảnh trên giây: 0,005 vẫn vừa video 24 giờ trong một màn hình

LAZY_THUMB_LIMIT = 1200.0  # file dài hơn (giây) thì ảnh thu nhỏ trích theo nhu cầu, chỉ ô đang thấy

TICK_STEPS = (0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200,
              14400, 21600, 43200, 86400)

GRAINS = (0.5, 1, 2, 5, 10, 30, 60, 120, 300, 600, 1800, 3600, 7200, 14400, 43200, 86400)

PROXY_Q = {"crf": 30, "preset": "ultrafast", "vabr": "96k"}  # bản phát thử: nhẹ và nhanh

PLAY_SPEEDS = ["0.5x", "1x", "1.5x", "2x", "4x", "8x", "16x", "32x", "60x", "100x"]
FAST_ABOVE = 4.0  # nhanh hơn mức này thì tắt tiếng và cho mpv bỏ bớt khung hình
KEYFRAME_ABOVE = 16.0  # nhanh hơn mức này thì chỉ giải mã khung then chốt

FILLER_SECONDS = 300  # độ dài video đen lấp khoảng trống khi xem trực tiếp

LIVE_PROXY_SECONDS = 180  # bản dựng thử của timeline dài chỉ lấy từng này giây tính từ đầu đọc
