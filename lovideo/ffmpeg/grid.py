"""Ghép nhiều camera lên một màn hình: chọn bố cục, dựng đồ thị lọc, tên ô, giờ quay, căn giờ, tiếng."""

import math

from lovideo.choices import AUDIO_PICK, GRID, LOUDNORM, NAME_MODES, SHAPES, TIME_FORMATS
from lovideo.ffmpeg.compose import fit_filter
from lovideo.ffmpeg.core import base_cmd, h264
from lovideo.ffmpeg.overlay import find_font, stamp_text, text_filter, write_text
from lovideo.ffmpeg.shottime import name_time, shot_start


def edges(total, parts):
    """Các mốc chia đều `total` thành `parts` phần, mốc nào cũng chẵn và khít, không hở một điểm ảnh."""
    return [round(total * i / parts / 2) * 2 for i in range(parts + 1)]


def grid_plan(n, layout, size, shape, infos):
    """Chọn khung ra và vị trí từng ô (x, y, rộng, cao) cho n camera.

    Tự động: khung được dựng theo tỉ lệ thật của các camera nên ô gần như không phải cắt
    hay thêm viền. Chọn Ngang/Dọc/Vuông thì khung cố định và số cột × hàng được chọn sao
    cho ô vẫn giống tỉ lệ camera nhất. Ô luôn bằng nhau; hàng cuối thiếu camera thì các ô
    của hàng đó giãn ra cho kín, không để lại khoảng đen."""
    clamp = lambda v, lo, hi: min(max(v, lo), hi)
    aspects = [clamp(i["w"] / i["h"], 0.4, 3.0) for i in infos]
    typical = sorted(aspects)[len(aspects) // 2]
    short = {"720p": 720, "480p": 480}.get(size, 1080)
    long_ = short * 16 // 9 // 2 * 2  # cạnh dài, luôn chẵn
    fixed = shape != SHAPES[0]
    bw, bh = {SHAPES[2]: (short, long_), SHAPES[3]: (short, short)}.get(shape, (long_, short))

    def canvas(aspect):  # khung tự động: vừa trong hộp bw×bh, đúng tỉ lệ `aspect`
        if fixed:
            return bw, bh
        w, h = (bw, bw / aspect) if aspect >= bw / bh else (bh * aspect, bh)
        return max(2, round(w / 2) * 2), max(2, round(h / 2) * 2)

    if layout == GRID[1] and n >= 2:  # 1 hình lớn + (n-1) hình nhỏ bằng nhau
        m, first = n - 1, aspects[0]
        rest = sorted(aspects[1:])[m // 2]
        w, h = canvas(first + rest / m)
        if w >= h:  # hình lớn bên trái, các hình nhỏ xếp dọc bên phải
            share = first / (first + rest / m)
            big = round(w * (share if not fixed else clamp(share, 0.5, 0.78)) / 2) * 2
            ys = edges(h, m)
            return w, h, [(0, 0, big, h)] + [(big, ys[k], w - big, ys[k + 1] - ys[k])
                                             for k in range(m)]
        big = round(clamp(w / first, 0.4 * h, 0.7 * h) / 2) * 2  # khung dọc: hình lớn ở trên
        xs = edges(w, m)
        return w, h, [(0, 0, w, big)] + [(xs[k], big, xs[k + 1] - xs[k], h - big)
                                         for k in range(m)]
    target = bw / bh if fixed else 16 / 9
    best = None
    for cols in range(n, 0, -1):  # hoà điểm thì ưu tiên xếp ngang (nhiều cột hơn)
        rows = -(-n // cols)
        last = n - cols * (rows - 1)
        score = abs(math.log(cols * typical / rows / target)) + 0.5 * math.log(cols / last)
        if best is None or score < best[0] - 1e-6:
            best = (score, cols, rows, last)
    _, cols, rows, last = best
    w, h = canvas(cols * typical / rows)
    ys, cells = edges(h, rows), []
    for r in range(rows):
        k = cols if r < rows - 1 else last
        xs = edges(w, k)
        cells += [(xs[c], ys[r], xs[c + 1] - xs[c], ys[r + 1] - ys[r]) for c in range(k)]
    return w, h, cells


def grid_extras(files, infos, names, stamp, align, work):
    """Chuẩn bị nhãn tên ô, đồng hồ giờ quay và độ lệch căn giờ: ghi các file chữ tạm vào `work`."""
    n = len(files)
    starts = [shot_start(f, i["dur"]) for f, i in zip(files, infos)]
    offsets = [0.0] * n
    if align:
        stamps = [name_time(f) for f in files]
        if None in stamps:
            bad = files[stamps.index(None)].name
            raise ValueError(f"Không đọc được giờ quay từ tên file '{bad}'. Tên cần có dạng "
                             "20261215_073121 (ngày rồi giờ) thì mới căn theo giờ quay được.")
        first = min(stamps)
        offsets = [t - first for t in stamps]
        if max(offsets) > 7200:
            raise ValueError("Các camera quay cách nhau hơn 2 giờ, không căn theo giờ quay được.")
        starts = [first] * n  # sau khi căn, mọi camera cùng chạy một đồng hồ
    x = {"offsets": offsets, "labels": [None] * n, "stamps": [None] * n}
    if names != NAME_MODES[0] or stamp:
        x["font"] = find_font()
    for i, f in enumerate(files):
        if names != NAME_MODES[0]:
            x["labels"][i] = write_text(work, f"lab{i}.txt",
                                        f"CAM {i + 1}" if names == NAME_MODES[1] else f.stem)
        if stamp:
            x["stamps"][i] = write_text(work, f"ts{i}.txt",
                                        stamp_text(starts[i], TIME_FORMATS["Ngày và giờ"]))
    return x


def grid_audio(infos, offsets, pick, norm):
    """Filter âm thanh cho ghép nhiều camera: lấy tiếng một camera hoặc trộn tất cả. Rỗng = không tiếng."""
    if pick == AUDIO_PICK[0]:
        return []

    def chain(i):
        ms = round(offsets[i] * 1000)
        delay = f",adelay={ms}|{ms}" if ms > 0 else ""
        return f"[{i}:a:0]aresample=48000,aformat=channel_layouts=stereo{delay}"
    tail = f",{LOUDNORM}" if norm else ""
    if pick == AUDIO_PICK[-1]:
        have = [i for i, info in enumerate(infos) if info["audio"]]
        if not have:
            raise ValueError("Không có camera nào có tiếng.")
        if len(have) == 1:
            return [f"{chain(have[0])}{tail}[aout]"]
        parts = [f"{chain(i)}[m{i}]" for i in have]
        mix = "".join(f"[m{i}]" for i in have)
        parts.append(f"{mix}amix=inputs={len(have)}:duration=longest:normalize=0,"
                     f"alimiter=limit=0.95{tail}[aout]")
        return parts
    k = AUDIO_PICK.index(pick) - 1
    if k >= len(infos):
        raise ValueError(f"Chỉ có {len(infos)} camera, không có Camera {k + 1}.")
    if not infos[k]["audio"]:
        raise ValueError(f"Camera {k + 1} không có tiếng.")
    return [f"{chain(k)}{tail}[aout]"]


def grid_graph(files, infos, layout, size, shape, fit, x=None):
    """Đồ thị filter xếp các camera lên một khung. Trả về (đồ thị, rộng, cao).
    `x` là kết quả grid_extras (tên ô, giờ quay, căn giờ), có thể bỏ trống."""
    w, h, cells = grid_plan(len(files), layout, size, shape, infos)
    try:
        fps = min(30.0, float(infos[0]["fps"]))
    except ValueError:
        fps = 15.0
    parts = []
    for i, (cx, cy, cw, ch) in enumerate(cells):
        src = f"[{i}:v:0]"
        if x and x["offsets"][i] > 0.01:  # camera bật muộn: giữ khung đầu cho tới khi tới giờ
            parts.append(f"{src}tpad=start_duration={x['offsets'][i]:.3f}:start_mode=clone[p{i}]")
            src = f"[p{i}]"
        parts.append(fit_filter(src, cw, ch, fit, f"c{i}"))
        cur, size_px, margin = f"[c{i}]", max(12, ch // 18), max(4, ch // 60)
        if x and x["labels"][i]:
            parts.append(text_filter(cur, f"l{i}", x["labels"][i], x["font"], size_px,
                                     "Trên trái", margin, False))
            cur = f"[l{i}]"
        if x and x["stamps"][i]:
            parts.append(text_filter(cur, f"s{i}", x["stamps"][i], x["font"], size_px,
                                     "Dưới trái", margin))
            cur = f"[s{i}]"
        parts.append(f"{cur}fps={fps:g},format=yuv420p[v{i}]")
    where = "|".join(f"{cx}_{cy}" for cx, cy, _, _ in cells)
    parts.append("".join(f"[v{i}]" for i in range(len(files)))
                 + f"xstack=inputs={len(files)}:layout={where}:fill=black[v]")
    return ";".join(parts), w, h


def grid_cmd(ffmpeg, files, infos, out, layout, size, shape, fit, pick, norm, x, q):
    """Xếp 2–5 camera lên một màn hình, mỗi ô được lấp kín theo cách đã chọn."""
    graph, _, _ = grid_graph(files, infos, layout, size, shape, fit, x)
    audio = grid_audio(infos, x["offsets"] if x else [0.0] * len(files), pick, norm)
    if audio:
        graph += ";" + ";".join(audio)
    cmd = base_cmd(ffmpeg)
    for f in files:
        cmd += ["-i", str(f)]
    cmd += ["-filter_complex", graph, "-map", "[v]"]
    if audio:
        cmd += ["-map", "[aout]"]
    return cmd + [*h264(q), str(out)]


def grid_still_cmd(ffmpeg, files, infos, layout, size, shape, fit, at, max_w, max_h, x=None):
    """Lệnh dựng đúng một khung hình xem thử (PNG ra stdout). Trả về (lệnh, (rộng, cao)).
    Lấy khung ở giây `at` bằng cách bỏ qua phía đầu khi xuất, nên đồng hồ trên hình đúng thật."""
    graph, w, h = grid_graph(files, infos, layout, size, shape, fit, x)
    graph += f";[v]scale={max_w}:{max_h}:force_original_aspect_ratio=decrease[p]"
    cmd = [ffmpeg, "-hide_banner", "-v", "error"]
    for f in files:
        cmd += ["-i", str(f)]
    return cmd + ["-filter_complex", graph, "-map", "[p]", "-ss", f"{at:.2f}", "-frames:v", "1",
                  "-f", "image2pipe", "-vcodec", "png", "-"], (w, h)
