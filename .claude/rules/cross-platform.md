# macOS + Windows

App phải chạy trên **macOS 12+ chip Apple (M1 trở lên)** và **Windows 10/11 x64**. **Không hỗ trợ Mac chip Intel** (PRD).

- Windows cần **WebView2 Runtime** cho cửa sổ pywebview: Windows 11 có sẵn; khi thiếu, app báo rõ và đưa link cài của Microsoft. Code nào cũng phải đúng trên cả hai, kể cả khi chỉ đang thử trên một máy.

## Đường dẫn và file

- Luôn dùng `pathlib.Path`. Không viết cứng `/` hay `\\`, không viết cứng `/tmp`, `~/Library`, `C:\\`.
- Thư mục dữ liệu, cache, log lấy từ `platformdirs` (xem `architecture.md`).
- File tạm dùng `tempfile`, đặt trong thư mục cache của app, dọn khi job xong.
- Tên file và đường dẫn có thể có **dấu tiếng Việt, khoảng trắng, chữ Trung**, và trên Windows có thể dài hơn 260 ký tự. Test phải có ca như vậy.
- Windows không cho xoá / đổi tên file đang mở: đóng file và tiến trình con trước khi xoá, có thử lại khi gặp `PermissionError`.
- Không phụ thuộc vào phân biệt chữ hoa/thường của tên file.

## Tiến trình và ffmpeg

- ffmpeg / ffprobe **đóng kèm trong app** (bản static, giấy phép LGPL nếu được). Tìm theo thứ tự: thư mục đóng kèm, rồi biến `REA_DESKTOP_FFMPEG`, rồi PATH.
- Gọi tiến trình con qua `core/proc.py` (đã xử lý `CREATE_NO_WINDOW`, encoding UTF-8, timeout). Đọc output với `encoding="utf-8", errors="replace"`.
- `multiprocessing` dùng `spawn` trên mọi nền tảng, có `multiprocessing.freeze_support()` trong điểm vào (bắt buộc với PyInstaller trên Windows).
- Huỷ job: trên macOS gửi SIGTERM rồi SIGKILL; trên Windows dùng `terminate()` và dọn cả tiến trình con (ffmpeg) bằng `psutil`.

## Đóng gói

- Backend đóng gói bằng PyInstaller chế độ **onedir** (khởi động nhanh hơn onefile, ít bị antivirus chặn hơn). Spec ở `packaging/backend.spec`.
- Build trên đúng hệ điều hành đích (GitHub Actions: `macos-15` cho arm64; `macos-14` đã bị GitHub ngừng, `windows-latest`). Không cross-compile.
- pywebview trên Windows cần đóng gói kèm `pythonnet` (`Python.Runtime.dll`); kiểm tra bản đóng gói mở được cửa sổ trên máy Windows sạch.
- Gói OCR của lõi kéo theo `opencv-python` có GUI, xung đột với `opencv-python-headless`. Khi build phải gỡ bản GUI rồi cài lại bản headless, và có bước kiểm tra trong CI.
- Model AI **không** nhét vào bộ cài; tải lần đầu chạy (xem `upstream-rea-video.md`).
- macOS: ký bằng Developer ID, bật hardened runtime, notarize. Windows: ký Authenticode. Chưa có chứng chỉ thì ghi rõ trong ghi chú phát hành là bản chưa ký.

## Kiểm tra

- Tính năng đụng tới file, tiến trình, đóng gói thì phải chạy được trên CI cả hai hệ điều hành trước khi gộp.
- Khi chỉ thử được trên một máy, phải ghi rõ "chưa thử trên Windows" (hoặc macOS) khi báo kết quả.
