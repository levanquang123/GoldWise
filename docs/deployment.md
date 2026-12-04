# Triển khai GoldWise

Frontend chạy trên Cloudflare Pages, dự án `goldwise-preview`, qua [goldwise.levanquang.com](https://goldwise.levanquang.com/). Backend `goldwise-api` chạy trên Render qua [api.goldwise.levanquang.com](https://api.goldwise.levanquang.com/health) và kết nối Supabase PostgreSQL.

## Production sau nghiệm thu 04/12/2026

- Cloudflare Pages chạy v1.2 từ `32001a5`. Render Live chạy `bb8d98a` với `deploy.render.forecast_app:app`, chế độ Groq và job dự báo `sjc-rolling-v1.1`. Supabase ở `0010_rolling_model_bundles`. [GitHub Actions v1.2](https://github.com/levanquang123/GoldWise/actions/runs/47130200633)
- Worker `goldwise-market-cron` ở phiên bản `7a7d29d6` từ 19:37:19 giờ Việt Nam. Trigger chung `*/30 * * * *` chạy collector thị trường. Chỉ mốc 02:30 UTC (09:30 Việt Nam) gọi thêm job dự báo. Nhánh 20:00 đã được gỡ khỏi Worker. Bảng lịch sử thử nghiệm và cấu hình backend của chức năng xem lịch sử vẫn có sẵn. Khi triển khai lại Worker, dùng mã hiện hành. Quay về Worker `fc35d6f6` có thể kích hoạt lại lịch thử nghiệm nếu cờ Render còn bật.
- Đối chiếu log Worker và Render theo `scheduled_at_ms`. Lượt `1796351431000` ngày 04/12 có `stage=updated status=ok` và `exit_code=0`. Dùng `/api/v1/forecasts/upcoming`, `/api/v1/forecasts/history` và `/api/v1/evaluation/live?version=sjc-rolling-v1.1` để kiểm tra dữ liệu đã phát hành. Chỉ đọc Supabase nếu cần xác nhận ngày dự phòng, mã lượt đặt trước hoặc giá chốt. Lượt nghiệm thu không gọi thêm iGold.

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

Render cài `backend/requirements.txt`, các phụ thuộc ML theo build command production và nạp gói model bằng `python -m deploy.render.install_forecast_job`. Lệnh khởi động hiện hành là `python -u -m uvicorn deploy.render.forecast_app:app --host 0.0.0.0 --port $PORT`. Health Check Path là `/health`. Đặt `FRONTEND_ORIGIN=https://goldwise.levanquang.com`. Cloudflare DNS có bản ghi CNAME `api.goldwise` trỏ đến `goldwise-api.onrender.com` ở chế độ DNS only. Render quản lý chứng chỉ HTTPS cho tên API.

```cmd
curl.exe -fSs https://api.goldwise.levanquang.com/health
curl.exe -fSs https://api.goldwise.levanquang.com/api/v1/market/products
curl.exe -i -X OPTIONS https://api.goldwise.levanquang.com/api/v1/auth/login -H "Origin: https://goldwise.levanquang.com" -H "Access-Control-Request-Method: POST" -H "Access-Control-Request-Headers: content-type"
```

Preflight phải trả `200` và `Access-Control-Allow-Origin: https://goldwise.levanquang.com`. Sau khi triển khai, mở trang Tổng quan và Đánh giá rồi kiểm tra đăng nhập và giao dịch bằng tài khoản thử. Các bước thu thập giá và phát hành dự báo thủ công nằm trong `docs/phase-3.md` và `docs/phase-5.md`.

## Lịch dự báo ngày

### Lịch sử phát hành phương án ba ngày

Các bước dưới đây ghi lại trình tự nâng cấp từ `0008_shadow_forecasts` ngày 03/12/2026. Xem mục Production ở đầu tài liệu để lấy phiên bản và lịch hiện hành.

1. Duyệt SQL bằng `.venv\Scripts\python.exe -B -X utf8 -m alembic -c backend\alembic.ini upgrade 0008_shadow_forecasts:0009_rolling_forecasts --sql`. Sau khi duyệt, áp dụng `0009_rolling_forecasts` lên Supabase trước khi triển khai backend. Migration thêm phiên bản và giá bán ra vào `goldwise.predictions`. Các dòng cũ giữ `publication_date` và giá bán ra dự báo là `NULL`. Kiểm tra bảng `goldwise.forecast_daily_fetches` bật RLS và các vai trò Data API thiếu quyền. SQL dùng PostgreSQL 15 trở lên cho khóa duy nhất có `NULLS NOT DISTINCT`.
2. Giữ các phụ thuộc ML trong build command Render. Đổi đoạn gọi `/etc/secrets/install_forecast_job.py` thành `python -m deploy.render.install_forecast_job` để nạp artifact từ `render-model-bundle.json`, dùng mã job từ Git. Giữ start command `python -u -m uvicorn deploy.render.forecast_app:app --host 0.0.0.0 --port $PORT`. Phát hành backend trước. Chỉ đưa thay đổi `frontend/` lên `main` sau khi public API mới chạy với revision `0009_rolling_forecasts` và đã xác nhận cấu hình tác vụ nội bộ.
3. Cập nhật Worker bằng `deploy/cloudflare/market-cron.mjs`, giữ trigger hiện có. Render chỉ nhận lượt ghi có timestamp được lập lịch 09:30 và chạy trong khoảng 09:30 đến trước 10:00 cùng ngày Việt Nam. Job đặt trước lượt lấy nguồn trên Supabase để mỗi ngày chỉ có tối đa một lần thử, kể cả khi thiếu dữ liệu hoặc nguồn lỗi. Lượt lặp báo `already_requested` nếu đã đặt trước nhưng chưa có giá chốt. Nếu giá chốt hợp lệ đã lưu thì dùng lại. Kiểm tra JSON đã lưu bằng `run_daily_forecast --input` hoặc phát lại phép tính từ Supabase với `replay_forecast`. Không kích hoạt bổ sung lượt iGold để nghiệm thu.
4. Đối chiếu `/forecasts/upcoming`, `/forecasts/history`, `/evaluation/live` và hỏi trợ lý về giá mua/bán hôm nay, ngày mai. Kiểm tra khi đã có đủ các phiên phát hành liên tiếp để trang và chat dùng bản dự phòng trước 09:30, rồi chuyển sang bản mới sau 09:30. Xác nhận mỗi lần chạy lưu đủ D, D+1, D+2 nếu có giá chốt D−1. Trang và chat chỉ tra D và D+1 theo ngày hiện tại. So log Worker/Render với thời điểm phát hành, số dự báo đã đối chiếu và sai số cho từng phía giá.
5. Sau khi nghiệm thu ổn định trên production, dừng nhánh lịch 20:00 ở Worker và giữ lịch sử riêng tư đã ghi. Nếu cần quay về job cũ sau khi đã có phiên bản ba ngày, dùng mã tương thích chọn bản theo ngày phát hành. Bản trước `0009` giả định mỗi ngày mục tiêu chỉ có một bản cho một mô hình.

### Cấu hình trước revision 0009

- Render cài các gói ML từ build command và chạy `python /etc/secrets/install_forecast_job.py`. Bộ cài đọc `render-model-bundle.json` cùng ba tệp `import_igold_history.py`, `run_daily_forecast.py`, `replay_forecast.py` từ Secret Files. Gói model lưu ngoài Git. Mã suy luận so SHA-256 với cấu hình model đã đăng ký trong Supabase.
- Start command dùng `python -u -m uvicorn forecast_app:app --app-dir /etc/secrets --host 0.0.0.0 --port $PORT`. `forecast_app.py` thêm `POST /internal/jobs/publish-forecast` vào app hiện có. Đặt cùng giá trị `FORECAST_JOB_TOKEN` dưới loại Secret ở Worker và Render. Token lịch thị trường lưu riêng.
- Worker dùng trigger 30 phút đã có. Chỉ invocation 02:30 UTC (09:30 giờ Việt Nam) gọi thêm job dự báo. Mặc định Render trả `paused` và không gọi iGold. Bản job mới dùng API JSON công khai. Cập nhật `run_daily_forecast.py` trong Secret Files và triển khai frontend có dòng ghi nguồn trước khi chuyển `FORECAST_PUBLISH_ENABLED` thành `1`. [API công khai iGold](https://igoldvn.com/api-cong-khai)
- Kiểm tra lượt lịch đầu tiên qua log Worker và Render. `status=ok` xác nhận job hoàn tất. Đối chiếu `close_date`, `published_at`, giá mua/bán và SHA-256 trong log Render với kỳ mới nhất trên API GoldWise. Nếu iGold thiếu ngày hoặc một trong hai mức giá, job trả `waiting_for_close` và giữ kết quả đã công bố. Lỗi HTTP, lỗi kiểm tra hoặc giá xung đột hiển thị trong log Render. Dùng cùng log để nghiệm thu và tránh gọi nguồn thêm trong ngày.
- Kiểm thử chỉ đọc bằng POST có xác thực, tham số `verify_date=2026-12-01`. Job đọc 30 giá chốt đã lưu và so kết quả hai model với dự báo đã phát hành. Kiểm tra API trả `verified` và log Render ghi `match=true`. Lượt kiểm tra không gọi nguồn hoặc ghi Supabase.

### Cấu hình lịch sử của thử nghiệm kín 20:00

1. Kiểm tra SQL bằng `alembic -c backend/alembic.ini upgrade 0007_assistant_confirmations:0008_shadow_forecasts --sql`. Sau khi duyệt, áp dụng revision trên Supabase và kiểm tra bảng `goldwise.shadow_forecasts` bật RLS, các vai trò Data API thiếu quyền truy cập. Migration chỉ thêm bảng thử nghiệm, dự báo công khai vẫn đọc bảng hiện có.
2. Triển khai mã backend và ML đã duyệt để Render có `backend.jobs.run_shadow_forecast` và `ml.src.shadow_model`. Start command dùng `python -u -m uvicorn deploy.render.forecast_app:app --host 0.0.0.0 --port $PORT` để lấy entry point từ bản code đang deploy. Đặt bundle đã khóa tại `/etc/secrets/shadow-model.json`, lấy từ `ml/artifacts/sjc-evening-igold-v1/shadow-model.json`. Bundle lưu ngoài Git. Dùng `python -m ml.src.shadow_model` để dựng trên môi trường ML đã kiểm tra nếu đường dẫn bản khóa chưa tồn tại.
3. Triển khai `deploy/cloudflare/market-cron.mjs` trên Worker hiện có, giữ trigger 30 phút. Worker gọi `/internal/jobs/shadow-forecast` lúc 13:00 UTC, tức 20:00 Việt Nam, với token hiện có. Timestamp Cron có thể kèm giây; Worker chuẩn hóa mốc dữ liệu gửi sang backend về đúng 20:00:00. Render mặc định trả `paused`. Sau khi kiểm tra bản triển khai, bật `FORECAST_SHADOW_ENABLED=1` riêng. Trên bản Render cũ, đường dẫn riêng trả `404` và không chạy nhánh 09:30. Lịch `FORECAST_PUBLISH_ENABLED` và lượt gọi iGold 09:30 không cần đổi.
4. Đặt `FORECAST_SHADOW_OWNER_ID` bằng UUID của tài khoản GoldWise chủ dự án đã xác nhận. Biến này chỉ cấu hình trên backend. API `/api/v1/forecasts/shadow` kiểm tra phiên và UUID ở server. Tài khoản khác nhận `404`; khi chưa đăng nhập nhận `401`. Phản hồi riêng tư dùng `Cache-Control: private, no-store`. Bỏ biến để thu hồi quyền xem.
5. Xem log Worker và Render, đối chiếu `stage=shadow` và `stored` hoặc `waiting_for_close`. `skipped` báo lượt nằm ngoài cửa sổ còn hiệu lực. Dùng `python -m backend.jobs.run_shadow_forecast --report` để xem số kỳ đủ giá thực tế và MAE so sánh. Kiểm tra API công khai vẫn chỉ trả dữ liệu từ `goldwise.predictions`. Khi cần dừng thử nghiệm, tắt `FORECAST_SHADOW_ENABLED`. Rollback ứng dụng hoặc Worker có thể giữ bảng mới cùng dữ liệu đã ghi; dùng migration tiến tới nếu cần thay đổi schema sau này.

## Lịch thu thập báo giá Thị trường

Cloudflare Workers Free có thể phát lịch `*/30 * * * *` theo UTC, tức phút 00 và 30 mỗi giờ tại Việt Nam. Worker `goldwise-market-cron` gửi một `POST` tới `goldwise-api` trên Render. Render chạy `backend.jobs.collect_market` bằng kết nối Supabase hiện có. Khoảng 30 phút tương ứng 48 lần gọi mỗi nguồn mỗi ngày và gần ngưỡng dữ liệu cũ của XAU/USD. Cold start, độ trễ tại nguồn và cuối tuần vẫn có thể làm báo giá XAU/USD hiện cũ. Render Cron Jobs có mức phí tối thiểu 1 USD/tháng. GitHub Actions theo lịch cần workflow có trên nhánh mặc định. [Cloudflare Cron Triggers](https://developers.cloudflare.com/workers/configuration/cron-triggers/) · [Giới hạn Workers](https://developers.cloudflare.com/workers/platform/limits/) · [Render Cron Jobs](https://render.com/docs/cronjobs) · [GitHub Actions schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

### Cấu hình trực tiếp khi chưa cập nhật GitHub

1. Trong Render → **goldwise-api → Environment**, lưu nguyên văn `backend/jobs/market_cron_api.py` dưới **Secret Files** với tên `market_cron_api.py`. Đặt biến `MARKET_CRON_TOKEN` bằng một giá trị ngẫu nhiên mạnh dành riêng cho job. Chọn **Save only** nếu có để gộp với lần triển khai khi đổi lệnh khởi động. [Render Secret Files](https://render.com/docs/configure-environment-variables#secret-files)
2. Trong Render → **goldwise-api → Settings → Build & Deploy**, thay **Start Command** bằng lệnh bên dưới. Xác nhận `/health` và `/api/v1/market/products` trả `200`. POST thiếu hoặc sai token phải trả `401`. Nếu cần quay lui, dừng Cron Trigger rồi khôi phục Start Command FastAPI ban đầu ở trên.

   ```sh
   python -u -m uvicorn market_cron_api:app --app-dir /etc/secrets --host 0.0.0.0 --port $PORT
   ```

3. Trong Cloudflare → **Workers & Pages**, tạo Worker `goldwise-market-cron` trên gói Free và triển khai nội dung `deploy/cloudflare/market-cron.mjs`. Trong **Settings → Variables and Secrets**, lưu cùng giá trị `MARKET_CRON_TOKEN` dưới loại **Secret**. Worker chỉ cần token gọi collector.
4. Bật **Observability → Workers Logs** để có log lưu. Thêm `*/30 * * * *` ở **Settings → Triggers → Cron Triggers** sau khi Render đã sẵn sàng. Cấu hình Cron Trigger có thể mất tới 15 phút để lan truyền. [Cloudflare Cron Triggers](https://developers.cloudflare.com/workers/configuration/cron-triggers/) · [Workers Logs](https://developers.cloudflare.com/workers/observability/logs/workers-logs/)

### Nghiệm thu và theo dõi

- Xem **Cloudflare → goldwise-market-cron → Observability** để tìm invocation do cron và dòng `market-cron scheduled_at_ms=… completed`. Tại **Render → goldwise-api → Logs**, tìm cùng `scheduled_at_ms` và các dòng `stored`, `already stored` hoặc `collection failed` theo từng nguồn, rồi xác nhận `exit_code=0`. POST tay chỉ chạy kiểm tra với dấu `manual` trong log.
- Đối chiếu `observed_at` của nguồn và `available_at` lúc collector lấy giá trong Supabase. Với Frankfurter đối chiếu ngày tỷ giá vì nguồn thiếu giờ quan sát. Kiểm tra `/api/v1/market/latest?product_id=…` và mở **Thị trường → Làm mới**. `already stored` là kết quả bình thường nếu nguồn chưa thay đổi. Một lượt thành công có thể giữ nguyên `available_at` của bản đã lưu.
- Khi một nguồn lỗi, collector giữ báo giá cũ của nguồn đó và vẫn ghi được các nguồn còn lại nếu chúng thành công. Job trả mã `1`, route trả `503` và Cloudflare ghi lượt thất bại. Lỗi kết nối DB cũng trả `503`. Khi báo giá quá hạn, API trả `stale` và giao diện hiện **Dữ liệu cũ**. Nếu chưa từng có bản ghi, API trả `unavailable` và giao diện hiện **Chưa có dữ liệu**. Giao diện suy ra độ mới từ giờ báo giá, vì vậy một lượt poll thành công vẫn có thể trả dữ liệu cũ. Các ngưỡng nằm trong `docs/phase-3.md`.
