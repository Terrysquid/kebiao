from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from PySide6.QtCore import QFile
from main import wait_for_desktop
from startup import points_to, set_startup, startup_command

class StartupTest(unittest.TestCase):
    def test_toggle(self) -> None:
        with TemporaryDirectory() as folder:
            link = Path(folder) / "课表 Kebiao.lnk"
            exe = Path(sys.executable)
            self.assertFalse(points_to(link, exe))
            set_startup(link, exe, [], True)
            self.assertTrue(points_to(link, exe))
            set_startup(link, exe, [], True)
            set_startup(link, exe, [], False)
            set_startup(link, exe, [], False)
            self.assertFalse(link.exists())

    def test_keep_other_shortcut(self) -> None:
        with TemporaryDirectory() as folder:
            link = Path(folder) / "Kebiao.lnk"
            self.assertTrue(QFile.link(sys.executable, str(link)))
            original = link.read_bytes()
            for enabled in (True, False):
                with self.assertRaises(FileExistsError):
                    set_startup(link, Path(folder) / "kebiao.exe", [], enabled)
                self.assertEqual(link.read_bytes(), original)

    def test_command(self) -> None:
        config = Path("教室 201.json")
        exe = Path(sys.executable)
        with patch.object(sys, "frozen", True, create=True):
            self.assertEqual(startup_command(None), (exe, []))
            self.assertEqual(startup_command(config), (exe, ["--config", str(config.resolve())]))
        target, args = startup_command(None)
        self.assertEqual(target, exe.with_name("pythonw.exe"))
        self.assertEqual(Path(args[0]), Path(__file__).with_name("main.py").resolve())

    def test_desktop_not_ready(self) -> None:
        with patch("main.desktop_layers", side_effect=[RuntimeError(), (1, 2, 3)]), patch("main.wait", return_value=258):
            self.assertEqual(wait_for_desktop(1), (1, 2, 3))
        with patch("main.desktop_layers", side_effect=RuntimeError), patch("main.wait", return_value=0):
            self.assertIsNone(wait_for_desktop(1))
        with patch("main.desktop_layers", side_effect=RuntimeError), patch("main.QElapsedTimer") as timer:
            timer.return_value.elapsed.return_value = 10000
            with self.assertRaises(RuntimeError):
                wait_for_desktop(1)

if __name__ == "__main__":
    unittest.main()
