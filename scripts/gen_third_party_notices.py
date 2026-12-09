"""Regenerate backend/rea_desktop/licenses/THIRD_PARTY_NOTICES.md.

Python packages are read from the installed metadata of everything rea-desktop needs at runtime (dev tools
are left out). Core, ffmpeg and model sections are written here by hand: update them when they change.

    uv run python scripts/gen_third_party_notices.py
"""

from __future__ import annotations

import re
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "backend" / "rea_desktop" / "licenses" / "THIRD_PARTY_NOTICES.md"
CORE_EXTRAS = ('extra == "ocr"', 'extra == "asr"')

HEADER = """# Giấy phép bên thứ ba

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
"""


def _key(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def runtime_packages(root: str = "rea-desktop") -> list[tuple[str, str, str]]:
    seen: set[str] = set()
    rows: list[tuple[str, str, str]] = []

    def walk(name: str) -> None:
        key = _key(name)
        if key in seen:
            return
        try:
            d = distribution(name)
        except PackageNotFoundError:
            return
        seen.add(key)
        if key != root:
            lic = d.metadata.get("License-Expression") or d.metadata.get("License") or ""
            if not lic or len(lic) > 60:
                classifiers = d.metadata.get_all("Classifier") or []
                lic = (
                    ", ".join(c.split("::")[-1].strip() for c in classifiers if c.startswith("License ::"))
                    or "?"
                )
            rows.append((d.metadata["Name"], d.version, " ".join(lic.split())))
        for req in d.requires or []:
            if "extra ==" in req and not any(x in req for x in CORE_EXTRAS):
                continue
            walk(re.split(r"[ ;<>=!~\[(]", req, maxsplit=1)[0])

    walk(root)
    return sorted(rows, key=lambda r: r[0].lower())


def main() -> None:
    rows = runtime_packages()
    lines = [HEADER.rstrip("\n")] + [f"| {n} | {v} | {lic} |" for n, v, lic in rows]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(rows)} packages)")


if __name__ == "__main__":
    main()
