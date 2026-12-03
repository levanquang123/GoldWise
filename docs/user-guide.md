# Hướng dẫn sử dụng GoldWise v1.0

Mở [GoldWise](https://goldwise.levanquang.com/). Tổng quan, Thị trường, Dự báo, Đánh giá và phần tra giá của Trợ lý dùng được khi chưa đăng nhập.

## Xem báo giá và dự báo

1. **Tổng quan** hiển thị báo giá và dự báo giá chốt hôm nay, ngày mai. Chọn **Làm mới** để tải dữ liệu gần nhất đã lưu.
2. **Thị trường** tách báo giá trực tiếp SJC, giá vàng thế giới và tỷ giá tham chiếu USD/VND. Có thể lọc lịch sử giá chốt iGold theo ngày. Giá vàng thế giới quy đổi chỉ dùng làm tham chiếu.
3. **Dự báo** hiển thị hai phía giá cho từng ngày, ngày giá chốt tham chiếu và giờ phát hành. Naive giữ nguyên giá chốt tham chiếu. Trong lịch sử, giá chốt thực tế và sai số xuất hiện sau khi hệ thống thu thập được giá chốt đủ điều kiện.
4. **Đánh giá** tách số liệu kiểm thử lịch sử của ba phương pháp với kết quả đối chiếu sau phát hành. MAE là mức lệch tuyệt đối trung bình, tính theo đồng/lượng. Nhóm nào chưa có mẫu đối chiếu thì chưa có MAE.

**Cửa hàng mua vào** là mức giá liên quan khi bạn bán vàng. **Cửa hàng bán ra** là mức giá liên quan khi bạn mua vàng. Xem giờ cập nhật và trạng thái dữ liệu trước khi sử dụng. Dự báo giá chốt có thể khác báo giá trực tiếp tại thời điểm bạn xem.

## Quản lý giao dịch và tài sản

1. Chọn **Tài khoản → Đăng ký ngay**, điền họ tên, email và mật khẩu, rồi đăng nhập. Trên thiết bị dùng chung, chọn **Đăng xuất** khi kết thúc.
2. Trong **Giao dịch**, chọn mua hoặc bán, ngày, đơn vị, khối lượng, đơn giá và phí. Khối lượng và đơn giá phải dùng cùng đơn vị. Ví dụ mua 2 chỉ với giá 12 triệu đồng mỗi chỉ thì chọn **Chỉ**, nhập khối lượng `2` và đơn giá `12000000`. Phí nhập riêng bằng đồng.
3. Có thể chọn **Ghi bằng câu** và nhập “Hôm qua tôi mua 2 chỉ SJC, 12 triệu đồng mỗi chỉ, phí 50 nghìn”. Kiểm tra bản nháp rồi xác nhận lưu. Màn **Giao dịch** hỗ trợ lọc, sửa và xóa các bản ghi của tài khoản.
4. **Tài sản** hiển thị lượng đang giữ, giá vốn còn lại, lãi/lỗ đã thực hiện và ước tính theo giá cửa hàng mua vào. Khi báo giá thiếu hoặc đã cũ, phần định giá sẽ báo trạng thái tương ứng. GoldWise kiểm tra tồn kho theo lịch sử và từ chối thao tác làm âm tồn.

## Hỏi Trợ lý GoldWise

Mở nút trợ lý ở góc dưới trang. Ví dụ “Dự báo giá vàng ngày mai?”, “Ngày mai nếu mua vàng SJC thì xem giá nào?” hoặc “Ngày mai nếu bán vàng SJC thì xem giá nào?”. Chat dùng dự báo đã lưu và cho biết nguồn, ngày mục tiêu và phía giá liên quan.

Sau khi đăng nhập, có thể hỏi “Tôi đang giữ bao nhiêu vàng?”, “Giá vốn còn lại là bao nhiêu?” hoặc “Lịch sử mua bán”. Tra giá và các câu hỏi danh mục được hỗ trợ vẫn hoạt động khi giao diện báo **AI Offline · chế độ cơ bản**. Dùng biểu mẫu hoặc **Ghi bằng câu** nếu cần một cách nhập giao dịch ổn định trong chế độ này. Số liệu của trợ lý dùng để tham khảo.
