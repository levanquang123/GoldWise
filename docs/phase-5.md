# GoldWise giai đoạn 5 — Dự báo và đánh giá

## Dự báo công khai từ revision 0009

- Lượt 09:30 giờ Việt Nam dùng tối đa một phản hồi iGold mỗi ngày và chốt giá của D−1. Naive giữ nguyên từng phía giá để dự báo D, D+1 và D+2. Giá chốt đã lưu hợp lệ có thể dùng lại. Nếu nguồn thiếu D−1, giữ các phiên bản đã có. Mỗi bản lưu giờ và ngày phát hành theo lịch Việt Nam, giá chốt tham chiếu, ngày mục tiêu và cả hai giá dự báo. Khóa phiên bản theo mô hình, sản phẩm, ngày mục tiêu và ngày phát hành. Gọi lại trong cùng ngày giữ nguyên các bản đã lưu.
- `GET /api/v1/forecasts/upcoming` trả hai ngày mục tiêu tính theo giờ Việt Nam. Với mỗi ngày, API chọn bản Naive mới nhất đã phát hành hoặc trả `forecast: null`. Ngày D+2 trở thành dự phòng cho mục ngày mai sau khi qua nửa đêm. `/forecasts/latest` tiếp tục trả một bản chính gần nhất tính đến hôm nay. `/forecasts/history` trả cả các bản phát hành khác nhau của cùng ngày mục tiêu khi ngày đó đã vào cửa sổ hiển thị. Các trường giá cũ vẫn có nghĩa là giá cửa hàng mua vào. Các trường bổ sung gồm `publication_date`, `base_sell_price`, `predicted_sell_price`, `actual_sell_price` và `absolute_sell_error`. Dự báo cũ có thể thiếu giá bán ra.
- Đối chiếu gắn giá chốt iGold đã có sau mốc ngày mục tiêu kết thúc vào từng bản còn chờ. `GET /api/v1/evaluation/live` báo số mẫu và MAE riêng cho giá mua vào, bán ra theo mô hình và số ngày lịch tính từ ngày tham chiếu. Các số liệu này chỉ dùng phiên bản thuộc lịch mới đã gắn giá thực tế. Bảng backtest vẫn trình bày kết quả V1 đã lưu cho giá mua vào kỳ kế tiếp. Hồi quy tuyến tính và XGBoost V1 tiếp tục dự báo so sánh đúng phía giá và kỳ đã kiểm chứng. Các kỳ và phía còn lại chỉ dùng Naive. [Kết quả V1](phase-4.md)
- `POST /api/v1/trade-assistant/prices` tra cứu công khai báo giá SJC đủ mới hoặc hai ngày dự báo. Cùng logic xử lý câu hỏi về giá trong chat đăng nhập, kể cả khi Ollama ngoại tuyến. Chat hiển thị giá cửa hàng bán ra khi người dùng hỏi mua, giá cửa hàng mua vào khi hỏi bán. Báo giá hiện tại và dự báo giá chốt có nhãn riêng, giờ và nguồn đi kèm. Dữ liệu danh mục, bản nháp và thao tác giao dịch vẫn yêu cầu tài khoản.

## Cách phát hành trước revision 0009

GoldWise giữ **Naive** làm dự báo chính và dùng nó để tính tác động lên tài sản. Naive có MAE thấp nhất trên validation của lần chạy `sjc-v1-20261125`. Giá dự báo bằng giá **SJC mua vào chốt ngày iGold** của cùng nhóm vàng miếng 1L/10L/1KG ở TP.HCM tại ngày liền trước.

Cùng lệnh `publish` cũng chạy hồi quy tuyến tính và XGBoost V1 nếu đủ 30 giá chốt iGold liên tiếp, đã có trước giờ phát hành và kết thúc ở đúng giá gốc của Naive. Hai mô hình dùng bộ dựng đặc trưng đã dùng lúc train và các tệp mô hình có SHA-256 khớp lần chạy đã đăng ký. Cả ba dự báo lưu cùng kỳ mục tiêu, với giá và giờ phát hành của từng phương pháp. Thiếu lịch sử thì giữ dự báo chính. Chạy lại giữ nguyên kết quả đã phát hành của từng phương pháp.

Trong bản này, ngày mục tiêu là ngày Việt Nam tại thời điểm phát hành. Mốc chốt mục tiêu là **00:00 đầu ngày tiếp theo theo giờ Việt Nam**. Dự báo có thể được phát hành trong ngày mục tiêu sau khi đã có giá chốt ngày liền trước. Cách vận hành này dựa vào quy ước iGold hiển thị giá trong ngày hiện tại dưới dạng tạm thời. GoldWise ghi giờ phát hành thực sự để người xem biết độ dài khoảng dự báo. [Quy ước ngày và giá chốt iGold](https://igoldvn.com/lich-su-gia-vang)

Job kiểm tra giá chốt ngày gốc đã được nạp sau lúc ngày đó đóng và đã có tại thời điểm phát hành. Khi thiếu ngày gốc phù hợp hoặc đã thấy giá chốt kỳ mục tiêu, kỳ đó không được phát hành. Báo giá SJC trong ngày vẫn dùng cho định giá danh mục ở giai đoạn 3. Bản phát hành lưu đầu vào, giờ phát hành, giá dự báo và kỳ mục tiêu. Chạy lại cùng kỳ không ghi đè giá. Khi iGold có giá chốt của ngày mục tiêu, job chỉ gắn bản ghi thực tế một lần. Một kỳ đã hết hiệu lực mà chưa có giá chốt vẫn hiện trạng thái **Chờ giá chốt** trong lịch sử.

## API và giao diện

- `GET /api/v1/evaluation/models` trả chỉ số validation, test và lựa chọn trên validation của ba phương pháp. `GET /api/v1/evaluation/backtest` trả 100 mẫu lịch sử. `GET /api/v1/evaluation/backtest/chart` trả biểu đồ đã xác minh SHA-256 theo lần chạy đăng ký. Các tệp báo cáo cần được giữ tại `ml/results/sjc-v1-20261125/`. Bản nghiệm thu chạy local. Quyền công khai lại bộ backtest vẫn cần xác nhận trước khi triển khai công khai.
- `GET /api/v1/forecasts/latest` trả dự báo chính. `GET /api/v1/forecasts/history` trả lịch sử của cả ba phương pháp, cùng trạng thái và giá thực tế khi có. Màn **Dự báo** hiển thị các mô hình ML bên dưới dự báo chính nếu cùng kỳ.
- `GET /api/v1/portfolio/forecast-impact` yêu cầu đăng nhập. Nếu có dự báo đang hiệu lực và báo giá SJC mua vào đủ mới, ước tính bằng `khối lượng gram / 37,5 × (giá dự báo − giá mua vào hiện tại)`. Chỉ khối lượng của đúng sản phẩm trong tài khoản đang đăng nhập được tính. Kết quả xuất hiện trên màn **Tài sản**.

## Dự báo sơ bộ 20:00 để kiểm chứng nội bộ

- Bản công khai hiện là **bản cập nhật sau giá chốt**. Naive dùng làm dự báo chính, hồi quy tuyến tính và XGBoost V1 để so sánh. Màn Dự báo hiển thị ngày mục tiêu, ngày tham chiếu, giờ phát hành và mô hình. Kết quả 20:00 chỉ hiện cho tài khoản chủ dự án đã xác minh, qua phiên đăng nhập và UUID được cấu hình trên Render. Bản sơ bộ ghi rõ đang thử nghiệm và chưa kiểm chứng dài hạn. Không hiển thị nhãn hướng.
- Lượt 20:00 ngày D dự báo giá cửa hàng mua vào chốt ngày D+1. Chỉ đọc 30 giá chốt ngày iGold liên tiếp đến D−1 đã có trong Supabase vào đúng 20:00. Nếu thiếu một ngày hoặc giá chỉ đến sau giờ cắt, ghi `waiting_for_close`. Cửa sổ thực thi từ 20:00 đến trước 20:30 để ngăn ghi hồi tố. Job 20:00 không gọi iGold và không lấy báo giá trong ngày.
- `goldwise.shadow_forecasts` lưu một bộ dự báo riêng tư gồm Naive và ứng viên XGBoost lợi suất với đặc trưng tương đối cho mỗi phiên bản, sản phẩm và ngày mục tiêu. Lưu mã phiên bản, giờ cắt, giờ thực sự phát hành, mốc sẵn sàng muộn nhất của đầu vào và ID giá tham chiếu. Chạy lại cùng phiên bản và ngày giữ kết quả đã lưu. Bản cập nhật 09:30 vẫn đi qua bảng `goldwise.predictions`.
- Ứng viên `sjc-evening-igold-v1` được khóa bằng SHA-256 của artifact, dùng 664 mẫu có nhãn từ snapshot 695 điểm iGold đã kiểm định. Nhãn là lợi suất sau hai ngày lịch từ ngày tham chiếu. Dùng cấu hình cố định của phép thử cửa sổ, không mở đợt tối ưu mới. Chuỗi ứng viên 5.622 ngày chỉ dùng trong thực nghiệm hồi cứu. [Kết quả thực nghiệm](phase-4.md)
- `--report` đọc giá chốt thực tế của ngày mục tiêu nếu đã qua giờ chốt và giá đã có. Lượt 20:00 cũng tự ghi tổng hợp vào log. Báo MAE và đúng hướng của hai phương pháp trên cùng tập ngày đã đối chiếu. Đúng hướng tính theo giá tham chiếu D−1 với khoảng đi ngang ±1 đồng/lượng. Trường `paired_with_updated` báo thêm MAE của bản cập nhật công khai và hai bản sơ bộ trên đúng các ngày có đủ ba dự báo và giá thực tế. Lượt thiếu giá thực tế tiếp tục được tính vào số kỳ chờ và tự vào báo cáo khi giá được nạp. Chỉ số là nội bộ trong thời gian kiểm chứng.

## Vận hành từ CMD

Revision `0004_forecasts` đã được review. Khi thiết lập trên môi trường khác, sinh SQL, review trước khi áp dụng. Bundle ở `ml/artifacts/sjc-v1-20261125/` và `ml/results/sjc-v1-20261125/` phải khớp lần thực nghiệm. Tác vụ `publish` dùng thư viện trong `ml/requirements.txt` để nạp mô hình. FastAPI đọc kết quả đã lưu trong Supabase.

```bat
.venv\Scripts\python.exe -X utf8 -m alembic -c backend\alembic.ini upgrade 0003_market_quotes:0004_forecasts --sql
.venv\Scripts\python.exe -X utf8 -m backend.jobs.manage_forecasts register
.venv\Scripts\python.exe -X utf8 -m backend.jobs.manage_forecasts publish
.venv\Scripts\python.exe -X utf8 -m backend.jobs.manage_forecasts reconcile
```

Để chạy cho một kỳ mới, tải **phần CSV iGold chưa có** đúng sản phẩm và khu vực sau khi ngày đó đã kết thúc. Đối chiếu dòng cần nhập với bảng **Giá chốt từng ngày**. Giữ riêng tệp đầu vào, chạy `--dry-run` trước. Thay tên tệp và ngày dưới đây bằng giá trị đã xác minh. GoldWise không lấy dòng ngày hiện tại làm giá chốt.

```bat
.venv\Scripts\python.exe -X utf8 -m backend.jobs.import_igold_history --file "data\raw\iGoldVN\ban-xuat-moi.csv" --through YYYY-MM-DD --dry-run
.venv\Scripts\python.exe -X utf8 -m backend.jobs.import_igold_history --file "data\raw\iGoldVN\ban-xuat-moi.csv" --through YYYY-MM-DD
.venv\Scripts\python.exe -X utf8 -m backend.jobs.manage_forecasts reconcile
.venv\Scripts\python.exe -X utf8 -m backend.jobs.manage_forecasts publish
```

Các lệnh chạy thủ công. Tác vụ định kỳ và đóng gói triển khai thuộc checkpoint sau.

### Job dự báo ngày để nghiệm thu trước khi bật lịch

Từ thư mục gốc, chọn lệnh đầu cho một lượt kiểm tra chỉ đọc hoặc lệnh thứ hai cho một lượt phát hành đã được duyệt. Mỗi lệnh tự gọi nguồn một lần.

```bat
.venv\Scripts\python.exe -X utf8 -m backend.jobs.run_daily_forecast
.venv\Scripts\python.exe -X utf8 -m backend.jobs.run_daily_forecast --apply
```

Job lấy JSON từ `/api/v1/public/prices/history` với `product=sjc-gold-bar-1l-hcm` và `range=7d`. Mỗi lượt gửi một yêu cầu từ backend. Job chọn duy nhất điểm có `date` bằng ngày hôm qua theo giờ Việt Nam, kiểm tra sản phẩm SJC 1 lượng TP.HCM và đơn vị VND/lượng. Trường `publishedAt` là giờ công bố theo nguồn. Log lưu mốc này cùng giờ tải và SHA-256 của JSON. Trong Supabase, `available_at` vẫn là thời điểm GoldWise lấy được dữ liệu. [API công khai iGold](https://igoldvn.com/api-cong-khai)

Chế độ mặc định chỉ đọc nguồn. Khi thêm `--production-clock`, job đọc giờ Supabase trước và sau khi tải dữ liệu, rồi dừng nếu ngày Việt Nam đã đổi. Chế độ `--apply` lưu giá chốt, gắn giá thực tế và phát hành dự báo trong cùng transaction. Chạy lại với cùng dữ liệu giữ nguyên kết quả. Nếu giá nguồn khác giá đã lưu cho cùng ngày, job hoàn tác để đối chiếu. Lượt cron chỉ gọi nguồn một lần mỗi ngày. Khi kiểm tra, dùng log của lượt đó để đối chiếu giá và checksum.

Mã thoát `0` là kiểm tra hoặc phát hành thành công, `2` là chờ giá chốt và `1` là lỗi. Phản hồi hợp lệ nhưng thiếu đúng ngày cần lấy hoặc có `buy` hay `sell` bằng `null` trả `waiting_for_close`. Sai cấu trúc, sai sản phẩm/khu vực, HTTP lỗi và giá xung đột đi vào nhánh `error`. Với HTTP `429`, log ghi `Retry-After` nếu nguồn trả số giây và lượt hiện tại kết thúc. Hai nhánh dừng giữ nguyên dữ liệu đã công bố. Tệp CSV cũ vẫn dùng cho nhập lịch sử có kiểm soát. Lịch cập nhật báo giá Thị trường vận hành riêng.

### Khảo sát lấy giá chốt tự động 28/11/2026

Endpoint `/api/gold-history` của iGold trả HTTP `200` ở cả JSON và CSV với `key=sjc-mieng-1-luong-ca-loai-10-luong-1-kg`, `branch=ho-chi-minh`, `range=custom` và `unit=LUONG`. JSON xác nhận mã sản phẩm, thương hiệu SJC và chi nhánh Hồ Chí Minh. CSV xác nhận giá mua và bán chốt cùng đơn vị VND/lượng. Ngày 27/11 đã qua trả 131.000.000 và 136.000.000 đ/lượng ở cả hai định dạng. Truy vấn bao gồm 28/11 còn trả dòng cùng mức giá khi ngày đó đang mở. JSON quan sát được thiếu cờ chốt riêng của mỗi ngày và `primary.priceAt` là `null`. [Lịch sử iGold](https://igoldvn.com/lich-su-gia-vang) · [Cách iGold giải thích giá chốt và hiệu chỉnh](https://igoldvn.com/kien-thuc/tra-cuu-gia-vang-theo-ngay)

Ở checkpoint tiếp theo, xác minh giờ dòng ngày trước ổn định sau 00:00 Việt Nam, cách nhận biết ngày thiếu hoặc được hiệu chỉnh và điều khoản sử dụng tự động. Chỉ nhập ngày đã đóng và có dòng hợp lệ đúng sản phẩm, khu vực và đơn vị. Ghi giờ lấy dữ liệu thực tế. Nếu nguồn đổi giá của ngày đã lưu, dừng để đối chiếu theo kiểm tra xung đột hiện có. Dùng `reconcile` rồi `publish` với mô hình đã đăng ký sau khi đầu vào được duyệt. Lịch Thị trường chỉ thu thập ba nguồn báo giá trong `docs/phase-3.md`. [Điều khoản iGold](https://igoldvn.com/terms)

### Đối chiếu nguồn và diễn tập kỳ 28/11

- Hai lần đọc vào khoảng 06:18 và 09:10 ngày 28/11 theo giờ Việt Nam trả cùng giá chốt 27/11 là **131.000.000 mua vào và 136.000.000 bán ra đồng/lượng**. Lần sau JSON, CSV và bảng web khớp. CSV qua `read_history` khi lọc đến ngày 27/11. Dòng 28/11 vẫn xuất hiện trong phản hồi và bị loại khi áp dụng cutoff. [Bảng giá chốt iGold](https://igoldvn.com/lich-su-gia-vang)
- iGold dùng ngày theo UTC+7 và công bố dữ liệu có thể chậm khoảng 10 phút. Tài liệu còn nêu trường hợp thiếu dữ liệu hoặc đính chính sau công bố. Hai lần đọc chứng minh giá 27/11 đã có vào buổi sáng. Giờ dữ liệu xuất hiện lần đầu hoặc ổn định ngay sau nửa đêm vẫn chưa được quan sát. JSON thiếu cờ chốt theo dòng. `primary.priceAt` có lúc `null` và lúc 09:10 mang mốc thuộc ngày 28/11, nên chưa thể dùng trường này để xác định thời điểm chốt của dòng 27/11. Điều khoản công khai chưa nêu lịch hỗ trợ, giới hạn truy cập hoặc quyền sử dụng endpoint định kỳ để cung cấp dữ liệu cho dịch vụ khác. [Giải thích ngày thiếu và đính chính](https://igoldvn.com/kien-thuc/tra-cuu-gia-vang-theo-ngay) · [Điều khoản iGold](https://igoldvn.com/terms)
- Diễn tập trên Supabase trong transaction rollback. Dùng giá chốt 27/11 vừa kiểm tra, phát hành thử cho ngày 28/11. Naive trả 131.000.000, hồi quy tuyến tính trả 130.390.334,65 và XGBoost V1 trả 132.688.712 đồng/lượng. Chạy lại không tạo thêm giá chốt hay dự báo. `reconcile` trả 0 vì không có dự báo cho ngày 27/11. Đã kiểm tra giao dịch rollback và không còn bản ghi thử. Bước sau là quan sát thêm qua nửa đêm ở vài ngày, làm rõ khả năng dùng tự động với iGold và duyệt lịch trước khi bật phát hành production.

## Bài thực hành CMD — Đối chiếu kỳ 26/11/2026

Sáng 27/11/2026 theo giờ Việt Nam, bảng lịch sử xác nhận giá chốt ngày 26/11 cho vàng miếng SJC 1L/10L/1KG tại TP.HCM. Giá mua vào **129.500.000 đ/lượng**, giá bán ra **134.500.000 đ/lượng**. CSV iGold xuất đúng một ngày được lưu riêng thành `data\raw\iGoldVN\ban-xuat-2026-11-27.csv`, SHA-256 `6152f4702bac4379cf1c5e3acffb99b91b58a671ecf562adbfc2addef7cc33b2`. [Bảng giá chốt iGold](https://igoldvn.com/lich-su-gia-vang)

Nếu bản làm việc thiếu CSV, tải lại đúng khoảng ngày từ iGold trong CMD.

```bat
cd /d D:\DEV\GoldWise
if not exist "data\raw\iGoldVN\ban-xuat-2026-11-27.csv" curl.exe -fsSL "https://igoldvn.com/api/gold-history?key=sjc-mieng-1-luong-ca-loai-10-luong-1-kg&branch=ho-chi-minh&range=custom&from=2026-11-26&to=2026-11-26&side=sell&unit=LUONG&format=csv" -o "data\raw\iGoldVN\ban-xuat-2026-11-27.csv"
```

Nếu FastAPI chưa chạy, khởi động trong một cửa sổ CMD riêng để kiểm tra API sau khi đối chiếu.

```bat
cd /d D:\DEV\GoldWise
.venv\Scripts\python.exe -X utf8 -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

```bat
cd /d D:\DEV\GoldWise
.venv\Scripts\python.exe -X utf8 -m backend.jobs.import_igold_history --file "data\raw\iGoldVN\ban-xuat-2026-11-27.csv" --through 2026-11-26 --dry-run
.venv\Scripts\python.exe -X utf8 -m backend.jobs.import_igold_history --file "data\raw\iGoldVN\ban-xuat-2026-11-27.csv" --through 2026-11-26
.venv\Scripts\python.exe -X utf8 -m backend.jobs.manage_forecasts reconcile
curl.exe -fsS http://127.0.0.1:8000/api/v1/forecasts/history
```

Lần chạy ngày 27/11, `--dry-run` xác thực một dòng, lệnh nhập ghi một dòng và `reconcile` trả `Actuals linked: 3`. Chạy lại đã xác nhận `Imported 0 observations` và `Actuals linked: 0`.

API trả `status: settled` và `actual_price: 129500000.00` cho cả ba hàng ngày 26/11. `absolute_error` lần lượt là **400.000 đ/lượng** cho Naive, **989.291,66 đ/lượng** cho hồi quy tuyến tính và **1.632.680 đ/lượng** cho XGBoost V1. Cột **Sai số tuyệt đối** trên màn Dự báo dùng trị tuyệt đối của chênh lệch giữa giá dự báo và giá mua vào đã chốt.
