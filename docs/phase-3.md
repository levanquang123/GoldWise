# GoldWise giai đoạn 3

## Nguồn và phạm vi sử dụng

| Dữ liệu | Nguồn | Quy tắc |
|---|---|---|
| Giá vàng miếng SJC | [Bảng giá chính thức SJC](https://www.sjc.com.vn/?n=0) | Collector dùng endpoint chỉ đọc mà bảng giá công khai đang gọi. Chọn chính xác `Vàng SJC 1L, 10L, 1KG` tại `Hồ Chí Minh`. Kiểm tra `BuyValue`, `SellValue` và mốc `latestDate` của bảng. Hai trường giá có đơn vị VND/lượng, khớp bảng công khai khi đổi từ nghìn đồng/lượng. Mốc hiển thị được hiểu là giờ Việt Nam. |
| Giá SJC chốt ngày | [Lịch sử iGold](https://igoldvn.com/lich-su-gia-vang) · [Điều khoản iGold](https://igoldvn.com/terms) | Dùng bản CSV sẵn có trong workspace, giữ riêng nguồn iGold, đơn vị VND/lượng và ngày theo UTC+7. Nhập từ 31/12/2024 đến 25/11/2026. Nguồn nêu rõ ngày hiện tại dùng giá mới nhất đang có nên dòng 26/11 bị loại. Chỉ dùng trong bản chạy GoldWise hiện tại. Điều khoản không nêu rõ quyền tái phân phối bộ lịch sử, cần xác nhận trước khi xuất bản bộ dữ liệu. |
| XAU/USD | [Gold API](https://gold-api.com/faqs) | Giá giao ngay USD/oz troy, `updatedAt` là thời điểm Gold API lấy giá từ nguồn, theo UTC. |
| USD/VND | [Frankfurter](https://frankfurter.dev/) · [Phương pháp](https://frankfurter.dev/methodology/) | Tỷ giá tham chiếu tổng hợp từ nhiều nguồn, theo ngày hiệu lực, có thể được hiệu chỉnh. |

`data/raw/iGoldVN/sjc_historical.csv` là tệp đầu vào nguyên bản. Xem `data/audit/dataset_inventory.csv` để đối chiếu SHA-256. Lịch sử nhập theo ngày giữ `observed_at = null` vì CSV thiếu giờ công bố chính xác. `available_at` là mốc GoldWise thu thập hoặc nạp. Mốc này không xác lập dữ liệu đã sẵn có tại các ngày lịch sử để làm đặc trưng ML.

Vang.today `SJL1L10` được smoke test và có đơn vị VND/lượng, nhưng tài liệu API không xác nhận khu vực cho mã này. Collector không tự thay báo giá SJC TP.HCM bằng nguồn đó. Chuỗi SJC trực tiếp và lịch sử iGold có nguồn riêng trong DB và API.

## Chạy và kiểm tra

Revision đã review là `0003_market_quotes`. Từ CMD tại thư mục gốc GoldWise:

```bat
.venv\Scripts\python.exe -X utf8 -m alembic -c backend\alembic.ini current
.venv\Scripts\python.exe -m backend.jobs.import_igold_history --dry-run
.venv\Scripts\python.exe -m backend.jobs.import_igold_history
.venv\Scripts\python.exe -m backend.jobs.collect_market
.venv\Scripts\python.exe -X utf8 -m unittest backend.tests.test_phase3 backend.tests.test_phase2 -v
npm --prefix frontend run build
```

Collector chạy thủ công. Mỗi nguồn có timeout 8 giây và tối đa một lần thử lại khi lỗi mạng hoặc lỗi HTTP 5xx. Giá cũ vẫn được lưu nếu nguồn lỗi. Lần chạy trả mã lỗi khi có nguồn thất bại. PostgreSQL chống chèn lại cùng báo giá. Mỗi bản tỷ giá Frankfurter đã hiệu chỉnh được lưu theo ngày và giá trị đã quan sát.

## API và giao diện

- `GET /api/v1/market/latest?product_id=...` trả báo giá SJC, XAU/USD, USD/VND, trạng thái và giá thế giới quy đổi nếu hai nguồn tham chiếu còn đủ mới.
- `GET /api/v1/market/history?product_id=...` đọc riêng lịch sử chốt ngày iGold. Có bộ lọc `date_from`, `date_to`, mặc định trả 30 ngày có dữ liệu gần nhất trong khoảng chọn.
- Dữ liệu đủ mới khi SJC chưa quá 24 giờ, XAU/USD chưa quá 30 phút và USD/VND chưa quá 3 ngày lịch. Các ngưỡng là quy tắc hiển thị của GoldWise. API trả `stale` cùng bản ghi đã lưu khi vượt ngưỡng và `unavailable` khi chưa có bản ghi.
- Danh mục dùng giá SJC mua vào của đúng sản phẩm và khu vực, quy đổi từ lượng sang gram. Các chỉ số tổng cần giá thị trường chỉ tính khi mọi khoản đang nắm giữ có báo giá đủ mới. Giá thế giới quy đổi dùng để tham chiếu trên màn Thị trường.
- Trong giao diện, mở **Thị trường** để xem giá mới và lịch sử. Đăng nhập và mở **Tài sản** để kiểm tra định giá. Nút **Làm mới** đọc lại dữ liệu đã thu thập trong DB.
