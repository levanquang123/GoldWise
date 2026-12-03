# GoldWise v1.2 · Nâng cấp giao diện

[Website](https://goldwise.levanquang.com/) · [Hướng dẫn sử dụng](user-guide.md) · [Lịch sử phát hành frontend](https://github.com/levanquang123/GoldWise/actions/workflows/cloudflare-pages.yml)

- Giao diện navy và vàng kim có lựa chọn Sáng, Tối và Theo hệ thống. Tổng quan tách báo giá, lịch sử và dự báo. Thẻ nguồn phân biệt mốc báo giá với thời điểm GoldWise nhận dữ liệu.
- Dự báo cho biết chênh lệch giữa hôm nay và ngày mai theo từng phía giá. Tài sản hiển thị giá vốn theo chỉ và gram, tỷ suất chưa thực hiện khi giá vốn còn lại dương, và tác động ước tính của dự báo lên lượng vàng đang giữ.
- Menu tài khoản dùng phiên đăng nhập hiện tại. Nút GoldWise AI nổi độc lập trên hai chế độ màu. Luồng tra giá, bản nháp và xác nhận giao dịch tiếp tục dùng API hiện có.

## Nghiệm thu

Ma trận Chrome ở 1440, 1280, 768, 390 và 360 px bao gồm hai chế độ màu, tám màn hình và chatbot khách/tài khoản. Kiểm tra hồi quy qua bản frontend chạy với FastAPI và dữ liệu cô lập có hoàn tác, gồm đăng ký, đăng nhập, mua, bán một phần, danh mục, tác động dự báo, bản nháp Groq và đăng xuất. Workflow frontend chạy 7 bài kiểm thử và build Vite trước khi phát hành.

## Triển khai và quay lui

Thay đổi ứng dụng thuộc frontend. Backend, Supabase, lịch thu thập, ML và Groq tiếp tục dùng cấu hình v1.1. Nếu cần quay lui nhanh, chọn bản production Pages của v1.1 trong lịch sử deployment của `goldwise-preview`. Bản v1.1 đã phát hành qua [GitHub Actions](https://github.com/levanquang123/GoldWise/actions/runs/47110764472). Tag `v1.1` giữ mốc mã nguồn ổn định. [Hướng dẫn quay lui của Cloudflare](https://developers.cloudflare.com/pages/configuration/rollbacks/)
