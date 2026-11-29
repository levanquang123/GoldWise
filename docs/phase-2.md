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

### Triển khai phiên trình duyệt

Sinh SQL bằng `.venv\Scripts\python.exe -X utf8 -m alembic -c backend\alembic.ini upgrade 0004_forecasts:0005_auth_sessions --sql` và review trước khi áp dụng. Thứ tự triển khai là áp dụng revision `0005_auth_sessions`, cập nhật FastAPI, rồi triển khai frontend. Production dùng HTTPS trên các tên miền cùng site `goldwise.levanquang.com` và `api.goldwise.levanquang.com`. Khi chạy local, mở cả frontend và API trên `127.0.0.1` để trình duyệt gửi cookie. Bản HTML frontend cũ vẫn có thể gọi endpoint Bearer trong thời gian triển khai.

## Kiểm thử tích hợp

Chạy với cấu hình Supabase và JWT đã sẵn sàng. Các ca xác thực và kiểm tra quyền dùng hai tài khoản thử trong transaction rollback. Ca hai lệnh bán đồng thời dùng tài khoản thử riêng để hai kết nối cùng nhìn thấy số dư đã commit. Test dọn giao dịch và tài khoản thử theo đúng ID sau khi chạy.

```bat
.venv\Scripts\python.exe -m pip install -r backend\requirements-test.txt
.venv\Scripts\python.exe -X utf8 -m unittest backend.tests.test_phase2 -v
npm --prefix frontend run build
```
