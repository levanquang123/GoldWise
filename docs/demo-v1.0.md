# Kịch bản demo bảo vệ GoldWise v1.0

**Thời lượng gợi ý 8–10 phút.** Mục tiêu là chứng minh người dùng có thể xem giá và dự báo, ghi giao dịch và kiểm tra giá trị tài sản trên cùng một website.

## Chuẩn bị

- Mở [GoldWise](https://goldwise.levanquang.com/) và [kiểm tra sức khỏe API](https://api.goldwise.levanquang.com/health) trước khi trình bày để Render có thời gian sẵn sàng. Kiểm tra dữ liệu và giờ cập nhật hiển thị trên website.
- Dùng tài khoản demo riêng, đã đăng nhập thử và có thể nhập dữ liệu minh họa. Giữ một cửa sổ khách để trình bày luồng công khai. Không chiếu thông tin đăng nhập hoặc trang quản trị hạ tầng.
- Mở sẵn [bảng kết quả thực nghiệm](release-v1.0.md#kết-quả-thực-nghiệm-ml) và báo cáo đồ án đã có trong thư mục `report/`. Nếu mạng gặp sự cố, dùng ảnh hoặc số liệu đã lưu, nói rõ thời điểm ghi nhận và tiếp tục phần giải thích.

## Trình diễn

| Thời lượng | Thao tác | Nội dung trình bày |
| --- | --- | --- |
| 1 phút | Ở chế độ khách, mở **Tổng quan** rồi **Thị trường**. | Chỉ nguồn và thời điểm báo giá SJC. Khi người dùng bán vàng, họ nhìn giá cửa hàng mua vào. Giá vàng thế giới và tỷ giá là dữ liệu tham chiếu riêng. |
| 1 phút | Mở **Dự báo**, xem hôm nay, ngày mai và bảng đối chiếu. | Job phát hành thêm một ngày dự phòng. Trang hiện hai ngày gần nhất, ngày giá tham chiếu và giờ phát hành. Khi có giá chốt, hệ thống đối chiếu với từng phiên bản đã lưu. |
| 1 phút | Hỏi trợ lý “Ngày mai có nên mua vàng SJC không?” rồi “Ngày mai có nên bán vàng SJC không?”. | So đúng hai phía giá với màn Dự báo. Trợ lý lấy số đã lưu và đưa lưu ý tham khảo trước quyết định. |
| 3 phút | Đăng nhập tài khoản demo. Nhập hoặc mở ba giao dịch minh họa bên dưới. Vào **Tài sản**. | Chỉ lượng vàng còn lại, giá vốn, lãi/lỗ đã thực hiện và giá trị ước tính theo giá cửa hàng mua vào. Thử bán thêm 4 chỉ để thấy hệ thống từ chối. |
| 1 phút | Hỏi trợ lý “Tôi đang giữ bao nhiêu vàng?”. | Đối chiếu số gram với màn Tài sản. Có thể trình bày tra cứu cơ bản kể cả khi Ollama ngoại tuyến. |
| 2 phút | Mở **Đánh giá**, rồi giải thích kiến trúc. | React gọi FastAPI. FastAPI xử lý quyền tài khoản và đọc Supabase. Trình bày cách chia theo thời gian, kết quả MAE và lý do chọn Naive. Phân biệt backtest và mẫu đối chiếu sau phát hành. |

## Bộ giao dịch minh họa

Dùng cùng một sản phẩm SJC. Chọn ba ngày hợp lệ tăng dần và nhập phí `0`.

| Thao tác | Khối lượng | Đơn giá |
| --- | ---: | ---: |
| Mua | 2 chỉ | 12.000.000 đồng/chỉ |
| Mua | 3 chỉ | 14.000.000 đồng/chỉ |
| Bán | 2 chỉ | 15.000.000 đồng/chỉ |

Kết quả mong đợi là còn **3 chỉ = 11,25 gram**, giá vốn bình quân **13,2 triệu đồng/chỉ**, giá vốn còn lại **39,6 triệu đồng** và lãi đã thực hiện **3,6 triệu đồng**. Giá trị thị trường của 3 chỉ bằng `0,3 × giá cửa hàng mua vào hiện tại theo đồng/lượng` khi báo giá đủ mới. Dữ liệu giao dịch ở bảng là dữ liệu minh họa cho tài khoản demo.

## Câu hỏi thường gặp khi bảo vệ

- **Vì sao dùng Naive?** Phương pháp này có MAE validation thấp nhất trên bài toán giá mua vào kỳ kế tiếp và vẫn có MAE thấp nhất trên 100 mẫu test. Hồi quy tuyến tính có RMSE và tỷ lệ đúng hướng tốt hơn trong cùng bài thử. Nêu rõ chỉ số được dùng để ra quyết định.
- **Làm sao tránh dữ liệu tương lai?** Chia train, validation và test theo thời gian, giữ test để đánh giá sau khi chọn mô hình. Khi phát hành thật, chỉ dùng giá chốt đã có tại thời điểm phát hành và giữ bản gốc để đối chiếu về sau.
- **Tài khoản khác có đọc được giao dịch không?** Backend lấy danh tính từ phiên đã xác minh và lọc theo chủ sở hữu. API trả `404` khi tài khoản khác cố sửa hoặc xóa giao dịch. Kho dữ liệu nghiệp vụ giới hạn quyền truy cập trực tiếp.
- **Hạn chế hiện tại là gì?** Dự báo giới hạn ở vàng miếng SJC TP.HCM. Số liệu test lịch sử đã công bố áp dụng cho giá mua vào kỳ kế tiếp. Các nhóm phía giá và kỳ còn lại cần thêm mẫu đối chiếu sau phát hành.
