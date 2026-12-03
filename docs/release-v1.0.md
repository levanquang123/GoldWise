# GoldWise v1.0 · Bàn giao kỹ thuật và nghiệm thu

Bản sản phẩm được chốt ngày **03/12/2026**. Website công khai đã nghiệm thu cho demo và bảo vệ đồ án. [GoldWise](https://goldwise.levanquang.com/) · [API](https://api.goldwise.levanquang.com/docs)

| Thành phần production | Bản đã nghiệm thu |
| --- | --- |
| Frontend Cloudflare Pages | `2c5c5c7`, GitHub Actions `47059953250` |
| Backend Render | `7230696`, build `dep-dc8ho5ec6qcc73f2oijg` |
| Supabase PostgreSQL | `0009_rolling_forecasts` |
| Cloudflare Worker | `fc35d6f6`, lịch thị trường mỗi 30 phút |

## Kiến trúc và vận hành

```mermaid
flowchart LR
    Browser[Trình duyệt] --> Pages[React trên Cloudflare Pages]
    Browser -->|HTTPS REST| API[FastAPI trên Render]
    Worker[Cloudflare Worker] -->|Tác vụ có token riêng| API
    API -->|TLS verify-full| DB[(Supabase PostgreSQL)]
    API -->|Tác vụ lấy giá theo lịch| Source[SJC, iGold và nguồn tham chiếu]
```

- **Dữ liệu thị trường.** SJC cung cấp báo giá nội địa. Gold API cung cấp giá XAU/USD và Frankfurter cung cấp tỷ giá tham chiếu. Giá vàng thế giới quy đổi theo `XAU/USD × USD/VND × 37,5 / 31,1034768`. Lịch sử và đầu vào dự báo sử dụng giá chốt iGold cùng sản phẩm. [Hợp đồng thị trường](phase-3.md)
- **Phiên và giao dịch.** FastAPI xác thực trước khi truy cập tài sản hoặc giao dịch. Mật khẩu dùng Argon2id. Cookie phiên website dùng `HttpOnly`, `Secure`, `SameSite=Strict` và bị thu hồi phía máy chủ khi đăng xuất. Giao dịch dùng Decimal, lưu khối lượng theo gram, tính giá vốn bình quân di động theo sản phẩm và kiểm tra tồn kho trong transaction. [Hợp đồng tài khoản và giao dịch](phase-2.md)
- **Dự báo và chat.** Lượt 09:30 dùng giá chốt iGold D−1 đã có để phát hành D, D+1 và D+2 cho hai phía. API chọn bản mới nhất theo từng ngày mục tiêu và chỉ hiện hôm nay, ngày mai. Đối chiếu tự động ghi liên kết tới giá chốt đã có. Trợ lý dùng cùng dữ liệu dự báo và báo giá. Naive là dự báo chính. Hai mô hình còn lại so sánh giá cửa hàng mua vào kỳ một ngày trong phạm vi đã kiểm chứng. [Hợp đồng dự báo](phase-5.md)

### Chạy bản phát triển

Môi trường nghiệm thu dùng Python 3.13.2 và Node 24.11.1. Trong CMD tại gốc repo, dùng `.venv` hiện có hoặc tạo môi trường riêng nếu chưa có. Điền cấu hình Supabase kiểm thử trong `.env` dựa trên `.env.example`. Chạy với schema đã được duyệt tới `0009_rolling_forecasts` để các trang dự báo hoạt động đầy đủ.

```bat
.venv\Scripts\python.exe -m pip install -r backend\requirements-test.txt
.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

```bat
npm --prefix frontend ci
set "VITE_API_BASE_URL=http://127.0.0.1:8000"
npm --prefix frontend run dev
```

Mở `http://127.0.0.1:5173`. Các tệp raw, CSV và ảnh backtest chi tiết, model artifact và cấu hình chứa bí mật được quản lý riêng khỏi repo công khai. [Triển khai, kiểm tra và quay lui](deployment.md)

## Kết quả nghiệm thu

| Chức năng | Xác nhận trên production |
| --- | --- |
| Tổng quan và Thị trường | Trang tải dữ liệu đã lưu. Kiểm tra nguồn SJC, XAU/USD và USD/VND, thứ tự giá mua/bán và phép quy đổi khi dữ liệu đủ mới. |
| Dự báo | Khách và tài khoản thường xem được hai ngày. Giá Naive khớp cả hai phía của ngày chốt tham chiếu. Lịch sử giữ cả bản cũ và bản cập nhật, bản dự phòng có sẵn từ lượt phát hành trước. |
| Đánh giá | Ba mô hình trả đủ kết quả backtest. Thống kê live khởi đầu chưa có mẫu đã gắn giá chốt cho phiên bản mới. |
| Tài sản | Đối chiếu lượng, giá vốn, lãi/lỗ đã thực hiện, giá trị thị trường và tác động dự báo bằng dữ liệu API. |
| Giao dịch | Kiểm tra thêm, sửa, xóa, lọc, đổi đơn vị lưu trữ và chặn bán vượt tồn. Trình duyệt hiển thị đúng giao dịch đã thêm và phí sau khi sửa. |
| Xác thực và phân quyền | Đăng ký, sai mật khẩu, đăng nhập, tải lại giữ phiên và đăng xuất thu hồi cookie. Khách bị chặn ở các API riêng tư. Tài khoản khác không thể đọc danh mục hoặc sửa, xóa giao dịch của tài khoản thử. |
| Trợ lý | Khách hỏi giá mua/bán ngày mai. Tài khoản đăng nhập hỏi lượng vàng đang giữ. Dữ liệu đúng với dự báo hoặc danh mục đã lưu ở chế độ cơ bản. |
| Desktop và mobile | Trình duyệt kiểm tra desktop 1440 px và mobile 390 px. Các màn đã đo không tràn ngang toàn trang. Khung chat mobile nằm trong viewport. |

Kiểm tra thêm CORS với origin đúng và sai, API nội bộ trả `401` khi thiếu token, bảy bảng riêng tư bật RLS và ba vai trò Data API không có quyền đọc hoặc ghi. Tài khoản và giao dịch thử dùng cho nghiệm thu đã được dọn sau khi kiểm tra.

**Kết quả bộ kiểm thử.** 38 bài backend đạt trong 39 bài đã chọn, một bài Ollama tùy chọn được bỏ qua. Hai ca thao tác rộng trên phiên và bộ đếm hạn mức dùng chung được loại khỏi lần chạy với DB production. Phiên trình duyệt và thu hồi cookie đã nghiệm thu thật bằng tài khoản thử. Các bài frontend 7/7 và bài kiểm tra logic ML sẵn có 4/4 đạt. Build frontend với cấu hình production và `pip check` đạt. Không phát hiện lỗi chặn demo cần sửa trong lượt chốt.

## Kết quả thực nghiệm ML

Run `sjc-v1-20261125` dùng 695 giá chốt iGold từ 31/12/2024 đến 25/11/2026 cho vàng miếng SJC tại TP.HCM. Mục tiêu là **giá cửa hàng mua vào kỳ quan sát kế tiếp**. Huấn luyện ban đầu trên 464 mẫu, validation trên 99 mẫu theo các khối thời gian và test giữ riêng 100 mẫu. Mỗi khối chọn mô hình dựa trên dữ liệu đã có trước khối. Chỉ số chọn là MAE validation, tính theo đồng/lượng.

| Mô hình | MAE validation | MAE test | RMSE test | Đúng hướng trên test |
| --- | ---: | ---: | ---: | ---: |
| Naive | **1.108.081** | **589.000** | 950.421 | 34% |
| Hồi quy tuyến tính | 1.190.623 | 605.215 | **935.913** | **44%** |
| XGBoost V1 | 1.615.922 | 1.006.928 | 1.318.827 | 31% |

Naive có MAE thấp nhất trên validation và test. Naive dự đoán đi ngang cả 100 kỳ và có 34 kỳ thực tế đi ngang. Hồi quy tuyến tính có RMSE nhỏ nhất và đoán hướng tốt nhất trong ba phương pháp trên cửa sổ này.

Trong các phép thử hồi cứu đã thực hiện, XGBoost dùng lợi suất đạt MAE **625.537 đồng/lượng** trên cùng 100 ngày. Trên cửa sổ chung 80 ngày, thêm LBMA và VCB cho MAE **1.359.528 đồng/lượng**, so với **1.271.978** khi dùng XGBoost lợi suất với SJC và **1.116.250** của Naive. Trong thực nghiệm cửa sổ dài mô phỏng phát hành 20:00 trên 360 ngày, XGBoost dùng đặc trưng tương đối đạt **1.577.151 đồng/lượng**, còn Naive đạt **1.403.000**. Các kết quả được đọc lại từ tài liệu và đầu ra đã có. [Phương pháp và bằng chứng thực nghiệm](phase-4.md)

## Hạn chế được chấp nhận

- Dự báo áp dụng cho nhóm vàng miếng SJC 1L/10L/1KG tại TP.HCM. Kết quả backtest nêu trên chỉ đo giá mua vào kỳ kế tiếp. Chưa đủ mẫu live để kết luận cho giá bán ra hoặc từng kỳ dài hơn.
- CSV iGold dùng trong backtest thiếu giờ công bố từng giá. Các nghiên cứu chuỗi dài và dữ liệu đa nguồn còn giả định về thời điểm sẵn sàng hoặc cần xác minh quyền sử dụng. CSV và ảnh backtest chi tiết giữ local. Website production công khai các chỉ số tổng hợp.
- Khi Render chờ khởi động hoặc nguồn báo giá chậm, thời gian tải có thể tăng và website có thể hiển thị báo giá cũ hoặc đang chờ dữ liệu. Trợ lý tra cứu cơ bản hoạt động khi Ollama ngoại tuyến, còn diễn giải câu giao dịch tự do qua Ollama phụ thuộc kết nối.
- Nghiệm thu bảo mật tập trung vào phiên, phân quyền theo tài khoản, CORS và quyền DB. Chưa đo khả năng chịu tải hoặc kiểm thử bảo mật độc lập.

## Bảo trì sau phát hành

Kiểm tra lượt 09:30 ngày 04/12 bằng log Worker, Render và dữ liệu đã lưu. Khi có đủ bằng chứng luồng ba ngày hoạt động ổn định, tắt lịch thử nghiệm 20:00 và giữ lịch sử thử nghiệm. Đánh giá hằng ngày tiếp tục tự động. Hai việc này thuộc bảo trì sau v1.0.

Các hướng có thể cân nhắc cho một phiên bản khác gồm cải thiện theo dõi độ sẵn sàng của nguồn, tích lũy mẫu đối chiếu thực tế riêng từng phía giá và kỳ dự báo, và đánh giá tải trước khi mở rộng người dùng. Không có đợt huấn luyện hoặc nghiên cứu mới trong phạm vi v1.0.
