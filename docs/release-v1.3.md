# GoldWise v1.3 · Lịch sử GoldWise AI

Tài khoản có thể tiếp tục cuộc trò chuyện gần nhất khi mở chatbot sau đăng nhập hoặc tải lại. Nút Lịch sử cho phép mở lại, đổi tên, xóa từng cuộc hoặc xóa toàn bộ. Tiêu đề mặc định lấy từ tin nhắn đầu đã lọc. Khách giữ cuộc trò chuyện trong bộ nhớ của trang đang mở.

FastAPI xác thực tài khoản và kiểm tra chủ sở hữu khi thao tác trên hai bảng lịch sử. Hai bảng bật RLS và thu hồi quyền truy cập Data API. Lịch sử chỉ chứa văn bản, không chứa đối tượng giao dịch hoặc mã xác nhận. Các mẫu thông tin nhạy cảm được phát hiện sẽ bị ẩn trước khi lưu và loại khỏi ngữ cảnh Groq. Bộ lọc theo mẫu có thể bỏ sót dữ liệu tự do. Vui lòng không nhập dữ liệu nhận dạng hoặc thông tin xác thực.

Backend dùng tối đa bốn tin nhắn tra cứu gần nhất từ lịch sử lưu trữ để hiểu câu hỏi nối tiếp. Hai phía giá, tài sản và dự báo được tính từ dữ liệu hợp lệ tại thời điểm trả lời. Phần nội dung gửi Groq được rút gọn theo số lượt và ngân sách khoảng 1.600 byte JSON, với giới hạn đầu ra 1.024 token hiện có. Lượt xem lại lịch sử không gọi Groq. Khi hội thoại đã thay đổi trên thiết bị khác, mở lại lịch sử trước khi gửi tiếp.

Mỗi tài khoản có tối đa 50 cuộc trò chuyện, mỗi cuộc tối đa 100 lượt. Hạn mức chat hiện có vẫn áp dụng. Bảng giá Supabase Free công bố 500 MB database cho mỗi dự án, chia sẻ với dữ liệu GoldWise hiện có. Groq công bố mức tham khảo cho GPT-OSS 20B là 30 lượt/phút, 1.000 lượt/ngày, 8.000 token/phút và 200.000 token/ngày. Quota cụ thể xem trong GroqCloud. [Supabase Free](https://supabase.com/pricing) · [Groq rate limits](https://console.groq.com/docs/rate-limits)

## Triển khai

Rà soát SQL Alembic từ 0010_rolling_model_bundles đến 0011_chat_history. Áp dụng migration bổ sung bảng trước khi triển khai Render. Xác nhận API lịch sử ở production trả 401 cho khách, sau đó triển khai Pages. Khi quay lui, giữ migration và dữ liệu để bản backend cũ có thể bỏ qua hai bảng.
