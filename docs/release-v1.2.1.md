# GoldWise v1.2.1

- Giữ hội thoại GoldWise AI trong bộ nhớ khi đóng hoặc thu gọn. Đổi phiên hoặc tài khoản tạo trạng thái chat riêng. Tải lại trang khởi tạo lại hội thoại ở phiên bản này.
- Các điểm đăng nhập API và đăng nhập web chia sẻ giới hạn 20 yêu cầu/phút theo địa chỉ nguồn. Đăng ký dùng giới hạn riêng 5 yêu cầu/phút. Mỗi tiến trình nhận tối đa ba tác vụ Argon2 đồng thời. Hạn mức bộ nhớ theo tiến trình phù hợp với một instance Render, được đặt lại khi khởi động.
- Bộ lọc chặn một số mẫu thông tin định danh và xác thực ở API chat. Lớp gửi Groq lọc lại trước khi tạo payload. Bộ lọc văn bản tự do có thể bỏ sót thông tin viết theo cách khác.
- Worker production đã đồng bộ tại `023908b`. Kiểm tra phiên bản frontend và backend sau khi phát hành. Xác nhận khóa cũ đã được thu hồi trong GroqCloud sau khi kiểm tra khóa thay thế trên Render. [Triển khai](deployment.md)
