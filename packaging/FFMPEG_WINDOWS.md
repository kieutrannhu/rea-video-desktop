# ffmpeg đóng kèm bản Windows

Tải bởi `scripts/build_windows.ps1` (không sửa tay).

| | |
|---|---|
| Bản dựng | `ffmpeg-8.1.1-essentials_build.zip` của gyan.dev, https://github.com/GyanD/codexffmpeg/releases/tag/8.1.1 |
| SHA-256 file zip | `6f58ce889f59c311410f7d2b18895b33c03456463486f3b1ebc93d97a0f54541` |
| Kiến trúc | Windows x64, bản tĩnh (không cần DLL ngoài) |
| Giấy phép | **GNU GPL v3** (bản dựng có `--enable-gpl --enable-version3`, kèm libx264). Văn bản giấy phép: file `LICENSE` cùng thư mục |
| Mã nguồn | ffmpeg 8.1.1: https://ffmpeg.org/releases/ffmpeg-8.1.1.tar.xz; các thư viện đi kèm: xem https://www.gyan.dev/ffmpeg/builds/ |

Chỉ chép `ffmpeg.exe` và `ffprobe.exe` (không có `ffplay.exe`).
