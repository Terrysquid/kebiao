from argparse import ArgumentParser
import ctypes as ct
from collections.abc import Callable
from ctypes import wintypes as w
from datetime import datetime, timedelta
from io import BytesIO
import json
from pathlib import Path
import sys
import segno
from PySide6.QtCore import QElapsedTimer, QEvent, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent, QFontDatabase, QIcon, QPainter, QPaintEvent, QPixmap
from PySide6.QtWidgets import QApplication, QDateTimeEdit, QDialog, QDialogButtonBox, QMenu, QMessageBox
from PySide6.QtNetwork import QNetworkInterface
from PySide6.QtWidgets import QComboBox, QLabel, QSystemTrayIcon, QVBoxLayout, QWidget
from clock import clock_band, clock_text, scaled
from view import draw_birthday, draw_view, subtitle_band
from config import APP_DIR, DEFAULT_FONT, REMOTE_PORT, Colors, Config, ConfigFile, Layout, file_version
from remote import Remote, local_address
from schedule import Schedule
from startup import add_startup_action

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

def wait_for_desktop(stop: int) -> tuple[int, int, int] | None:
    elapsed = QElapsedTimer()
    elapsed.start()
    while True:
        try:
            return desktop_layers()
        except RuntimeError:
            if elapsed.elapsed() >= 10000:
                raise
            if wait(stop, 500) == 0:
                return None

class Surface(QWidget):
    changed = Signal()

    def __init__(self, config: Config, start: datetime | None = None) -> None:
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus)
        self.setWindowTitle("Kebiao")
        self.birthday = ()
        self.note = ""
        self.font_id = -1
        self.font_version = None
        self.font_families = ()
        self.start = start
        self.elapsed = QElapsedTimer()
        self.elapsed.start()
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setGeometry(QApplication.primaryScreen().geometry())
        self.clock_timer = QTimer(self)
        self.clock_timer.setSingleShot(True)
        self.clock_timer.setTimerType(Qt.PreciseTimer)
        self.clock_timer.timeout.connect(self.tick)
        self.set_config(config)

    def load_font(self, name: str) -> None:
        try:
            version = file_version(APP_DIR / "fonts" / name) if name else None
        except OSError:
            version = None
        if version == self.font_version:
            return
        if self.font_id != -1:
            QFontDatabase.removeApplicationFont(self.font_id)
        self.font_version = version
        self.font_id = QFontDatabase.addApplicationFont(str(version[0])) if version else -1
        self.font_families = tuple(QFontDatabase.applicationFontFamilies(self.font_id))

    def closeEvent(self, event: QCloseEvent) -> None:
        self.load_font("")
        super().closeEvent(event)

    def set_config(self, config: Config) -> None:
        self.schedule = Schedule(config)
        display = config.get("display", {})
        self.load_font(display.get("font_file", DEFAULT_FONT))
        self.text_layout = Layout(**display.get("layout", {}))
        self.colors = Colors(**display.get("colors", {}))
        self.side = display.get("schedule_side", "left")
        self.extra_text = tuple(config.get("extra_text", ()))
        self.state = None
        self.tick()

    def set_time(self, start: datetime | None = None) -> None:
        self.start = start
        self.elapsed.start()
        self.state = None
        self.tick()

    def now(self) -> datetime:
        if self.start is None:
            return datetime.now()
        return self.start + timedelta(milliseconds=self.elapsed.elapsed())

    def tick(self) -> None:
        now = self.now()
        self.text = clock_text(now)
        previous = self.state
        self.state = self.schedule.at(now)
        names = self.schedule.birthday_at(now)
        note = self.schedule.note_at(now) if self.start is None else "模拟时间"
        self.clock_timer.start(1000 - now.microsecond // 1000)
        if previous is None or names != self.birthday or note != self.note:
            self.birthday = names
            self.note = note
            self.update()
        elif not names:
            if (self.state.title != previous.title or self.state.sidebar != previous.sidebar or
                    self.state.duty != previous.duty):
                self.update()
            else:
                padding = scaled(self.size(), self.text_layout.stroke_width + 2)
                self.update(clock_band(self.size(), self.text_layout).adjusted(0, -padding, 0, padding))
                if self.state.subtitle != previous.subtitle:
                    self.update(subtitle_band(self.size(), self.text_layout).adjusted(0, -padding, 0, padding))
        else:
            return
        self.changed.emit()

    def draw(self, target: QWidget) -> None:
        with QPainter(target) as painter:
            if self.birthday:
                draw_birthday(painter, target.size(), self.birthday, self.font_families)
                return
            draw_view(painter, target.size(), self.text, self.state, self.side, self.note,
                      self.extra_text, self.colors, self.font_families, self.text_layout)

    def paintEvent(self, event: QPaintEvent) -> None:
        self.draw(self)

    def attach(self, layers: tuple[int, int, int]) -> None:
        self.host, self.icons, self.wallpaper = layers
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
                  for y in (0, sample.height() - 1)}
        checks = {
            "attached": parent_of(h) == self.host,
            "ordered": ordered,
            "visible": bool(visible(h) and visible(self.host)),
            "passive": get_style(h, GWL_EXSTYLE) & PASSIVE == PASSIVE,
            "primary": size == [0, 0, metric(0), metric(1)],
        }
        if self.birthday:
            checks["greeting"] = not sample.isNull() and pixels != {Colors.background}
        else:
            checks["background"] = pixels == {self.colors.background.lower()}
        return {"mode": "raised" if self.raised else "classic", "rect": size,
                "colors": sorted(pixels), **checks, "ok": all(checks.values())}

class FullScreen(QWidget):
    def __init__(self, surface: Surface) -> None:
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.surface = surface
        self.setWindowModality(Qt.ApplicationModal)
        self.setScreen(QApplication.primaryScreen())
        self.setCursor(Qt.BlankCursor)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setAttribute(Qt.WA_AcceptTouchEvents)
        surface.changed.connect(self.update)

    def paintEvent(self, event: QPaintEvent) -> None:
        self.surface.draw(self)

    def event(self, event: QEvent) -> bool:
        if event.type() in (QEvent.MouseButtonPress, QEvent.TouchBegin, QEvent.TouchUpdate):
            event.accept()
            return True
        if event.type() in (QEvent.TouchEnd, QEvent.MouseButtonRelease):
            event.accept()
            self.hide()
            return True
        return super().event(event)

class SimulationDialog(QDialog):
    def __init__(self, surface: Surface) -> None:
        super().__init__()
        self.surface = surface
        self.setWindowTitle("Kebiao · 模拟时间")
        self.setModal(True)
        layout = QVBoxLayout(self)
        self.editor = QDateTimeEdit()
        self.editor.setDisplayFormat("yyyy-MM-dd HH:mm:ss")
        self.editor.setCalendarPopup(True)
        layout.addWidget(self.editor)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("开始模拟")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def show_editor(self) -> None:
        if not self.isVisible():
            self.editor.setDateTime(self.surface.now())
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def accept(self) -> None:
        self.surface.set_time(self.editor.dateTime().toPython().replace(microsecond=0))
        super().accept()

class RemoteDialog(QDialog):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Kebiao · 局域网管理")
        self.setModal(True)
        self.port = None
        self.addresses = QComboBox()
        self.qr = QLabel()
        self.link = QLabel()
        self.link.setOpenExternalLinks(True)
        self.qr.setAlignment(Qt.AlignCenter)
        self.link.setAlignment(Qt.AlignCenter)
        layout = QVBoxLayout(self)
        layout.addWidget(self.addresses)
        layout.addWidget(self.qr)
        layout.addWidget(self.link)
        self.addresses.currentIndexChanged.connect(self.update_link)

    def set_port(self, port: int | None) -> None:
        if self.port == port:
            return
        self.port = port
        if port is None:
            self.reject()
        elif self.isVisible():
            self.update_link()

    def refresh_addresses(self) -> None:
        selected = self.addresses.currentData()
        with QSignalBlocker(self.addresses):
            self.addresses.clear()
            for interface in QNetworkInterface.allInterfaces():
                if not interface.flags() & QNetworkInterface.InterfaceFlag.IsUp:
                    continue
                for entry in interface.addressEntries():
                    ip = entry.ip().toString()
                    if local_address(ip) and not entry.ip().isLoopback():
                        self.addresses.addItem(f"{interface.humanReadableName()} · {ip}", ip)
            self.addresses.addItem("本机 · 127.0.0.1", "127.0.0.1")
            self.addresses.setCurrentIndex(max(0, self.addresses.findData(selected)))
        self.update_link()

    def update_link(self) -> None:
        url = f"http://{self.addresses.currentData()}:{self.port}/"
        data = BytesIO()
        segno.make_qr(url).save(data, kind="png", scale=6)
        image = QPixmap()
        image.loadFromData(data.getvalue())
        self.qr.setPixmap(image)
        self.link.setText(f'<a href="{url}">{url}</a>')

    def show_manager(self) -> None:
        if self.port is None:
            return
        if not self.isVisible():
            self.refresh_addresses()
        self.showNormal()
        self.raise_()
        self.activateWindow()

def main() -> int:
    parser = ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--at", type=datetime.fromisoformat)
    args = parser.parse_args()
    checking = args.check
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
    tray = QSystemTrayIcon()
    menu = QMenu()
    surface = None
    server = None
    try:
        settings = ConfigFile(args.config)
        layers = wait_for_desktop(stop)
        if layers is None:
            return 0
        surface = Surface(settings.config, args.at)
        surface.attach(layers)
        tray.setIcon(QIcon(str(Path(__file__).parent / "assets" / "kebiao.ico")))
        tray.setToolTip("Kebiao · 桌面课表")
        fullscreen = FullScreen(surface)
        menu.addAction("全屏", fullscreen.showFullScreen)
        menu.addSeparator()
        simulation = SimulationDialog(surface)
        menu.addAction("模拟时间…", simulation.show_editor)
        menu.addAction("跟随系统时间", lambda: surface.set_time())
        menu.addSeparator()
        remote_dialog = RemoteDialog()
        manage = menu.addAction("局域网管理…")

        def configure_remote() -> None:
            nonlocal server
            options = settings.config.get("remote", {})
            enabled = not checking and options.get("enabled", False)
            port = options.get("port", REMOTE_PORT)
            manage.setVisible(enabled)
            if server and (not enabled or server.port != port):
                server.close()
                server = None
            if enabled and server is None:
                try:
                    server = Remote(settings, port, "0.0.0.0")
                except OSError:
                    manage.setText(f"管理端口 {port} 不可用 · 点击重试")
                else:
                    manage.setText("局域网管理…")
            remote_dialog.set_port(server.port if server else None)

        def open_remote() -> None:
            configure_remote()
            if server:
                remote_dialog.show_manager()
            else:
                QMessageBox.warning(None, "Kebiao", "无法启动局域网服务，请检查 remote.port。")

        manage.triggered.connect(open_remote)
        configure_remote()
        add_startup_action(menu, args.config)
        menu.addSeparator()
        menu.addAction("退出桌面课表", app.quit)
        tray.setContextMenu(menu)
        tray.show()

        if checking:
            if args.snapshot and not surface.grab().save(str(args.snapshot)):
                raise OSError("无法保存预览图")
            first_text = surface.text
            first_frame = surface.grab(clock_band(surface.size(), surface.text_layout)).toImage()

        def verify() -> None:
            report = surface.inspect()
            if checking:
                current = surface.grab(clock_band(surface.size(), surface.text_layout)).toImage()
                report["clock"] = surface.text
                report["title"] = surface.state.title
                report["subtitle"] = surface.state.subtitle
                report["rows"] = len(surface.state.sidebar)
                report["birthday"] = bool(surface.birthday)
                report["ticking"] = surface.text != first_text and (report["birthday"] or current != first_frame)
                report["ok"] = report["ok"] and report["ticking"]
                message = json.dumps(report, ensure_ascii=False)
                if sys.stdout:
                    print(message, flush=True)
                if args.report:
                    args.report.write_text(message, encoding="utf-8")
                app.exit(0 if report["ok"] else 1)
            elif not report["ok"]:
                surface.hide()
                QMessageBox.warning(None, "Kebiao", "桌面层级或显示检查失败，已停止显示课表。")
                app.exit(1)

        def poll() -> None:
            if wait(stop, 0) == 0 or parent_of(surface.hwnd) != surface.host:
                app.quit()
            elif settings.reload():
                surface.set_config(settings.config)
                configure_remote()

        timer = QTimer()
        timer.timeout.connect(poll)
        timer.start(500)
        QTimer.singleShot(1300, verify)
        return app.exec()
    except (OSError, RuntimeError, ValueError) as error:
        if checking:
            raise
        QMessageBox.warning(None, "Kebiao", str(error))
        return 1
    finally:
        tray.hide()
        if server:
            server.close()
        if surface is not None:
            surface.close()
        close(stop)

if __name__ == "__main__":
    sys.exit(main())
