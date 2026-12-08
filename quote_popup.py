#!/usr/bin/env python3
"""명언알림 — Windows·Linux용 구현.

macOS 버전(QuotePopup.swift + install.sh + quote-popup)과 같은 동작을 Python 표준 라이브러리와
tkinter만으로 제공한다. 한 파일이 팝업, 상주 알림(daemon), qp 명령, 설치와 제거를 모두 맡는다.

    quote_popup.py install [간격(분)] [표시 시간(초)]
    quote_popup.py uninstall
    quote_popup.py preview [표시 시간(초)]
    quote_popup.py now | list | add '문구' ['출처'] | timing [간격 표시 시간] | help
    quote_popup.py popup <폴더> [표시 시간(초)] [번호]      (상주 알림이 실행)
    quote_popup.py daemon <폴더>                            (자동 실행이 실행)
"""
from __future__ import annotations

import contextlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Iterator, List, NamedTuple, Optional

APP_NAME = "Quote Popup"
APP_ID = "io.github.geunyoung0120.quote-popup"
DEFAULT_INTERVAL = 25.0
DEFAULT_DURATION = 7.0
MANUAL_INTERVAL = 25.0  # qp now 뒤 첫 알림까지의 화면 사용 시간(분). macOS 버전과 같다.
SECTION = "명언 목록"
SEPARATOR = " — "
# Swift CharacterSet.whitespaces / .newlines 와 같은 범위
WHITESPACE = " \t\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000"
NEWLINES = "\n\r\u2028\u2029\x0b\x0c\x85"
LINE_BREAK = re.compile("[" + NEWLINES + "]")
NUMBER = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?\Z")

SCRIPT = Path(__file__).resolve()
SOURCE_DIR = SCRIPT.parent
IS_WINDOWS = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

LOCK_FILE = "daemon.lock"
LOG_FILE = "daemon.log"
NOW_REQUEST = "request-now"
STOP_REQUEST = "request-stop"
QP_MARKER = "Quote Popup qp command (" + APP_ID + ")"


def say(message: str, error: bool = False) -> None:
    stream = sys.stderr if error else sys.stdout
    if stream is None:  # pythonw 에는 콘솔이 없다
        return
    try:
        print(message, file=stream)
    except UnicodeEncodeError:
        print(message.encode(stream.encoding or "ascii", "replace").decode(stream.encoding or "ascii"), file=stream)


# MARK: - 명언 읽기 (quotes.md 의 "- 문구 — 출처" 줄)

class Quote(NamedTuple):
    text: str
    author: str


def read_text(path: Path) -> str:
    return path.read_bytes().decode("utf-8-sig")


def parse_quotes(raw: str) -> List[Quote]:
    quotes: List[Quote] = []
    in_list = False
    for line in LINE_BREAK.split(raw):
        t = line.strip(WHITESPACE)
        if t.startswith("## "):
            in_list = SECTION in t
            continue
        if not in_list or not t.startswith("- "):
            continue
        body = t[2:]
        cut = body.rfind(SEPARATOR)
        if cut >= 0:
            quotes.append(Quote(body[:cut].strip(WHITESPACE), body[cut + len(SEPARATOR):].strip(WHITESPACE)))
        else:
            quotes.append(Quote(body, ""))
    return quotes


def load_quotes(path: Path) -> List[Quote]:
    try:
        return parse_quotes(read_text(path))
    except (OSError, UnicodeDecodeError):
        return []


def pick_quote(quotes: List[Quote], state_file: Path) -> Optional[Quote]:
    """직전에 띄운 명언은 (2개 이상이면) 연속으로 나오지 않게 고른다."""
    if not quotes:
        return None
    try:
        last = int(state_file.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        last = -1
    avoid_last = len(quotes) > 1 and 0 <= last < len(quotes)
    draw = random.randrange(len(quotes) - (1 if avoid_last else 0))
    index = draw + 1 if avoid_last and draw >= last else draw
    with contextlib.suppress(OSError):
        state_file.write_text(str(index), encoding="utf-8")
    return quotes[index]


# MARK: - 파일 잠금과 원자적 쓰기

class LockBusy(Exception):
    pass


@contextlib.contextmanager
def file_lock(path: Path, blocking: bool = True) -> Iterator[int]:
    fd = os.open(str(path), os.O_CREAT | os.O_RDWR, 0o600)
    locked = False
    try:
        if IS_WINDOWS:
            import msvcrt
            while True:
                try:
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    locked = True
                    break
                except OSError:
                    if not blocking:
                        raise LockBusy() from None
                    time.sleep(0.05)
        else:
            import fcntl
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
                locked = True
            except BlockingIOError:
                raise LockBusy() from None
        yield fd
    finally:
        if locked and IS_WINDOWS:
            import msvcrt
            with contextlib.suppress(OSError):
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        os.close(fd)


def atomic_write(path: Path, data: bytes, mode: int = 0o644) -> None:
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-", suffix=path.suffix)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        if not IS_WINDOWS:
            os.chmod(tmp, mode)
        for attempt in range(40):
            try:
                os.replace(tmp, str(path))
                return
            except PermissionError:  # Windows: 다른 프로세스가 잠깐 열고 있으면 교체가 거부된다
                if attempt == 39:
                    raise
                time.sleep(0.05)
    finally:
        with contextlib.suppress(OSError):
            os.unlink(tmp)


# MARK: - 명언 추가

class QuoteError(Exception):
    pass


INVALID_ENTRY = "명언과 출처는 비어 있지 않은 한 줄로 입력하세요. 문구 안에 ‘ — ’는 사용할 수 없습니다."


def add_quote(text: str, author: Optional[str], path: Path) -> None:
    fields = [f for f in (text, author) if f is not None]
    if not all(f and not LINE_BREAK.search(f) and SEPARATOR not in f for f in fields):
        raise QuoteError(INVALID_ENTRY)

    with file_lock(path.with_name(path.name + ".lock")):
        lines = read_text(path).split("\n")

        def heading(line: str) -> str:
            return line.strip(WHITESPACE + NEWLINES)

        sections = [i for i, line in enumerate(lines) if heading(line).startswith("## ") and SECTION in heading(line)]
        if not sections:
            raise QuoteError("명언 목록 제목을 찾지 못했습니다.")
        section = sections[-1]
        insertion = next((i for i in range(section + 1, len(lines)) if heading(lines[i]).startswith("## ")), len(lines))
        while insertion > section + 1 and heading(lines[insertion - 1]) == "":
            insertion -= 1
        if lines[-1] != "":
            lines.append("")
        lines.insert(insertion, "- " + SEPARATOR.join(fields))
        atomic_write(path, "\n".join(lines).encode("utf-8"))


def remove_quote(number: int, path: Path) -> Quote:
    """qp list 의 번호(1부터)에 해당하는 명언 줄을 지우고, 지운 명언을 돌려준다."""
    with file_lock(path.with_name(path.name + ".lock")):
        lines = read_text(path).split("\n")
        # parse_quotes 와 같은 규칙으로 읽되, 각 명언이 몇 번째 "\n" 줄에 있는지 함께 기록한다.
        found = []
        in_list = False
        for index, line in enumerate(lines):
            segments = LINE_BREAK.split(line)
            shared = sum(1 for segment in segments if segment.strip(WHITESPACE)) > 1
            for segment in segments:
                t = segment.strip(WHITESPACE)
                if t.startswith("## "):
                    in_list = SECTION in t
                    continue
                if in_list and t.startswith("- "):
                    found.append((index, parse_quotes("## " + SECTION + "\n" + t)[0], shared))
        if not found:
            raise QuoteError("등록된 명언이 없습니다.")
        if not 1 <= number <= len(found):
            raise QuoteError("명언 번호는 1부터 {} 사이로 입력하세요. 번호는 qp list에서 확인할 수 있습니다.".format(len(found)))
        index, quote, shared = found[number - 1]
        if shared:
            raise QuoteError("이 명언은 다른 줄과 붙어 있어 삭제할 수 없습니다. quotes.md를 직접 편집하세요.")
        del lines[index]
        atomic_write(path, "\n".join(lines).encode("utf-8"))
        return quote


# MARK: - 팝업 시간 설정 (timing.json)

def format_number(value: float) -> str:
    return repr(float(value))  # Swift 의 "\(Double)" 과 같은 표기 (25.0, 0.5, 1e-05)


def parse_number(text: str) -> Optional[float]:
    return float(text) if NUMBER.match(text) else None


class Timing(NamedTuple):
    interval: float
    duration: float

    @property
    def valid(self) -> bool:
        return (math.isfinite(self.interval) and 0 < self.interval <= 1440
                and math.isfinite(self.duration) and 0 < self.duration <= 3600)

    @staticmethod
    def parse(interval: str, duration: str) -> Optional["Timing"]:
        minutes, seconds = parse_number(interval), parse_number(duration)
        if minutes is None or seconds is None:
            return None
        timing = Timing(minutes, seconds)
        return timing if timing.valid else None

    @staticmethod
    def read(directory: Path) -> Optional["Timing"]:
        try:
            raw = json.loads(read_text(directory / "timing.json"))
            timing = Timing(float(raw["interval"]), float(raw["duration"]))
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return timing if timing.valid else None

    def write(self, directory: Path) -> None:
        data = json.dumps({"interval": self.interval, "duration": self.duration})
        atomic_write(directory / "timing.json", data.encode("utf-8"))

    @property
    def description(self) -> str:
        return "화면 사용 시간 {}분마다 {}초 동안 표시".format(format_number(self.interval), format_number(self.duration))


FALLBACK_TIMING = Timing(DEFAULT_INTERVAL, DEFAULT_DURATION)
TIMING_RANGE = "간격은 0 초과 1440 이하(분), 표시 시간은 0 초과 3600 이하(초)로 입력하세요."


# MARK: - 경로

def data_dir() -> Path:
    override = os.environ.get("QUOTE_POPUP_HOME")
    if override:
        return Path(override)
    if IS_WINDOWS:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / APP_NAME
    if IS_MAC:
        # macOS 에는 Swift 버전이 설치된다. 같은 폴더를 건드리지 않도록 이 스크립트는 따로 쓴다.
        return Path.home() / "Library" / "Application Support" / (APP_NAME + " (Python)")
    xdg = os.environ.get("XDG_DATA_HOME", "")
    base_dir = Path(xdg) if os.path.isabs(xdg) else Path.home() / ".local" / "share"
    return base_dir / "quote-popup"


def config_home() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME", "")
    return Path(xdg) if os.path.isabs(xdg) else Path.home() / ".config"


def install_command() -> str:
    return "install.cmd" if IS_WINDOWS else "./install.sh"


# MARK: - 화면 사용 여부 (잠금 화면과 화면이 꺼진 시간은 세지 않음)

def windows_screen_active() -> bool:
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.OpenInputDesktop.restype = wintypes.HANDLE
    user32.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    user32.GetUserObjectInformationW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p,
                                                 wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    user32.CloseDesktop.argtypes = [wintypes.HANDLE]
    desktop = user32.OpenInputDesktop(0, False, 0x0001)  # DESKTOP_READOBJECTS
    if not desktop:
        return False  # 잠금 화면(Winlogon)이거나 다른 사용자로 전환된 세션
    try:
        name = ctypes.create_unicode_buffer(256)
        needed = wintypes.DWORD()
        if user32.GetUserObjectInformationW(desktop, 2, ctypes.addressof(name), ctypes.sizeof(name),  # UOI_NAME
                                             ctypes.byref(needed)):
            return name.value.lower() == "default"
        return True
    finally:
        user32.CloseDesktop(desktop)


def run_quiet(args: List[str]) -> Optional[str]:
    try:
        result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=3,
                                universal_newlines=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout if result.returncode == 0 else None


def linux_screen_active() -> bool:
    if shutil.which("loginctl"):
        session = os.environ.get("XDG_SESSION_ID") or "auto"
        out = run_quiet(["loginctl", "show-session", session, "-p", "Active", "-p", "LockedHint"])
        if out:
            props = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
            if props.get("Active") == "no" or props.get("LockedHint") == "yes":
                return False
    if os.environ.get("DISPLAY") and shutil.which("xset"):
        out = run_quiet(["xset", "q"])
        if out and re.search(r"Monitor is (Off|in Standby|in Suspend)", out):
            return False
    return True


class ActivityProbe:
    def __init__(self) -> None:
        self.checked = -math.inf
        self.value = True

    def active(self) -> bool:
        if os.environ.get("QUOTE_POPUP_ASSUME_ACTIVE") == "1":
            return True
        now = time.monotonic()
        if now - self.checked >= 1.0:
            self.checked = now
            try:
                self.value = windows_screen_active() if IS_WINDOWS else (True if IS_MAC else linux_screen_active())
            except Exception:  # 확인할 수 없으면 사용 중으로 본다
                self.value = True
        return self.value


# MARK: - 상주 모드: 화면이 켜져 있던 시간만 세어서 주기마다 명언 띄우기

def gui_python() -> str:
    exe = Path(sys.executable)
    if IS_WINDOWS:
        windowless = exe.with_name("pythonw.exe")
        if windowless.exists():
            return str(windowless)
    return str(exe)


def background_flags() -> int:
    if IS_WINDOWS:
        return subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    return 0


def consume(path: Path) -> bool:
    try:
        path.unlink()
        return True
    except OSError:
        return False


def daemon_running(home: Path) -> bool:
    if not (home / LOCK_FILE).exists():
        return False
    try:
        with file_lock(home / LOCK_FILE, blocking=False):
            return False
    except LockBusy:
        return True
    except OSError:
        return False


def run_daemon(home: Path) -> int:
    home.mkdir(parents=True, exist_ok=True)
    log_path = home / LOG_FILE
    with contextlib.suppress(OSError):
        if log_path.stat().st_size > 512 * 1024:
            log_path.unlink()

    def log(message: str) -> None:
        line = "[{}] {}\n".format(time.strftime("%Y-%m-%d %H:%M:%S"), message)
        with contextlib.suppress(OSError):
            with open(str(log_path), "a", encoding="utf-8") as f:
                f.write(line)

    try:
        lock = file_lock(home / LOCK_FILE, blocking=False)
        lock.__enter__()
    except LockBusy:
        log("이미 실행 중인 알림이 있어 종료")
        return 0

    for stale in (NOW_REQUEST, STOP_REQUEST):
        consume(home / stale)
    probe = ActivityProbe()
    popup: Optional[subprocess.Popen] = None
    on_time = 0.0
    last_tick = time.monotonic()
    manual_cycle = False

    def show_quote(duration: float) -> bool:
        nonlocal popup
        if not load_quotes(home / "quotes.md"):
            log("표시 실패: 명언 목록이 비어 있습니다")
            return False
        try:
            process = subprocess.Popen([gui_python(), str(SCRIPT), "popup", str(home), repr(duration)],
                                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL, creationflags=background_flags())
        except OSError as error:
            log("표시 실패: {}".format(error))
            return False
        if popup is not None and popup.poll() is None:
            popup.terminate()
        popup = process
        return True

    log("시작: " + (Timing.read(home) or FALLBACK_TIMING).description)
    try:
        while True:
            time.sleep(0.25)
            if consume(home / STOP_REQUEST):
                log("종료 요청")
                break
            if consume(home / NOW_REQUEST):
                timing = Timing.read(home) or FALLBACK_TIMING
                if probe.active() and show_quote(timing.duration):
                    on_time = 0.0
                    last_tick = time.monotonic()
                    manual_cycle = True
                    log("명언 즉시 표시 ({}초), {:g}분 타이머 재시작".format(
                        format_number(timing.duration), MANUAL_INTERVAL))
            now = time.monotonic()
            elapsed = min(max(now - last_tick, 0.0), 2.0)  # 잠자기에서 깨어난 직후의 큰 간격은 세지 않음
            last_tick = now
            if not probe.active():
                continue
            if not manual_cycle and popup is not None and popup.poll() is None:
                continue
            on_time += elapsed
            timing = Timing.read(home) or FALLBACK_TIMING
            interval = MANUAL_INTERVAL if manual_cycle else timing.interval
            if on_time >= interval * 60 and show_quote(timing.duration):
                on_time = 0.0
                manual_cycle = False
                log("명언 표시 ({}초)".format(format_number(timing.duration)))
    except KeyboardInterrupt:
        pass
    finally:
        lock.__exit__(None, None, None)
    return 0


def stop_daemon(home: Path, timeout: float = 6.0) -> bool:
    if not daemon_running(home):
        return True
    with contextlib.suppress(OSError):
        (home / STOP_REQUEST).write_bytes(b"")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not daemon_running(home):
            return True
        time.sleep(0.1)
    return False


def start_daemon(home: Path) -> None:
    kwargs = {}
    if IS_WINDOWS:
        kwargs["creationflags"] = 0x00000008 | subprocess.CREATE_NEW_PROCESS_GROUP  # DETACHED_PROCESS
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen([gui_python(), str(home / SCRIPT.name), "daemon", str(home)], cwd=str(home),
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     close_fds=True, **kwargs)


# MARK: - 팝업 창 (tkinter)

def blend(alpha: float, fg: tuple = (255, 255, 255), bg: tuple = (38, 38, 38)) -> str:
    return "#" + "".join("{:02x}".format(round(f * alpha + b * (1 - alpha))) for f, b in zip(fg, bg))


CARD = "#262626"        # macOS HUD 창(vibrantDark)과 비슷한 어두운 회색
TRANSPARENT_KEY = "#ff00fe"
TARGET_ALPHA = 0.9      # macOS 버전의 배경 투명도


def monitor_frame(root) -> tuple:
    """마우스 포인터가 있는 모니터의 (x, y, 너비, 높이, 작업 영역 너비)."""
    if IS_WINDOWS:
        import ctypes
        from ctypes import wintypes

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

        user32 = ctypes.windll.user32
        user32.MonitorFromPoint.restype = wintypes.HANDLE
        user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
        user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]
        point = wintypes.POINT()
        if user32.GetCursorPos(ctypes.byref(point)):
            info = MONITORINFO()
            info.cbSize = ctypes.sizeof(MONITORINFO)
            if user32.GetMonitorInfoW(user32.MonitorFromPoint(point, 2), ctypes.byref(info)):
                m, w = info.rcMonitor, info.rcWork
                return m.left, m.top, m.right - m.left, m.bottom - m.top, w.right - w.left
    elif not IS_MAC and shutil.which("xrandr"):
        out = run_quiet(["xrandr", "--query"]) or ""
        monitors = []
        for line in out.splitlines():
            found = re.search(r" connected (primary )?(\d+)x(\d+)\+(\d+)\+(\d+)", line)
            if found:
                w, h, x, y = (int(v) for v in found.groups()[1:])
                monitors.append((bool(found.group(1)), x, y, w, h))
        if monitors:
            px, py = root.winfo_pointerxy()
            under = [m for m in monitors if m[1] <= px < m[1] + m[3] and m[2] <= py < m[2] + m[4]]
            chosen = (under or [m for m in monitors if m[0]] or monitors)[0]
            return chosen[1], chosen[2], chosen[3], chosen[4], chosen[3]
    w, h = root.winfo_screenwidth(), root.winfo_screenheight()
    return 0, 0, w, h, w


def first_font(families: set, names: List[str]) -> Optional[str]:
    lowered = {f.lower(): f for f in families}
    for name in names:
        if name.lower() in lowered:
            return lowered[name.lower()]
    return None


def system_font(families: set, mono: bool = False) -> str:
    if IS_WINDOWS:
        names = ["Segoe UI Light", "Segoe UI"] if mono else ["Malgun Gothic", "맑은 고딕", "Segoe UI"]
    elif IS_MAC:
        names = ["Helvetica Neue"] if mono else ["Apple SD Gothic Neo", "Helvetica Neue"]
    else:
        names = (["Noto Sans", "DejaVu Sans", "Cantarell"] if mono else
                 ["Noto Sans CJK KR", "Noto Sans KR", "NanumGothic", "Nanum Gothic", "UnDotum", "Noto Sans", "DejaVu Sans"])
    return first_font(families, names) or "TkDefaultFont"


def rounded_rect(canvas, width: int, height: int, radius: int, fill: str) -> None:
    r = radius
    points = [r, 0, width - r, 0, width, 0, width, r, width, height - r, width, height,
              width - r, height, r, height, 0, height, 0, height - r, 0, r, 0, 0]
    canvas.create_polygon(points, smooth=True, splinesteps=24, fill=fill, outline="")


def show_popup(home: Path, duration: float, index: Optional[int]) -> int:
    quotes = load_quotes(home / "quotes.md")
    chosen = quotes[index] if index is not None and 0 <= index < len(quotes) else None
    quote = chosen or pick_quote(quotes, home / ".last")
    if quote is None:
        say("quotes.md 에서 명언을 찾지 못했습니다: {}".format(home / "quotes.md"), error=True)
        return 1
    if os.environ.get("QUOTE_POPUP_FAKE_UI") == "1":  # 테스트: 창 대신 기록만 남긴다
        with open(str(home / "popup-test.log"), "a", encoding="utf-8") as f:
            f.write("{}\t{}\t{}\n".format(quote.text, quote.author, format_number(duration)))
        time.sleep(min(duration, 5))
        return 0

    if IS_WINDOWS:
        import ctypes
        with contextlib.suppress(Exception):
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
    import tkinter as tk
    import tkinter.font as tkfont

    root = tk.Tk()
    root.withdraw()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    scale = 1.0 if IS_MAC else max(1.0, root.winfo_fpixels("1i") / 96.0)

    def px(points: float) -> int:
        return int(round(points * scale))

    families = set(tkfont.families(root))
    pen = first_font(families, ["Nanum Pen Script", "NanumPen", "나눔손글씨 펜"])
    brush = first_font(families, ["Nanum Brush Script", "NanumBrush", "나눔손글씨 붓"])
    text_font = tkfont.Font(root, family=pen, size=-px(52)) if pen else \
        tkfont.Font(root, family=system_font(families), size=-px(28))
    author_font = tkfont.Font(root, family=brush, size=-px(34)) if brush else \
        tkfont.Font(root, family=system_font(families), size=-px(18))
    clock_font = tkfont.Font(root, family=pen, size=-px(36)) if pen else \
        tkfont.Font(root, family=system_font(families, mono=True), size=-px(24))

    mon_x, mon_y, mon_w, mon_h, work_w = monitor_frame(root)
    width = int(min(px(760), work_w - px(80)))
    wrap = width - px(120)

    rounded = IS_WINDOWS or IS_MAC
    if IS_WINDOWS:
        backdrop = TRANSPARENT_KEY
        root.attributes("-transparentcolor", TRANSPARENT_KEY)
    elif IS_MAC:
        backdrop = "systemTransparent"
        root.attributes("-transparent", True)
    else:
        backdrop = CARD  # X11 의 Tk 는 창 모양을 둥글게 자를 수 없다
    root.configure(bg=backdrop)
    canvas = tk.Canvas(root, width=width, height=10, bg=backdrop, highlightthickness=0, bd=0)
    canvas.pack()

    shadow = "#0d0d0d"
    center = width // 2

    def draw(y: int, text: str, font, color: str) -> int:
        common = dict(text=text, font=font, width=wrap, justify="center", anchor="n")
        canvas.create_text(center, y + max(1, px(1)), fill=shadow, tags="text", **common)
        item = canvas.create_text(center, y, fill=color, tags="text", **common)
        box = canvas.bbox(item)
        return max(box[3] - box[1], font.metrics("linespace")) if box else font.metrics("linespace")

    y = px(52)
    y += draw(y, "“{}”".format(quote.text), text_font, "#ffffff") + px(18)
    y += draw(y, "— {}".format(quote.author) if quote.author else "", author_font, blend(0.8)) + px(22)
    clock_shadow = canvas.create_text(center, y + max(1, px(1)), text="", font=clock_font, fill=shadow, anchor="n")
    clock = canvas.create_text(center, y, text="", font=clock_font, fill=blend(0.75), anchor="n")
    y += clock_font.metrics("linespace") + px(36)
    height = y
    canvas.configure(height=height)
    if rounded:
        rounded_rect(canvas, width, height, px(28), CARD)
        canvas.tag_lower("all")
        canvas.tag_raise("text")
        canvas.tag_raise(clock_shadow)
        canvas.tag_raise(clock)

    def update_clock() -> None:
        now = time.strftime("%H:%M:%S")
        canvas.itemconfigure(clock, text=now)
        canvas.itemconfigure(clock_shadow, text=now)

    def tick() -> None:  # 다음 초 경계까지 기다렸다가 갱신 → 오차가 쌓이지 않음
        update_clock()
        now = time.time()
        root.after(max(1, int(((math.floor(now) + 1) - now + 0.002) * 1000)), tick)

    tick()
    x = mon_x + (mon_w - width) // 2
    top = mon_y + (mon_h - height) // 2
    root.geometry("{}x{}+{}+{}".format(width, height, x, top))
    root.attributes("-alpha", 0.0)

    if IS_WINDOWS:  # 작업 표시줄에 나타나지 않고 다른 창의 포커스를 빼앗지 않게
        import ctypes
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
        style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
        ctypes.windll.user32.SetWindowLongW(hwnd, -20, style | 0x08000000 | 0x00000080)  # NOACTIVATE | TOOLWINDOW
    root.deiconify()
    root.lift()

    state = {"closing": False}

    def fade(start: float, end: float, done=None) -> None:
        steps = 36
        began = time.monotonic()

        def step() -> None:
            progress = min(1.0, (time.monotonic() - began) / 0.6)
            with contextlib.suppress(tk.TclError):
                root.attributes("-alpha", start + (end - start) * progress)
            if progress < 1.0:
                root.after(int(600 / steps), step)
            elif done:
                done()

        step()

    def dismiss(_event=None) -> None:
        if state["closing"]:
            return
        state["closing"] = True
        fade(TARGET_ALPHA, 0.0, root.destroy)

    canvas.bind("<Button-1>", dismiss)  # 클릭하면 바로 닫힘
    fade(0.0, TARGET_ALPHA)
    root.after(int(duration * 1000), dismiss)
    root.mainloop()
    return 0


def preview(args: List[str]) -> int:
    duration = DEFAULT_DURATION
    if args:
        parsed = Timing.parse("25", args[0])
        duration = parsed.duration if parsed else DEFAULT_DURATION
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copyfile(str(SOURCE_DIR / "quotes.md"), os.path.join(tmp, "quotes.md"))
        return show_popup(Path(tmp), duration, None)


# MARK: - qp 명령

def help_lines() -> List[str]:
    q = '"' if IS_WINDOWS else "'"
    return ["qp timing [간격(분) 표시 시간(초)]", "qp now", "qp list", "qp add {0}문구{0} [{0}출처{0}]".format(q),
            "qp remove 번호"]


def require_installed(home: Path) -> bool:
    if (home / SCRIPT.name).exists():
        return True
    say("먼저 {}를 실행해 명언알림을 설치하세요.".format(install_command()), error=True)
    return False


def qp(args: List[str]) -> int:
    home = data_dir()
    command = args[0] if args else "help"
    q = '"' if IS_WINDOWS else "'"
    if command == "now":
        if len(args) != 1:
            say("사용법: qp now", error=True)
            return 2
        if not daemon_running(home):
            say("먼저 {}를 실행해 명언알림을 설치하거나 업데이트하세요.".format(install_command()), error=True)
            return 1
        request = home / NOW_REQUEST
        request.write_bytes(b"")
        deadline = time.monotonic() + 5
        while request.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        if request.exists():
            consume(request)
            say("명언알림이 응답하지 않습니다. {}를 다시 실행해 보세요.".format(install_command()), error=True)
            return 1
        return 0
    if command in ("list", "add", "remove", "timing"):
        if not require_installed(home):
            return 1
        if command == "timing":
            if len(args) == 1:
                say((Timing.read(home) or FALLBACK_TIMING).description)
                return 0
            if len(args) == 3:
                timing = Timing.parse(args[1], args[2])
                if timing is None:
                    say(TIMING_RANGE, error=True)
                    return 2
                try:
                    timing.write(home)
                except OSError as error:
                    say("설정을 저장하지 못했습니다: {}".format(error), error=True)
                    return 1
                say(timing.description)
                return 0
            say("사용법: qp timing [간격(분) 표시 시간(초)]", error=True)
            return 2
        path = home / "quotes.md"
        try:
            if command == "list" and len(args) == 1:
                quotes = parse_quotes(read_text(path))
                if not quotes:
                    say("등록된 명언이 없습니다.")
                for number, quote in enumerate(quotes, 1):
                    say("{}. {}{}".format(number, quote.text, SEPARATOR + quote.author if quote.author else ""))
                return 0
            if command == "add" and len(args) in (2, 3):
                author = args[2].strip(WHITESPACE) if len(args) == 3 else None
                add_quote(args[1].strip(WHITESPACE), author, path)
                say("명언을 추가했습니다.")
                return 0
            if command == "remove" and len(args) == 2 and re.fullmatch(r"[0-9]+", args[1]):
                quote = remove_quote(int(args[1]), path)
                say("명언을 삭제했습니다: {}{}".format(quote.text, SEPARATOR + quote.author if quote.author else ""))
                return 0
        except (OSError, UnicodeDecodeError, QuoteError) as error:
            say("명언 목록 오류: {}".format(error), error=True)
            return 1
        say("사용법: qp list | qp add {0}문구{0} [{0}출처{0}] | qp remove 번호".format(q), error=True)
        return 2
    if command in ("help", "--help", "-h"):
        for line in help_lines():
            say(line)
        return 0
    say("사용법: qp now | qp list | qp add {0}문구{0} [{0}출처{0}] | qp remove 번호".format(q), error=True)
    return 2


# MARK: - 설치와 제거

def windows_registry_paths(home: Path) -> tuple:
    return home / "bin", home / "bin" / "qp.cmd"


def batch_quote(path: str) -> str:
    """cmd.exe 가 읽는 경로. 사용자 폴더는 환경 변수로 바꿔 한글 사용자 이름에서도 깨지지 않게 한다."""
    path = path.replace("%", "%%")
    for var in ("LOCALAPPDATA", "APPDATA", "USERPROFILE", "ProgramFiles", "ProgramFiles(x86)"):
        value = os.environ.get(var)
        if value and path.lower().startswith(value.lower() + "\\"):
            return "%{}%{}".format(var, path[len(value):])
    return path


def windows_oem_encoding() -> str:
    try:
        import ctypes
        return "cp{}".format(ctypes.windll.kernel32.GetOEMCP())
    except Exception:
        return "mbcs"


def windows_install(home: Path) -> bool:
    import winreg
    bin_dir, qp_cmd = windows_registry_paths(home)
    bin_dir.mkdir(parents=True, exist_ok=True)
    python = batch_quote(str(Path(sys.executable)))
    script = '@echo off\r\nrem {}\r\n"{}" "%~dp0..\\{}" %*\r\n'.format(QP_MARKER, python, SCRIPT.name)
    qp_cmd.write_bytes(script.encode(windows_oem_encoding(), "replace"))

    run_value = '"{}" "{}" daemon "{}"'.format(gui_python(), home / SCRIPT.name, home)
    # 새로 만든 사용자 프로필(예: CI 러너)에는 Run 키가 아직 없을 수 있으므로 없으면 만든다.
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0,
                            winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, run_value)

    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "Environment", 0,
                            winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
        try:
            current, kind = winreg.QueryValueEx(key, "Path")
        except FileNotFoundError:
            current, kind = "", winreg.REG_EXPAND_SZ
        entries = [e for e in current.split(";") if e]
        if not any(os.path.normcase(os.path.expandvars(e)).rstrip("\\") == os.path.normcase(str(bin_dir))
                   for e in entries):
            winreg.SetValueEx(key, "Path", 0, kind, ";".join(entries + [str(bin_dir)]))
            broadcast_environment()
            return True
    return False


def windows_uninstall(home: Path) -> None:
    import winreg
    bin_dir, qp_cmd = windows_registry_paths(home)
    with contextlib.suppress(OSError):
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0,
                            winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, APP_NAME)
    with contextlib.suppress(OSError):
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0,
                            winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
            current, kind = winreg.QueryValueEx(key, "Path")
            entries = [e for e in current.split(";") if e]
            kept = [e for e in entries
                    if os.path.normcase(os.path.expandvars(e)).rstrip("\\") != os.path.normcase(str(bin_dir))]
            if kept != entries:
                winreg.SetValueEx(key, "Path", 0, kind, ";".join(kept))
                broadcast_environment()
    if qp_cmd.exists() and QP_MARKER.encode("ascii") in qp_cmd.read_bytes():
        qp_cmd.unlink()
    with contextlib.suppress(OSError):
        bin_dir.rmdir()


def broadcast_environment() -> None:
    with contextlib.suppress(Exception):
        import ctypes
        result = ctypes.c_ulong()
        ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, "Environment", 0x0002, 3000, ctypes.byref(result))


def posix_paths(home: Path) -> tuple:
    bin_dir = Path.home() / ".local" / "bin"
    return bin_dir, bin_dir / "qp", home / "qp", config_home() / "autostart" / (APP_ID + ".desktop")


def shell_quote(text: str) -> str:
    return "'" + text.replace("'", "'\"'\"'") + "'"


def desktop_quote(text: str) -> str:
    return '"' + re.sub(r'([\\"`$])', r"\\\1", text).replace("%", "%%") + '"'


def posix_install(home: Path) -> bool:
    bin_dir, link, target, autostart = posix_paths(home)
    target.write_text("#!/bin/sh\n# {}\nexec {} {} \"$@\"\n".format(
        QP_MARKER, shell_quote(sys.executable), shell_quote(str(home / SCRIPT.name))), encoding="utf-8")
    target.chmod(0o755)
    bin_dir.mkdir(parents=True, exist_ok=True)
    if not link.is_symlink():
        link.symlink_to(target)

    autostart.parent.mkdir(parents=True, exist_ok=True)
    autostart.write_text("\n".join([
        "[Desktop Entry]", "Type=Application", "Name=Quote Popup", "Name[ko]=명언알림",
        "Comment=화면 가운데에 명언과 현재 시각을 잠깐 띄웁니다",
        "Exec={} {} daemon {}".format(desktop_quote(sys.executable), desktop_quote(str(home / SCRIPT.name)),
                                      desktop_quote(str(home))),
        "Terminal=false", "NoDisplay=true", "X-GNOME-Autostart-enabled=true", ""]), encoding="utf-8")

    if str(bin_dir) in os.environ.get("PATH", "").split(os.pathsep):
        return False
    shell = os.path.basename(os.environ.get("SHELL", ""))
    rc = {"zsh": Path(os.environ.get("ZDOTDIR") or Path.home()) / ".zshrc",
          "bash": Path.home() / ".bashrc"}.get(shell, Path.home() / ".profile")
    line = 'export PATH="$HOME/.local/bin:$PATH"'
    try:
        existing = rc.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        existing = []
    if line not in existing:
        with open(str(rc), "a", encoding="utf-8") as f:
            f.write("\n{}\n".format(line))
    return True


def posix_uninstall(home: Path) -> None:
    _, link, target, autostart = posix_paths(home)
    if link.is_symlink() and os.readlink(str(link)) == str(target):
        link.unlink()
    for path in (target, autostart):
        with contextlib.suppress(OSError):
            path.unlink()


def qp_conflict(home: Path) -> Optional[Path]:
    """다른 프로그램의 qp 명령이 있으면 그 경로. 덮어쓰지 않도록 설치를 중단한다."""
    if IS_WINDOWS:
        qp_cmd = windows_registry_paths(home)[1]
        if qp_cmd.exists() and QP_MARKER.encode("ascii") not in qp_cmd.read_bytes():
            return qp_cmd
        return None
    _, link, target, _ = posix_paths(home)
    if link.exists() or link.is_symlink():
        if not link.is_symlink() or os.readlink(str(link)) != str(target):
            return link
    return None


def check_platform() -> bool:
    if IS_MAC and not os.environ.get("QUOTE_POPUP_HOME"):
        say("macOS 에서는 저장소의 ./install.sh 를 사용하세요.", error=True)
        return False
    return True


def install(args: List[str]) -> int:
    if len(args) > 2:
        say("사용법: {} [간격(분)] [표시 시간(초)]".format(install_command()), error=True)
        return 2
    if not check_platform():
        return 1
    home = data_dir()
    conflict = qp_conflict(home)
    if conflict:
        say("기존 qp 명령을 보호하기 위해 설치를 중단했습니다: {}".format(conflict), error=True)
        return 1
    timing = None
    if args:
        timing = Timing.parse(args[0], args[1] if len(args) == 2 else format_number(DEFAULT_DURATION))
        if timing is None:
            say("간격(분)은 0 초과 1440 이하, 표시 시간(초)은 0 초과 3600 이하로 지정하세요.", error=True)
            return 2
    if not IS_WINDOWS and not IS_MAC:
        import importlib.util
        if importlib.util.find_spec("tkinter") is None:
            say("tkinter 가 없습니다. 예: sudo apt install python3-tk  /  sudo dnf install python3-tkinter", error=True)
            return 1

    home.mkdir(parents=True, exist_ok=True)
    if not stop_daemon(home):
        say("실행 중인 명언알림을 멈추지 못했습니다. 로그아웃 후 다시 시도하세요.", error=True)
        return 1
    if SCRIPT != (home / SCRIPT.name).resolve():
        atomic_write(home / SCRIPT.name, SCRIPT.read_bytes(), 0o755)
    if not (home / "quotes.md").exists():
        shutil.copyfile(str(SOURCE_DIR / "quotes.md"), str(home / "quotes.md"))
    if timing is not None:
        timing.write(home)

    no_system = os.environ.get("QUOTE_POPUP_NO_SYSTEM") == "1"  # 테스트: 레지스트리·자동 실행을 건드리지 않음
    path_changed = False
    if not no_system:
        path_changed = windows_install(home) if IS_WINDOWS else posix_install(home)
        graphical = IS_WINDOWS or IS_MAC or os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
        if graphical and os.environ.get("QUOTE_POPUP_NO_START") != "1":
            start_daemon(home)
        elif not graphical:
            say("그래픽 세션이 아니어서 알림을 바로 시작하지 않았습니다. 다음 로그인부터 자동으로 시작합니다.")
    if path_changed:
        say("새 터미널을 열면 qp 명령을 사용할 수 있습니다.")
    say("설치 완료.")
    say((Timing.read(home) or FALLBACK_TIMING).description)
    return 0


def uninstall(args: List[str]) -> int:
    if args:
        say("사용법: uninstall", error=True)
        return 2
    if not check_platform():
        return 1
    home = data_dir()
    if not stop_daemon(home):
        say("실행 중인 명언알림을 멈추지 못했습니다. 로그아웃 후 다시 시도하세요.", error=True)
        return 1
    if os.environ.get("QUOTE_POPUP_NO_SYSTEM") != "1":
        if IS_WINDOWS:
            windows_uninstall(home)
        else:
            posix_uninstall(home)
    for name in (SCRIPT.name, LOCK_FILE, LOG_FILE, ".last", NOW_REQUEST, STOP_REQUEST, "quotes.md.lock"):
        with contextlib.suppress(OSError):
            (home / name).unlink()
    say("자동 알림을 제거했습니다. 명언 목록은 {} 에 보관됩니다.".format(home))
    return 0


# MARK: - 진입점

def main(argv: List[str]) -> int:
    if not argv:
        return qp([])
    command, rest = argv[0], argv[1:]
    if command == "popup" and 1 <= len(rest) <= 3:
        duration = DEFAULT_DURATION
        if len(rest) >= 2:
            parsed = Timing.parse("25", rest[1])
            duration = parsed.duration if parsed else DEFAULT_DURATION
        index = int(rest[2]) if len(rest) == 3 and re.fullmatch(r"\d+", rest[2]) else None
        return show_popup(Path(rest[0]), duration, index)
    if command == "daemon" and len(rest) <= 1:
        return run_daemon(Path(rest[0]) if rest else data_dir())
    if command == "preview" and len(rest) <= 1:
        return preview(rest)
    if command == "install":
        return install(rest)
    if command == "uninstall":
        return uninstall(rest)
    return qp(argv)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError):
            stream.reconfigure(errors="replace")
    sys.exit(main(sys.argv[1:]))
