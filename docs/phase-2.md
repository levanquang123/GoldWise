# GoldWise giai đoạn 2

## Chạy trên Windows

Chạy lệnh từ CMD tại thư mục gốc GoldWise. Backend cần cấu hình kết nối Supabase và `JWT_SECRET` trong `.env`. Tạo secret ngẫu nhiên riêng cho mỗi môi trường. Git bỏ qua tệp `.env`.

```bat
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.venv\Scripts\python.exe -X utf8 -m alembic -c backend\alembic.ini current
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Revision của giai đoạn này là `0002_sjc_catalog`. Nếu chuẩn bị một môi trường mới, review SQL của các revision cần áp dụng rồi chạy migration đúng trên Supabase của môi trường đó. `-X utf8` giữ tiếng Việt trong SQL khi CMD đang dùng bảng mã cũ.

```bat
.venv\Scripts\python.exe -X utf8 -m alembic -c backend\alembic.ini upgrade 0001_foundation:0002_sjc_catalog --sql
```

Ở cửa sổ CMD khác, chạy `npm --prefix frontend run dev` và mở [GoldWise](http://127.0.0.1:5173). Mở [Swagger UI](http://127.0.0.1:8000/docs) để thử API.

## Hợp đồng giai đoạn 2

- `POST /api/v1/auth/register` tạo tài khoản từ email, họ tên và mật khẩu. Backend băm mật khẩu bằng Argon2id. `POST /auth/login` vẫn trả Bearer JWT hạn 30 phút cho khách API. JWT đã phát hết hạn theo thời gian.
- Web dùng `POST /auth/session` để tạo phiên 7 ngày với cookie `HttpOnly`, `SameSite=Strict` và `Secure` qua HTTPS. Khi mở lại, web xác minh phiên bằng `GET /auth/me`. `POST /auth/logout` thu hồi phiên web trong Supabase và xóa cookie. Supabase lưu dấu băm của mã phiên. Yêu cầu ghi dùng cookie, kể cả đăng nhập và đăng xuất web, phải đến từ đúng `FRONTEND_ORIGIN`.
- `GET /api/v1/market/products` trả danh mục sản phẩm. Revision `0002_sjc_catalog` thêm nhóm vàng miếng SJC 1L/10L/1KG ở TP. Hồ Chí Minh theo cột sản phẩm và chi nhánh của CSV lịch sử trong workspace.
- `GET /api/v1/transactions` hỗ trợ lọc `product_id`, `type`, `date_from`, `date_to` và phân trang `limit`, `offset`. `POST /transactions`, `PUT /transactions/{id}` và `DELETE /transactions/{id}` lấy tài khoản từ phiên đã xác minh hoặc JWT. Khi dùng cookie, web gửi thêm `X-GoldWise-Account` khớp ID đang hiển thị để tránh ghi nhầm nếu đã đổi tài khoản ở tab khác. Backend kiểm tra giá trị này với phiên đã xác minh. ID giao dịch ngoài tài khoản trả `404`.
- Khi thêm hoặc sửa, gửi `quantity` và `unit_price` theo cùng `unit`. Các đơn vị là `gram`, `chi`, `luong`. Backend lưu khối lượng gram chính xác tới 6 chữ số thập phân và làm tròn đơn giá VND/gram tới 6 chữ số. Phí tính bằng VND với tối đa 2 chữ số thập phân. Ngày giao dịch theo giờ Việt Nam. API trả Decimal dạng chuỗi.
- Mọi thao tác ghi giao dịch khóa theo tài khoản trong một transaction. Backend tính lại chuỗi theo ngày và ID, trả `409` và hoàn tác nếu một lần bán làm âm tồn. Giá vốn bình quân di động tính riêng theo sản phẩm. Phí mua vào giá vốn, phí bán trừ khỏi số tiền thu.
- `GET /api/v1/portfolio` và `GET /api/v1/portfolio/holdings` trả kết quả theo tài khoản. Danh mục có vàng đang nắm giữ sẽ trả `null` cho giá trị thị trường, lãi/lỗ chưa thực hiện và tổng lãi/lỗ cho đến khi có báo giá mua vào đã kiểm chứng ở giai đoạn 3.

### Ghi giao dịch bằng câu

Tại Tổng quan hoặc Giao dịch, chọn **Ghi bằng câu** rồi nhập một giao dịch mua hoặc bán. Ví dụ `Hôm qua mua 2 chỉ SJC, 12 triệu một chỉ, phí 50 nghìn.` GoldWise phân tích câu ngay trong trình duyệt và mở bản nháp chỉnh được. Câu thiếu ngày dùng ngày hiện tại theo giờ Việt Nam. Nếu dữ liệu chưa rõ, bản nháp yêu cầu điền lại trường tương ứng. Giá ghi rõ là tổng tiền được hiểu là tổng trước phí và chỉ quy ra đơn giá khi chia chính xác.

Chỉ nút **Xác nhận lưu giao dịch** mới gọi API tạo giao dịch hiện có. Câu nhập ban đầu được xử lý trong trình duyệt. Chạy `node --test frontend\tests\tradeSentence.test.ts` bằng Node 24 để kiểm tra các mẫu câu và tình huống mơ hồ.

### Trợ lý GoldWise

Trợ lý trả lời về số vàng đang giữ, giá vốn còn lại, giá trị danh mục, lãi/lỗ, lịch sử và thống kê. Backend đọc dữ liệu theo tài khoản đã xác thực, tính theo sổ giao dịch và chỉ định giá bằng báo giá mua vào đủ mới đã có tại thời điểm tra cứu. Nội dung trả lời và dữ liệu lấy từ sổ do backend xử lý trực tiếp. Ở chế độ local, Ollama chỉ nhận câu chat cần trích xuất cho một giao dịch mua hoặc bán đã thực hiện.

Ví dụ: “Tôi đang giữ bao nhiêu vàng?”, “Lịch sử mua bán”, tiếp theo là “Còn tháng trước?” và “Chỉ bán”. “Thống kê theo tuần tháng này” tổng hợp số lần mua bán, khối lượng, tiền trả và tiền thu gồm phí. Lịch sử hiện tối đa 10 giao dịch gần nhất. Thống kê hiện tối đa 12 kỳ có giao dịch. Thời gian dùng lịch Việt Nam và hỗ trợ ngày đầy đủ, tháng/năm, khoảng giữa hai ngày, cùng các mốc như tuần này hoặc tháng trước. Trình duyệt gửi tối đa 8 tin nhắn gần nhất để giữ ngữ cảnh. Nút **Cuộc trò chuyện mới** xóa ngữ cảnh hiện tại.

Backend xác định đơn giá và phí từ các câu trả lời rõ ràng, giữ phí khi người dùng chỉ sửa giá, và yêu cầu làm rõ tổng tiền với đơn giá. Để sửa hoặc hủy giao dịch đã lưu, hỏi lịch sử để tìm mã, rồi nhập “sửa giao dịch #123” hoặc “hủy giao dịch #123” với mã tương ứng. Khi sửa, nhập thay đổi trong biểu mẫu.

**Xem lại giao dịch** gọi `POST /api/v1/trade-assistant/preview` để chuẩn hóa và hiển thị nội dung. Chỉ bước xác nhận tiếp theo gọi `POST /api/v1/trade-assistant/confirm` để ghi. Mã xác nhận gắn với tài khoản, thao tác và bản dữ liệu đã duyệt, có hiệu lực 15 phút. Backend từ chối sửa hoặc xóa nếu giao dịch gốc đã thay đổi. Gửi lại cùng xác nhận đã thực hiện thành công trả về cùng trạng thái thành công trong thời hạn. Trợ lý từ chối ghi nếu đã có giao dịch trùng toàn bộ trường nghiệp vụ. Nếu hai giao dịch giống nhau thực sự đã xảy ra, có thể nhập giao dịch còn lại từ màn Giao dịch.

#### Chạy trên Render

Sau khi áp dụng revision `0007_assistant_confirmations`, đặt `GOLDWISE_AI_MODE=portfolio` để bật phần tra cứu và giao dịch qua biểu mẫu. Người dùng chọn **Ghi mua** hoặc **Ghi bán** trong trợ lý để mở bản nháp. Sửa và hủy dùng mã giao dịch trong lịch sử. Chế độ này xử lý số liệu và câu tra cứu trong FastAPI, với cùng bước xem lại và xác nhận như bản local.

#### Chạy local bằng Ollama

Chế độ local dùng mô hình `qwen3:1.7b` đã có trên ổ D:. Backend chỉ chấp nhận chế độ này khi frontend dùng địa chỉ loopback. Ollama nhận một lượt mỗi lần. Luồng xác nhận cần bảng `goldwise.assistant_confirmations` từ revision `0007_assistant_confirmations`. Migration đã được chạy thử và hoàn tác trong kiểm thử. Khi nghiệm thu trên trình duyệt, dùng môi trường Supabase kiểm thử có schema tương ứng.

Khi Ollama đang chạy ở `127.0.0.1:11435`, mở hai cửa sổ CMD tại gốc dự án. Chạy nhóm đầu trong cửa sổ thứ nhất và nhóm sau trong cửa sổ thứ hai.

```bat
set "GOLDWISE_AI_MODE=ollama"
set "FRONTEND_ORIGIN=http://127.0.0.1:5173"
.venv\Scripts\python.exe -X utf8 -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

```bat
set "VITE_API_BASE_URL=http://127.0.0.1:8000"
npm --prefix frontend run dev
```

Mở `http://127.0.0.1:5173`, đăng nhập rồi chọn nút **Trợ lý GoldWise** ở góc dưới bên phải. Giao dịch đã xác nhận được lưu vào tài khoản trong Supabase theo cấu hình backend. Để chạy ca kiểm thử với Ollama thật và tài khoản thử trong transaction hoàn tác, đặt `GOLDWISE_TEST_OLLAMA=1` rồi chạy `.venv\Scripts\python.exe -X utf8 -m unittest backend.tests.test_portfolio_assistant -v`.

#### Bật Gemini trên production

Mặc định trợ lý tắt. Trước khi bật production, kiểm thử Gemini bằng câu giả và review SQL revision `0006_trade_chat_quota`. Chỉ cấu hình `GOLDWISE_AI_MODE=paid` trên Render khi dự án Google đã có billing và người vận hành chấp nhận chi phí. Đặt `GEMINI_API_KEY` dưới biến môi trường backend. Không dùng quota miễn phí cho câu chat có nội dung riêng tư. Trợ lý giới hạn 12 lượt gọi/tài khoản và 120 lượt gọi toàn ứng dụng theo ngày UTC, tối thiểu 5 giây giữa hai lượt gọi của cùng tài khoản. Mỗi cuộc trò chuyện giữ tối đa 8 tin nhắn hợp lệ, mỗi tin tối đa 300 ký tự. Supabase chỉ lưu bộ đếm sử dụng.

Để thử kết nối bằng khóa local và dữ liệu giả, có thể đặt `GEMINI_API_KEY` vào `.env` rồi chạy lệnh dưới đây. Lệnh chỉ in loại giao dịch và trường đơn vị từ Gemini, không ghi cơ sở dữ liệu.

```bat
.venv\Scripts\python.exe -X utf8 -c "from datetime import date; from backend.app.config import get_setting; from backend.app.trade_assistant import extract; key = get_setting('GEMINI_API_KEY'); assert key, 'Missing GEMINI_API_KEY'; result = extract(key, ['Hom qua toi mua 2 chi vang mieng SJC tai TP HCM', '12 trieu VND mot chi, khong phi'], date(2026, 11, 29)); assert result.type == 'BUY' and result.unit == 'chi' and result.transaction_date == date(2026, 11, 28); print(result.type, result.unit)"
```

### Triển khai phiên trình duyệt

Sinh SQL bằng `.venv\Scripts\python.exe -X utf8 -m alembic -c backend\alembic.ini upgrade 0004_forecasts:0005_auth_sessions --sql` và review trước khi áp dụng. Thứ tự triển khai là áp dụng revision `0005_auth_sessions`, cập nhật FastAPI, rồi triển khai frontend. Production dùng HTTPS trên các tên miền cùng site `goldwise.levanquang.com` và `api.goldwise.levanquang.com`. Khi chạy local, mở cả frontend và API trên `127.0.0.1` để trình duyệt gửi cookie. Bản HTML frontend cũ vẫn có thể gọi endpoint Bearer trong thời gian triển khai.

## Kiểm thử tích hợp

Chạy với cấu hình Supabase và JWT đã sẵn sàng. Các ca xác thực và kiểm tra quyền dùng hai tài khoản thử trong transaction rollback. Ca hai lệnh bán đồng thời dùng tài khoản thử riêng để hai kết nối cùng nhìn thấy số dư đã commit. Test dọn giao dịch và tài khoản thử theo đúng ID sau khi chạy.

```bat
.venv\Scripts\python.exe -m pip install -r backend\requirements-test.txt
.venv\Scripts\python.exe -X utf8 -m unittest backend.tests.test_phase2 -v
npm --prefix frontend run build
```
