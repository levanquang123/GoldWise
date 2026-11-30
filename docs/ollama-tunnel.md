# Thử Ollama từ Render qua Cloudflare

## Chạy hai tiến trình trên laptop

Từ PowerShell, chạy Ollama trên loopback bằng model 1.7B đã có ở ổ D.

```powershell
$env:OLLAMA_HOST = '127.0.0.1:11435'
$env:OLLAMA_MODELS = 'D:/Tools/GoldWiseOllamaLab/models'
$env:OLLAMA_NO_CLOUD = '1'
& 'D:/Tools/GoldWiseOllamaLab/runtime/ollama.exe' serve
```

Trong cửa sổ PowerShell thứ hai, từ gốc GoldWise, chạy gateway.

```powershell
.venv/Scripts/python.exe -m uvicorn backend.app.ollama_gateway:app --host 127.0.0.1 --port 11436
```

Kiểm tra `http://127.0.0.1:11436/health` trả `{"ready":true}`. Gateway chỉ chuyển hai loại yêu cầu cần thiết, cố định model `qwen3:1.7b`, giới hạn kích thước và một lượt suy luận đồng thời.

## Cloudflare Zero Trust

1. Tạo Service Token riêng cho GoldWise Render. Giữ Client Secret ở nơi quản lý bí mật.
2. Tạo ứng dụng Access Self-hosted cho toàn bộ `ollama-goldwise.levanquang.com`. Chỉ tạo policy **Service Auth** cho đúng token. Không thêm **Bypass** hoặc chính sách rộng hơn.
3. Cài `cloudflared` từ Cloudflare trên Windows. Tạo Named Tunnel, rồi chạy connector bằng thông tin xác thực do dashboard cấp, chỉ trên laptop.
4. Tạo Published Application Route cho hostname trên, với service HTTP `127.0.0.1:11436`. Bật **Protect with Access** và chọn đúng ứng dụng Access đã tạo. Kiểm tra yêu cầu thiếu token và sai token đều bị từ chối trước khi thêm thông tin xác thực vào Render.

## Render

Giữ `GOLDWISE_AI_MODE=portfolio`. Chỉ thêm hai biến `GOLDWISE_OLLAMA_ACCESS_ID` và `GOLDWISE_OLLAMA_ACCESS_SECRET` trực tiếp vào Environment của backend Render sau khi xác nhận chính sách Access. Không đặt chúng trong GitHub, frontend, tài liệu hoặc nhật ký. Hai biến này tách khỏi token chạy connector và token deploy Cloudflare Pages.

Thử lần lượt tra cứu tài sản, hội thoại ghi mua nhiều lượt, xem lại và xác nhận. Dừng Ollama, kiểm tra trợ lý vẫn tra cứu được và giao diện báo AI Offline sau lần làm mới trạng thái. Khởi động lại Ollama và kiểm tra AI Online. Xóa hai biến bên Render để quay về chế độ cơ bản.

Backend giữ truy vấn danh mục, tên tài khoản và nhật ký trong FastAPI. Ollama nhận tối đa tám câu người dùng đã nhập để trích xuất bản nháp hoặc chọn ý định và bộ lọc có cấu trúc. Số liệu và giá vàng do backend tính và trình bày. Kỳ quá khứ chỉ báo cáo lãi/lỗ đã thực hiện từ giao dịch bán. Khi model không phản hồi, các truy vấn nhận diện được và biểu mẫu giao dịch vẫn hoạt động.

“AI đã kết nối” phản ánh kiểm tra gateway và model có sẵn. “AI Online · đã phản hồi” cho biết worker đã nhận suy luận Ollama hợp lệ trong năm phút gần nhất. Log Render ghi sự kiện thành công hoặc chuyển về chế độ cơ bản, không ghi prompt hay thông tin xác thực. Kiểm tra sức khỏe được lưu 15 giây trên Render, giao diện làm mới sau mỗi 30 giây khi mở. Yêu cầu chat thông thường dùng timeout kết nối/đọc 15 giây, đường truyền streaming dùng 20 giây.

Sau khi cập nhật mã, khởi động lại gateway chạy cổng 11436 để hỗ trợ NDJSON từ Ollama. Render chuyển tiếp các giai đoạn xử lý sang trình duyệt bằng SSE qua POST /api/v1/trade-assistant/stream. JSON cấu trúc từ Ollama được tích lũy và xác thực ở backend trước khi gửi câu trả lời hoàn chỉnh. Dừng phản hồi đóng luồng trình duyệt và ngắt socket Ollama nếu đang nhận NDJSON. Gateway cũ trả 422 cho yêu cầu NDJSON, khi đó Render giữ luồng SSE nhưng nhận kết quả Ollama theo cách thông thường. Trình duyệt cũng dùng endpoint JSON cũ nếu backend chưa có route stream. Model đang được giới hạn ở 1.7B cho đợt thử này.
