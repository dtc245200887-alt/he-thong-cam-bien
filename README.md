# Hệ thống giám sát cảm biến IoT

Hệ thống dùng C#/.NET 10, ASP.NET Core Minimal API, PostgreSQL và RabbitMQ.
Các thành phần chạy độc lập trong Docker Compose:

```mermaid
flowchart LR
    Clients[Sensor clients] --> API[Sensor API]
    API -->|sensor.readings| MQ[(RabbitMQ)]
    MQ --> Worker[Monitor worker]
    Worker --> DB[(PostgreSQL)]
    Worker -->|sensor.alerts| MQ
    MQ --> Notify[Notification service]
    Notify -->|SSE| Dashboard[Web dashboard]
    API --> DB
    Dashboard -->|REST| API
```

## Chức năng

1. Đăng ký cảm biến.
2. Nhận readings từ nhiều client/cảm biến.
3. Đưa readings vào RabbitMQ để xử lý bất đồng bộ.
4. Worker kiểm tra ngưỡng và lưu readings vào PostgreSQL.
5. Phát sự kiện khi giá trị vượt ngưỡng.
6. Gửi cảnh báo realtime tới dashboard/client và tra cứu dữ liệu mới nhất/lịch sử.

Reading được xác nhận bởi RabbitMQ publisher confirms trước khi API trả `202`.
Worker chỉ ACK reading sau khi lưu thành công và phát alert (nếu cần); lỗi lưu
hoặc phát alert sẽ requeue message. Worker và Notification Service thử kết nối
lại khi RabbitMQ bị gián đoạn.

## Chạy toàn hệ thống bằng Docker Compose

Cần Docker Desktop đang chạy:

```powershell
docker compose up --build -d
docker compose ps
```

- Dashboard: <http://localhost:8082>
- REST API: <http://localhost:8000>
- API health: <http://localhost:8000/health>
- RabbitMQ Management: <http://localhost:15672> (`sensor` / `sensor`)
- PostgreSQL: `localhost:5432` (database `sensors`, user/password `sensor`)

Các thông tin đăng nhập mặc định chỉ dành cho phát triển local. Không dùng
chúng trong môi trường triển khai thật.

Dừng các container nhưng giữ dữ liệu PostgreSQL:

```powershell
docker compose down
```

Xóa cả dữ liệu PostgreSQL local:

```powershell
docker compose down -v
```

## Chạy API trực tiếp bằng .NET

Cần .NET 10 SDK, PostgreSQL và RabbitMQ đang chạy. Tạo database và cung cấp
connection string qua biến môi trường:

```powershell
$env:ConnectionStrings__Postgres = "Host=localhost;Port=5432;Database=sensors;Username=sensor;Password=sensor"
$env:RabbitMq__Url = "amqp://sensor:sensor@localhost:5672/%2F"
dotnet run --project src/Sensor.Api
```

Worker và notification service cũng có thể chạy độc lập bằng `dotnet run
--project src/Sensor.Worker` và `dotnet run --project src/Sensor.Notifications`.
Mặc định khi chạy trực tiếp, RabbitMQ dùng tài khoản `guest` nếu không đặt
`RabbitMq__Url`.

## API

| Method | Endpoint | Mô tả |
|---|---|---|
| `POST` | `/sensors` | Đăng ký cảm biến |
| `GET` | `/sensors` | Liệt kê cảm biến |
| `POST` | `/sensors/{sensorId}/readings` | Gửi reading; trả `202` khi đã vào queue |
| `GET` | `/readings?from=...&to=...&limit=100&offset=0` | Lịch sử theo khoảng thời gian |
| `GET` | `/sensors/{sensorId}/readings?from=...&to=...&limit=100&offset=0` | Lịch sử theo cảm biến/khoảng thời gian |
| `GET` | `/sensors/{sensorId}/readings/latest` | Reading mới nhất |
| `GET` | `/alerts/stream` | SSE cảnh báo realtime |

Đăng ký cảm biến:

```json
{
  "name": "Room temperature",
  "sensorType": "temperature",
  "unit": "C",
  "alertThreshold": 30
}
```

Gửi reading:

```json
{
  "value": 31.2,
  "measuredAt": "2026-12-19T02:10:00Z"
}
```

Nếu bỏ `measuredAt`, server dùng thời gian UTC hiện tại. Cảnh báo phát ra khi
`value > alertThreshold`; giá trị bằng ngưỡng chưa được xem là cảnh báo.

## Cấu trúc dự án

- `src/Sensor.Api`: Minimal API, PostgreSQL store và publisher.
- `src/Sensor.Worker`: consumer queue readings, xử lý ngưỡng và lưu dữ liệu.
- `src/Sensor.Notifications`: consumer queue alerts, SSE và web dashboard.
- `src/Sensor.Contracts`: message/DTO dùng chung giữa các service.
- `src/Sensor.Simulator`: .NET console client mô phỏng nhiều cảm biến.
- Mỗi service có Dockerfile riêng; `docker-compose.yml` dựng toàn bộ stack.

## Build và kiểm thử

```powershell
dotnet build SensorMonitoring.sln
dotnet test SensorMonitoring.sln
```

Để chạy nhiều sensor client giả lập (sau khi Docker Compose đã chạy):

```powershell
dotnet run --project src/Sensor.Simulator -- 3 2 http://localhost:8000
```

Tham số lần lượt là số cảm biến, chu kỳ gửi theo giây và URL API. Dừng bằng
`Ctrl+C`.
