#!/usr/bin/env bash
# Build rea-desktop.app and rea-desktop-<version>-mac-arm64.dmg (Apple Silicon, ad-hoc signed, not notarized).
#
#   bash scripts/build_mac.sh
#
# Output: packaging/dist/rea-desktop.app and packaging/dist/rea-desktop-<version>-mac-arm64.dmg
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
[ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] || { echo "Run this on a Mac with Apple Silicon." >&2; exit 1; }

echo "== ffmpeg"
[ -x packaging/build/ffmpeg/bin/ffmpeg ] && [ -x packaging/build/ffmpeg/bin/ffprobe ] || bash packaging/build_ffmpeg_mac.sh

echo "== environment"
uv sync --quiet
uv run python scripts/gen_third_party_notices.py

VERSION="$(uv run python -c 'import rea_desktop; print(rea_desktop.__version__)')"
DIST="$ROOT/packaging/dist"
APP="$DIST/rea-desktop.app"
DMG="$DIST/rea-desktop-$VERSION-mac-arm64.dmg"

echo "== app $VERSION"
rm -rf "$APP" "$DIST/rea-desktop"
uv run pyinstaller packaging/rea-desktop.spec --noconfirm --clean \
  --distpath "$DIST" --workpath "$ROOT/packaging/build/pyinstaller" > "$ROOT/packaging/build/pyinstaller.log" 2>&1 \
  || { tail -40 "$ROOT/packaging/build/pyinstaller.log"; exit 1; }
codesign --force --deep --sign - "$APP"   # ad-hoc: required to run on Apple Silicon; not a Developer ID
codesign --verify --deep --strict "$APP"

echo "== dmg"
STAGE="$ROOT/packaging/build/dmg"
rm -rf "$STAGE" "$DMG"
mkdir -p "$STAGE"
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
cp "$ROOT/packaging/FIRST_RUN.txt" "$STAGE/Read me first.txt"
cp "$ROOT/packaging/MO_LAN_DAU.txt" "$STAGE/Mở lần đầu - đọc trước.txt"
hdiutil create -quiet -volname "rea-desktop $VERSION" -srcfolder "$STAGE" -ov -format UDZO "$DMG"

du -sh "$APP" "$DMG"
echo "OK -> $DMG"
