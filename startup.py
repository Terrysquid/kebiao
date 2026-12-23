import ctypes as ct
import os
from pathlib import Path
import subprocess
import sys
from PySide6.QtCore import QFile
from PySide6.QtWidgets import QMenu, QMessageBox

CSIDL_STARTUP = 7

def startup_link() -> Path:
    folder = ct.create_unicode_buffer(260)
    ct.OleDLL("shell32").SHGetFolderPathW(None, CSIDL_STARTUP, None, 0, folder)
    if not folder.value:
        raise OSError("找不到当前用户的 Windows 启动目录。")
    return Path(folder.value) / "Kebiao.lnk"

def startup_command(config: Path | None) -> tuple[Path, list[str]]:
    exe = Path(sys.executable)
    args = []
    if not getattr(sys, "frozen", False):
        exe = exe.with_name("pythonw.exe")
        args.append(str(Path(__file__).with_name("main.py").resolve()))
    if config is not None:
        args.extend(["--config", str(config.resolve())])
    return exe, args

def points_to(link: Path, exe: Path) -> bool:
    return link.is_file() and not link.is_symlink() and Path(QFile.symLinkTarget(str(link))) == exe

def set_startup(link: Path, exe: Path, args: list[str], enabled: bool) -> None:
    if link.exists() or link.is_symlink():
        if not points_to(link, exe):
            raise FileExistsError(f"启动目录已有同名文件，请先检查\n{link}")
        if not enabled:
            link.unlink()
        return
    if not enabled:
        return
    if not exe.is_file():
        raise FileNotFoundError(f"找不到启动程序\n{exe}")
    if args:
        shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        result = subprocess.run([str(shell), "-NoProfile", "-NonInteractive", "-Command",
                                 "$ErrorActionPreference='Stop';"
                                 "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:KB_LINK);"
                                 "$s.TargetPath=$env:KB_EXE; $s.Arguments=$env:KB_ARGS; $s.Save()"],
                                env=dict(os.environ, KB_LINK=str(link), KB_EXE=str(exe),
                                         KB_ARGS=subprocess.list2cmdline(args)),
                                creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode:
            raise OSError("无法创建带启动参数的快捷方式。")
    elif not QFile.link(str(exe), str(link)):
        raise OSError(f"无法创建快捷方式\n{link}")

def add_startup_action(menu: QMenu, config: Path | None) -> None:
    action = menu.addAction("开机自启动")
    action.setCheckable(True)
    exe, args = startup_command(config)

    def refresh() -> None:
        try:
            action.setChecked(points_to(startup_link(), exe))
        except OSError:
            action.setChecked(False)

    def toggle(enabled: bool) -> None:
        try:
            set_startup(startup_link(), exe, args, enabled)
        except OSError as error:
            QMessageBox.warning(None, "Kebiao", str(error))
        refresh()

    menu.aboutToShow.connect(refresh)
    action.triggered.connect(toggle)
