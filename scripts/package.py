"""Build a native folder bundle on the host OS. Run with uv run scripts/package.py."""

import os
import sys
from pathlib import Path

from PyInstaller.__main__ import run

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def make_icon():
    from PySide6.QtWidgets import QApplication

    from digitalpinyin.widgets import icon_image

    _app = QApplication.instance() or QApplication(["DigitalPinyin", "-platform", "offscreen"])
    dest = ROOT / "build/icon.png"
    dest.parent.mkdir(exist_ok=True)
    if not icon_image(1024).save(str(dest)):
        raise OSError("Could not create app icon")
    return dest


def main():
    os.chdir(ROOT)
    args = [
        "--name",
        "DigitalPinyin",
        "--noconfirm",
        "--windowed",
        "--onedir",
        "--specpath",
        "build",
        "--paths",
        str(ROOT),
        "--add-data",
        f"{ROOT}/digitalpinyin/data:digitalpinyin/data",
        "--exclude-module",
        "PySide6.QtQml",
        "--exclude-module",
        "PySide6.QtQuick",
    ]
    if sys.platform == "linux":
        args.extend(
            [
                "--collect-submodules",
                "Xlib",
                "--add-data",
                f"{ROOT}/digitalpinyin/platforms/ibus_engine.py:digitalpinyin/platforms",
            ]
        )
    else:
        args.extend(["--icon", str(make_icon())])
    if sys.platform == "darwin":
        args.extend(["--osx-bundle-identifier", "com.digitalpinyin.keypad"])
    run([*args, str(ROOT / "digitalpinyin/__main__.py")])


if __name__ == "__main__":
    main()
