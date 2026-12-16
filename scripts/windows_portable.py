"""Cross-build the x64 portable folder from official Windows wheels and CPython.

Requires Zig 0.14.1 (zig cc), Pillow and the regular development environment.
For native compilation on a Windows machine, scripts/package.py is sufficient.
"""

import hashlib
import os
import shutil
import subprocess
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlretrieve
from zipfile import ZipFile

from package import ROOT, make_icon
from PIL import Image

CACHE = ROOT / "build/win"
RUNTIME_URL = "https://www.python.org/ftp/python/3.13.16/python-3.13.16-embed-amd64.zip"
RUNTIME_SHA = "97dae5274cc54867065e8d5a3226e48c35017ed332a0fdb0e27d5b5821961297"


def archive(url, digest, file):
    path = CACHE / file
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        urlretrieve(url, path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(f"Hash mismatch in {file}")
    return ZipFile(path)


def launcher(output):
    Image.open(make_icon()).save(CACHE / "icon.ico")
    (CACHE / "icon.rc").write_text('1 ICON "build/win/icon.ico"\n')
    subprocess.run(
        [
            os.getenv("ZIG", "zig"),
            "cc",
            "-target",
            "x86_64-windows-gnu",
            "-Os",
            "-s",
            "-Wl,--subsystem,windows",
            "scripts/windows_launcher.c",
            "build/win/icon.rc",
            "-o",
            str(output / "DigitalPinyin.exe"),
        ],
        check=True,
    )


def include(name):
    if not name.startswith("PySide6/"):
        return True
    short = name.removeprefix("PySide6/")
    return (
        short.startswith(
            (
                "support/",
                "plugins/platforms/qwindows.",
                "plugins/styles/",
                "msvcp",
                "vcruntime",
                "concrt",
            )
        )
        or short.endswith(".py")
        or short
        in {
            "Qt6Core.dll",
            "Qt6Gui.dll",
            "Qt6Widgets.dll",
            "Qt6Network.dll",
            "QtCore.pyd",
            "QtGui.pyd",
            "QtWidgets.pyd",
            "QtNetwork.pyd",
            "pyside6.abi3.dll",
        }
    )


def main():
    os.chdir(ROOT)
    CACHE.mkdir(parents=True, exist_ok=True)
    (ROOT / "dist").mkdir(exist_ok=True)
    with TemporaryDirectory(dir=CACHE) as staging:
        folder = Path(staging) / "DigitalPinyin"
        runtime = folder / "runtime"
        runtime.mkdir(parents=True)
        launcher(folder)
        with archive(RUNTIME_URL, RUNTIME_SHA, "python.zip") as source:
            source.extractall(runtime)
        packages = tomllib.loads(Path("uv.lock").read_text())["package"]
        for name in ("pyside6-essentials", "shiboken6"):
            pkg = next(p for p in packages if p["name"] == name)
            wheel = next(w for w in pkg["wheels"] if w["url"].endswith("abi3-win_amd64.whl"))
            with archive(wheel["url"], wheel["hash"].removeprefix("sha256:"), name + ".whl") as source:
                source.extractall(runtime, [entry for entry in source.namelist() if include(entry)])
        shutil.copytree(
            "digitalpinyin", runtime / "digitalpinyin", ignore=shutil.ignore_patterns("__pycache__")
        )
        shutil.make_archive("dist/DigitalPinyin-Windows-x64", "zip", staging, "DigitalPinyin")


if __name__ == "__main__":
    main()
