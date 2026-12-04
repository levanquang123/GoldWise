# GoldWise v1.1 · Dự báo hai phía, ba kỳ

Đợt thực nghiệm dùng lại snapshot 695 giá chốt iGold đã kiểm định, feature builder V1, một hồi quy tuyến tính và một cấu hình XGBoost đã có (`max_depth=3`, `n_estimators=200`, `learning_rate=0.05`). Ba kỳ tính từ ngày chốt tham chiếu, lần lượt tương ứng hôm nay, ngày mai và ngày dự phòng của lượt 09:30. Hai mô hình hồi quy dự báo giá mua vào và chênh lệch bán–mua. Cộng chênh lệch không âm vào giá mua để có giá bán. Naive giữ cả hai giá chốt gốc.

Validation gồm 97 ngày gốc trên ba khối thời gian. Mỗi khối chỉ học nhãn kỳ xa nhất đã kết thúc trước ngày gốc đầu khối. Test gồm 98 ngày gốc bắt đầu 17/08/2026, giữ trọng số cố định. Snapshot này từng được dùng cho nghiên cứu, vì vậy kết quả test là đánh giá hồi cứu. Chọn Naive trước khi tính điểm test theo MAE trung bình sáu nhóm trên validation. MAE validation của Naive, tuyến tính và XGBoost lần lượt là **1.740.893**, **1.848.561** và **2.457.152** đồng/lượng. Naive thấp nhất ở cả sáu nhóm validation. Tuyến tính có MAE test thấp hơn ở các nhóm kỳ hai và ba ngày. Kết quả này được báo cáo riêng, lựa chọn đã chốt theo validation được giữ.

Màn Đánh giá trình bày 18 nhóm với số mẫu và MAE cho hai tập, rồi liệt kê đối chiếu live theo phiên bản. Thiếu giá chốt mục tiêu thì bản dự báo tiếp tục chờ. Thiếu 30 giá chốt liên tục thì lượt phát hành vẫn ghi Naive cho cả ba ngày. Các mô hình học máy cần đủ cửa sổ.

## Vận hành

`python -m ml.src.rolling` tạo bundle bất biến ngoài Git. Migration `0010_rolling_model_bundles` thêm bảng riêng có RLS và thu hồi quyền Data API. Dùng `python -m backend.jobs.rolling_models <bundle>` để đăng ký gói và SHA-256. FastAPI chỉ trả số liệu đánh giá. Job 09:30 đọc gói khi `FORECAST_ROLLING_MODELS=1`, kiểm hash rồi dùng một lần tính để lưu chín cặp mô hình–ngày. Tính năng đặt trước lượt gọi iGold và đối chiếu vẫn dùng cơ chế hiện có.

Lượt 09:30 ngày 04/12/2026 đọc giá chốt 03/12 và phát hành đủ chín dự báo cho 04–06/12. Đối chiếu live kỳ đầu có một mẫu mua và một mẫu bán cho mỗi mô hình v1.1. Cần thêm kỳ đã đối chiếu để so sánh chất lượng live. Đã tắt lịch thử nghiệm 20:00 ở Worker và giữ dữ liệu thử nghiệm kín. [Nhật ký và cấu hình vận hành](deployment.md)

Khi quay lui ứng dụng, giữ bảng và lịch sử đã phát hành. Tắt `FORECAST_ROLLING_MODELS` để trở về tác vụ v1.0. Nếu chuyển lại `GOLDWISE_AI_MODE=portfolio`, kiểm tra cấu hình tunnel cũ vì chế độ này có thể dùng Ollama khi còn thông tin truy cập.
