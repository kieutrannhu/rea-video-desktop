# Git

- Nhánh chính: `main`, luôn chạy được. Không commit thẳng lên `main`.
- Tên nhánh: `feat/<việc>`, `fix/<việc>`, `chore/<việc>`, `docs/<việc>`, tiếng Anh, chữ thường, gạch nối.
- Commit message tiếng Anh, theo Conventional Commits: `feat(mcp): add wait_job tool`, `fix(proc): hide console window on Windows`.
- Mỗi commit làm một việc; không gộp format lại cả file với thay đổi logic.
- Commit ở các mốc ổn định: sau khi kiểm thử một chức năng đạt, và **trước** mỗi thay đổi có rủi ro. Claude chủ động **đề xuất** commit vào những lúc đó, nêu nội dung commit, và chỉ commit khi chủ dự án đồng ý.
- Push lên GitHub, tạo PR, kết nối GitHub: chỉ làm khi chủ dự án yêu cầu.
- PR mô tả: làm gì, vì sao, đã kiểm tra những gì (macOS / Windows), còn gì chưa làm.
- Không commit: video lớn, model, thư mục `out/`, `dist/`, `build/`, `.venv/`, file khoá.
- Cập nhật lõi rea-video luôn ở nhánh và PR riêng (xem `upstream-rea-video.md`).
