"""Thông tin app, nơi lưu cài đặt, mức chất lượng và cờ dùng chung."""

import json
import os
import subprocess
from pathlib import Path


APP_NAME = "Lò Video"  # tên hiện trên cửa sổ và trong phần Giới thiệu

AUTHOR = "Made by zolmkoz"  # người tạo app, hiện ở cuối cửa sổ và trong phần Giới thiệu

VERSION = "2.3"

SENDTO = Path(os.environ.get("APPDATA", ".")) / "Microsoft" / "Windows" / "SendTo" / "Lò Video.lnk"

SETTINGS = Path.home() / ".lo_video.json"  # nơi ghi nhớ cài đặt

QUALITY = {  # mức chất lượng: CRF/preset cho hình, bitrate hoặc mức nén cho tiếng
    "Nhỏ gọn": {"crf": 28, "preset": "fast", "vp9": 36, "vabr": "128k",
                "mp3": "5", "m4a": "128k", "ogg": "3", "opus": "96k"},
    "Cân bằng": {"crf": 23, "preset": "medium", "vp9": 32, "vabr": "160k",
                 "mp3": "2", "m4a": "192k", "ogg": "5", "opus": "128k"},
    "Cao (chậm hơn)": {"crf": 18, "preset": "slow", "vp9": 27, "vabr": "256k",
                       "mp3": "0", "m4a": "256k", "ogg": "7", "opus": "192k"},
}

DEFAULT_QUALITY = "Cân bằng"


def load_settings():
    try:
        data = json.loads(SETTINGS.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError
    except (OSError, ValueError):
        data = {}
    folder = data.get("folder")
    return {
        "folder": folder if isinstance(folder, str) and Path(folder).is_dir() else "",
        "gpu": bool(data.get("gpu", True)),
        "quality": data.get("quality") if data.get("quality") in QUALITY else DEFAULT_QUALITY,
        "sound": bool(data.get("sound", True)),
        "ui": "classic" if data.get("ui") == "classic" else "modern",
        "parallel": 2 if data.get("parallel") == 2 else 1,
        "tab": data["tab"] if isinstance(data.get("tab"), int) and data["tab"] >= 0 else 0,
    }


def save_settings(settings):
    try:
        SETTINGS.write_text(json.dumps(settings), encoding="utf-8")
    except OSError:
        pass


NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # ẩn cửa sổ đen trên Windows
