# GoldWise v1.1 · Phát hành 03/12/2026

Backend Render `dep-dc8mf5ei0phs73d60fh0` chạy bản ứng dụng `bb8d98a`. Cloudflare Pages phát hành từ cùng commit qua [GitHub Actions](https://github.com/levanquang123/GoldWise/actions/runs/47110764472). Tag `v1.0` giữ làm mốc quay lui. [GoldWise](https://goldwise.levanquang.com/)

- **Chatbot** dùng Groq Free `openai/gpt-oss-20b` trên Render. Kiểm tra production đã nhận kết quả suy luận và bản nháp đúng dữ liệu nhập trong 2,31 giây khi Ollama local không lắng nghe. Mã chế độ Groq bỏ qua luồng truy cập tunnel. Không tắt vật lý laptop hoặc dịch vụ Cloudflared dùng chung trong phép thử. [Cấu hình và kết quả 40 câu](groq-chatbot.md)
- **Dự báo** giữ Naive làm chính sau validation. Cả ba mô hình dự báo mua vào và bán ra ở ba kỳ. Supabase revision `0010_rolling_model_bundles` lưu gói đã khóa trong bảng riêng có RLS. Web hiển thị hai ngày cùng các mô hình so sánh. Màn Đánh giá tách 18 nhóm hồi cứu và đối chiếu live của phiên bản mới. [Thực nghiệm và vận hành](rolling-v1.1.md)
- **Tự động hóa** dùng lại lịch iGold 09:30, giới hạn đặt trước một lượt/ngày và cơ chế gắn giá chốt. Kiểm thử diễn tập trên bảng tạm lưu đủ chín cặp, gọi lại thêm 0 và gắn ba dự báo đến hạn. Khởi tạo production bằng giá chốt đã lưu cho đủ chín cặp, lần lặp thêm 0. Các bước này không gọi iGold.
- **Nghiệm thu** gồm 25 bài Python tập trung, 7 bài frontend, build Vite, kiểm tra API production và trang Dự báo, Đánh giá. Chat ghi bản nháp mà chưa lưu giao dịch. Tài khoản kiểm thử đã được dọn.

Giữ lịch 20:00 và dữ liệu thử nghiệm kín tới khi xác nhận lượt 09:30 thật đầu tiên của v1.1. Lượt này dự kiến ngày 04/12 và có thể báo chờ nếu iGold chưa cung cấp giá chốt. Khi cần quay lui, giữ migration và lịch sử dự báo. Hướng dẫn tắt các cờ v1.1 ở tài liệu vận hành.
