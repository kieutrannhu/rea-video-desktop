---
paths:
  - "vendor/**"
  - "backend/rea_desktop/adapters/**"
---

# Lõi rea-video (upstream)

## Vị trí và phiên bản

- Nguồn: https://github.com/JuneYaooo/rea-video, giấy phép Apache-2.0.
- Nằm ở `vendor/rea-video/`, đưa vào bằng `git subtree --squash`.
- Phiên bản đang dùng ghi trong `vendor/UPSTREAM.md` (commit hash + ngày + lý do cập nhật). Commit khảo sát ban đầu: `ac470773188574833b839be17abee6162201ddf9` (18/11/2026).
- `pyproject.toml` của backend cài lõi dạng path dependency: `rea-video = { path = "vendor/rea-video" }`, kèm phần tùy chọn `ocr` và `asr`.
- Lõi **cần Python 3.12 trở lên** (dùng cú pháp f-string của 3.12), dù `pyproject.toml` của nó ghi `>=3.10`. Đã kiểm chứng ở Bước 2.

## Không sửa lõi

- **Không chỉnh bất kỳ file nào trong `vendor/rea-video/`**, kể cả sửa lỗi nhỏ.
- Cần hành vi khác thì xử lý ở `adapters/`: đặt biến môi trường, truyền tham số, xử lý trước/sau kết quả.

## Bản vá lúc chạy (`adapters/patches.py`)

Khi lõi có lỗi mà không vòng qua được bằng tham số, được phép **thay một hàm của lõi lúc chạy** (gán lại thuộc tính của module), với các điều kiện:

- Tất cả bản vá nằm trong **một file** `adapters/patches.py`, áp dụng bằng một hàm `apply_patches()` gọi đúng một lần trong worker, trước khi gọi lõi.
- Mỗi bản vá có: lý do, cách tái hiện lỗi, link báo lỗi lên repo gốc, và **kiểm tra chữ ký** hàm gốc (`inspect.signature`). Lõi đổi chữ ký thì bản vá báo lỗi rõ ràng khi khởi động, không âm thầm chạy sai.
- Mỗi bản vá có test tái hiện lỗi (chạy được khi không có bản vá thì fail, có bản vá thì pass).
- Ghi danh sách bản vá trong `vendor/PATCHES.md`. Khi lõi đã sửa lỗi ở bản mới, xoá bản vá.
- Bản vá đầu tiên (đã duyệt ở Bước 2, phương án A): `rea_video.media.extract_frames` lấy quá nhiều khung trong một lệnh ffmpeg thì lỗi (100 khung chạy được, 138 khung lỗi với ffmpeg 8.1.1). Bản vá chia thành nhiều lần, **tối đa 50 khung mỗi lần**, trả kết quả đúng như hàm gốc.
- Lõi gọi `ffmpeg` / `ffprobe` theo tên trong PATH: worker phải đặt thư mục ffmpeg đóng kèm lên **đầu** PATH trước khi gọi lõi.

## Lỗi đã biết của lõi (commit `ac47077`)

| Lỗi | Xử lý |
|---|---|
| Cần Python 3.12 | Dùng Python 3.12 |
| Lấy khung hình lỗi khi video nhiều cảnh | Bản vá lúc chạy (xem trên) |
| Model phân biệt người nói sai checksum | Chấp nhận ở MVP (báo cáo thiếu phần người nói); báo lỗi lên repo gốc |
- Gặp lỗi thật trong lõi mà không vòng qua được:
  1. Ghi vào `vendor/PATCHES.md`: mô tả lỗi, cách tái hiện, đề xuất sửa.
  2. Hỏi chủ dự án trước khi sửa.
  3. Nếu được đồng ý: sửa tối thiểu, đánh dấu `# rea-desktop patch: <lý do>` ngay tại chỗ sửa, và báo lỗi lên repo gốc.
- Không đổi tên, không xoá file của lõi, không thay đổi license hay `NOTICE`. Ngoại lệ duy nhất (chủ dự án đồng ý 09/12/2026): thư mục `docs/cases/` (video mẫu chưa rõ quyền) đã bị xoá và phải xoá lại sau mỗi lần cập nhật lõi; xem `vendor/UPSTREAM.md`.

## Cách gọi lõi

- Ưu tiên gọi hàm Python (`rea_video.pipeline.decompose`, `rea_video.stems`, `rea_video.probe`…) thay cho chạy CLI `rea-video` bằng subprocess.
- Chỉ dùng CLI khi tính năng đó không có hàm public rõ ràng; khi ấy gọi `[sys.executable, "-m", "rea_video", ...]`, không dựa vào lệnh `rea-video` có trong PATH.
- Lõi ghi log và chú thích phần lớn bằng **tiếng Trung**. Khi đổi lỗi của lõi thành thông báo cho người dùng, phải dịch hoặc diễn giải lại; không đưa nguyên văn tiếng Trung lên giao diện.
- Lõi có thể thay đổi cấu trúc `breakdown.json` giữa các phiên bản. Adapter chỉ đọc những trường đã được kiểm chứng trong test, và chịu được trường bị thiếu (trả về `None`, không crash).
- Lõi tự tải model lần đầu chạy (UVR khoảng 216 MB, SenseVoice khoảng 160 MB, phân biệt người nói khoảng 35 MB). App phải tải trước, có thanh tiến độ, ở bước khởi tạo, vào thư mục cache của app. Không để lần phân tích đầu tiên đứng im vì đang tải ngầm.

## Cập nhật lõi

1. Tạo nhánh `chore/upstream-<ngày>`.
2. `git subtree pull --prefix vendor/rea-video https://github.com/JuneYaooo/rea-video main --squash`.
3. Đọc thay đổi của upstream (đặc biệt `pipeline.py`, `cli.py`, `pyproject.toml`, cấu trúc `breakdown.json`).
4. Chạy toàn bộ test, gồm test "hợp đồng" với adapter (`tests/adapters/`) và phân tích thử các video mẫu.
5. Xoá lại `vendor/rea-video/docs/cases/` nếu bản mới mang nó về. Cập nhật `vendor/UPSTREAM.md`, ghi rõ những thay đổi ảnh hưởng tới app.
6. Không gộp việc cập nhật lõi với tính năng khác trong cùng một PR.
