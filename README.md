# Hệ thống giám sát cảm biến IoT

Giai đoạn hiện tại triển khai đầy đủ sáu chức năng:

1. Đăng ký thông tin cảm biến.
2. Nhận readings từ nhiều cảm biến giả lập.
3. Đưa readings vào RabbitMQ để worker xử lý ở giai đoạn sau.
4. Worker lưu readings vào SQLite và đánh dấu cảnh báo nếu giá trị vượt ngưỡng.
5. Worker phát sự kiện vào RabbitMQ khi reading vượt ngưỡng.
6. Cung cấp dữ liệu giám sát và cảnh báo realtime cho dashboard/client.

Thông tin cảm biến và readings được lưu trong SQLite. Reading được gửi vào
queue bền vững `sensor.readings`; API chỉ trả thành công sau khi RabbitMQ xác
nhận đã nhận tin. Nếu RabbitMQ không khả dụng, API trả `503` để client có thể
gửi lại. Worker chỉ xác nhận message sau khi lưu thành công; message lỗi dữ
liệu sẽ bị từ chối, còn lỗi lưu trữ sẽ được đưa lại vào queue.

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
`RABBITMQ_URL`, `RABBITMQ_QUEUE` và `RABBITMQ_ALERT_QUEUE`.

## Cấu trúc mã nguồn

- `app/sensors.py`: API đăng ký cảm biến.
- `app/readings.py`: API tiếp nhận readings và đóng gói message.
- `app/rabbitmq.py`: gửi message vào RabbitMQ.
- `app/events.py`: tạo và phát sự kiện vượt ngưỡng.
- `app/worker.py`: đọc queue, kiểm tra ngưỡng và lưu readings.
- `app/database.py`: lưu và truy vấn dữ liệu trong SQLite.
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
trị và ngưỡng cảnh báo.

## API giám sát và dashboard

Các endpoint đọc dữ liệu tối thiểu cho dashboard:

- `GET /sensors`: danh sách cảm biến đã đăng ký.
- `GET /readings`: các reading gần nhất.
- `GET /sensors/{sensor_id}/readings`: lịch sử reading của một cảm biến.
- `GET /sensors/{sensor_id}/readings/latest`: reading mới nhất của cảm biến.
- `GET /dashboard`: trang dashboard mẫu nhận cảnh báo realtime.
- `GET /alerts/stream`: Server-Sent Events (SSE) cho cảnh báo.
- `WebSocket /ws/alerts`: kênh realtime cho dashboard/client.

Endpoint danh sách reading hỗ trợ `limit` và `offset`. Notification service
đọc queue `sensor.alerts`, chuyển từng sự kiện sang SSE và WebSocket; có thể
tắt bằng biến môi trường `NOTIFICATION_SERVICE=false`.

## Chạy worker xử lý dữ liệu

Giữ API và RabbitMQ đang chạy, sau đó mở một terminal khác trong thư mục dự án:

```powershell
python -m app.worker
```

Worker lưu reading cùng ngưỡng đã áp dụng vào bảng `readings`. `is_alert` được
đặt thành `1` khi `value > alert_threshold`; bằng ngưỡng thì chưa được tính là
cảnh báo. Khi vượt ngưỡng, worker đồng thời phát event JSON có `event_type`
`sensor.threshold_exceeded` vào queue bền vững `sensor.alerts` (có thể đổi tên
bằng `RABBITMQ_ALERT_QUEUE`). `event_id` dùng `reading_id` để consumer phía sau
có thể nhận diện event được gửi lại khi worker retry. Event được xác nhận trước
khi worker ACK reading gốc.

Queue sự kiện mới là đầu ra cho chức năng 5; gửi realtime tới dashboard/client
chưa nằm trong phần này. Có thể xem event trong RabbitMQ Management UI sau khi
chạy worker và gửi reading vượt ngưỡng. Có thể kiểm tra readings đã lưu trực
tiếp trong SQLite:

```powershell
python -c "import sqlite3; c=sqlite3.connect('data/sensors.db'); print(c.execute('SELECT reading_id, sensor_id, measured_at, value, alert_threshold, is_alert FROM readings ORDER BY measured_at DESC LIMIT 10').fetchall())"
```

## Chạy nhiều cảm biến giả lập

Sau khi API và RabbitMQ đã chạy:

```powershell
python scripts/simulate_sensors.py --count 3 --interval 2
```

Script đăng ký ba cảm biến và gửi readings đồng thời. Cần chạy worker riêng để
đọc queue và lưu readings. Dừng script bằng `Ctrl+C`.

## Kiểm thử

```powershell
pytest
```
