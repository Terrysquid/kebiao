import ctypes as ct
from collections.abc import Callable
from ctypes import wintypes as w
from datetime import datetime
import json
from pathlib import Path
import sys
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPaintEvent, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon, QWidget
from classic_clock import BGCOLOR, clock_band, clock_text, draw_clock

STOP_EVENT = r"Local\Kebiao.WorkerW.Demo.Stop"
user = ct.WinDLL("user32", use_last_error=True)
kernel = ct.WinDLL("kernel32", use_last_error=True)

def bind(lib: ct.WinDLL, name: str, result: type, *args: type) -> Callable:
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = result, args
    return fn

H = w.HWND
find = bind(user, "FindWindowExW", H, H, H, w.LPCWSTR, w.LPCWSTR)
send = bind(user, "SendMessageTimeoutW", ct.c_ssize_t, H, w.UINT, w.WPARAM,
            w.LPARAM, w.UINT, w.UINT, ct.POINTER(ct.c_size_t))
get_style = bind(user, "GetWindowLongW", w.LONG, H, ct.c_int)
set_style = bind(user, "SetWindowLongW", w.LONG, H, ct.c_int, w.LONG)
set_parent = bind(user, "SetParent", H, H, H)
parent_of = bind(user, "GetParent", H, H)
sibling = bind(user, "GetWindow", H, H, w.UINT)
visible = bind(user, "IsWindowVisible", w.BOOL, H)
set_alpha = bind(user, "SetLayeredWindowAttributes", w.BOOL, H, w.DWORD, ct.c_ubyte, w.DWORD)
position = bind(user, "SetWindowPos", w.BOOL, H, H, ct.c_int, ct.c_int, ct.c_int, ct.c_int, w.UINT)
to_client = bind(user, "ScreenToClient", w.BOOL, H, ct.POINTER(w.POINT))
get_rect = bind(user, "GetWindowRect", w.BOOL, H, ct.POINTER(w.RECT))
metric = bind(user, "GetSystemMetrics", ct.c_int, ct.c_int)
create_event = bind(kernel, "CreateEventW", w.HANDLE, w.LPVOID, w.BOOL, w.BOOL, w.LPCWSTR)
signal_event = bind(kernel, "SetEvent", w.BOOL, w.HANDLE)
wait = bind(kernel, "WaitForSingleObject", w.DWORD, w.HANDLE, w.DWORD)
close = bind(kernel, "CloseHandle", w.BOOL, w.HANDLE)

GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_POPUP, WS_CHILD = 0x80000000, 0x40000000
NO_REDIRECTION = 0x00200000
PASSIVE = 0x08000000 | 0x80000 | 0x20

def desktop_layers() -> tuple[int, int, int]:
    progman = find(None, None, "Progman", None)
    if not progman:
        raise RuntimeError("找不到 Windows 桌面。")
    result = ct.c_size_t()
    if not send(progman, 0x052C, 0xD, 1, 2, 1500, ct.byref(result)):
        raise RuntimeError("Windows 桌面没有响应。")

    icons = find(progman, None, "SHELLDLL_DefView", None)
    if get_style(progman, GWL_EXSTYLE) & NO_REDIRECTION:
        wallpaper = find(progman, None, "WorkerW", None)
        if icons and wallpaper:
            return progman, icons, wallpaper
    else:
        host = progman if icons else None
        while not icons:
            host = find(None, host, "WorkerW", None)
            if not host:
                break
            icons = find(host, None, "SHELLDLL_DefView", None)
        if icons:
            wallpaper = find(None, host, "WorkerW", None)
            if wallpaper:
                return wallpaper, icons, wallpaper
    raise RuntimeError("未识别桌面窗口层级，已取消显示。")

class Surface(QWidget):
    def __init__(self) -> None:
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setWindowTitle("Kebiao Desktop Clock")
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setGeometry(QApplication.primaryScreen().geometry())
        self.clock_timer = QTimer(self)
        self.clock_timer.setSingleShot(True)
        self.clock_timer.setTimerType(Qt.PreciseTimer)
        self.clock_timer.timeout.connect(self.tick)
        self.tick()

    def tick(self) -> None:
        now = datetime.now()
        self.text = clock_text(now)
        self.update(clock_band(self.size()))
        self.clock_timer.start(1000 - now.microsecond // 1000)

    def paintEvent(self, event: QPaintEvent) -> None:
        with QPainter(self) as painter:
            painter.fillRect(event.rect(), QColor(BGCOLOR))
            if event.rect().intersects(clock_band(self.size())):
                draw_clock(painter, self.size(), self.text)

    def attach(self) -> None:
        self.host, self.icons, self.wallpaper = desktop_layers()
        self.raised = self.host != self.wallpaper
        h = self.hwnd = int(self.winId())
        set_style(h, GWL_STYLE, (get_style(h, GWL_STYLE) & ~WS_POPUP) | WS_CHILD)
        set_style(h, GWL_EXSTYLE, get_style(h, GWL_EXSTYLE) | PASSIVE)
        set_parent(h, self.host)
        if parent_of(h) != self.host:
            raise RuntimeError("嵌入桌面失败。")
        if not set_alpha(h, 0, 255, 2):
            raise ct.WinError(ct.get_last_error())
        origin = w.POINT(0, 0)
        if not to_client(self.host, ct.byref(origin)):
            raise ct.WinError(ct.get_last_error())
        self.show()
        after = self.icons if self.raised else None
        if not position(h, after, origin.x, origin.y, metric(0), metric(1), 0x10 | 0x20):
            raise ct.WinError(ct.get_last_error())

    def inspect(self) -> dict[str, object]:
        h = self.hwnd
        rect = w.RECT()
        get_rect(h, ct.byref(rect))
        size = [rect.left, rect.top, rect.right, rect.bottom]
        if self.raised:
            ordered = sibling(h, 3) == self.icons and sibling(h, 2) == self.wallpaper
        else:
            ordered = find(None, parent_of(self.icons), "WorkerW", None) == self.host
        sample = self.grab().toImage()
        pixels = {sample.pixelColor(x, y).name()
                  for x in (0, sample.width() // 2, sample.width() - 1)
                  for y in (0, sample.height() // 2, sample.height() - 1)}
        checks = {
            "attached": parent_of(h) == self.host,
            "ordered": ordered,
            "visible": bool(visible(h) and visible(self.host)),
            "passive": get_style(h, GWL_EXSTYLE) & PASSIVE == PASSIVE,
            "primary": size == [0, 0, metric(0), metric(1)],
            "beige": pixels == {BGCOLOR},
        }
        return {"mode": "raised" if self.raised else "classic", "rect": size,
                "colors": sorted(pixels), **checks, "ok": all(checks.values())}

def main() -> int:
    checking = "--check" in sys.argv
    stop = create_event(None, True, False, STOP_EVENT)
    if not stop:
        raise ct.WinError(ct.get_last_error())
    if ct.get_last_error() == 183:
        if not checking:
            signal_event(stop)
        close(stop)
        return 2 if checking else 0

    app = QApplication([sys.argv[0]])
    app.setQuitOnLastWindowClosed(False)
    surface = Surface()
    tray = QSystemTrayIcon()
    menu = QMenu()
    try:
        surface.attach()
        icon = QPixmap(32, 32)
        icon.fill(QColor("#795736"))
        with QPainter(icon) as painter:
            painter.fillRect(3, 3, 26, 26, QColor(BGCOLOR))
        tray.setIcon(QIcon(icon))
        tray.setToolTip("Kebiao · 桌面时钟（右键退出）")
        menu.addAction("退出桌面时钟", app.quit)
        tray.setContextMenu(menu)
        tray.show()

        if checking:
            first_text = surface.text
            first_frame = surface.grab(clock_band(surface.size())).toImage()

        def verify() -> None:
            report = surface.inspect()
            if checking:
                current = surface.grab(clock_band(surface.size())).toImage()
                report["clock"] = surface.text
                report["ticking"] = surface.text != first_text and current != first_frame
                report["ok"] = report["ok"] and report["ticking"]
                message = json.dumps(report, ensure_ascii=False)
                if sys.stdout:
                    print(message, flush=True)
                if "--report" in sys.argv:
                    Path(sys.argv[sys.argv.index("--report") + 1]).write_text(message, encoding="utf-8")
                app.exit(0 if report["ok"] else 1)
            elif not report["ok"]:
                surface.hide()
                QMessageBox.warning(None, "Kebiao", "桌面层级或显示检查失败，已停止演示。")
                app.exit(1)

        def check_stop() -> None:
            if wait(stop, 0) == 0 or parent_of(surface.hwnd) != surface.host:
                app.quit()

        timer = QTimer()
        timer.timeout.connect(check_stop)
        timer.start(500)
        QTimer.singleShot(1300, verify)
        return app.exec()
    except (OSError, RuntimeError) as error:
        if checking:
            raise
        QMessageBox.warning(None, "Kebiao", str(error))
        return 1
    finally:
        tray.hide()
        surface.close()
        close(stop)

if __name__ == "__main__":
    sys.exit(main())
