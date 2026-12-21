# PRD: rea-desktop

Phiên bản: 1.0, 19/11/2026
Trạng thái: **ĐÃ DUYỆT** (19/11/2026), đồng ý chia MVP-A / MVP-B

## Ghi chú sau khi duyệt (cập nhật 21/12/2026, bản app 0.2.0)

Phần dưới là bản đã duyệt, giữ nguyên. Những điểm thực tế đã khác:

- **Ngôn ngữ giao diện (09/12/2026):** tiếng Anh (mặc định) và tiếng Việt, đổi trong Cài đặt. MCP trả lời AI bằng tiếng Anh.
- **F10 Cập nhật app** (thêm 09/12/2026, phát hành trong 0.2.0): ngoài tải model lần đầu, app còn hỏi GitHub để kiểm tra và tải bản cập nhật (tắt được trong Cài đặt). Tiêu chí 8 vì vậy hiểu là: "không kết nối nào ngoài tải model, kiểm tra / tải cập nhật, và VLM khi bật". Đo thật: `docs/08-test-report.md`, mục 4.
- **F9:** model tải lần đầu khoảng **450 MB** (không phải 400 MB).
- **Phát hành:** bộ cài trên GitHub Releases của repo public `kieutrannhu/rea-video-desktop`, không ký số (quyết định 15/12/2026), mã nguồn mở Apache-2.0.
- **Câu hỏi còn mở ở mục 9:** đã trả lời. Chia MVP-A / MVP-B đã duyệt; có máy Windows để thử (CI + máy thật của chủ dự án); ChatGPT desktop để ở mức thử nghiệm.

## 1. Vấn đề cần giải quyết

Người làm video (nhà sáng tạo nội dung, đội sản xuất nhỏ) thường cần học hỏi và làm lại các video hay (quảng cáo, video viral, video AI). Hiện việc này làm thủ công: xem đi xem lại, đoán cách quay, tự viết prompt, tự tách nhạc và phụ đề. Tốn thời gian và dễ đoán sai.

rea-desktop là app chạy trên máy, nhận một video và cho ra:

1. **Hiểu video làm thế nào:** chia cảnh, từng cảnh là quay thật / AI / 3D / dựng bằng code / quay màn hình, cách quay, ánh sáng, nhịp dựng.
2. **Prompt tái tạo từng cảnh** để dán vào công cụ tạo video.
3. **Âm thanh và chữ:** tách giọng / nhạc / hiệu ứng, phụ đề có thời gian.
4. **Kế hoạch làm lại:** cảnh nào quay thật, cảnh nào tạo bằng AI, cảnh nào dựng bằng code, gom thành bao nhiêu lượt tạo.

## 2. Người dùng

| Ai | Cách dùng | Ghi chú |
|---|---|---|
| Chủ dự án | Giao diện + qua Claude (MCP) | Người dùng chính, duyệt mọi thay đổi |
| Người làm video khác | Giao diện + qua Claude / Codex | Mã nguồn mở (Apache-2.0), bộ cài phát hành công khai trên GitHub Releases |

- **Máy:** Mac chip Apple (M1–M4) và Windows 10/11. **Không hỗ trợ Mac chip Intel.**
- **Cách thao tác:** giao diện và MCP quan trọng ngang nhau.
- **Không cần đăng nhập, không phân quyền:** mỗi người cài trên máy mình, dữ liệu nằm trên máy đó.

## 3. Tính năng MVP (bắt buộc)

| Mã | Tính năng | Mô tả |
|---|---|---|
| F1 | Phân tích video | Chọn hoặc kéo-thả **file video có sẵn trên máy**, chạy phân tích, xem tiến độ, huỷ được |
| F2 | Báo cáo | Xem báo cáo của lõi (`report.html`, tiếng Anh) trong app; mở thư mục kết quả |
| F3 | Prompt từng cảnh | Mỗi cảnh có một prompt tái tạo, nút sao chép. Prompt **dạng chung, không gắn model cụ thể**, viết tiếng Anh |
| F4 | Tách âm thanh + phụ đề | Xuất file giọng nói / nhạc nền / hiệu ứng (WAV) và phụ đề SRT |
| F5 | Kế hoạch làm lại | Bảng gợi ý quay thật / AI / code cho từng cảnh, cách gom lượt tạo |
| F6 | Cổng MCP | Claude Desktop / Claude Code / Codex gọi được các chức năng F1–F5; Claude xem được ảnh từng cảnh và gửi lại kết quả soát / prompt |
| F7 | Lịch sử | Danh sách video đã phân tích, mở lại, xoá |
| F8 | Cài đặt | Nhập API key VLM (tuỳ chọn), bật/tắt VLM, xem đoạn cấu hình MCP để dán vào Claude |
| F9 | Khởi tạo lần đầu | Kiểm tra ffmpeg, tải model (khoảng 400 MB) có thanh tiến độ |
| F10 | Cập nhật app | Báo khi có bản mới trên GitHub; bấm "Cập nhật" là app tự tải, kiểm tra chữ ký và cài. Có tuỳ chọn tự cập nhật không cần bấm. Kế hoạch: `docs/plan-auto-update.md` (thêm 09/12/2026 theo quyết định của chủ dự án) |

### Cách tạo prompt (F3), hai đường

- **Đường 1, qua gói Claude / ChatGPT đang có:** người dùng mở Claude Desktop, Claude Code hoặc Codex, yêu cầu phân tích video. AI gọi app qua MCP, tự xem ảnh từng cảnh và viết prompt. **Không tốn thêm tiền API.**
  - Lưu ý: gói Claude / ChatGPT **không cho app gọi trực tiếp**. App chỉ dùng được gói đó khi người dùng làm việc trong ứng dụng AI có hỗ trợ MCP (Claude Desktop, Claude Code, Codex). ChatGPT bản web / desktop có hỗ trợ MCP chạy trên máy hay không sẽ kiểm chứng ở Bước 2.
- **Đường 2, VLM trong app:** người dùng nhập API key (Gemini hoặc dịch vụ tương thích OpenAI). Bấm phân tích là có prompt, **tốn phí API theo từng video**.
- Không có đường nào thì app vẫn phân tích được (F1, F2, F4, F5) nhưng **không có prompt từng cảnh**; giao diện phải nói rõ điều này và chỉ cách bật.

### Ngôn ngữ

- Giao diện: **tiếng Anh và tiếng Việt**, chọn trong Cài đặt; mặc định tiếng Anh (quyết định của chủ dự án, 09/12/2026). Cổng MCP luôn trả lời AI bằng tiếng Anh.
- Báo cáo của lõi: **tiếng Anh** (dùng sẵn của rea-video). Khi cần, Claude tóm tắt tiếng Việt qua MCP.
- Prompt: tiếng Anh (các model tạo video hiểu tốt nhất).

## 4. Để sau (không làm trong MVP)

- Dán link TikTok / YouTube để tự tải video.
- Prompt riêng theo từng model (Kling, Veo, Seedance…).
- Báo cáo tiếng Việt.
- Chạy tạo video tự động (capsule-cinema, tính phí).
- Ký số bộ cài (bản đầu chưa ký: người dùng bấm qua cảnh báo khi cài, có hướng dẫn trong README).
- Hỗ trợ Mac chip Intel.
- Bán bản quyền, thu phí.

## 5. Ràng buộc

- Chạy hoàn toàn trên máy; video không gửi đi đâu trừ khi bật VLM.
- Không ngân sách cho ký số ở MVP.
- Lõi phân tích dùng nguyên rea-video, không sửa.
- **Thời gian:** chủ dự án muốn có MVP dùng thử trong khoảng **1 ngày**, rồi làm tiếp bản hoàn chỉnh.

### Đề xuất chia MVP để đạt mốc 1 ngày

| Mốc | Nội dung | Chạy trên |
|---|---|---|
| **MVP-A (khoảng 1 ngày)** | Backend + MCP (F1–F6) + giao diện tối giản (F1, F2, F3, F7), chạy từ mã nguồn bằng một lệnh | Mac chip Apple |
| **MVP-B** | Cài đặt, khởi tạo lần đầu (F8, F9), đóng gói bộ cài | Mac + Windows |
| **Bản hoàn chỉnh** | Hoàn thiện giao diện, kiểm thử Windows đầy đủ, các mục "để sau" được chọn | Mac + Windows |

Lý do: đóng gói bộ cài và kiểm thử trên Windows cần máy Windows thật và thường phát sinh lỗi về đường dẫn, ffmpeg, antivirus. Gộp vào mốc 1 ngày sẽ dễ trễ hoặc làm ẩu.

## 6. Tiêu chí nghiệm thu MVP

Mỗi tiêu chí phải kiểm tra được và được chủ dự án xác nhận:

1. **Phân tích:** kéo một video 30–90 giây vào app, phân tích xong mà không lỗi; tiến độ hiển thị; bấm huỷ thì dừng trong vòng 10 giây.
2. **Báo cáo:** xem được báo cáo trong app; số cảnh và nhãn từng cảnh khớp với chạy trực tiếp lõi rea-video trên cùng video.
3. **Prompt:** qua Claude (MCP), mỗi cảnh có prompt; sao chép một prompt bằng một cú bấm. Bật VLM thì có prompt mà không cần Claude.
4. **Âm thanh:** xuất được 3 file giọng / nhạc / hiệu ứng nghe được và file SRT mở được trong CapCut / Premiere.
5. **Kế hoạch làm lại:** mỗi cảnh có gợi ý cách làm; có tổng số lượt tạo AI.
6. **MCP:** từ Claude Desktop, câu "phân tích video <đường dẫn>" chạy hết luồng phân tích → đọc tổng quan → xem ảnh cảnh → ghi prompt, không cần thao tác tay trong app.
7. **Lịch sử:** đóng và mở lại app vẫn thấy các video đã phân tích.
8. **Riêng tư:** khi chưa bật VLM, không có kết nối mạng nào ngoài tải model lần đầu.
9. **Đường dẫn:** video có tên chứa dấu tiếng Việt và khoảng trắng vẫn chạy được.
10. **Hệ điều hành:** MVP-A đạt 1–9 trên Mac chip Apple. MVP-B đạt 1–9 trên cả Mac chip Apple và Windows 11.

## 7. Quy mô và hiệu năng

- 1 đến vài người dùng, mỗi người phân tích vài đến vài chục video mỗi ngày.
- Video phổ biến: dưới 3 phút.
- Mục tiêu: video 1 phút phân tích xong trong khoảng **5 phút** trên Mac M1 (chưa có VLM). Con số này sẽ đo thực tế ở Bước 2, có thể điều chỉnh.

## 8. Rủi ro đã biết

| Rủi ro | Mức | Cách xử lý |
|---|---|---|
| Lõi rea-video thay đổi liên tục, không có test | Trung bình | Cố định phiên bản, có test "hợp đồng" |
| Độ chính xác giảm với video tải từ mạng xã hội (đã bị nén lại) | Trung bình | Khuyến khích soát lại bằng Claude hoặc bật VLM |
| Lỗi trên Windows chưa lường hết | Cao | Tách sang MVP-B, cần máy Windows để thử |
| Video người dùng có bản quyền | Thấp (dùng để học và phân tích) | Không chia sẻ lại; chỉ dùng để phân tích |
| Gửi khung hình ra nước ngoài khi bật VLM | Thấp | Tắt mặc định, giao diện cảnh báo rõ |

## 9. Câu hỏi còn mở

- Đồng ý chia MVP-A / MVP-B như mục 5 không?
- Người dùng có ai dùng ChatGPT mà không dùng Claude / Codex không? (ảnh hưởng tới cách kết nối MCP)
- Có sẵn máy Windows để thử ở MVP-B không?
