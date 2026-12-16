#!/usr/bin/env bash
# Run from the source checkout after scripts/package.py, on a native Ubuntu runner.
set -euo pipefail
umask 022

arch=$(dpkg --print-architecture)
case "$arch" in
    amd64) platform=x64 ;;
    arm64) platform=arm64 ;;
    *) echo "Unsupported Debian architecture: $arch" >&2; exit 1 ;;
esac
version=$(uv run --locked python -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')
base="DigitalPinyin-$version-Linux-$platform"
work=$(mktemp -d)
trap 'rm -r -- "$work"' EXIT
root="$work/package"
app="$root/opt/DigitalPinyin"

test -x dist/DigitalPinyin/DigitalPinyin
install -d "$root/opt" "$root/usr/bin" "$root/usr/share/applications" "$root/DEBIAN"
cp -a dist/DigitalPinyin "$app"
cp -a LICENSE licenses "$app/"
install -Dm644 digitalpinyin/data/NOTICE.txt "$app/digitalpinyin/data/NOTICE.txt"
install -Dm644 LICENSE "$root/usr/share/doc/digitalpinyin/copyright"
ln -s ../../opt/DigitalPinyin/DigitalPinyin "$root/usr/bin/digitalpinyin"

QT_QPA_PLATFORM=offscreen uv run --locked python - "$app/digitalpinyin.png" <<'PY'
import sys
from PySide6.QtWidgets import QApplication
from digitalpinyin.widgets import icon_image

app = QApplication(["DigitalPinyin"])
if not icon_image(256).save(sys.argv[1]):
    raise SystemExit("Could not write the application icon")
PY
install -Dm644 "$app/digitalpinyin.png" "$root/usr/share/icons/hicolor/256x256/apps/digitalpinyin.png"
cat > "$root/usr/share/applications/digitalpinyin.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=DigitalPinyin
Name[zh_CN]=九键拼音
Comment=Type Chinese using the numeric keypad
Comment[zh_CN]=使用数字小键盘输入中文
Exec=/usr/bin/digitalpinyin
Icon=digitalpinyin
Terminal=false
Categories=Utility;
DESKTOP

# Keep IBus optional so installing on X11 does not replace another input framework.
cat > "$root/DEBIAN/control" <<CONTROL
Package: digitalpinyin
Version: $version
Architecture: $arch
Section: utils
Priority: optional
Maintainer: ssssmy <56857232+ssssmy@users.noreply.github.com>
Homepage: https://github.com/ssssmy/DigitalPinyin
Installed-Size: $(du -sk "$root" | cut -f1)
Depends: libc6 (>= 2.39), libstdc++6, libglib2.0-0t64, libfontconfig1, libdbus-1-3,
 libgl1, libegl1, libsm6, libice6, libgssapi-krb5-2, libx11-xcb1, libxkbcommon-x11-0,
 libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1, libxcb-randr0, libxcb-shape0,
 libxcb-sync1, libxcb-xfixes0, libxcb-xinerama0, libxcb-xkb1,
 libwayland-client0, libwayland-cursor0, libwayland-egl1
Recommends: fonts-noto-cjk
Suggests: ibus, python3-gi, gir1.2-ibus-1.0
Description: Offline Chinese pinyin input for the numeric keypad
 Switch between numbers and nine-key pinyin on X11 or Wayland.
 Wayland input requires IBus and the system Python GI bindings.
CONTROL

deb="$work/$base.deb"
archive="$work/$base.tar.gz"
dpkg-deb --root-owner-group --build "$root" "$deb"
tar --owner=0 --group=0 --numeric-owner -C "$root/opt" -czf "$archive" DigitalPinyin

# Check dependency resolution without installing anything, then run both actual payloads.
apt-get --simulate --no-install-recommends install "$deb"
dpkg-deb --extract "$deb" "$work/deb"
mkdir "$work/portable"
tar -xzf "$archive" -C "$work/portable"
for binary in "$work/deb/usr/bin/digitalpinyin" "$work/portable/DigitalPinyin/DigitalPinyin"; do
    xvfb-run -a env XDG_SESSION_TYPE=x11 QT_QPA_PLATFORM=xcb "$binary" --self-test
done
mkdir -p release
mv "$deb" "$archive" release/
