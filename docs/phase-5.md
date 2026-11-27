# GoldWise giai đoạn 5 — Dự báo và đánh giá

## Cách phát hành dự báo

GoldWise giữ **Naive** làm dự báo chính và dùng nó để tính tác động lên tài sản. Naive có MAE thấp nhất trên validation của lần chạy `sjc-v1-20261125`. Giá dự báo bằng giá **SJC mua vào chốt ngày iGold** của cùng nhóm vàng miếng 1L/10L/1KG ở TP.HCM tại ngày liền trước.

Cùng lệnh `publish` cũng chạy hồi quy tuyến tính và XGBoost V1 nếu đủ 30 giá chốt iGold liên tiếp, đã có trước giờ phát hành và kết thúc ở đúng giá gốc của Naive. Hai mô hình dùng bộ dựng đặc trưng đã dùng lúc train và các tệp mô hình có SHA-256 khớp lần chạy đã đăng ký. Cả ba dự báo lưu cùng kỳ mục tiêu, với giá và giờ phát hành của từng phương pháp. Thiếu lịch sử thì giữ dự báo chính. Chạy lại giữ nguyên kết quả đã phát hành của từng phương pháp.

Trong bản này, ngày mục tiêu là ngày Việt Nam tại thời điểm phát hành. Mốc chốt mục tiêu là **00:00 đầu ngày tiếp theo theo giờ Việt Nam**. Dự báo có thể được phát hành trong ngày mục tiêu sau khi đã có giá chốt ngày liền trước. Cách vận hành này dựa vào quy ước iGold hiển thị giá trong ngày hiện tại dưới dạng tạm thời. GoldWise ghi giờ phát hành thực sự để người xem biết độ dài khoảng dự báo. [Quy ước ngày và giá chốt iGold](https://igoldvn.com/lich-su-gia-vang)

Job kiểm tra giá chốt ngày gốc đã được nạp sau lúc ngày đó đóng và đã có tại thời điểm phát hành. Khi thiếu ngày gốc phù hợp hoặc đã thấy giá chốt kỳ mục tiêu, kỳ đó không được phát hành. Báo giá SJC trong ngày vẫn dùng cho định giá danh mục ở giai đoạn 3. Bản phát hành lưu đầu vào, giờ phát hành, giá dự báo và kỳ mục tiêu. Chạy lại cùng kỳ không ghi đè giá. Khi iGold có giá chốt của ngày mục tiêu, job chỉ gắn bản ghi thực tế một lần. Một kỳ đã hết hiệu lực mà chưa có giá chốt vẫn hiện trạng thái **Chờ giá chốt** trong lịch sử.

## API và giao diện

- `GET /api/v1/evaluation/models` trả chỉ số validation, test và lựa chọn trên validation của ba phương pháp. `GET /api/v1/evaluation/backtest` trả 100 mẫu lịch sử. `GET /api/v1/evaluation/backtest/chart` trả biểu đồ đã xác minh SHA-256 theo lần chạy đăng ký. Các tệp báo cáo cần được giữ tại `ml/results/sjc-v1-20261125/`. Bản nghiệm thu chạy local. Quyền công khai lại bộ backtest vẫn cần xác nhận trước khi triển khai công khai.
- `GET /api/v1/forecasts/latest` trả dự báo chính. `GET /api/v1/forecasts/history` trả lịch sử của cả ba phương pháp, cùng trạng thái và giá thực tế khi có. Màn **Dự báo** hiển thị các mô hình ML bên dưới dự báo chính nếu cùng kỳ.
- `GET /api/v1/portfolio/forecast-impact` yêu cầu đăng nhập. Nếu có dự báo đang hiệu lực và báo giá SJC mua vào đủ mới, ước tính bằng `khối lượng gram / 37,5 × (giá dự báo − giá mua vào hiện tại)`. Chỉ khối lượng của đúng sản phẩm trong tài khoản đang đăng nhập được tính. Kết quả xuất hiện trên màn **Tài sản**.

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
