# GoldWise v1.3

GoldWise theo dõi giá vàng, dự báo giá chốt vàng miếng SJC tại TP.HCM và quản lý tài sản vàng cá nhân. Dữ liệu thị trường và dự báo công khai. Đăng nhập để quản lý giao dịch, xem giá vốn và lãi/lỗ.

- [Website production](https://goldwise.levanquang.com/) và [tài liệu API](https://api.goldwise.levanquang.com/docs)
- [Hướng dẫn sử dụng](docs/user-guide.md)
- [Lịch sử GoldWise AI và phát hành v1.3](docs/release-v1.3.md)
- [Bản vá v1.2.1](docs/release-v1.2.1.md) và [phát hành v1.2](docs/release-v1.2.md)
- [Kịch bản demo bảo vệ đồ án](docs/demo-v1.0.md)
- [Bàn giao kỹ thuật, nghiệm thu và kết quả thực nghiệm](docs/release-v1.0.md)
- [Phát hành v1.1](docs/release-v1.1.md), [Chatbot Groq](docs/groq-chatbot.md) và [dự báo ba kỳ](docs/rolling-v1.1.md)
- [Triển khai và vận hành](docs/deployment.md)

Frontend dùng React, TypeScript và Vite. FastAPI xử lý nghiệp vụ và truy cập Supabase PostgreSQL. Cloudflare Pages phục vụ frontend, Render chạy backend và Cloudflare Worker lập lịch thu thập báo giá, phát hành và đối chiếu dự báo.

Naive là dự báo chính. Giá dự báo dựa trên giá chốt gần nhất và chỉ dùng để tham khảo khi cân nhắc mua bán. Website không thực hiện giao dịch vàng.
