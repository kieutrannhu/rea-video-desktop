# Lỗi đã biết của lõi rea-video và cách app xử lý

Commit lõi: `ac47077`. Bản vá lúc chạy nằm trong `backend/rea_desktop/adapters/patches.py`.

| # | Lỗi | Tái hiện | Cách xử lý | Trạng thái | Báo lỗi lên repo gốc |
|---|---|---|---|---|---|
| 1 | Cần Python 3.12 dù `pyproject.toml` ghi `>=3.10` (f-string trong `report.py`) | Chạy `decompose` bằng Python 3.11: `SyntaxError` ở `report.py:492` | App dùng Python 3.12 | Đã xử lý | Chưa |
| 2 | `media.extract_frames` lỗi khi lấy nhiều khung hình một lần (biểu thức `select` quá dài) | ffmpeg 8.1.1: 100 khung chạy được, 138 khung báo "Cannot allocate memory". Video mẫu `unboxing.mp4` (khoảng 70 cảnh) không phân tích xong | Bản vá lúc chạy `chunked_extract_frames` (vá cả `media.extract_frames` và `pipeline.extract_frames`): chia tối đa 50 khung mỗi lần, có kiểm tra chữ ký hàm gốc. Test: `tests/unit/test_adapter.py`, `tests/adapters/test_real_analysis.py` | Đã xử lý (Bước 6, chức năng 1) | Chưa |
| 3 | Model phân biệt người nói `3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx` sai checksum (28 281 165 byte), tải lại vẫn sai | Chạy `decompose` lần đầu | Chấp nhận ở MVP: báo cáo thiếu phần người nói. Bản vá lúc chạy `guarded_speaker_models` (vá `speakers.ensure_models`): sau một lần sai checksum thì ghi dấu `.speaker-model-checksum-failed` trong thư mục model và không tải lại ở các lần phân tích sau; 7 ngày thử lại một lần; nút Thử lại ở màn Khởi tạo luôn tải thật; lỗi mạng không ghi dấu. Test: `tests/unit/test_adapter.py` | Đã giảm tác hại (không còn tải lại ~28 MB mỗi lần) | Chưa |
