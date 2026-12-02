# Triển khai GoldWise

Frontend chạy trên Cloudflare Pages, dự án `goldwise-preview`, qua [goldwise.levanquang.com](https://goldwise.levanquang.com/). Backend `goldwise-api` chạy trên Render qua [api.goldwise.levanquang.com](https://api.goldwise.levanquang.com/health) và kết nối Supabase PostgreSQL.

## Phát hành frontend qua GitHub Actions

Quy trình thường dùng là commit các thay đổi frontend đã kiểm tra rồi push lên `main` sau khi được duyệt. Workflow `Deploy frontend to Cloudflare Pages` tự chạy khi `main` thay đổi `frontend/` hoặc `.github/workflows/cloudflare-pages.yml`. Workflow cài gói từ lockfile, chạy test, build với URL API production và phát hành `frontend/dist` lên Cloudflare Pages. Xác nhận lượt chạy trong GitHub Actions rồi kiểm tra giao diện mới tại [GoldWise](https://goldwise.levanquang.com/).

Nếu chỉ thay đổi tài liệu, có thể chạy workflow thủ công từ nhánh `main` khi cần triển khai. Khi đã tải ZIP trực tiếp, hãy đồng bộ cùng mã nguồn vào `main` trước lần phát hành tự động kế tiếp để bản build lấy đúng thay đổi.

## Build frontend production để tải trực tiếp

Chạy trong CMD tại thư mục gốc dự án. Bản đã nghiệm thu dùng Node 24.11.1 và npm 11.21.1.

```cmd
set "VITE_API_BASE_URL=https://api.goldwise.levanquang.com"
set "VITE_SHOW_BACKTEST_CHART=false"
npm --prefix frontend run build
```

Nếu máy chưa có dependency, chạy `npm --prefix frontend ci` từ thư mục gốc trước khi build. Trên Cloudflare Dashboard mở **Workers & Pages → goldwise-preview → Create deployment → Production** và tải lên thư mục `frontend/dist`. Nếu tải ZIP, đặt `index.html` và `assets/` ở gốc ZIP. Vite đưa URL API vào bundle lúc build. Màn Đánh giá công khai hiển thị các chỉ số tổng hợp từ API. CSV và ảnh backtest iGold được lưu local.

## Cấu hình và kiểm tra backend

Render dùng `pip install -r backend/requirements.txt` để cài dependency và lệnh khởi động `uvicorn backend.app.main:app --host 0.0.0.0 --port $PORT`. Health Check Path là `/health`. Đặt `FRONTEND_ORIGIN=https://goldwise.levanquang.com`. Cloudflare DNS có bản ghi CNAME `api.goldwise` trỏ đến `goldwise-api.onrender.com` ở chế độ DNS only. Render quản lý chứng chỉ HTTPS cho tên API.

```cmd
curl.exe -fSs https://api.goldwise.levanquang.com/health
curl.exe -fSs https://api.goldwise.levanquang.com/api/v1/market/products
curl.exe -i -X OPTIONS https://api.goldwise.levanquang.com/api/v1/auth/login -H "Origin: https://goldwise.levanquang.com" -H "Access-Control-Request-Method: POST" -H "Access-Control-Request-Headers: content-type"
```

Preflight phải trả `200` và `Access-Control-Allow-Origin: https://goldwise.levanquang.com`. Sau khi triển khai, mở trang Tổng quan và Đánh giá rồi kiểm tra đăng nhập và giao dịch bằng tài khoản thử. Các bước thu thập giá và phát hành dự báo thủ công nằm trong `docs/phase-3.md` và `docs/phase-5.md`.
