"""Thanh dưới cửa sổ chính: thư mục lưu, GPU, chất lượng, chạy cùng lúc, tiến độ và các nút."""

import threading
import tkinter as tk
from tkinter import ttk

from lovideo.config import APP_NAME, AUTHOR, QUALITY, VERSION


def build_bottom(app, bottom, settings):
    """Dựng các điều khiển ở thanh dưới (thư mục lưu, GPU, chất lượng, tiến độ, Bắt đầu / Huỷ…)."""
    out = ttk.Frame(bottom)
    out.pack(fill="x", pady=(10, 0))
    app.folder = tk.StringVar(value=settings["folder"])
    if app.ui == "modern":
        ttk.Label(out, text="Lưu vào (để trống: cùng thư mục file gốc)").pack(side="left")
        ttk.Entry(out, textvariable=app.folder).pack(side="left", fill="x", expand=True, padx=8)
        ttk.Button(out, text="Chọn thư mục…", command=app.pick_folder).pack(side="left")
    else:
        ttk.Button(out, text="Thư mục lưu…", command=app.pick_folder).pack(side="left")
        ttk.Entry(out, textvariable=app.folder).pack(side="left", fill="x", expand=True,
                                                      padx=(8, 0))
        ttk.Label(bottom, text="Để trống: lưu cùng chỗ với file gốc").pack(anchor="w", pady=(4, 0))
    line = ttk.Frame(bottom)
    line.pack(fill="x", pady=(8, 0))
    app.use_gpu, app.encoders = tk.BooleanVar(value=settings["gpu"]), []
    app.gpu_note = tk.StringVar(value="Dùng GPU (đang dò card…)")
    app.gpu_box = ttk.Checkbutton(line, variable=app.use_gpu, command=app.save,
                                   textvariable=app.gpu_note, state="disabled")
    app.gpu_box.pack(side="left")
    threading.Thread(target=app.detect_cards, args=(app.ffmpeg,), daemon=True).start()
    if app.ui == "classic":  # kiểu cũ: GPU một dòng, chất lượng một dòng
        line = ttk.Frame(bottom)
        line.pack(fill="x", pady=(6, 0))
    ttk.Label(line, text="Chất lượng").pack(side="left", padx=(0 if app.ui == "classic" else 18, 6))
    app.quality = tk.StringVar(value=settings["quality"])
    box = ttk.Combobox(line, textvariable=app.quality, values=list(QUALITY), width=15,
                       state="readonly")
    box.pack(side="left")
    box.bind("<<ComboboxSelected>>", lambda e: app.save())
    ttk.Label(line, text="Chạy cùng lúc").pack(side="left", padx=(18, 6))
    app.parallel = tk.StringVar(value=str(settings["parallel"]))
    pbox = ttk.Combobox(line, textvariable=app.parallel, values=["1", "2"], width=3,
                        state="readonly")
    pbox.pack(side="left")
    pbox.bind("<<ComboboxSelected>>", lambda e: app.save())
    ttk.Label(line, text="file").pack(side="left", padx=4)
    app.sound = tk.BooleanVar(value=settings["sound"])
    ttk.Checkbutton(line, variable=app.sound, command=app.save,
                    text="Báo tiếng khi xong").pack(side="left", padx=(18, 0))
    app.progress = ttk.Progressbar(bottom, maximum=100)
    app.progress.pack(fill="x", pady=(12, 8))
    row = ttk.Frame(bottom)
    row.pack(fill="x")
    more = ttk.Menubutton(row, text="Thêm ▾")
    app.more = tk.Menu(more, tearoff=False)
    app.more.add_command(label="", command=app.sendto)
    app.more.add_command(label="Giới thiệu", command=app.about)
    app.more.add_separator()
    for ui, name in (("modern", "Hiện đại"), ("classic", "Cổ điển")):
        app.more.add_command(label=f"Giao diện: {name}" + (" ✓" if ui == app.ui else ""),
                              command=lambda u=ui: app.set_ui(u))
    more["menu"] = app.more
    more.pack(side="right")
    app.sendto_text()
    ttk.Button(row, text="Lịch sử", command=app.show_history).pack(side="right", padx=(0, 6))
    app.opener = ttk.Button(row, text="Mở thư mục", command=app.open_folder,
                             state="disabled")
    app.opener.pack(side="right", padx=6)
    ttk.Button(row, text="Huỷ", command=app.cancel).pack(side="right")
    app.go = ttk.Button(row, text="▶  Bắt đầu", style="Go.TButton", command=app.start)
    app.go.pack(side="right", padx=(0, 8))
    app.status = tk.StringVar(value="Sẵn sàng")
    if app.ui == "modern":
        ttk.Label(row, textvariable=app.status, wraplength=500, justify="left").pack(
            side="left", fill="x", expand=True)
    else:
        ttk.Label(bottom, textvariable=app.status, wraplength=800, justify="left").pack(
            anchor="w", before=row)
        ttk.Label(bottom, text=f"{APP_NAME} v{VERSION} · {AUTHOR}", style="Foot.TLabel").pack(
            anchor="w", pady=(6, 0))
