"""Bộ phát video nhúng libmpv cho trình chỉnh sửa timeline của Lò Video.

Gọi thẳng libmpv bằng ctypes nên chỉ cần MỘT file thư viện (libmpv-2.dll trên Windows), không cần
cài thêm gói Python nào. Có thể đặt file đó cạnh file .exe (không cần build lại) hoặc đóng gói vào
exe bằng --add-binary. Không có thư viện thì find_library() trả về None và app dùng cách xem trước
bằng khung hình tĩnh.

Mọi hàm của MpvPlayer phải gọi từ cùng một luồng (luồng giao diện); poll() được gọi định kỳ.
"""
import ctypes
import ctypes.util
import locale
import os
import sys
from pathlib import Path

from lovideo.paths import search_dirs

WIN_NAMES = ("libmpv-2.dll", "mpv-2.dll", "libmpv.dll", "mpv-1.dll")
OTHER_NAMES = ("libmpv.so.2", "libmpv.so.1", "libmpv.so", "libmpv.2.dylib", "libmpv.dylib")
EV_NONE, EV_SHUTDOWN, EV_END_FILE, EV_FILE_LOADED = 0, 1, 7, 8
END_FILE_ERROR = 4


class MpvError(Exception):
    """Không dùng được libmpv (thiếu thư viện, sai phiên bản, khởi tạo lỗi…)."""


class _Event(ctypes.Structure):
    _fields_ = [("event_id", ctypes.c_int), ("error", ctypes.c_int),
                ("reply_userdata", ctypes.c_uint64), ("data", ctypes.c_void_p)]


class _EndFile(ctypes.Structure):
    _fields_ = [("reason", ctypes.c_int), ("error", ctypes.c_int)]


def library_dirs():
    """Các thư mục sẽ tìm thư viện: nơi tìm file đi kèm (kể cả assets/), rồi thư mục hiện tại."""
    return [str(d) for d in search_dirs()] + [os.getcwd()]


def find_library():
    """Đường dẫn thư viện libmpv, hoặc None nếu không có."""
    for folder in library_dirs():
        for name in WIN_NAMES if os.name == "nt" else OTHER_NAMES:
            found = Path(folder) / name
            if found.is_file():
                return str(found)
    return ctypes.util.find_library("mpv")


def edl_url(segments):
    """Địa chỉ edl:// để mpv phát liền mạch các đoạn (đường dẫn, giây vào, độ dài).
    Tên file được bọc theo độ dài (%n%) nên dấu phẩy, chấm phẩy, % hay tiếng Việt đều an toàn."""
    parts = []
    for path, start, length in segments:
        name = str(path)
        parts.append(f"%{len(name.encode('utf-8'))}%{name},{start:.3f},{length:.3f}")
    return "edl://" + ";".join(parts)


_lib = None
_x11 = {}


def guard_x11():
    """Chỉ Linux/X11: khi cửa sổ cha vừa bị huỷ, libmpv có thể còn hỏi hoặc huỷ cửa sổ của nó và Xlib mặc
    định kết thúc cả tiến trình vì lỗi BadWindow. Bỏ qua riêng lỗi đó, các lỗi khác vẫn xử lý như cũ.
    libmpv tự đặt lại trình xử lý lỗi khi mở/đóng cửa sổ hình, nên hàm này được gọi lại sau các lúc đó."""
    if not sys.platform.startswith("linux"):
        return
    if not _x11:
        try:
            xlib = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
        except OSError:
            return

        class XErrorEvent(ctypes.Structure):
            _fields_ = [("type", ctypes.c_int), ("display", ctypes.c_void_p),
                        ("resourceid", ctypes.c_ulong), ("serial", ctypes.c_ulong),
                        ("error_code", ctypes.c_ubyte), ("request_code", ctypes.c_ubyte),
                        ("minor_code", ctypes.c_ubyte)]

        handler_type = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(XErrorEvent))
        xlib.XSetErrorHandler.argtypes = [handler_type]
        xlib.XSetErrorHandler.restype = handler_type
        previous = [None]

        def handler(display, event):
            err = event.contents
            if err.error_code == 3:  # BadWindow: cửa sổ mpv/cửa sổ cha vừa bị huỷ, vô hại khi đang đóng
                return 0
            return previous[0](display, event) if previous[0] else 0

        _x11.update(xlib=xlib, previous=previous, callback=handler_type(handler))
    prev = _x11["xlib"].XSetErrorHandler(_x11["callback"])
    mine = ctypes.cast(_x11["callback"], ctypes.c_void_p).value
    if prev and ctypes.cast(prev, ctypes.c_void_p).value != mine:  # không tự nối vào chính mình
        _x11["previous"][0] = prev


def _fit_native(handle, width, height):
    """Đặt cỡ cửa sổ hình của mpv (HWND trên Windows, cửa sổ X11 trên Linux). mpv không phải lúc nào cũng
    tự co theo khung cha, nhất là sau khi nạp lại timeline, nên app chủ động ép cho đúng cỡ."""
    if os.name == "nt":
        user32 = ctypes.windll.user32
        user32.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        user32.SetWindowPos(handle, None, 0, 0, width, height, 0x0004 | 0x0010)  # NOZORDER | NOACTIVATE
        return
    if not sys.platform.startswith("linux"):
        return
    guard_x11()
    xlib = _x11.get("xlib")
    if xlib is None:
        return
    if "display" not in _x11:
        xlib.XOpenDisplay.restype, xlib.XOpenDisplay.argtypes = ctypes.c_void_p, [ctypes.c_char_p]
        xlib.XResizeWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_uint, ctypes.c_uint]
        xlib.XFlush.argtypes = [ctypes.c_void_p]
        _x11["display"] = xlib.XOpenDisplay(None)
    if _x11["display"]:
        xlib.XResizeWindow(_x11["display"], handle, width, height)
        xlib.XFlush(_x11["display"])


def _load():
    global _lib
    if _lib is not None:
        return _lib
    path = find_library()
    if not path:
        raise MpvError("Không tìm thấy libmpv (libmpv-2.dll).")
    if os.name == "nt" and os.path.isabs(path) and hasattr(os, "add_dll_directory"):
        try:
            os.add_dll_directory(os.path.dirname(path))
        except OSError:
            pass
    try:
        lib = ctypes.CDLL(path)
    except OSError as err:
        raise MpvError(f"Không nạp được {path}: {err}") from None
    c_void, c_char, c_int = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int
    try:
        lib.mpv_client_api_version.restype = ctypes.c_ulong
        if lib.mpv_client_api_version() >> 16 < 1:
            raise MpvError("Phiên bản libmpv quá cũ.")
        lib.mpv_create.restype = c_void
        for name, args, res in (
                ("mpv_initialize", [c_void], c_int),
                ("mpv_set_option_string", [c_void, c_char, c_char], c_int),
                ("mpv_set_property_string", [c_void, c_char, c_char], c_int),
                ("mpv_get_property_string", [c_void, c_char], c_void),
                ("mpv_free", [c_void], None),
                ("mpv_command", [c_void, ctypes.POINTER(ctypes.c_char_p)], c_int),
                ("mpv_wait_event", [c_void, ctypes.c_double], ctypes.POINTER(_Event)),
                ("mpv_terminate_destroy", [c_void], None),
                ("mpv_error_string", [c_int], ctypes.c_char_p)):
            fn = getattr(lib, name)
            fn.argtypes, fn.restype = args, res
    except AttributeError as err:
        raise MpvError(f"Thư viện libmpv thiếu hàm cần dùng: {err}") from None
    _lib = lib
    return lib


class _Value(ctypes.Union):
    _fields_ = [("string", ctypes.c_char_p), ("int64", ctypes.c_int64), ("list", ctypes.c_void_p)]


class _Node(ctypes.Structure):
    _fields_ = [("u", _Value), ("format", ctypes.c_int)]


class _NodeList(ctypes.Structure):
    _fields_ = [("num", ctypes.c_int), ("values", ctypes.POINTER(_Node)), ("keys", ctypes.POINTER(ctypes.c_char_p))]


class MpvPlayer:
    """Một bộ phát mpv. Nếu truyền wid (mã cửa sổ), hình được vẽ vào cửa sổ đó."""

    def __init__(self, wid=None, options=None):
        lib = self.lib = _load()
        if wid is not None:
            guard_x11()
        try:
            locale.setlocale(locale.LC_NUMERIC, "C")  # libmpv bắt buộc
        except locale.Error:
            pass
        self.h = lib.mpv_create()
        if not self.h:
            raise MpvError("Không tạo được bộ phát mpv.")
        self.ready, self.error, self.closed = False, None, False
        self.wid, self.guarded, self.fitted = wid, False, None
        self.want_start, self.want_paused = 0.0, True
        opts = {"terminal": "no", "idle": "yes", "keep-open": "yes", "pause": "yes",
                "input-default-bindings": "no", "input-vo-keyboard": "no", "input-cursor": "no", "osc": "no",
                "osd-level": "0", "hr-seek": "yes", "hwdec": "auto-safe", "sid": "no",
                "audio-display": "no", "cursor-autohide": "no"}
        if wid is not None:
            opts["wid"] = str(int(wid))
        opts.update(options or {})
        for name, value in opts.items():
            lib.mpv_set_option_string(self.h, name.encode(), str(value).encode())  # lỗi tuỳ chọn thì bỏ qua
        rc = lib.mpv_initialize(self.h)
        if rc < 0:
            msg = lib.mpv_error_string(rc).decode(errors="replace")
            lib.mpv_terminate_destroy(self.h)
            self.h = None
            raise MpvError(f"Khởi tạo mpv lỗi: {msg}")
        self.set("volume", "80")

    # ---- cấp thấp
    def set(self, name, value):
        return bool(self.h) and self.lib.mpv_set_property_string(
            self.h, name.encode(), str(value).encode()) >= 0

    def get(self, name):
        if not self.h:
            return None
        ptr = self.lib.mpv_get_property_string(self.h, name.encode())
        if not ptr:
            return None
        try:
            return ctypes.string_at(ptr).decode(errors="replace")
        finally:
            self.lib.mpv_free(ptr)

    def number(self, name):
        try:
            return float(self.get(name))
        except (TypeError, ValueError):
            return None

    def command(self, *args):
        if not self.h:
            return False
        arr = (ctypes.c_char_p * (len(args) + 1))(*[str(a).encode() for a in args], None)
        return self.lib.mpv_command(self.h, arr) >= 0

    def overlay(self, events, width=0, height=0):
        """Vẽ lớp phủ ASS (toạ độ theo điểm ảnh cửa sổ); chuỗi rỗng thì xoá. Lệnh này bắt buộc tham số có tên."""
        if not self.h:
            return False
        args = {"name": "osd-overlay", "id": 1, "format": "ass-events" if events else "none", "data": events,
                "res_x": int(width), "res_y": int(height)}
        values, keys = (_Node * len(args))(), (ctypes.c_char_p * len(args))(*[k.encode() for k in args])
        for node, value in zip(values, args.values()):
            if isinstance(value, str):
                node.format, node.u.string = 1, value.encode()  # MPV_FORMAT_STRING
            else:
                node.format, node.u.int64 = 4, value  # MPV_FORMAT_INT64
        items = _NodeList(len(args), values, keys)
        root = _Node()
        root.format, root.u.list = 8, ctypes.addressof(items)  # MPV_FORMAT_NODE_MAP
        fn = self.lib.mpv_command_node
        fn.argtypes, fn.restype = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p], ctypes.c_int
        return fn(self.h, ctypes.byref(root), None) >= 0

    # ---- phát
    def load(self, url, start=0.0, paused=True):
        """Nạp địa chỉ (thường là edl://…). Tải bất đồng bộ: `ready` thành True khi xong, rồi tự tua
        tới `start` và (nếu paused=False) bắt đầu phát."""
        self.ready, self.error, self.fitted = False, None, None
        self.want_start, self.want_paused = max(float(start), 0.0), paused
        self.set("pause", "yes")
        self.command("loadfile", url, "replace")

    def fit_window(self, width, height):
        """Ép cửa sổ hình của mpv đúng cỡ khung chứa (điểm ảnh). Trả về True nếu vừa áp dụng."""
        raw = self.get("window-id")
        if not raw or width < 2 or height < 2:
            return False
        try:
            handle = int(raw, 0)
        except ValueError:
            return False
        key = (handle, int(width), int(height))
        if key == self.fitted:
            return False
        self.fitted = key
        _fit_native(handle, int(width), int(height))
        return True

    def seek(self, t):
        t = max(float(t), 0.0)
        if not self.ready:  # chưa tải xong: nhớ lại, áp dụng khi tải xong
            self.want_start = t
            return
        self.command("seek", f"{t:.3f}", "absolute+exact")

    def play(self):
        self.want_paused = False
        if self.ready:
            self.set("pause", "no")

    def pause(self):
        self.want_paused = True
        self.set("pause", "yes")

    def set_sync(self, mixed):
        """Timeline trộn clip có tiếng với clip không tiếng thì mpv mất đồng hồ âm thanh và chạy
        nhanh hơn thực tế; khi đó cho hình chạy theo đồng hồ riêng (desync)."""
        self.set("video-sync", "desync" if mixed else "audio")

    def set_speed(self, value):
        self.set("speed", f"{float(value):g}")

    def set_volume(self, value):
        self.set("volume", int(min(max(value, 0), 130)))

    def stop(self):
        self.ready = False
        self.command("stop")

    def drain(self):
        """Lấy hết sự kiện đang chờ từ mpv (tải xong, lỗi, thoát)."""
        while self.h:
            ev = self.lib.mpv_wait_event(self.h, 0.0).contents
            if ev.event_id == EV_NONE:
                return
            if ev.event_id == EV_FILE_LOADED:
                self.ready = True
                if self.wid is not None and not self.guarded:
                    self.guarded = True
                    guard_x11()  # cửa sổ hình của mpv đã tạo xong
                if self.want_start > 0.001:
                    self.command("seek", f"{self.want_start:.3f}", "absolute+exact")
                if not self.want_paused:
                    self.set("pause", "no")
            elif ev.event_id == EV_END_FILE and ev.data:
                end = ctypes.cast(ev.data, ctypes.POINTER(_EndFile)).contents
                if end.reason == END_FILE_ERROR:
                    self.ready = False
                    self.error = self.lib.mpv_error_string(end.error).decode(errors="replace")
            elif ev.event_id == EV_SHUTDOWN:
                self.closed = True
                return

    def poll(self):
        """Trạng thái hiện tại: ready, error, pos (giây trên timeline), dur, paused, eof."""
        self.drain()
        if not self.ready:
            return {"ready": False, "error": self.error, "pos": None, "dur": None,
                    "paused": True, "eof": False}
        return {"ready": True, "error": None, "pos": self.number("time-pos"),
                "dur": self.number("duration"), "paused": self.get("pause") != "no",
                "eof": self.get("eof-reached") == "yes"}

    def close(self):
        if self.h:
            h, self.h = self.h, None
            self.lib.mpv_terminate_destroy(h)
            if self.wid is not None:
                guard_x11()
