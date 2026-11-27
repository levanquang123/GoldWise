# GoldWise giai đoạn 4 — Thực nghiệm dự báo SJC

## Chuỗi dữ liệu đã chọn

Lần chạy `sjc-v1-20261125` dùng **695 giá chốt ngày iGold**, từ 31/12/2024 đến 25/11/2026. Mỗi ngày có một cặp giá cửa hàng mua vào và bán ra, đơn vị VND/lượng, cùng nhóm vàng miếng SJC 1L/10L/1KG tại TP.HCM. CSV ngày 26/11 được giữ nguyên trong raw và loại khỏi cửa sổ thực nghiệm vì ngày đó chưa chốt. Tệp đầu vào được xác minh SHA-256 theo danh mục audit. Không có ngày lịch thiếu trong khoảng chọn và không nội suy thêm dòng. Ngày giá giữ nguyên vẫn được giữ vì nguồn có thể ghi nhận mức giá còn hiệu lực của ngày trước. [Lịch sử giá iGold](https://igoldvn.com/lich-su-gia-vang) · [Điều khoản iGold](https://igoldvn.com/terms)

Bản lưu trữ dài hơn có nhãn `sjc_official_history` khớp cả giá mua lẫn giá bán với iGold ở **558/558 ngày giao nhau** sau khi lấy báo giá hợp lệ cuối cùng theo ngày Việt Nam. Có **1.701 ngày** mà báo giá hợp lệ cuối trong bản lưu trữ rơi vào giờ 00 theo giờ Việt Nam. Kết quả trùng giá là bằng chứng về đoạn giao nhau. Nguồn gốc, ý nghĩa timestamp và quy tắc chốt ở giai đoạn trước giao nhau còn cần xác minh, nên thực nghiệm V1 dùng một chuỗi iGold.

CSV iGold có ngày chốt và thiếu giờ công bố từng giá. Bài kiểm thử mô phỏng việc dự báo **sau khi giá chốt kỳ hiện tại có sẵn**, với nhãn là giá mua vào của **kỳ quan sát hợp lệ kế tiếp**. Đây là backtest theo chuỗi chốt công bố hồi cứu. Chưa đo độ trễ công bố thực tế và chưa kiểm tra tương thích với báo giá trực tiếp SJC cho dự báo live. V2 chưa chạy vì cần chứng minh dữ liệu ngoại sinh thực sự có trước thời điểm dự báo.

## Chia tập và chống rò rỉ dữ liệu

Đặc trưng tại kỳ t dùng giá mua/bán và spread của t, lag 1/3/7 kỳ, trung bình trượt 7/14/30 kỳ, lợi suất 1/7 kỳ và độ lệch chuẩn mẫu của 7 lợi suất ngày. Các cửa sổ trượt chỉ nhìn từ t trở về trước. Hồi quy tuyến tính bỏ giá bán riêng vì giá bán bằng giá mua cộng spread. Naive dự báo giá mua bằng chính giá mua của kỳ t.

| Tập | Số mẫu | Ngày của giá mục tiêu |
|---|---:|---|
| Train ban đầu | 464 | 30/01/2025–08/05/2026 |
| Validation mở rộng theo thời gian | 99 | 10/05/2026–16/08/2026 |
| Test giữ riêng | 100 | 18/08/2026–25/11/2026 |

Tỷ lệ chia ban đầu xấp xỉ 70/15/15. Trong 695 quan sát, 29 dòng đầu dùng làm lịch sử cho cửa sổ 30 kỳ, dòng cuối chưa có nhãn kế tiếp và hai mẫu có nhãn chạm sang giai đoạn sau được loại khỏi các tập trong lúc so sánh. Validation chia thành ba khối liên tiếp, mỗi khối chỉ huấn luyện với các nhãn có ngày sớm hơn ngày bắt đầu khối. Chuẩn hóa cho hồi quy tuyến tính được fit lại trên phần huấn luyện của từng khối. Chọn cấu hình XGBoost và phương pháp theo MAE validation. Sau khi khóa lựa chọn, fit lại hồi quy tuyến tính và XGBoost trên **564** mẫu có nhãn sớm hơn mốc bắt đầu test, rồi giữ trọng số cố định khi dự báo cả 100 mẫu test.

## Kết quả đã đo

Sai số ở bảng tính theo đồng/lượng. MAE là chỉ số chính và đo chênh lệch tuyệt đối trung bình với giá thực tế. RMSE đặt trọng số cao hơn lên các lỗi lớn. Tỷ lệ đúng hướng có ba nhóm tăng, giảm và đi ngang. Biến động trong khoảng ±1 đồng/lượng được tính đi ngang.

| Mô hình | MAE validation | MAE test | RMSE test | MAPE test | R² test | Đúng hướng test |
|---|---:|---:|---:|---:|---:|---:|
| Naive | 1.108.081 | **589.000** | 950.421 | 0,4225% | 0,9507 | 34% |
| Hồi quy tuyến tính | 1.190.623 | 605.215 | **935.913** | 0,4332% | 0,9522 | **44%** |
| XGBoost V1 | 1.615.922 | 1.006.928 | 1.318.827 | 0,7266% | 0,9051 | 31% |

Naive được chọn bằng MAE validation và vẫn có MAE thấp nhất trên test. Hồi quy tuyến tính tốt hơn trên RMSE và tỷ lệ đúng hướng. Tập test có 27 lần tăng, 39 lần giảm và 34 lần đi ngang. Naive luôn dự đoán đi ngang, nên tỷ lệ đúng hướng của nó chính là 34%. XGBoost V1 đã thử ba cấu hình trên validation. Cấu hình tốt nhất trong số đó dùng độ sâu 3, 200 cây và learning rate 0,05. Thực nghiệm này chưa cho thấy XGBoost V1 cải thiện MAE so với việc giữ nguyên giá chốt gần nhất.

## Tái lập và dùng kết quả

Từ CMD tại thư mục gốc GoldWise, dùng `.venv` đã cài thư viện backend để tái sử dụng bộ đọc CSV iGold. Một lần chạy có ID riêng và giữ lại kết quả của lần trước.

```bat
.venv\Scripts\python.exe -m pip install --only-binary=:all: -r ml\requirements.txt
.venv\Scripts\python.exe -X utf8 -m unittest ml.tests.test_phase4 -v
.venv\Scripts\python.exe -X utf8 -m ml.src.train --run-id sjc-v1-recheck
```

Lần chạy gốc `sjc-v1-20261125` lưu dataset có nhãn và cột split ở `data/processed/sjc-hcm-igold-20261125-v1/samples.csv`. Kết quả gồm `metrics.json`, `backtest_predictions.csv` và `backtest.png` trong `ml/results/sjc-v1-20261125/`. Tham số chuẩn hóa, hệ số hồi quy, XGBoost UBJSON và metadata nằm trong `ml/artifacts/sjc-v1-20261125/`. Kiểm tra đã nạp lại hai mô hình và tái tạo dự báo test từ bundle. Các tệp dữ liệu, kết quả và mô hình nằm trong đường dẫn đã được Git ignore. Cần xác nhận quyền tái phân phối bộ lịch sử trước khi phát hành dữ liệu hoặc công khai bộ backtest.
