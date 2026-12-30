"""Các danh sách lựa chọn hiện trong giao diện và được các bộ dựng lệnh FFmpeg dùng chung."""


AUDIO = ("mp3", "m4a", "wav", "ogg", "opus", "flac")

VIDEO = ("mp4", "mkv", "mov", "webm")

SIZES = ["Giữ nguyên", "1080p", "720p", "480p"]

ORIENT_SIZES = ["1080p", "720p", "480p"]

RATIOS = {  # tên: (rộng, cao, đuôi tên file)
    "Dọc 9:16": (9, 16, "_doc"),
    "Ngang 16:9": (16, 9, "_ngang"),
    "Vuông 1:1": (1, 1, "_vuong"),
}

FITS = ["Nền mờ", "Viền đen", "Cắt vừa khung"]

FIT_MODES = ["Phủ kín (cắt mép)", "Nền mờ (thấy đủ hình)", "Kéo giãn (có thể méo)", "Viền đen"]

SHAPES = ["Tự động (khớp camera)", "Ngang 16:9", "Dọc 9:16", "Vuông 1:1"]

SHRINK = ["Tăng tốc (timelapse)", "Bỏ đoạn tĩnh"]

SPEEDS = ["2x", "4x", "8x", "16x", "32x", "60x", "100x"]

SENS = {"Nhạy cao": (384, 192), "Vừa": (768, 320), "Nhạy thấp": (1536, 640)}  # ngưỡng mpdecimate

ORIENT_PRESETS = {  # mẫu: (tỉ lệ, kiểu lấp khung, độ phân giải)
    "Tự chọn": None,
    "TikTok / Reels / Shorts": ("Dọc 9:16", "Nền mờ", "1080p"),
    "YouTube": ("Ngang 16:9", "Nền mờ", "1080p"),
    "Facebook / Instagram (vuông)": ("Vuông 1:1", "Nền mờ", "1080p"),
}

ZIP_PRESETS = {"Tự nhập": None, "Email · 10 MB": 10, "Zalo / Messenger · 25 MB": 25,
               "Gửi nhanh · 5 MB": 5}

CUT_MODES = ["Cắt một đoạn (Từ - Đến)", "Cắt nhiều đoạn",
             "Chia thành N phần bằng nhau", "Chia mỗi phần dài X"]

AUDIO_EXT = {".mp3", ".m4a", ".wav", ".ogg", ".opus", ".flac", ".aac", ".wma"}

MEDIA_EXT = AUDIO_EXT | {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".ts", ".mts", ".flv",
                         ".wmv", ".mpg", ".mpeg", ".dav", ".h264", ".3gp"}

MERGE_MODES = ["Nối tiếp nhau", "Nhiều camera trên 1 màn hình"]

GRID = ["Lưới đều", "1 hình lớn + các hình nhỏ"]

FIX = ["Sửa file lỗi", "Khử nhiễu hình & tiếng", "Làm sáng video tối", "Chống rung hình"]

REPAIR = ["Nhanh (đóng gói lại)", "Kỹ (nén lại, chậm hơn)"]

VDEN = {"Không": None, "Nhẹ": "hqdn3d=2:1.5:3:3", "Vừa": "hqdn3d=4:3:6:4.5",
        "Mạnh": "hqdn3d=8:6:10:8"}

ADEN = {"Không": None, "Nhẹ": "afftdn=nr=8:nf=-35", "Vừa": "afftdn=nr=15:nf=-30",
        "Mạnh": "afftdn=nr=25:nf=-25"}

LEVELS = ["Nhẹ", "Vừa", "Mạnh"]

BRIGHT = {  # làm sáng video tối; mức Vừa/Mạnh kèm giảm hạt vì kéo sáng làm nhiễu lộ rõ hơn
    "Nhẹ": "eq=brightness=0.04:contrast=1.08:gamma=1.15",
    "Vừa": "eq=brightness=0.06:contrast=1.15:gamma=1.35:saturation=1.1,hqdn3d=2:1.5:3:3",
    "Mạnh": "eq=brightness=0.08:contrast=1.2:gamma=1.7:saturation=1.15,hqdn3d=4:3:6:4.5"}

STAB = {"Nhẹ": "deshake=rx=16:ry=16", "Vừa": "deshake=rx=32:ry=32", "Mạnh": "deshake=rx=64:ry=64"}

LOUDNORM = "loudnorm=I=-16:TP=-1.5:LRA=11"  # chuẩn hoá về mức nghe thoải mái, như YouTube

POSITIONS = ["Trên trái", "Trên phải", "Dưới trái", "Dưới phải", "Giữa"]

TEXT_XY = {"Trên trái": "x={m}:y={m}", "Trên phải": "x=w-text_w-{m}:y={m}",
           "Dưới trái": "x={m}:y=h-text_h-{m}", "Dưới phải": "x=w-text_w-{m}:y=h-text_h-{m}",
           "Giữa": "x=(w-text_w)/2:y=(h-text_h)/2"}

LOGO_XY = {"Trên trái": "{m}:{m}", "Trên phải": "W-w-{m}:{m}", "Dưới trái": "{m}:H-h-{m}",
           "Dưới phải": "W-w-{m}:H-h-{m}", "Giữa": "(W-w)/2:(H-h)/2"}

TIME_FORMATS = {"Ngày và giờ": "%d/%m/%Y %H\\:%M\\:%S", "Chỉ giờ": "%H\\:%M\\:%S"}

LOGO_SIZES = ["5%", "10%", "15%", "20%", "30%"]

LOGO_ALPHAS = ["100%", "80%", "60%", "40%"]

NAME_MODES = ["Không ghi tên", "CAM 1, CAM 2…", "Tên file"]

AUDIO_PICK = ["Không tiếng", "Camera 1", "Camera 2", "Camera 3", "Camera 4", "Camera 5",
              "Trộn tất cả camera"]

MASK_STYLES = ["Làm mờ", "Mosaic (ô vuông)", "Phủ đen"]

TIME_SOURCES = ["Tên file (mặc định)", "Tự nhập"]
