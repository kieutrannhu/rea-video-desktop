---
paths:
  - "backend/**"
  - "tests/**"
  - "scripts/**/*.py"
---

# Quy ước code Python

## Chung

- Python 3.12. Đầu mỗi file có `from __future__ import annotations`.
- Có type hint cho mọi hàm public; `pyright` (mức `standard`) không được báo lỗi.
- Code phải qua `ruff check` và `ruff format`. Không tắt rule bằng `# noqa` khi không ghi lý do.
- Tên biến, hàm, log, docstring viết **tiếng Anh**.
- Dùng `pathlib.Path` cho mọi đường dẫn; không ghép chuỗi bằng `"/"` hay `os.path.join` với chuỗi viết cứng.
- Đọc / ghi file văn bản luôn ghi rõ `encoding="utf-8"`.
- Không dùng `print` trong code của gói; dùng `logging.getLogger(__name__)`. `print` chỉ được dùng trong `cli.py` cho đầu ra cho người dùng.

## Dữ liệu

- Dữ liệu đi qua ranh giới (API, MCP, lưu xuống đĩa) dùng **Pydantic v2 model** trong `core/models.py`.
- Dữ liệu nội bộ đơn giản dùng `dataclass(frozen=True, slots=True)`.
- Không truyền `dict` thô của lõi rea-video ra khỏi `adapters/`.
- Thời gian lưu dạng UTC, ISO 8601. Thời điểm trong video dùng **giây kiểu `float`**, đặt tên có hậu tố `_s` (`start_s`, `end_s`).

## Lỗi

- Định nghĩa lỗi của app trong `core/errors.py`, gốc là `ReaDesktopError`, mỗi lỗi có `code` (chuỗi cố định, ví dụ `ffmpeg_missing`, `video_unreadable`, `model_download_failed`) và thông điệp dễ hiểu.
- `web/` và `mcp/` đổi lỗi thành phản hồi có `code` + `message`. Không để traceback lộ ra cho người dùng; traceback chỉ ghi vào log.
- Không `except Exception: pass`. Bắt lỗi rộng chỉ ở biên (worker, handler) và phải ghi log.

## Tiến trình con

- Gọi `subprocess.run([...], check=True)` với **danh sách đối số**, không bao giờ `shell=True`.
- Đường dẫn ffmpeg / ffprobe lấy từ `core/proc.py` (`ffmpeg_dir()`: bản đóng kèm, rồi biến `REA_DESKTOP_FFMPEG`, rồi PATH), không gọi tên trần `"ffmpeg"`.
- Trên Windows, tiến trình con phải tạo với `creationflags=subprocess.CREATE_NO_WINDOW` để không nháy cửa sổ console. Dùng hàm tiện ích chung trong `core/proc.py`.
- Luôn đặt `timeout` hợp lý cho lệnh không phải phân tích dài.

## Bất đồng bộ

- `web/` viết `async`. Tool MCP viết dạng hàm thường (thư viện `mcp` tự chạy chúng ngoài event loop). Việc nặng (CPU, ffmpeg) không chạy trong event loop: đẩy vào worker job hoặc `asyncio.to_thread` nếu ngắn.
- Không dùng biến toàn cục có trạng thái thay đổi; trạng thái dùng chung đi qua đối tượng tạo một lần khi khởi động: `WebContext` (`web/context.py`) cho giao diện, `build_server(...)` cho MCP. Ngoại lệ có chủ đích: các công tắc cấp tiến trình trong `core/net.py` và `core/proc.py` (ưu tiên IPv4, tắt telemetry thư viện, ẩn cửa sổ console).
