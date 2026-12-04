# Chatbot Groq cho GoldWise v1.1

## Cấu hình Groq Free

1. Đăng nhập GroqCloud và chọn project thuộc tổ chức dùng Free. Tạo khóa riêng cho GoldWise trong trang API Keys. Giữ tài khoản ở gói Free. [API Keys](https://console.groq.com/keys) · [Quickstart](https://console.groq.com/docs/quickstart)
2. Lưu `GROQ_API_KEY` vào `.env` local để kiểm thử. Khi phát hành, lưu khóa trong biến môi trường của backend Render. `.env.example` chỉ ghi tên biến. Quyền đọc khóa thuộc cấu hình backend.
3. Đặt `GOLDWISE_AI_MODE=groq` cho tiến trình FastAPI thử nghiệm. Khi triển khai, chế độ này ưu tiên Groq ngay cả khi Render còn biến cấu hình tunnel cũ. Để quay về tra cứu cơ bản, đặt `GOLDWISE_AI_MODE=portfolio`.

Groq nhận một lượt yêu cầu cho mỗi câu cần phân loại. GoldWise dùng lại hạn mức hệ thống 120 lượt/ngày, 12 lượt mỗi tài khoản/ngày và cách nhau tối thiểu 5 giây cho mỗi tài khoản. Giới hạn phân loại của Groq có thể khác theo project. [Hạn mức Groq](https://console.groq.com/docs/rate-limits)

## Dữ liệu và cơ chế fallback

Khách vẫn dùng luồng tra giá và dự báo từ GoldWise. Với tài khoản đăng nhập, Groq nhận câu người dùng nhập khi cần nhận diện ý định hoặc trích xuất bản nháp. Giá trị số và ngày cụ thể được thay bằng mã tham chiếu ở backend. Bộ lọc chặn các mẫu email, URL, số điện thoại và thông tin nhận dạng phổ biến. Các câu truy vấn danh mục và dự báo được thực hiện trong FastAPI theo quyền của phiên. Dữ liệu từ Supabase hoặc câu trả lời của trợ lý không có trong payload gửi Groq.

Groq trả JSON theo schema giới hạn. Backend đối chiếu khối lượng và ngày theo mã tham chiếu trong câu người dùng, kiểm lại đơn giá và phí từ văn bản gốc và yêu cầu người dùng xác nhận trước khi ghi giao dịch. Khi quá hạn mức, timeout, JSON lỗi hoặc thiếu khóa, chatbot giữ tra cứu cơ bản và biểu mẫu giao dịch. Nhật ký chỉ ghi mã HTTP hoặc loại lỗi của bước gọi model.

## Kiểm thử

Chạy trong CMD tại `D:\DEV\GoldWise`. Bộ offline dùng phản hồi mô phỏng để kiểm tra hợp đồng, quyền, giới hạn và luồng fallback. Bộ live chạy 40 câu tổng hợp qua bộ định tuyến GoldWise, dùng dữ liệu thử cho các hàm đọc sổ và gọi Groq thật khi cần AI. Các lượt Groq cách nhau khoảng 7 giây. Kết quả in số ca, độ trễ và loại sai khác.

```cmd
.venv\Scripts\python.exe -B -X utf8 -m unittest backend.tests.test_groq_assistant -v
set "GOLDWISE_TEST_GROQ=1"
.venv\Scripts\python.exe -B -X utf8 -m unittest backend.tests.test_groq_vietnamese -v
set "GOLDWISE_TEST_GROQ="
```

Tiêu chí nghiệm thu là ít nhất 36/40 ca khớp, p95 dưới 5 giây, các câu hỏi hoặc tình huống giả định không tạo bản nháp và các câu cần số liệu đều đi qua cùng nguồn dữ liệu với website.

Ngày 03/12/2026, bộ phân loại Groq đứng riêng đúng 22/40 ca với p95 1,25 giây. Sau khi bổ sung quy tắc nghiệp vụ cho ngữ cảnh, phía giá và hướng giao dịch, luồng GoldWise đúng **38/40**. Có 29 lượt qua Groq với p95 **1,28 giây** từ máy phát triển. Không sinh bản nháp ngoài yêu cầu. Một câu không dấu có nhiều lỗi chính tả bị bỏ sót và một câu sửa khối lượng nhận HTTP `400` rồi về chế độ cơ bản. Kiểm tra riêng qua FastAPI với kho dữ liệu thật xác nhận luồng bản nháp, tra dự báo công khai và fallback `429`. Lượt production khi phát hành v1.1 nhận bản nháp trong 2,31 giây. [Ghi chú v1.1](release-v1.1.md)

Ngày 04/12/2026, giao diện production v1.2 báo AI đã phản hồi và tạo đúng bản nháp thử khi máy phát triển không có Ollama lắng nghe. Chế độ Groq bỏ qua cấu hình truy cập tunnel cũ trên Render. Kiểm thử hồi quy mô phỏng timeout, HTTP `429`, phản hồi không hợp lệ và thiếu khóa. Không tạo sự cố Groq trên production để thử fallback.
