# Giấy phép bên thứ ba

rea-desktop dùng các phần mềm và model dưới đây. File này được tạo bởi `scripts/gen_third_party_notices.py`.

## Lõi phân tích

| Thành phần | Giấy phép | Nguồn |
|---|---|---|
| rea-video (commit ac47077) | Apache-2.0 (kèm LICENSE và NOTICE trong `vendor/rea-video/`) | https://github.com/JuneYaooo/rea-video |

## ffmpeg / ffprobe

Bộ cài đóng kèm ffmpeg và ffprobe **bản GPL** (cần `libx264` cho các chức năng cắt clip của lõi), chạy như
**chương trình riêng** (app gọi qua dòng lệnh, không liên kết thư viện). Giấy phép: GNU GPL v3 trở lên.
Mã nguồn ffmpeg: https://ffmpeg.org/download.html. Bản build cụ thể (phiên bản, nơi tải, mã SHA-256) được ghi
ở `packaging/FFMPEG.md` khi đóng gói (Bước MVP-B, phần B3 / B4).

## Model AI (tải về máy ở lần chạy đầu, không nằm trong bộ cài)

| Model | Dùng để | Giấy phép | Đã xác minh |
|---|---|---|---|
| silero_vad.onnx | Phát hiện có giọng nói | MIT | Có |
| sherpa-onnx-pyannote-segmentation-3-0 | Chia đoạn theo người nói | MIT (pyannote/segmentation-3.0) | Có |
| 3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx | Nhận ra cùng một người nói | Apache-2.0 (3D-Speaker) | Có |
| face_detection_yunet_2023mar.onnx | Tìm khuôn mặt | MIT (OpenCV Zoo) | Có |
| sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8 | Nhận dạng lời nói | Giấy phép model riêng của FunASR / SenseVoice | **Chưa** – kiểm tra trước khi phát hành ra ngoài công ty |
| UVR-MDX-NET-Inst_HQ_3.onnx | Tách nhạc / giọng | Chưa rõ (bộ model của Ultimate Vocal Remover) | **Chưa** – kiểm tra trước khi phát hành ra ngoài công ty |
| bandit-v2-multi.onnx | Tách hiệu ứng âm thanh | Chưa rõ (tải từ một repo bên thứ ba do lõi chọn) | **Chưa** – kiểm tra trước khi phát hành ra ngoài công ty |

## Thành phần giao diện và bộ cài

| Thành phần | Dùng để | Giấy phép |
|---|---|---|
| htmx 2.0.4 (`web/static/htmx.min.js`) | Cập nhật trang không tải lại | 0BSD |
| Inno Setup 6.7 | Tạo bộ cài Windows (chỉ lúc build, không nằm trong app) | Inno Setup License (cho dùng tự do) |
| `Vietnamese.isl` (bản dịch của Inno Setup) | Chữ tiếng Việt trong trình cài đặt Windows | Theo giấy phép của Inno Setup |
| Microsoft Edge WebView2 Runtime (trình tải `MicrosoftEdgeWebview2Setup.exe`) | Hiển thị cửa sổ app trên Windows; bộ cài chỉ chạy trình tải của Microsoft khi máy chưa có | Điều khoản của Microsoft (được phép phân phối lại trình tải) |

## Thư viện Python

| Gói | Phiên bản | Giấy phép (theo metadata của gói) |
|---|---|---|
| annotated-doc | 0.0.7 | MIT |
| annotated-types | 0.8.0 | MIT |
| anyio | 4.16.0 | MIT |
| attrs | 26.1.0 | MIT |
| bottle | 0.13.4 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| fastapi | 0.165.0 | MIT |
| flatbuffers | 25.12.19 | Apache 2.0 |
| h11 | 0.16.0 | MIT |
| httpcore2 | 2.16.2 | BSD-3-Clause |
| httpx2 | 2.16.2 | BSD-3-Clause |
| idna | 3.20 | BSD-3-Clause |
| jaraco.classes | 3.4.0 | MIT License |
| jaraco.context | 6.1.2 | MIT |
| jaraco.functools | 4.6.0 | MIT |
| Jinja2 | 3.1.6 | BSD License |
| jsonschema | 4.26.0 | MIT |
| jsonschema-specifications | 2025.9.1 | MIT |
| keyring | 25.7.0 | MIT |
| markdown-it-py | 4.3.0 | MIT License |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| mcp | 2.3.0 | MIT |
| mcp-types | 2.3.0 | MIT |
| mdurl | 0.1.2 | MIT License |
| more-itertools | 11.2.1 | MIT |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| onnxruntime | 1.32.0 | MIT License |
| opencv-python-headless | 4.14.0.94 | Apache 2.0 |
| opentelemetry-api | 1.45.2 | Apache-2.0 |
| packaging | 26.3 | Apache-2.0 OR BSD-2-Clause |
| pillow | 13.0.0 | MIT-CMU |
| platformdirs | 4.14.7 | MIT |
| protobuf | 7.36.2 | 3-Clause BSD License |
| proxy_tools | 0.1.0 | MIT |
| psutil | 7.2.2 | BSD-3-Clause |
| pyclipper | 1.4.0 | MIT |
| pydantic | 2.14.4 | MIT |
| pydantic_core | 2.50.5 | MIT |
| PyJWT | 2.15.1 | MIT |
| pyobjc-core | 13.0 | MIT |
| pyobjc-framework-Cocoa | 13.0 | MIT |
| pyobjc-framework-Quartz | 13.0 | MIT |
| pyobjc-framework-Security | 13.0 | MIT |
| pyobjc-framework-UniformTypeIdentifiers | 13.0 | MIT |
| pyobjc-framework-WebKit | 13.0 | MIT |
| python-multipart | 0.0.34 | Apache-2.0 |
| pywebview | 6.2.1 | BSD License |
| PyYAML | 6.0.3 | MIT |
| rapidocr-onnxruntime | 1.4.4 | Apache-2.0 |
| rea-video | 0.1.0 | Apache-2.0 |
| referencing | 0.37.0 | MIT |
| rpds-py | 2026.9.1 | MIT |
| Send2Trash | 2.2.0 | BSD-3-Clause |
| shapely | 2.2.0 | BSD-3-Clause |
| sherpa-onnx-core | 2.0.2 | Apache-2.0 |
| sherpa_onnx | 2.0.2 | Apache licensed, as found in the LICENSE file |
| six | 1.17.0 | MIT |
| sse-starlette | 3.7.0 | BSD-3-Clause |
| starlette | 1.10.0 | BSD-3-Clause |
| tqdm | 4.70.1 | MPL-2.0 AND MIT |
| truststore | 0.10.5 | MIT |
| typing-inspection | 0.4.5 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| uvicorn | 0.54.0 | BSD-3-Clause |
| videomd | 1.2.0 | Apache-2.0 |
