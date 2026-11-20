# ffmpeg đóng kèm bản cài Mac

Tạo bởi `packaging/build_ffmpeg_mac.sh` (không sửa tay).

| | |
|---|---|
| ffmpeg | 8.1.1, mã nguồn https://ffmpeg.org/releases/ffmpeg-8.1.1.tar.xz (SHA-256 `b6863adde98898f42602017462871b5f6333e65aec803fdd7a6308639c52edf3`) |
| x264 | commit `b35605ace3ddf7c1a5d67a2eb553f034aef41d55` của https://code.videolan.org/videolan/x264 |
| Kiến trúc | arm64 (Apple Silicon), macOS 12 trở lên, bản tĩnh |
| Giấy phép | **GNU GPL** (do `--enable-gpl --enable-libx264`). Mã nguồn: hai đường dẫn ở trên |
| Thư viện liên kết | chỉ thư viện có sẵn của macOS (kiểm tra bằng `otool -L` khi build) |

Cấu hình ffmpeg:

```
--prefix=/Users/nhukt/Codes/rea-desktop/packaging/build/ffmpeg
--pkg-config-flags=--static
--extra-cflags='-I/Users/nhukt/Codes/rea-desktop/packaging/build/ffmpeg/include -mmacosx-version-min=12.0'
--extra-ldflags='-L/Users/nhukt/Codes/rea-desktop/packaging/build/ffmpeg/lib -mmacosx-version-min=12.0'
--extra-libs=-liconv
--enable-gpl
--enable-libx264
--disable-autodetect
--enable-zlib
--enable-bzlib
--enable-iconv
--enable-videotoolbox
--enable-audiotoolbox
--disable-ffplay
--disable-doc
--disable-debug
--enable-static
--disable-shared
```
