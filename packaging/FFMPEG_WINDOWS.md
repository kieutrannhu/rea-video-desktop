# ffmpeg bundled with the Windows installer

Downloaded by `scripts/build_windows.ps1` (do not edit by hand).

| | |
|---|---|
| Build | `ffmpeg-8.1.1-essentials_build.zip` from gyan.dev, https://github.com/GyanD/codexffmpeg/releases/tag/8.1.1 |
| SHA-256 of the zip | `6f58ce889f59c311410f7d2b18895b33c03456463486f3b1ebc93d97a0f54541` |
| Architecture | Windows x64, static build (no extra DLLs) |
| License | **GNU GPL v3** (built with `--enable-gpl --enable-version3`, includes libx264). License text: the `LICENSE` file in the same folder |
| Source code | ffmpeg 8.1.1: https://ffmpeg.org/releases/ffmpeg-8.1.1.tar.xz; bundled libraries: see https://www.gyan.dev/ffmpeg/builds/ |

Only `ffmpeg.exe` and `ffprobe.exe` are copied (no `ffplay.exe`).
