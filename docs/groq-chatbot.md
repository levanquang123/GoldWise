# Chatbot Groq cho GoldWise v1.1

## Cấu hình Groq Free

1. Đăng nhập GroqCloud và chọn project thuộc tổ chức dùng Free. Tạo khóa riêng cho GoldWise trong trang API Keys. Giữ tài khoản ở gói Free. [API Keys](https://console.groq.com/keys) · [Quickstart](https://console.groq.com/docs/quickstart)
2. Lưu `GROQ_API_KEY` vào `.env` local để kiểm thử. Khi phát hành, lưu khóa trong biến môi trường của backend Render. `.env.example` chỉ ghi tên biến. Quyền đọc khóa thuộc cấu hình backend.
3. Đặt `GOLDWISE_AI_MODE=groq` cho tiến trình FastAPI thử nghiệm. Khi triển khai, chế độ này ưu tiên Groq ngay cả khi Render còn biến cấu hình tunnel cũ. Để quay về tra cứu cơ bản, đặt `GOLDWISE_AI_MODE=portfolio`.

Groq nhận một lượt yêu cầu cho mỗi câu cần phân loại. GoldWise dùng lại hạn mức hệ thống 120 lượt/ngày, 12 lượt mỗi tài khoản/ngày và cách nhau tối thiểu 5 giây cho mỗi tài khoản. Giới hạn phân loại của Groq có thể khác theo project. [Hạn mức Groq](https://console.groq.com/docs/rate-limits)

## Dữ liệu và cơ chế fallback

Khách vẫn dùng luồng tra giá và dự báo từ GoldWise. Với tài khoản đăng nhập, Groq nhận câu người dùng nhập khi cần nhận diện ý định hoặc trích xuất bản nháp. Giá trị số và ngày cụ thể được thay bằng mã tham chiếu ở backend. Bộ lọc chặn các mẫu email, URL, số điện thoại và thông tin nhận dạng phổ biến. Các câu truy vấn danh mục và dự báo được thực hiện trong FastAPI theo quyền của phiên. Dữ liệu từ Supabase hoặc câu trả lời của trợ lý không có trong payload gửi Groq.

Groq trả JSON theo schema giới hạn. Backend đối chiếu khối lượng và ngày theo mã tham chiếu trong câu người dùng, kiểm lại đơn giá và phí từ văn bản gốc và yêu cầu người dùng xác nhận trước khi ghi giao dịch. Khi quá hạn mức, timeout, JSON lỗi hoặc thiếu khóa, chatbot giữ tra cứu cơ bản và biểu mẫu giao dịch. Nhật ký chỉ ghi mã HTTP hoặc loại lỗi của bước gọi model.

Trong hội thoại đang mở, FastAPI xử lý trực tiếp các câu nhập giao dịch và câu bổ sung theo mẫu thông dụng. Người dùng có thể điền dần loại giao dịch, sản phẩm và khu vực, khối lượng, đơn giá, phí và ngày. Các trường rõ ràng được dùng để tạo bản nháp. Lượt tạo bản nháp và lượt xem lại chỉ trả dữ liệu để kiểm tra. Lượt xác nhận mới cập nhật lịch sử giao dịch. Khi trợ lý vừa hỏi mã để sửa hoặc hủy, người dùng có thể trả lời riêng bằng mã giao dịch.

Phép đổi đơn vị đơn giản, truy vấn đúng hai mốc giá chốt, tra sai số theo kỳ và thông báo kỳ dự báo vượt phạm vi có thể xử lý ngay trong FastAPI. Những câu hỏi công khai cần tra nguồn ngoài vẫn phụ thuộc độ sẵn sàng của dịch vụ tìm kiếm.

Câu hỏi về ý nghĩa chênh lệch mua–bán được giải thích trực tiếp. Khi tìm chi nhánh, cửa hàng hoặc đại lý SJC, trợ lý chỉ hiển thị địa chỉ có nguồn trên tên miền chính thức. Nếu thiếu nguồn đạt điều kiện, trợ lý dẫn người dùng đến danh mục chính thức của SJC.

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

## Bộ định tuyến nguồn · 08/12/2026

Backend dùng JSON có cấu trúc từ Groq để nhận diện ý định. FastAPI đọc dữ liệu thị trường hoặc tài khoản với quyền của phiên. Câu kiến thức gửi sang lượt trả lời Groq thường. Browser Search chỉ nhận phần câu hỏi công khai đã đối chiếu với chính lượt mới nhất. Lịch sử, số dư, kết quả đọc tài khoản và nội dung trợ lý nằm ngoài payload tìm web. Câu trả lời web chỉ hiển thị URL có bằng chứng từ metadata công cụ.

Lỗi gốc là bộ phân tách có thể coi “ngày mai thế nào?” sau chữ “và” như một yêu cầu web trong câu dự báo hai ngày. Nhánh kết hợp cũ còn ghép tiêu đề web khi không có phần công khai hợp lệ hoặc công cụ tắt. Bản local sửa hướng dẫn phân loại, loại mệnh đề chỉ có mốc thời gian và chỉ thêm tiêu đề web khi thực sự thử gọi công cụ. Một phần web thực sự lỗi vẫn được báo ngắn gọn và phần dữ liệu nội bộ vẫn hiển thị.

“N ngày tới” tính từ ngày mai. GoldWise đọc dự báo đến ngày mốt, báo rõ ngày nào chưa phát hành và giới hạn phạm vi nếu yêu cầu xa hơn. Câu hỏi nối tiếp giữ phạm vi và phía giá, chỉ thay trường người dùng đổi. “So sánh với hôm nay” dùng dự báo ngày hôm nay làm mốc. Với giả định giá vàng thế giới tăng 2%, chatbot giải thích chưa có mô hình quy đổi mức biến động đó sang giá SJC và có thể hiện giá trị hiện tại của danh mục sau khi xác thực.

### Ma trận nghiệm thu

| Tình huống | Tuyến kỳ vọng | Tuyến quan sát được | Kết quả |
|---|---|---|---|
| Dự báo hôm nay và ngày mai | GOLDWISE_DATA | GOLDWISE_DATA | HTTP local với Groq và Supabase thật trả hai ngày, trace chỉ có phân loại |
| Giá hôm nay, giá mua/bán, tài sản, lãi lỗ, thống kê tháng | GOLDWISE_DATA | GOLDWISE_DATA | Kiểm thử định tuyến và quyền đọc theo chủ tài khoản |
| Lạm phát, USD/vàng, lãi suất thực, blockchain | GENERAL_KNOWLEDGE | GENERAL_KNOWLEDGE | HTTP local với Groq thật trả lời câu lạm phát và không gọi web. Bộ test kiểm tra cả bốn câu |
| Chi nhánh SJC tại Đà Nẵng | WEB_SEARCH | WEB_SEARCH | Groq thật trả hai địa điểm và URL hệ thống cửa hàng SJC có metadata |
| Tin quốc tế, thông báo NHNN, chính sách vàng | WEB_SEARCH | WEB_SEARCH | HTTP local gọi công cụ thật cho câu tin quốc tế nhưng không có nguồn đủ điều kiện hiển thị. Một lượt gọi trực tiếp gặp HTTP 429. Hai chủ đề còn lại kiểm tra bằng phản hồi mô phỏng |
| Lãi danh mục và giá vàng thế giới | HYBRID | HYBRID | Groq thật phân loại và phần thị trường vượt bộ lọc mệnh đề. Test xác nhận chỉ gửi phần công khai, phần tài khoản nhận đúng ID phiên |
| Giá GoldWise và thông tin quốc tế | HYBRID | HYBRID | HTTP local trả báo giá thật và chỉ gửi “thông tin thị trường quốc tế mới nhất” đến công cụ. Lượt web không trả nguồn đủ điều kiện, chatbot vẫn hiển thị báo giá |
| Giả định vàng thế giới tăng 2% | GOLDWISE_DATA | GOLDWISE_DATA | HTTP local với Groq thật yêu cầu khách đăng nhập. Test chặn ước tính tác động thiếu mô hình và kiểm tra quyền đọc danh mục |
| 5 ngày → bán ra → 2 ngày → so hôm nay | Theo ngữ cảnh | GOLDWISE_DATA | HTTP local với Supabase thật giữ phía bán ra, truy vấn các ngày cần so sánh. Test kiểm tra từng lượt và tình huống thiếu dữ liệu |
| Câu web có dữ liệu riêng tư, URL không có bằng chứng, chèn chỉ dẫn | Từ chối nội dung không hợp lệ | Từ chối | Kiểm tra payload và bộ lọc phản hồi. Các ca 403, timeout và thiếu nguồn được mô phỏng riêng |

### Kiểm tra thủ công

Bản local bổ sung so sánh hai ngày cụ thể và đối chiếu sai số dự báo theo ngày mục tiêu. So hôm nay với ngày trước dùng báo giá SJC có giờ quan sát của hôm nay và giá chốt iGold của ngày trước. Khi hỏi sai số, GoldWise dùng giá chốt đã gắn với dự báo chính, hiển thị giờ phát hành và báo rõ nếu chưa có giá chốt. Câu hỏi nêu bản phát hành hôm qua sẽ chọn đúng ngày phát hành đó.

Bật cờ trong **CMD local** tại thư mục gốc. Dùng `GROQ_API_KEY` từ cấu hình backend hiện có. Lượt xác minh ngày 08/12 thấy cả hai cờ tắt trong cấu hình local thường và có khóa Groq. Thử Browser Search bằng tiến trình riêng, qua HTTP trực tiếp tới Chat Completions với `openai/gpt-oss-20b`, `tools=[{"type":"browser_search"}]` và `tool_choice="required"`. Lượt chi nhánh xác nhận cặp endpoint/model hoạt động. Lượt tin tức cho thấy chất lượng nguồn và hạn mức vẫn phụ thuộc từng yêu cầu.

```cmd
set "GOLDWISE_AI_MODE=groq"
set "GOLDWISE_SOURCE_ROUTER=1"
set "GOLDWISE_BROWSER_SEARCH=1"
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Trong CMD khác, chạy `npm --prefix frontend run dev`. Dùng cửa sổ khách để thử dự báo, kiến thức, tìm chi nhánh và chuỗi hỏi tiếp. Dùng tài khoản thử để kiểm tra danh mục và lịch sử. Đổi `GOLDWISE_BROWSER_SEARCH=0` và khởi động lại API local để kiểm tra phần dữ liệu nội bộ còn trả lời khi tìm web tắt. Kiểm tra HTTP stream và lịch sử theo phiên bằng `backend.tests.test_assistant_stream` và `backend.tests.test_chat_history`.
