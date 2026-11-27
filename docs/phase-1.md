# Chạy nền tảng GoldWise trên Windows

Các lệnh dưới đây chạy bằng CMD tại thư mục gốc GoldWise. FastAPI dùng cổng 8000 và frontend dùng cổng 5173.

## Chạy ứng dụng

Cài dependencies vào môi trường của dự án.

```bat
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
npm --prefix frontend ci
```

Nếu `npm ci` báo `EPERM` ở tệp Rollup trong `node_modules`, dừng Vite bằng `Ctrl+C` trong cửa sổ đang chạy `npm run dev` rồi cài lại. `npm ci` thay toàn bộ `node_modules` từ phiên bản đã khóa trong `package-lock.json`. [Tài liệu npm ci](https://docs.npmjs.com/cli/commands/npm-ci/)

Mở hai cửa sổ CMD và chạy mỗi lệnh ở một cửa sổ.

```bat
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
npm --prefix frontend run dev
```

Mở [GoldWise](http://127.0.0.1:5173) để xem trạng thái kết nối API. FastAPI sinh tài liệu tương tác ở [Swagger UI](http://127.0.0.1:8000/docs). `GET /health` trả `{"status":"ok"}` khi tiến trình API hoạt động. Việc kiểm tra kết nối PostgreSQL dùng lệnh riêng bên dưới. `FRONTEND_ORIGIN` đặt origin mà FastAPI cho phép qua CORS. Khi cấu hình frontend ở môi trường khác, `VITE_API_BASE_URL` chỉ chứa địa chỉ HTTP của FastAPI.

## Cấu hình Supabase

1. Mở dự án GoldWise trong Supabase Dashboard. Chọn **Connect** rồi **Session pooler** và lấy URI PostgreSQL cổng `5432`. Session pooler hỗ trợ mạng IPv4. [Hướng dẫn kết nối Supabase](https://supabase.com/docs/guides/database/connecting-to-postgres)
2. Mở **Database → Settings → SSL Configuration** trong dashboard và tải chứng chỉ máy chủ. Lưu thành `.venv\supabase-ca.crt`. Driver dùng `verify-full` để kiểm tra chứng chỉ và tên máy chủ trước khi xác thực. [Hướng dẫn chứng chỉ Supabase](https://supabase.com/docs/guides/database/psql)
3. Từ CMD chạy `copy .env.example .env` nếu chưa có `.env`. Mở `.env` trên máy. Trong URI, bỏ phần `:[YOUR-PASSWORD]` ngay trước dấu `@` và giữ nguyên username, host và tên database từ dashboard. Điền mật khẩu database vào biến riêng. Ví dụ dưới đây minh họa định dạng.

```dotenv
FRONTEND_ORIGIN=http://127.0.0.1:5173
DATABASE_URL=postgresql://postgres.PROJECT_REF@POOLER_HOST:5432/postgres
DATABASE_PASSWORD=YOUR_DATABASE_PASSWORD
DATABASE_SSL_ROOT_CERT=.venv/supabase-ca.crt
```

Dùng mật khẩu PostgreSQL của dự án và lưu trong `.env` trên máy. Với dấu nháy đơn hoặc gạch chéo ngược bên trong mật khẩu, escape lần lượt bằng `\'` hoặc `\\` trong giá trị đặt trong nháy đơn. Báo lại khi cấu hình xong, giữ thông tin đăng nhập trên máy.

## Kiểm tra và review migration

```bat
.venv\Scripts\python.exe -m backend.jobs.check_db
.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head --sql
```

Lệnh đầu kiểm tra kết nối bằng truy vấn chỉ đọc. Lệnh sau in SQL để review. Migration `0001_foundation` tạo schema `goldwise` cùng các bảng tài khoản, danh mục sản phẩm và giao dịch. Migration bật RLS cho `users` và `transactions`, thu hồi quyền của các vai trò Data API trên schema và bảng phiên bản. Kiểm tra ownership theo JWT sẽ nằm ở backend khi có các API riêng tư ở giai đoạn 2.

Sau khi duyệt migration và xác nhận đúng dự án đích, chạy lệnh áp dụng rồi kiểm tra phiên bản và quyền.

```bat
.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
.venv\Scripts\python.exe -m alembic -c backend\alembic.ini current
.venv\Scripts\python.exe -m backend.jobs.check_db
```
