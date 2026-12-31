"""Dữ liệu timeline: clip, dự án (chia, cắt, xoá, đổi thứ tự, hoàn tác) và các hàm thuần liên quan."""

from dataclasses import dataclass
from dataclasses import replace
from pathlib import Path


MIN_CLIP = 0.1  # clip ngắn nhất (giây)

MAX_EXPORT_CLIPS = 80  # mỗi đoạn là một đầu vào của FFmpeg, nhiều quá sẽ nặng máy

OUT_SHAPES = ["Theo clip đầu tiên", "Ngang 16:9", "Dọc 9:16", "Vuông 1:1"]

OUT_SIDES = ["Giữ nguyên", "1080p", "720p", "480p"]

PROJECT_EXT = ".lovproj"

UPPER_TRACKS = (1, 2)  # V2, V3: các đường xếp chồng lên đường chính V1 (track 0)


def fmt(t):
    """Giây → 'p:gg.d' hoặc 'g:pp:gg.d'."""
    t = max(float(t), 0.0)
    whole = int(t)
    tenth = min(int((t - whole) * 10 + 1e-6), 9)
    hours, rest = divmod(whole, 3600)
    minutes, seconds = divmod(rest, 60)
    base = f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"
    return f"{base}.{tenth}"


def parse_time(text):
    """'1:23:45', '83:45', '5025.5', '1:02:03,5' → giây; None nếu không hiểu."""
    text = text.strip().replace(",", ".")
    if not text:
        return None
    try:
        total = 0.0
        for part in text.split(":"):
            total = total * 60 + float(part)
    except ValueError:
        return None
    return total if total >= 0 else None


@dataclass
class Clip:
    """Một đoạn của một file nguồn, từ src_in tới src_out (giây trong file gốc)."""
    path: Path
    src_in: float
    src_out: float
    src_dur: float
    w: int = 0
    h: int = 0
    fps: str = "30"
    audio: bool = False
    track: int = 0  # 0 = đường chính; 1, 2 = đường xếp chồng
    start: float = 0.0  # giây bắt đầu trên timeline (chỉ dùng cho đường xếp chồng)

    @property
    def dur(self):
        return self.src_out - self.src_in

    @property
    def end(self):
        return self.start + self.dur


class Project:
    """Đường chính (V1) gồm các clip nối tiếp nhau; V2, V3 gồm các clip đặt tự do theo giây bắt đầu
    và che đường bên dưới. Có hoàn tác / làm lại.

    Mỗi clip được chỉ bằng (track, i): i là thứ tự trong lane(track)."""

    def __init__(self, clips=None):
        self.clips = list(clips or [])  # đường chính
        self.upper = []  # clip của V2, V3
        self.hidden = set()  # các đường đang ẩn (chỉ 1, 2)
        self.marks = []  # mốc sự việc (extras.Mark)
        self.titles = []  # chữ / logo / giờ quay (dict, chỉ thay chứ không sửa tại chỗ)
        self.undo_stack, self.redo_stack = [], []

    @property
    def empty(self):
        return not self.clips and not self.upper

    def lane(self, track):
        """Các clip của một đường, theo thứ tự thời gian."""
        if track == 0:
            return self.clips
        return sorted((c for c in self.upper if c.track == track), key=lambda c: c.start)

    def lane_starts(self, track):
        return self.starts() if track == 0 else [c.start for c in self.lane(track)]

    def visible_upper(self):
        """Clip V2, V3 không bị ẩn, đường thấp trước (đường sau đè lên đường trước)."""
        return [c for t in UPPER_TRACKS if t not in self.hidden for c in self.lane(t)]

    def base_total(self):
        return sum(c.dur for c in self.clips)

    def total(self):
        return max([self.base_total(), *(c.end for c in self.upper)])

    def starts(self):
        """Giây bắt đầu của từng clip đường chính."""
        out, at = [], 0.0
        for c in self.clips:
            out.append(at)
            at += c.dur
        return out

    def locate(self, t, track=0):
        """Giây t nằm ở clip nào của đường: (chỉ số, vị trí trong clip).
        Đường chính thì kẹp vào phạm vi; V2, V3 trả về None nếu t rơi vào khoảng trống."""
        if track:
            for i, c in enumerate(self.lane(track)):
                if c.start <= t < c.end - 1e-9:
                    return i, t - c.start
            return None
        if not self.clips:
            return None
        at = 0.0
        for i, c in enumerate(self.clips):
            if t < at + c.dur - 1e-9 or i == len(self.clips) - 1:
                return i, min(max(t - at, 0.0), c.dur)
            at += c.dur

    def snapshot(self):
        return [replace(c) for c in self.clips], [replace(c) for c in self.upper], list(self.marks), list(self.titles)

    def checkpoint(self):
        """Ghi lại trạng thái hiện tại để hoàn tác được. Gọi một lần trước khi bắt đầu sửa."""
        self.undo_stack.append(self.snapshot())
        del self.undo_stack[:-100]
        self.redo_stack.clear()

    def undo(self):
        if not self.undo_stack:
            return False
        self.redo_stack.append(self.snapshot())
        self.clips, self.upper, self.marks, self.titles = self.undo_stack.pop()
        return True

    def redo(self):
        if not self.redo_stack:
            return False
        self.undo_stack.append(self.snapshot())
        self.clips, self.upper, self.marks, self.titles = self.redo_stack.pop()
        return True

    def add(self, clip):
        self.checkpoint()
        self.clips.append(clip)

    def split(self, t, track=0):
        """Chia clip tại giây t. Trả về chỉ số clip bên phải, hoặc None nếu t quá sát mép clip."""
        loc = self.locate(t, track)
        if loc is None:
            return None
        i, off = loc
        c = self.lane(track)[i]
        if off < MIN_CLIP or c.dur - off < MIN_CLIP:
            return None
        self.checkpoint()
        cut = c.src_in + off
        if track:
            self.upper.append(replace(c, src_in=cut, start=c.start + off))
            c.src_out = cut
        else:
            self.clips[i:i + 1] = [replace(c, src_out=cut), replace(c, src_in=cut)]
        return i + 1

    def _drop(self, clip):
        """Bỏ đúng đối tượng clip này khỏi V2/V3 (hai clip giống hệt nhau vẫn là hai clip)."""
        self.upper = [c for c in self.upper if c is not clip]

    def delete(self, i, track=0):
        """Xoá clip. Đường chính thì các clip sau dồn lên; V2, V3 thì để lại khoảng trống."""
        self.checkpoint()
        if track:
            self._drop(self.lane(track)[i])
        else:
            del self.clips[i]

    def move(self, i, j):
        """Đưa clip i của đường chính tới vị trí j (tính sau khi đã bỏ clip i ra)."""
        if i == j:
            return False
        self.checkpoint()
        self.clips.insert(j, self.clips.pop(i))
        return True

    def free_start(self, track, start, dur, ignore=None):
        """Giây bắt đầu gần `start` nhất mà clip dài `dur` đặt vào đường không đè lên clip khác."""
        others = [c for c in self.lane(track) if c is not ignore]

        def fits(s):
            return s >= 0 and all(s + dur <= c.start + 1e-6 or s >= c.end - 1e-6 for c in others)
        start = max(start, 0.0)
        if fits(start):
            return start
        spots = [0.0, *(c.end for c in others), *(c.start - dur for c in others)]
        return min((s for s in spots if fits(s)), key=lambda s: abs(s - start))

    def place(self, track, i, to_track, start=0.0, gap=0):
        """Chuyển clip (track, i) sang đường to_track. Lên V2/V3 thì đặt tại giây `start` (tự né clip
        khác); về đường chính thì chèn vào khe `gap`. Trả về chỉ số mới của clip."""
        self.checkpoint()
        clip = self.lane(track)[i]
        if track:
            self._drop(clip)
        else:
            del self.clips[i]
        if not to_track:
            clip.track, clip.start = 0, 0.0
            self.clips.insert(gap, clip)
            return gap
        clip.start = self.free_start(to_track, start, clip.dur)
        clip.track = to_track
        self.upper.append(clip)
        return next(n for n, c in enumerate(self.lane(to_track)) if c is clip)

    def set_in(self, i, value, track=0):
        """Đặt điểm vào của clip (không ghi hoàn tác: dùng khi đang kéo mép).
        Ở V2, V3 mép phải đứng yên còn điểm bắt đầu dời theo, và không đè lên clip đứng trước."""
        c = self.lane(track)[i]
        low = 0.0
        if track:
            floor = self.lane(track)[i - 1].end if i else 0.0
            low = max(c.src_in - (c.start - floor), 0.0)
        new = min(max(value, low), c.src_out - MIN_CLIP)
        if track:
            c.start += new - c.src_in
        c.src_in = new

    def set_out(self, i, value, track=0):
        lane = self.lane(track)
        c = lane[i]
        high = c.src_dur
        if track and i + 1 < len(lane):
            high = min(high, c.src_in + lane[i + 1].start - c.start)
        c.src_out = max(min(value, high), c.src_in + MIN_CLIP)

    def trim_left_to(self, t, track=0):
        """Cắt bỏ phần đầu clip tới giây t. Trả về chỉ số clip, hoặc None."""
        loc = self.locate(t, track)
        if loc is None:
            return None
        i, off = loc
        c = self.lane(track)[i]
        if off <= 0.001 or c.dur - off < MIN_CLIP:
            return None
        self.checkpoint()
        c.src_in += off
        if track:
            c.start += off  # phần còn lại đứng yên đúng chỗ
        return i

    def trim_right_to(self, t, track=0):
        """Cắt bỏ phần đuôi clip từ giây t."""
        loc = self.locate(t, track)
        if loc is None:
            return None
        i, off = loc
        c = self.lane(track)[i]
        if off < MIN_CLIP or c.dur - off <= 0.001:
            return None
        self.checkpoint()
        c.src_out = c.src_in + off
        return i

    def to_json(self, options):
        def item(c):
            return {"path": str(c.path), "in": round(c.src_in, 3), "out": round(c.src_out, 3)}
        return {"app": "Lò Video", "version": 2, "options": options,
                "clips": [item(c) for c in self.clips],
                "upper": [{**item(c), "track": c.track, "start": round(c.start, 3)} for c in self.upper],
                "hidden": sorted(self.hidden),
                "marks": [{"path": str(m.path), "t": round(m.t, 3), "note": m.note} for m in self.marks]}


def flatten(project):
    """Đường nhìn thấy trên cùng theo thời gian, dùng để xem trực tiếp: mỗi đoạn là clip của đường cao
    nhất đang hiện tại lúc đó. Trả về [(clip hoặc None nếu trống, giây vào trong file, độ dài)]."""
    spans = [(c, s) for s, c in zip(project.starts(), project.clips)]
    spans += [(c, c.start) for c in project.visible_upper()]  # sau cùng = trên cùng
    total = project.total()
    edges = sorted({0.0, total, *(s for _, s in spans), *(s + c.dur for c, s in spans)})
    out = []
    for a, b in zip(edges, edges[1:]):
        if b - a < 0.002:
            continue
        mid = (a + b) / 2
        clip, at = next(((c, s) for c, s in reversed(spans) if s <= mid < s + c.dur), (None, a))
        src = clip.src_in + a - at if clip else 0.0
        last = out[-1] if out else None
        if last and (last[0] is clip is None or (
                last[0] and clip and last[0].path == clip.path and abs(last[1] + last[2] - src) < 0.002)):
            out[-1] = (last[0], last[1], last[2] + b - a)
        else:
            out.append((clip, src, b - a))
    return out


def window_upper(upper, t0, length):
    """Giống window_clips nhưng cho V2, V3: giữ phần nằm trong [t0, t0 + length), dời mốc về 0."""
    out, end = [], t0 + length
    for c in upper:
        lo, hi = max(c.start, t0), min(c.end, end)
        if hi - lo >= 0.02:
            out.append(replace(c, src_in=c.src_in + lo - c.start, src_out=c.src_in + hi - c.start,
                               start=lo - t0))
    return out


def merged(clips):
    """Gộp các clip liền kề cắt từ cùng một file mà không bỏ phần nào, để xuất ít đầu vào hơn."""
    out = []
    for c in clips:
        if out and out[-1].path == c.path and abs(out[-1].src_out - c.src_in) < 0.002:
            out[-1] = replace(out[-1], src_out=c.src_out)
        else:
            out.append(replace(c))
    return out


def window_clips(clips, t0, length):
    """Cắt timeline lấy khoảng [t0, t0 + length): các clip được cắt lại cho vừa khoảng đó.
    Dùng để dựng bản xem thử của timeline rất dài mà không phải dựng cả nhiều giờ."""
    out, at, end = [], 0.0, t0 + length
    for c in clips:
        a, b = at, at + c.dur
        at = b
        if b <= t0 or a >= end:
            continue
        lo, hi = max(a, t0), min(b, end)
        if hi - lo >= 0.02:
            out.append(replace(c, src_in=c.src_in + (lo - a), src_out=c.src_in + (hi - a)))
    return out


def canvas_size(shape, side, first):
    """Khung hình ra (rộng, cao), luôn là số chẵn."""
    short = None if side == OUT_SIDES[0] else int(side[:-1])
    if shape == OUT_SHAPES[0]:
        w, h = first.w or 1920, first.h or 1080
        if short:
            scale = short / min(w, h)
            w, h = w * scale, h * scale
    else:
        s = short or 1080
        long_ = s * 16 // 9
        w, h = {OUT_SHAPES[1]: (long_, s), OUT_SHAPES[2]: (s, long_), OUT_SHAPES[3]: (s, s)}[shape]
    return max(2, int(w) // 2 * 2), max(2, int(h) // 2 * 2)
