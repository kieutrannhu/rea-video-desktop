# Trạng thái dự án rea-desktop

Cập nhật lần cuối: 21/12/2026

**Giai đoạn hiện tại: Bước 6 gần xong (còn thử Windows thật); tài liệu Bước 7–10 đã viết, CHỜ XÁC NHẬN**

### Tiếp tục từ đây

1. Chủ dự án gộp PR #7 (kiểm tra lại cập nhật khi lưu cài đặt, tháo ổ đĩa ảo trên Mac) và PR tài liệu Bước 7–10 (gồm bản sửa telemetry của onnxruntime).
2. Phát hành bản thử **0.2.0rc3** (`docs/09-release.md`), rồi thử trên **máy Windows thật**: cài, phân tích, MCP, và cập nhật trong app rc.2 → rc.3. Đây là việc chặn còn lại của B4 / F10.
3. Kiểm chứng nốt MVP-A: mở SRT trong CapCut / Premiere; nhánh VLM nếu chủ dự án muốn (tốn phí); đo mạng trên Windows.
4. Chủ dự án đọc và xác nhận `docs/07-security.md` (nhất là mục 5: rủi ro còn lại), `08`, `09`, `10`; sao lưu khoá ký bản cập nhật.
5. Quyết định đã chốt: đóng kèm ffmpeg bản GPL (lõi cần libx264) như chương trình riêng, kèm thông báo giấy phép + link mã nguồn; **không mua chứng chỉ ký số** (15/12/2026).

### Đối chiếu tiêu chí nghiệm thu MVP-A (PRD mục 6, trên Mac chip Apple)

| # | Tiêu chí | Kết quả |
|---|---|---|
| 1 | Phân tích, tiến độ, huỷ < 10 s | Đạt (chủ dự án thử kéo-thả, huỷ; test tự động: huỷ 0,4–1,1 s) |
| 2 | Báo cáo trong app, khớp lõi | Đạt (app đọc thẳng đầu ra của lõi) |
| 3 | Prompt qua Claude + sao chép một cú bấm | Đạt (chủ dự án thử với Claude thật). **Nhánh VLM chưa thử** vì chưa có API key VLM |
| 4 | 3 file âm thanh + SRT | Đạt phần xuất và lưu file. **Chưa thử mở SRT trong CapCut / Premiere** |
| 5 | Kế hoạch làm lại | Đạt (tab Kế hoạch làm lại: gom theo cách làm + kế hoạch của lõi có số lượt tạo AI) |
| 6 | MCP từ Claude chạy trọn luồng | Đạt (chủ dự án thử; test stdio với lõi thật) |
| 7 | Mở lại app vẫn thấy lịch sử | Đạt |
| 8 | Không kết nối mạng ngoài tải model khi chưa bật VLM | **Đạt trên Mac sau khi sửa** (đo 15/12/2026): trước khi sửa, onnxruntime gửi telemetry tới Microsoft mỗi lần phân tích; nay tắt, đo lại 0 kết nối. Chưa đo trên Windows. Chi tiết: `docs/08-test-report.md`, mục 4 |
| 9 | Tên có dấu tiếng Việt, khoảng trắng | Đạt (test tự động + video "Dự án mới (3).mp4" của chủ dự án) |

## Tổng quan 10 giai đoạn

| # | Giai đoạn | Trạng thái | Đầu ra | Ghi chú |
|---|---|---|---|---|
| 1 | Phân tích ý tưởng và yêu cầu | ĐÃ HOÀN THÀNH | `docs/01-prd.md` (bản 1.0) | Duyệt 19/11/2026, đồng ý chia MVP-A / MVP-B |
| 2 | Kiến trúc hệ thống | ĐÃ HOÀN THÀNH | `docs/02-architecture.md` (bản 1.0) | Duyệt 19/11/2026: pywebview + htmx, Python 3.12, lỗi lấy khung hình xử lý bằng bản vá lúc chạy (phương án A). Quy tắc AI đã cập nhật theo |
| 3 | Thiết kế dữ liệu | ĐÃ HOÀN THÀNH | `docs/03-data.md` (bản 1.0) | Duyệt 19/11/2026: xoá job vào Thùng rác (`send2trash`), video trùng thì hỏi người dùng |
| 4 | Giao diện và trải nghiệm | ĐÃ HOÀN THÀNH | `docs/04-ux.md` (bản 1.0), `docs/mockup/index.html` | Duyệt 19/11/2026: thanh bên thu nhỏ được, tab mặc định Các cảnh |
| 5 | Thiết lập dự án | ĐÃ HOÀN THÀNH | Khung dự án, README, `.env.example`, CI | Duyệt 19/11/2026, đã gộp vào `main`. ruff / pyright / 10 test đạt; MCP qua stdio và cửa sổ app chạy thử được trên Mac. Chưa thử Windows. Chỉ để trên máy |
| 6 | Lập trình từng chức năng | ĐANG THỰC HIỆN | Code + test + báo cáo từng chức năng | Chức năng 1, 2 đã nghiệm thu (nhánh `feat/job-engine`). Phần 4a (Phân tích / Tiến độ / Lịch sử) đã nghiệm thu 20/11/2026. Phần 4b đã nghiệm thu. Chức năng 3 (MCP + Kết nối AI) đã nghiệm thu 20/11/2026 (chủ dự án thử với Claude thật) trên nhánh `feat/mcp`: 103 test nhanh, 18 test Playwright (sáng + tối), 4 test lõi thật gồm luồng MCP qua stdio |
| 7 | Bảo mật | CHỜ XÁC NHẬN | `docs/07-security.md` (bản 1.0) | Checklist 22 mục có bằng chứng; tìm và sửa telemetry của onnxruntime; giấy phép có trong bản cài |
| 8 | Kiểm thử toàn hệ thống | ĐANG THỰC HIỆN | `docs/08-test-report.md` (bản 1.0) | Mac đạt (gồm cập nhật thật rc.1 → rc.2). Còn Windows máy thật, SRT, VLM |
| 9 | Phát hành | CHỜ XÁC NHẬN | `docs/09-release.md` (bản 1.0) | Quy trình qua GitHub Releases + CI; đã phát hành thử 0.2.0rc1, rc2. Chưa có bản chính thức |
| 10 | Bảo trì và phát triển | CHỜ XÁC NHẬN | `docs/10-maintenance.md` (bản 1.0) | Lịch việc định kỳ, cập nhật lõi / thư viện, đo mạng, xử lý báo lỗi |

## Những điều đã biết

- **Lõi phân tích:** rea-video (Apache-2.0), commit `ac47077` (18/11/2026). Cần Python 3.12. Có 3 lỗi đã biết, ghi trong `.claude/rules/upstream-rea-video.md`.
- **Sản phẩm:** app desktop mã nguồn mở cho người làm video, Mac chip Apple + Windows, có giao diện tiếng Việt và cổng MCP cho Claude / Codex / ChatGPT desktop (thử nghiệm).
- **Tốc độ đo được (qua hệ thống job, M1 Pro, đã có model):** video 19 giây / 10 cảnh: 87 giây; video 72 giây / 69 cảnh: 3 phút 42 giây.
- **Nơi phát hành:** GitHub Releases của repo public `kieutrannhu/rea-video-desktop` (trước 09/12/2026 là Google Drive). Bộ cài không ký số; bản cập nhật ký Ed25519.
- **AI dùng để phát triển:** Claude Code.

## Câu hỏi còn mở

- Người dùng có ai chỉ dùng ChatGPT (không dùng Claude / Codex) không? (từ PRD, không chặn tiến độ)

## Ngoại lệ đã đồng ý

- 15/12/2026: Chủ dự án yêu cầu viết tài liệu Bước 7–10 khi Bước 6 chưa xong hẳn (còn thử Windows thật), để hoàn thiện sản phẩm. Các tài liệu ở trạng thái CHỜ XÁC NHẬN.
- 15/12/2026: Chủ dự án quyết định **không mua chứng chỉ ký số** (Apple Developer ID, Authenticode). Người dùng tự cho phép mở app lần đầu; hướng dẫn trong ghi chú phát hành.
- 21/11/2026: Chủ dự án chọn đưa code lên GitHub (repo riêng tư `kieutrannhu/rea-desktop`, nay là `kieutrannhu/rea-video-desktop` (public)) để máy Windows của GitHub tự build bản cài (`.github/workflows/build-windows.yml` chạy `scripts/build_windows.ps1`). CI mới có Windows; macOS vẫn build tay bằng `scripts/build_mac.sh` (máy Mac của GitHub tính phí gấp 10). Bản cài chưa ký số, kèm hướng dẫn bấm qua cảnh báo. Nơi phát hành: Google Drive.
- 20/11/2026 (tối): Chủ dự án giao cho Claude tự làm chức năng 3 (MCP + Kết nối AI) **không cần duyệt từng bước**, tự kiểm thử thay (dùng Playwright nếu được), mục tiêu là sản phẩm tốt. Claude commit trên nhánh `feat/mcp`, không push, không gộp vào `main`, không sửa file cấu hình Claude thật của chủ dự án. Báo cáo đầy đủ khi chủ dự án quay lại.
- 19/11/2026: Trong Bước 5, Claude được tự commit 3 mốc (tài liệu + quy tắc; `vendor/rea-video`; khung dự án) khi mỗi mốc kiểm tra đạt, rồi báo lại. Không push. Commit đầu tiên nằm trên `main` (bắt buộc để có lịch sử git); phần còn lại làm trên nhánh `chore/project-setup`.

## Nhật ký thay đổi trạng thái

- 21/12/2026: Chủ dự án báo thử trên Windows đạt và yêu cầu phát hành bản chính thức **0.2.0** (PR đổi phiên bản + ghi chú phát hành "What's new"). Trước đó 15/12/2026 đã phát hành thử 0.2.0rc3; lần này CI tự tạo bản nháp có chữ ký.
- 15/12/2026: Viết `docs/07-security.md`, `08-test-report.md`, `09-release.md`, `10-maintenance.md` (CHỜ XÁC NHẬN). Đo kết nối mạng thật trên Mac: phát hiện **onnxruntime gửi telemetry** tới `mobile.events.data.microsoft.com` mỗi lần phân tích; sửa bằng `ORT_DISABLE_TELEMETRY=1` cho mọi tiến trình, đo lại 0 kết nối. File ghi chú ffmpeg đi kèm bộ cài chuyển sang tiếng Anh. 233 test nhanh đạt.
- 15/12/2026: **Thử thật cập nhật trong app trên Mac: đạt** (0.2.0rc1 → 0.2.0rc2, app tự thay và mở lại, cài đặt còn nguyên). Tìm ra 2 lỗi nhỏ, sửa ở PR #7: phải bấm "Check now" sau khi bật bản thử; ổ đĩa ảo có lúc không được tháo. Chủ dự án quyết định không mua chứng chỉ ký số.
- 10/12/2026: Phát hành thử 0.2.0rc1 và 0.2.0rc2 (pre-release) trên GitHub Releases. CI build xong nhưng không tạo được bản nháp (không tìm thấy `.dmg`), nên Claude tạo bản nháp bằng tay với cùng bộ cài, `SHA256SUMS` ký bằng khoá dự án, kiểm lại bằng code của app. Lỗi CI sửa ở PR #6. Sửa lỗi huỷ job để sót ffmpeg vừa sinh ra (PR #5).
- 10/12/2026: F10 phần U2–U4 (nhánh `feat/in-app-update`): app tự kiểm tra GitHub Releases, báo trên thanh bên, màn Cập nhật có ghi chú phát hành, tải bộ cài + kiểm chữ ký Ed25519 của `SHA256SUMS` + SHA-256, cài rồi tự mở lại (Mac: script thay `.app`; Windows: Inno Setup im lặng `/relaunch=1`); tuỳ chọn tự động cập nhật và nhận bản thử. CI ký `SHA256SUMS`. Phiên bản 0.2.0rc1. Đã thử trên Mac: test nhanh, Playwright, script thay app với `.dmg` giả. Chưa thử vòng cập nhật thật, chưa thử trên Windows.
- 09/12/2026: PR #1 đã gộp vào `main` (mọi kiểm tra trên GitHub đạt, gồm build-mac lần đầu). Chủ dự án chọn giấy phép **Apache-2.0** cho app (`LICENSE`, `NOTICE`, ghi trong mục Giới thiệu). Test không còn dùng video mẫu của lõi: dùng video chủ dự án cung cấp (`tests/fixtures/sample-ai-fashion.mp4`, 17 giây, 9 cảnh) và một video 60 cảnh tự tạo bằng ffmpeg khi chạy test (đã kiểm: lõi gốc không có bản vá lỗi ngay với video này).
- 09/12/2026: Theo yêu cầu của chủ dự án: đẩy code lên GitHub (repo đã public), mở PR vào `main`, thêm CI/CD: `build-mac` (máy Mac của GitHub, miễn phí vì repo public) và `build-windows` build + kiểm tra bộ cài; tag `v*` chạy `release` tạo bản phát hành **nháp** kèm hai bộ cài và `SHA256SUMS` (chủ dự án bấm Publish mới phát hành). Đây là phần U1 của F10 trừ chữ ký số. Bộ cài Windows ưu tiên tiếng Anh, tiếng Việt khi Windows dùng tiếng Việt; .dmg có hướng dẫn mở lần đầu bằng cả hai thứ tiếng.
- 09/12/2026: Bản tiếng Anh (nhánh `feat/english-ui`), theo quyết định của chủ dự án: giao diện Anh + Việt, **mặc định tiếng Anh**, đổi ở Cài đặt (người dùng cũ có sẵn `"vi"` trong settings.json nên vẫn thấy tiếng Việt). 57 thông báo lỗi trong `core/` chuyển vào file ngôn ngữ; lỗi đã lưu của job cũ được dịch lại theo mã lỗi; MCP luôn trả lời AI bằng tiếng Anh. README.md tiếng Anh (GitHub hiện mặc định) + README.vi.md, có ảnh chụp màn hình. Danh sách giấy phép bên thứ ba chuyển sang tiếng Anh. Chờ nghiệm thu.
- 09/12/2026: Chủ dự án duyệt hướng đi F10 (cập nhật app): bộ cài trên GitHub Releases, repo sẽ chuyển public; mặc định báo + bấm "Cập nhật", có tuỳ chọn tự động cập nhật. Kế hoạch: `docs/plan-auto-update.md`. Chưa viết code.
- 09/12/2026: Theo phản hồi của chủ dự án sau khi thử Windows thật: (1) Claude Desktop bản Microsoft Store lưu cấu hình ở `%LOCALAPPDATA%\Packages\Claude_*\LocalCache\Roaming\Claude`, app nay tìm đúng chỗ này trước. (2) Màn Kết nối AI: mỗi ứng dụng (Claude Desktop, Claude Code, Codex) có một nút "Kết nối", app tự ghi cấu hình (có sao lưu, không đụng mục khác); cách làm tay giấu trong "Tự làm bằng tay". (3) Rà toàn bộ mã nguồn bằng 3 lượt soát độc lập, sửa các lỗi tiềm ẩn: huỷ đúng lúc job xong làm mất kết quả; huỷ job đang chờ bị tranh với worker bên kia; máy ngủ dậy bị báo lỗi nhầm job đang chạy; worker gặp lỗi bỏ rơi tiến trình phân tích; tắt MCP để lại phân tích chạy mồ côi; một ô cài đặt lạ làm mất cả file cài đặt; dải cảnh "1-999999999" làm sập MCP; bấm đúp tạo 2 job; hộp Lưu làm đứng cửa sổ; link trong kế hoạch làm lại chiếm cửa sổ app; ảnh từ internet tự tải; dán đường dẫn có ngoặc kép bị từ chối; chữ chỉ đúng cho Mac hiện trên Windows. Test: 194 nhanh, 22 Playwright. Chưa build lại bộ cài Windows.
- 21/11/2026: B4: build Windows trên GitHub Actions đạt 14/14 bước (lần 3): test nhanh + 4 test lõi thật (lần 2), đóng gói, phân tích video tên tiếng Việt, 0 cửa sổ console qua 2417 lần thấy ffmpeg, MCP stdio, cửa sổ mở và chỉ nghe 127.0.0.1, Setup (Inno Setup, tiếng Việt, không cần Admin) cài im lặng / chạy / gỡ đạt. File `rea-desktop-setup-0.1.0-windows-x64.exe` 162 MB, SHA-256 `f7335f9c99354a931c527c5c970aee0be3650058dbaeda6c259d6ba8d22e9488`. Lần 1–2 tìm ra và sửa 6 lỗi chỉ có trên Windows. Chưa thử bằng người thật trên máy Windows thật.
- 20/11/2026: B4 code xong trên Mac (nhánh `feat/mvp-b-packaging-mac`): bản vá ẩn cửa sổ console cho tiến trình con trên Windows, cặp `rea-desktop.exe` + `rea-desktop-cli.exe`, kiểm tra WebView2, spec PyInstaller Windows, ffmpeg 8.1.1 của gyan.dev (GPL v3, SHA-256 ghim), `scripts/build_windows.ps1`, hướng dẫn `docs/build-windows.md`. Chưa chạy trên Windows: chờ chủ dự án chạy script và gửi `build-report.txt`.
- 20/11/2026: B3 được nghiệm thu (chủ dự án cài từ .dmg) và commit.
- 20/11/2026: B3 bộ cài Mac xong trên nhánh `feat/mvp-b-packaging-mac`, chờ nghiệm thu: ffmpeg 8.1.1 + x264 tự build (chỉ liên kết thư viện macOS), .app 362 MB, .dmg 162 MB. Thử như máy mới (HOME trống, PATH không Homebrew): analyze tự tải model và xong trong 94 s; MCP qua stdio của bản cài đạt; cửa sổ mở, server chỉ nghe 127.0.0.1, màn Khởi tạo tải trong app.
- 20/11/2026: Bản vá: lõi không còn tải lại model người nói (~28 MB) ở mỗi lần phân tích sau khi đã biết file sai checksum. Chạy thật 2 lần: lần 2 không tải, nhanh hơn ~10 s.
- 20/11/2026: B2 được nghiệm thu và commit.
- 20/11/2026: B2 (màn Khởi tạo lần đầu) xong trên nhánh `feat/mvp-b-settings`, chờ nghiệm thu. Tải thật 6 model vào thư mục trống: 457 MB trong 36 giây, model người nói báo cảnh báo như dự kiến. 138 test nhanh, 22 Playwright, 4 lõi thật.
- 20/11/2026: B1 được nghiệm thu: chủ dự án nhập key Gemini thật, "Kiểm tra kết nối" báo kết nối được (sau bản sửa IPv4).
- 20/11/2026: Chủ dự án báo "Kiểm tra kết nối" VLM không hiện gì. Nguyên nhân: mạng có IPv6 không dùng được, urllib thử 8 địa chỉ IPv6 trước (20 s mỗi cái) → vài phút im lặng; cùng lỗi sẽ làm treo tải model và gọi VLM của lõi. Sửa: ưu tiên IPv4 cho mọi tiến trình (`core/net.py`), giới hạn kiểm tra 30 s, hiện "Đang kiểm tra…", báo đúng key sai của Gemini (lỗi 400), gợi ý địa chỉ Gemini dạng OpenAI.
- 20/11/2026: B1 (màn hình Cài đặt, VLM với key trong Keychain, giấy phép bên thứ ba) xong trên nhánh `feat/mvp-b-settings`, chờ nghiệm thu: 127 test nhanh, 20 Playwright, 4 lõi thật.
- 20/11/2026: Gộp `feat/mcp` vào `main` (fast-forward). Duyệt kế hoạch MVP-B, bắt đầu B1 trên nhánh `feat/mvp-b-settings`.
- 20/11/2026: Chức năng 3 được nghiệm thu: chủ dự án kết nối Claude thật, Claude phân tích và soát video (`grok-video…mp4`, ghi "claude"). MVP-A đủ chức năng trên Mac; còn 3 điểm chưa kiểm chứng (VLM, SRT trong CapCut/Premiere, đo kết nối mạng).
- 20/11/2026 (đêm): Claude tự làm chức năng 3 theo ủy quyền. Tìm và sửa 4 lỗi trong lúc tự kiểm thử: `get_shot` không trả được ảnh; database mới bị "locked" khi nhiều nơi mở cùng lúc lần đầu; ghi `job.json` đồng thời đụng nhau; nút Sao chép hiện chữ lạ. Phát hiện lõi bỏ qua câu trả lời soát thiếu `label_probs` → app báo lỗi rõ cho AI thay vì tự điền.
- 20/11/2026: Phần 4b được nghiệm thu (chủ dự án thử Sao chép câu lệnh, Lưu file) và commit, cùng bản sửa lỗi treo.
- 20/11/2026: Sửa lỗi job treo ở 2% khi chạy app hoặc `analyze` từ Terminal thật (ffmpeg đọc Terminal từ nhóm tiến trình nền, bị hệ điều hành dừng). Lỗi có từ chức năng 2; thêm test tái hiện. Sửa luôn việc tiến độ bỏ sót bước khi nhiều bước bắt đầu trong cùng một giây.
- 20/11/2026: Phần 4b (màn hình Kết quả) xong, chờ nghiệm thu. Thêm thư viện markdown-it-py.
- 20/11/2026: Phần 4a được nghiệm thu và commit.
- 20/11/2026: Phần 4a giao diện xong, chờ nghiệm thu. Thêm thư viện htmx 2.0.4 (đóng kèm). Sửa `__main__.py` thiếu kiểm tra `__name__`.
- 20/11/2026: Chức năng 2 được nghiệm thu và commit.
- 20/11/2026: Chức năng 2 (lệnh `analyze`) xong, chờ nghiệm thu. Thêm `REA_DESKTOP_DATA_DIR` để thử không đụng lịch sử thật.
- 20/11/2026: Chức năng 1 được nghiệm thu và commit.
- 19/11/2026: Chức năng 1 (nền móng xử lý job + bản vá lấy khung hình) xong, chờ nghiệm thu. Video 72 giây trước đây lỗi nay phân tích xong.
- 19/11/2026: Bước 5 được duyệt, gộp `chore/project-setup` vào `main`.
- 19/11/2026: Hoàn tất khung dự án Bước 5 (git, vendor rea-video, uv, lint, khung app + MCP, README, CI), chờ duyệt. Đổi tên thư viện MCP: 2.x gọi là `MCPServer` (trước đây FastMCP), cùng thư viện, không đổi quyết định kiến trúc.
- 19/11/2026: Giao diện 1.0 được duyệt. Bắt đầu Bước 5. Chủ dự án cho phép commit các mốc Bước 5, chưa đưa lên GitHub.
- 19/11/2026: Sửa giao diện theo góp ý (thanh bên thu nhỏ, tab mặc định Các cảnh), bản 0.2 chờ duyệt.
- 19/11/2026: Thiết kế dữ liệu 1.0 được duyệt. Viết `docs/04-ux.md` 0.1 và bản phác thảo giao diện, Bước 4 chờ duyệt.
- 19/11/2026: Kiến trúc 1.0 được duyệt (phương án A). Cập nhật CLAUDE.md và quy tắc AI. Viết bản nháp thiết kế dữ liệu 0.1, Bước 3 chờ duyệt.
- 19/11/2026: Đo tốc độ thật bằng Python 3.12, phát hiện 3 lỗi của lõi. Kiến trúc 0.2 chờ duyệt.
- 19/11/2026: PRD được duyệt, chuyển sang Bước 2. Viết bản nháp kiến trúc 0.1. Tạm dừng khi đang đo tốc độ.
- 19/11/2026: Viết bản nháp PRD 0.1 sau 3 nhóm câu hỏi. Bước 1 chuyển sang CHỜ XÁC NHẬN.
- 19/11/2026: Áp dụng quy trình 10 giai đoạn. Xác định dự án đang ở Bước 1. Các quyết định kiến trúc / công nghệ trước đó chuyển thành bản nháp chờ duyệt ở Bước 2.
