#!/usr/bin/env bash
# Run from the source root, after scripts/package.py.
set -euo pipefail

version=$(uv run --locked python -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])')
arch=$(uname -m)
image="release/DigitalPinyin-${version}-macOS-${arch}.dmg"
work=$(mktemp -d)
stage="$work/stage"
app="$stage/DigitalPinyin.app"
mount="$work/mount"
mounted=false
cleanup() {
    if "$mounted"; then hdiutil detach "$mount"; fi
    rm -rf "$stage"
    if [[ -d "$mount" ]]; then rmdir "$mount"; fi
    rmdir "$work"
}
trap cleanup EXIT
mkdir -p release "$stage" "$mount"

ditto --noextattr --norsrc dist/DigitalPinyin.app "$app"
plist="$app/Contents/Info.plist"
plutil -replace CFBundleShortVersionString -string "$version" "$plist"
plutil -replace CFBundleVersion -string "$version" "$plist"
resources="$app/Contents/Resources"
cp LICENSE "$resources/"
cp -R licenses "$resources/"
# Only the bundle's metadata and resources changed. Keep nested signatures intact.
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
ln -s /Applications "$stage/Applications"
hdiutil create -volname "DigitalPinyin $version" -srcfolder "$stage" \
    -fs HFS+ -format UDZO -ov "$image"
hdiutil verify "$image"
hdiutil attach -readonly -nobrowse -mountpoint "$mount" "$image"
mounted=true
installed="$mount/DigitalPinyin.app"
codesign --verify --deep --strict "$installed"
test "$(readlink "$mount/Applications")" = /Applications
test -s "$installed/Contents/Resources/digitalpinyin/data/NOTICE.txt"
"$installed/Contents/MacOS/DigitalPinyin" --self-test
