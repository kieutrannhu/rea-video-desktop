# Thiết kế dữ liệu: rea-desktop

Phiên bản: 1.0, 19/11/2026
Trạng thái: **ĐÃ DUYỆT** (19/11/2026): xoá job chuyển vào Thùng rác; video trùng thì hỏi người dùng
Dựa trên: `docs/01-prd.md` 1.0, `docs/02-architecture.md` 1.0

## Ghi chú sau khi duyệt (cập nhật 21/12/2026, bản app 0.2.0)

Phần dưới là bản đã duyệt, giữ nguyên. Những điểm thực tế đã khác:

- **`settings.json`** có thêm `ui_language` (`en` / `vi`, mặc định `en`) và nhóm `updates` (`check`, `auto`, `prerelease`). File cũ thiếu các trường này vẫn đọc được (điền giá trị mặc định).
- **Thông điệp lỗi** của job hiển thị theo ngôn ngữ giao diện (dịch lại theo `error_code` khi hiển thị), không cố định tiếng Việt.
- **Thư mục cache** có thêm `updates/<phiên bản>/` (bộ cài tải về, giữ một bản trước) và `update.log`.

## 1. Nguyên tắc

- App lưu **ít nhất có thể** trong database. Kết quả phân tích của lõi rea-video (báo cáo, ảnh, âm thanh, `VIDEO.md`…) giữ nguyên dạng **file trong thư mục của từng job**; database chỉ giữ thông tin để quản lý và hiển thị lịch sử.
- **Không chép video gốc** vào app (video có thể vài trăm MB). Chỉ lưu đường dẫn và vài thông tin nhận dạng.
- Mọi dữ liệu nằm trên máy người dùng. Không có máy chủ, không có tài khoản.
- Mất database vẫn khôi phục được lịch sử từ các thư mục job (mục 6).

## 2. Nơi lưu trên máy

Thư mục do `platformdirs` quyết định theo hệ điều hành:

| Loại | macOS | Windows | Nội dung |
|---|---|---|---|
| Dữ liệu | `~/Library/Application Support/rea-desktop/` | `%LOCALAPPDATA%\rea-desktop\` | `jobs.db`, thư mục `jobs/` |
| Cache | `~/Library/Caches/rea-desktop/` | `%LOCALAPPDATA%\rea-desktop\Cache\` | `models/` (khoảng 460 MB, tải lại được) |
| Cài đặt | `~/Library/Application Support/rea-desktop/` | `%LOCALAPPDATA%\rea-desktop\` | `settings.json` |
| Log | `~/Library/Logs/rea-desktop/` | `%LOCALAPPDATA%\rea-desktop\Logs\` | log xoay vòng, tối đa 5 file × 5 MB |
| Bí mật | Keychain | Credential Manager | API key VLM (qua `keyring`) |

Đường dẫn chính xác sẽ in ra trong màn hình Cài đặt; không viết cứng trong code.

```
<data_dir>/
  jobs.db                    SQLite (+ jobs.db-wal, jobs.db-shm khi đang mở)
  jobs/
    <job_id>/
      job.json               bản sao thông tin job, để khôi phục khi mất jobs.db
      VIDEO.md, video/,      nguyên đầu ra của rea-video, không đổi tên
      report.html, report.md,
      breakdown.json, shots/,
      stems/, frames/, ...
```

## 3. Bảng `jobs`

Một dòng cho mỗi lần phân tích (hoặc tách âm thanh).

| Cột | Kiểu | Bắt buộc | Ràng buộc / ý nghĩa |
|---|---|---|---|
| `id` | TEXT | có | **Khoá chính**. UUID4 dạng chuỗi |
| `kind` | TEXT | có | `analyze` hoặc `separate_audio` (CHECK) |
| `status` | TEXT | có | `queued`, `running`, `done`, `failed`, `cancelled` (CHECK) |
| `video_path` | TEXT | có | Đường dẫn tuyệt đối tới video gốc lúc tạo job |
| `video_name` | TEXT | có | Tên file, để hiển thị |
| `video_size` | INTEGER | có | Số byte, ≥ 0 |
| `video_mtime` | REAL | có | Thời điểm sửa file (giây), cùng `video_size` để biết file gốc đã đổi |
| `video_fingerprint` | TEXT | không | SHA-256 của 64 MB đầu file (lõi cũng dùng cách này), để nhận ra cùng một video dù đã đổi tên / chuyển chỗ |
| `duration_s` | REAL | không | Độ dài video (giây), điền sau khi đọc file |
| `options` | TEXT | có | JSON: `{"lang":"en","use_vlm":false,"ocr":true,"asr":true}` |
| `core_version` | TEXT | có | Commit rea-video đã dùng |
| `app_version` | TEXT | có | Phiên bản app đã dùng |
| `created_at` | TEXT | có | ISO 8601 UTC |
| `started_at` | TEXT | không | |
| `finished_at` | TEXT | không | |
| `progress` | REAL | có | 0 đến 1 (CHECK), mặc định 0 |
| `stage` | TEXT | không | Giai đoạn đang chạy (`starting`, `shots`, `stems`, `text`, `classify`, `speech`, `report`) |
| `worker_pid` | INTEGER | không | Tiến trình đang chạy job |
| `heartbeat_at` | TEXT | không | Worker cập nhật mỗi 5 giây khi đang chạy |
| `cancel_requested` | INTEGER | có | 0/1, mặc định 0. Tiến trình nào cũng đặt được; worker đang chạy job sẽ đọc và dừng |
| `error_code` | TEXT | không | Mã lỗi cố định (`ffmpeg_missing`, `video_unreadable`, `core_failed`…) |
| `error_message` | TEXT | không | Thông điệp dễ hiểu (hiển thị theo ngôn ngữ giao diện) |
| `shot_count` | INTEGER | không | Số cảnh, điền khi xong |
| `made_summary` | TEXT | không | JSON tỉ lệ theo thời lượng, ví dụ `{"live_action":0.83,"screen_capture":0.12}`, để hiện trong lịch sử |
| `vlm_used` | INTEGER | có | 0/1: lần chạy có dùng VLM thật không (lấy từ kết quả của lõi, không phải từ tuỳ chọn) |
| `reviewed_by` | TEXT | không | Ai đã soát ảnh và viết prompt (`claude`, `codex`…), qua `submit_review` |
| `reviewed_at` | TEXT | không | |
| `result_bytes` | INTEGER | không | Dung lượng thư mục kết quả, cập nhật khi xong / khi soát lại |

Chỉ mục: `(status)`, `(created_at DESC)`, `(video_fingerprint)`.

Không có bảng nào khác ở MVP. Không có khoá ngoại vì chỉ có một bảng.

### Vì sao không lưu kết quả phân tích vào database

Kết quả của lõi rất lớn (`breakdown.json` có thể vài trăm nghìn ký tự) và thay đổi cấu trúc giữa các phiên bản lõi. Giữ nguyên dạng file giúp: không phải đổi database mỗi khi lõi thay đổi, Claude đọc thẳng `VIDEO.md` theo từng lớp, và người dùng mở được thư mục kết quả bằng Finder / Explorer.

## 4. Trạng thái của job

```
queued ──► running ──► done
   │          │──────► failed
   │          └──────► cancelled
   └─────────────────► cancelled
```

- Chỉ đi theo mũi tên trên. Muốn chạy lại thì **tạo job mới**, không sửa job cũ.
- `submit_review` (Claude gửi kết quả soát / prompt) chỉ áp dụng cho job `done`, ghi lại `reviewed_by`, `reviewed_at`, không đổi `status`.
- Worker nhận job bằng một câu lệnh có điều kiện, trong một giao dịch:

```sql
UPDATE jobs SET status='running', worker_pid=?, started_at=?, heartbeat_at=?
WHERE id = (SELECT id FROM jobs WHERE status='queued' ORDER BY created_at LIMIT 1)
  AND (SELECT COUNT(*) FROM jobs WHERE status='running') < ?;   -- giới hạn job chạy cùng lúc
```

- Job `running` mà `heartbeat_at` cũ hơn 60 giây (tiến trình đã chết, máy tắt đột ngột) được chuyển sang `failed` với mã `worker_lost` khi app hoặc MCP khởi động lại.

## 5. Cài đặt (`settings.json`)

```json
{
  "schema_version": 1,
  "max_concurrent_jobs": 1,
  "default_lang": "en",
  "vlm": {
    "enabled": false,
    "base_url": "",
    "model": "",
    "media": "both"
  },
  "ui_language": "en",
  "ui": {
    "sidebar_collapsed": false
  },
  "updates": {
    "check": true,
    "auto": false,
    "prerelease": false
  }
}
```

- API key **không** nằm ở đây: lưu trong Keychain / Credential Manager với tên dịch vụ `rea-desktop`, tài khoản `vlm_api_key`.
- Thiếu trường nào thì dùng giá trị mặc định; có trường lạ thì bỏ qua (không báo lỗi). Trường có giá trị không hợp lệ (ví dụ do bản app khác ghi) thì chỉ bỏ trường đó, giữ phần còn lại.
- `updates` (từ 0.2.0, F10): `check` hỏi GitHub bản mới khi mở app và mỗi 24 giờ; `auto` tải ngầm và cài khi đóng app; `prerelease` nhận cả bản thử. Bộ cài tải về nằm trong `<cache>/updates/<phiên bản>/`, giữ bản hiện tại và một bản trước.
- `ui_language`: `"en"` (mặc định, từ 09/12/2026) hoặc `"vi"`. File cài đặt cũ có sẵn `"vi"` nên người dùng cũ vẫn thấy tiếng Việt.
- File hỏng (không đọc được JSON) thì đổi tên thành `settings.json.broken-<thời gian>`, tạo file mặc định, và báo người dùng.

## 6. Sao lưu và khôi phục

Dữ liệu của app **tạo lại được**: kết quả phân tích có thể chạy lại từ video gốc. Vì vậy MVP không làm sao lưu tự động, mà làm cho dữ liệu khó mất và dễ dựng lại:

- **`job.json` trong mỗi thư mục job:** bản sao các cột của bảng `jobs`, ghi lại mỗi khi job đổi trạng thái.
- **Dựng lại lịch sử:** nếu `jobs.db` mất hoặc hỏng, app quét `jobs/*/job.json` và tạo lại database. Có nút "Dựng lại lịch sử" trong Cài đặt.
- **Trước mỗi lần nâng cấp cấu trúc database** (mục 7): chép `jobs.db` thành `jobs.db.bak-v<số cũ>`.
- Người dùng muốn sao lưu thì chép cả thư mục dữ liệu; đường dẫn hiện trong Cài đặt.

## 7. Nâng cấp cấu trúc (migration)

- Phiên bản cấu trúc lưu bằng `PRAGMA user_version`. Bản đầu là `1`.
- Mỗi lần đổi cấu trúc là một hàm trong bảng `MIGRATIONS` của `core/db.py` (`MIGRATIONS[n]` nâng từ bản n lên n+1), chạy lần lượt khi app khởi động, trong một giao dịch.
- Trước khi chạy: sao lưu `jobs.db` (mục 6). Lỗi giữa chừng thì huỷ giao dịch, giữ nguyên dữ liệu, báo người dùng.
- **Chỉ nâng, không hạ.** Database mới hơn app (người dùng cài lại bản cũ) thì app báo rõ "cần bản app mới hơn", không mở và không ghi.
- Chỉ thêm cột / bảng; không xoá hay đổi tên cột đang dùng trong cùng một lần nâng cấp.
- `settings.json` có `schema_version` riêng, nâng cấp cùng cách.
- Mỗi migration có test: tạo database bản cũ có dữ liệu, chạy nâng cấp, kiểm tra dữ liệu còn đủ.

## 8. Xoá dữ liệu

- Xoá một job: **chuyển thư mục `jobs/<id>/` vào Thùng rác** của hệ điều hành (thư viện `send2trash`, giấy phép BSD), rồi xoá dòng trong `jobs`. Người dùng lấy lại thư mục được từ Thùng rác, và dùng "Dựng lại lịch sử" để nó hiện lại trong app. Luôn hỏi xác nhận, ghi rõ dung lượng.
- Không xoá được job đang `running`; phải huỷ trước.
- Trên Windows, file đang mở không xoá được: thử lại vài lần, nếu vẫn lỗi thì báo, giữ nguyên dòng database để không mất dấu thư mục.
- Không tự động xoá job cũ ở MVP. Màn hình Lịch sử hiện tổng dung lượng để người dùng tự dọn.
- Video gốc **không bao giờ** bị app xoá hay sửa.
- Video gốc đã bị chuyển / xoá: job cũ vẫn xem được (kết quả không cần video gốc), nhưng không chạy lại được; lịch sử ghi "không tìm thấy video gốc".

## 9. Truy cập và quyền

- Database và file chỉ nằm trong thư mục của người dùng hiện tại trên máy, dùng quyền mặc định của hệ điều hành.
- Không có cổng nào cho máy khác đọc dữ liệu: web server nội bộ chỉ nghe 127.0.0.1 và cần token; MCP chạy qua stdio.
- Tool MCP và trang web chỉ đọc file **bên trong** thư mục của job đó (kiểm tra đường dẫn sau khi chuẩn hoá), không đọc file tuỳ ý.
- Mọi câu SQL dùng tham số (`?`), không ghép chuỗi.

## 10. Quyết định đã chốt

1. **Xoá job:** chuyển vào Thùng rác (mục 8). Thêm thư viện `send2trash`.
2. **Video trùng:** khi người dùng thả lại video đã có job `done` cùng `video_fingerprint`, app **hỏi** "Mở kết quả cũ" hay "Phân tích lại". Qua MCP, `analyze_video` trả về job cũ kèm ghi chú, trừ khi AI truyền `force=true`.
