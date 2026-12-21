# Kiến trúc

Bản chính thức: `docs/02-architecture.md` (đã duyệt). File này là tóm tắt quy tắc để làm theo khi viết code.

## Các lớp và chiều phụ thuộc

```
desktop.py (pywebview)        mcp/ (MCPServer)      cli.py
        │ http://127.0.0.1         │                    │
        ▼                          ▼                    ▼
      web/  ───────────────►   core/  ◄─────────────────┘
                                 │
                                 ▼
                           adapters/  (rea.py, patches.py)
                                 │
                                 ▼
                       vendor/rea-video (rea_video)
```

- Phụ thuộc chỉ đi **từ trên xuống**. `core/` không import `web/` hay `mcp/`. `adapters/` không import `core/`, trừ `core/models.py` (kiểu dữ liệu mà adapter trả về).
- `web/` và `mcp/` là hai "cửa" mỏng, cùng gọi vào `core/`. Một tính năng có ở cả giao diện lẫn MCP thì viết logic **một lần** trong `core/`.
- `adapters/` là chỗ duy nhất `import rea_video`. Nó đổi dữ liệu của lõi (dict, file trong thư mục kết quả) thành kiểu dữ liệu của app (Pydantic model trong `core/models.py`).

## Hai tiến trình dùng chung dữ liệu

Cửa sổ app và tiến trình MCP (do Claude / Codex tự khởi chạy) có thể chạy **cùng lúc** hoặc **riêng lẻ**. Cả hai:

- Đọc ghi chung `jobs.db` (SQLite, chế độ WAL, `busy_timeout` khoảng 5 giây).
- Đều có thể chạy worker. Một job chỉ được một worker nhận, bằng một câu `UPDATE ... WHERE status = 'queued'` có điều kiện, kiểm tra số dòng bị ảnh hưởng.
- Giới hạn số job chạy cùng lúc (mặc định 1) tính trên **toàn máy**, kiểm tra trong cùng giao dịch nhận job.
- Worker ghi `heartbeat` định kỳ. Job `running` mà heartbeat quá cũ (tiến trình chết) được đánh dấu `failed` khi có tiến trình khác khởi động.

## Job

Phân tích một video mất vài phút, nên mọi thao tác nặng đều chạy dạng **job**:

1. Tạo job: trả về ngay `job_id` (UUID4), trạng thái `queued`.
2. Worker nhận job: `running`, có `progress` (0–1) và `stage`.
3. Kết thúc: `done`, `failed` (kèm mã lỗi + thông điệp dễ hiểu) hoặc `cancelled`.

- Worker chạy lõi trong **tiến trình con riêng** (`multiprocessing` với `spawn`), để huỷ được job và lỗi native không làm sập app hay MCP.
- Mỗi job có thư mục kết quả riêng: `<data_dir>/jobs/<job_id>/`, bên trong là nguyên đầu ra của rea-video. Không đổi tên hay di chuyển các file đó. **Không chép video gốc** vào; chỉ lưu đường dẫn.

## Thư mục dữ liệu

Lấy bằng `platformdirs`, không viết cứng đường dẫn:

- `user_data_dir("rea-desktop")`: `jobs.db`, `jobs/`
- `user_cache_dir("rea-desktop")`: model tải về (đặt `REA_VIDEO_MODELS` cho lõi trỏ vào đây)
- `user_config_dir("rea-desktop")`: `settings.json`
- `user_log_dir("rea-desktop")`: log xoay vòng

## Cài đặt (settings)

- Một model Pydantic duy nhất `Settings` trong `core/settings.py`, có giá trị mặc định cho mọi trường.
- API key (VLM) **không** lưu trong `settings.json`. Lưu bằng `keyring`.
- Đổi cấu trúc settings thì phải có bước migrate; không được để app lỗi khi đọc file cài đặt cũ.

## Giao diện ↔ backend

- `desktop.py` chạy web server nội bộ trên `127.0.0.1` với cổng ngẫu nhiên và token ngẫu nhiên, rồi mở cửa sổ pywebview trỏ vào đó.
- Mọi request phải có token (cookie đặt ở lần tải đầu, hoặc header). Kiểm tra `Host` / `Origin`.
- Tiến độ job: htmx tải lại phần tiến độ mỗi 1–2 giây. Không dùng polling dày hơn.
- Đóng cửa sổ thì web server dừng; job đang chạy được đánh dấu `cancelled` hoặc tiếp tục nếu tiến trình MCP đang giữ (tuỳ worker nào nhận).
