# Hệ thống giám sát cảm biến IoT

Giai đoạn hiện tại triển khai ba chức năng đầu:

1. Đăng ký thông tin cảm biến.
2. Nhận readings từ nhiều cảm biến giả lập.
3. Đưa readings vào RabbitMQ để worker xử lý ở giai đoạn sau.

Thông tin cảm biến được lưu trong SQLite. Reading được gửi vào queue bền vững
`sensor.readings`; API chỉ trả thành công sau khi RabbitMQ xác nhận đã nhận tin.
Nếu RabbitMQ không khả dụng, API trả `503` để client có thể gửi lại.

## Chạy hệ thống

Cần Python 3.10+ và Docker Compose.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
docker compose up -d rabbitmq
uvicorn app.main:app --reload
```

Mở tài liệu API tại <http://localhost:8000/docs>. RabbitMQ Management UI ở
<http://localhost:15672> (`guest` / `guest`).

Mặc định SQLite được tạo tại `data/sensors.db`. Có thể cấu hình qua biến môi
trường `DATABASE_PATH`; địa chỉ broker và tên queue có thể cấu hình bằng
`RABBITMQ_URL` và `RABBITMQ_QUEUE`.

## Cấu trúc mã nguồn

- `app/sensors.py`: API đăng ký cảm biến.
- `app/readings.py`: API tiếp nhận readings và đóng gói message.
- `app/rabbitmq.py`: gửi message vào RabbitMQ.
- `app/database.py`: lưu và truy vấn thông tin cảm biến trong SQLite.
- `app/main.py`: khởi tạo ứng dụng và kết nối các router.
- `scripts/simulate_sensors.py`: mô phỏng nhiều cảm biến gửi dữ liệu.

## API hiện có

### Đăng ký cảm biến

`POST /sensors`

```json
{
  "name": "Room temperature",
  "sensor_type": "temperature",
  "unit": "C",
  "alert_threshold": 30
}
```

Response `201` trả về thông tin cảm biến cùng `sensor_id` để client dùng khi gửi
reading.

### Gửi reading

`POST /sensors/{sensor_id}/readings`

```json
{
  "value": 27.1,
  "measured_at": "2026-11-21T00:10:00+07:00"
}
```

`measured_at` có thể bỏ qua; khi đó thời gian nhận trên server được dùng. API
trả `202` khi reading đã vào queue, `404` nếu cảm biến chưa đăng ký và `503` nếu
không thể đưa reading vào queue.

Mỗi message trong queue có `reading_id`, thông tin cảm biến, thời điểm đo, giá
trị và ngưỡng cảnh báo. Worker, lưu readings và cảnh báo chưa nằm trong giai
đoạn này.

## Chạy nhiều cảm biến giả lập

Sau khi API và RabbitMQ đã chạy:

```powershell
python scripts/simulate_sensors.py --count 3 --interval 2
```

Script đăng ký ba cảm biến và gửi readings đồng thời. Dừng bằng `Ctrl+C`.

## Kiểm thử

```powershell
pytest
```
