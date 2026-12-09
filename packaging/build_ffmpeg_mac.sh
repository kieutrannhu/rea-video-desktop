#!/usr/bin/env bash
# Build static ffmpeg + ffprobe for Apple Silicon (arm64) with libx264 (GPL), for the Mac app bundle.
#
# Why build: ffmpeg.org links no arm64 static build for macOS, and Homebrew's ffmpeg depends on ~35 dylibs.
# Result: packaging/build/ffmpeg/bin/{ffmpeg,ffprobe}, linked only against macOS system libraries.
# Sources: ffmpeg.org release tarball (pinned SHA-256) and VideoLAN x264 (pinned commit of "stable").
# Takes ~10 minutes on an M1 Pro. Needs Xcode command line tools; nothing from Homebrew is linked.
#
#   bash packaging/build_ffmpeg_mac.sh
set -euo pipefail

FFMPEG_VERSION="8.1.1"   # the version rea-video and our frame-extraction patch were tested with
FFMPEG_SHA256="b6863adde98898f42602017462871b5f6333e65aec803fdd7a6308639c52edf3"
X264_COMMIT="b35605ace3ddf7c1a5d67a2eb553f034aef41d55"   # refs/heads/stable on 2026-11-20

HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="$HERE/build"
SRC="$WORK/src"
PREFIX="$WORK/ffmpeg"
JOBS="$(sysctl -n hw.ncpu)"

[ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ] || { echo "Run this on a Mac with Apple Silicon." >&2; exit 1; }
mkdir -p "$SRC" "$PREFIX"

# Only our own prefix for pkg-config: never pick up Homebrew libraries by accident.
export PKG_CONFIG_LIBDIR="$PREFIX/lib/pkgconfig"
export PKG_CONFIG_PATH="$PREFIX/lib/pkgconfig"
export MACOSX_DEPLOYMENT_TARGET="12.0"
export CFLAGS="-mmacosx-version-min=12.0"
export LDFLAGS="-mmacosx-version-min=12.0"

echo "== x264 $X264_COMMIT"
if [ ! -d "$SRC/x264/.git" ]; then
  git clone --quiet https://code.videolan.org/videolan/x264.git "$SRC/x264"
fi
git -C "$SRC/x264" fetch --quiet origin "$X264_COMMIT"
git -C "$SRC/x264" checkout --quiet --force "$X264_COMMIT"
( cd "$SRC/x264"
  ./configure --prefix="$PREFIX" --enable-static --disable-cli --enable-pic --disable-opencl > /dev/null
  make -j"$JOBS" > /dev/null
  make install > /dev/null )

echo "== ffmpeg $FFMPEG_VERSION"
TARBALL="$SRC/ffmpeg-$FFMPEG_VERSION.tar.xz"
[ -f "$TARBALL" ] || curl -sfL -o "$TARBALL" "https://ffmpeg.org/releases/ffmpeg-$FFMPEG_VERSION.tar.xz"
echo "$FFMPEG_SHA256  $TARBALL" | shasum -a 256 -c - > /dev/null || { echo "ffmpeg tarball checksum mismatch" >&2; exit 1; }
rm -rf "$SRC/ffmpeg-$FFMPEG_VERSION"
tar -xf "$TARBALL" -C "$SRC"
( cd "$SRC/ffmpeg-$FFMPEG_VERSION"
  ./configure \
    --prefix="$PREFIX" \
    --pkg-config-flags="--static" \
    --extra-cflags="-I$PREFIX/include -mmacosx-version-min=12.0" \
    --extra-ldflags="-L$PREFIX/lib -mmacosx-version-min=12.0" \
    --extra-libs="-liconv" \
    --enable-gpl --enable-libx264 \
    --disable-autodetect --enable-zlib --enable-bzlib --enable-iconv \
    --enable-videotoolbox --enable-audiotoolbox \
    --disable-ffplay --disable-doc --disable-debug \
    --enable-static --disable-shared > /dev/null
  make -j"$JOBS" > /dev/null
  make install > /dev/null )

echo "== check"
for bin in ffmpeg ffprobe; do
  "$PREFIX/bin/$bin" -hide_banner -version | head -1
  # every linked library must be part of macOS itself
  if otool -L "$PREFIX/bin/$bin" | tail -n +2 | grep -vE "^\s+(/usr/lib/|/System/Library/)"; then
    echo "$bin links a non-system library" >&2; exit 1
  fi
done
"$PREFIX/bin/ffmpeg" -hide_banner -encoders | grep -q libx264 || { echo "libx264 missing" >&2; exit 1; }

cat > "$HERE/FFMPEG.md" <<EOF
# ffmpeg đóng kèm bản cài Mac

Tạo bởi \`packaging/build_ffmpeg_mac.sh\` (không sửa tay).

| | |
|---|---|
| ffmpeg | $FFMPEG_VERSION, mã nguồn https://ffmpeg.org/releases/ffmpeg-$FFMPEG_VERSION.tar.xz (SHA-256 \`$FFMPEG_SHA256\`) |
| x264 | commit \`$X264_COMMIT\` của https://code.videolan.org/videolan/x264 |
| Kiến trúc | arm64 (Apple Silicon), macOS 12 trở lên, bản tĩnh |
| Giấy phép | **GNU GPL** (do \`--enable-gpl --enable-libx264\`). Mã nguồn: hai đường dẫn ở trên |
| Thư viện liên kết | chỉ thư viện có sẵn của macOS (kiểm tra bằng \`otool -L\` khi build) |

Cấu hình ffmpeg:

\`\`\`
$("$PREFIX/bin/ffmpeg" -hide_banner -buildconf | sed 's/^ *//' | grep -- '^--' | sed "s|$(dirname "$HERE")/|<repo>/|g")
\`\`\`
EOF
echo "OK -> $PREFIX/bin (details in packaging/FFMPEG.md)"
