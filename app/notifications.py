import asyncio
import json
import logging
import os
import threading
from typing import Any, Dict, Set

import pika
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, StreamingResponse


logger = logging.getLogger(__name__)


class NotificationHub:
    def __init__(self) -> None:
        self._queues: Set[asyncio.Queue] = set()
        self._lock = threading.Lock()

    async def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        with self._lock:
            self._queues.add(queue)
        return queue

    async def unsubscribe(self, queue: asyncio.Queue) -> None:
        with self._lock:
            self._queues.discard(queue)

    def publish(self, event: Dict[str, Any]) -> None:
        with self._lock:
            queues = list(self._queues)
        for queue in queues:
            try:
                loop = queue.get_loop()
                loop.call_soon_threadsafe(queue.put_nowait, event)
            except RuntimeError:
                continue


def create_notification_router(hub: NotificationHub) -> APIRouter:
    router = APIRouter()

    @router.websocket("/ws/alerts")
    async def alerts_websocket(websocket: WebSocket) -> None:
        await websocket.accept()
        queue = await hub.subscribe()
        try:
            while True:
                event = await queue.get()
                await websocket.send_json(event)
        except WebSocketDisconnect:
            pass
        finally:
            await hub.unsubscribe(queue)

    @router.get("/alerts/stream")
    async def alerts_stream() -> StreamingResponse:
        queue = await hub.subscribe()

        async def events():
            try:
                while True:
                    event = await queue.get()
                    yield "data: {}\n\n".format(
                        json.dumps(event, ensure_ascii=False)
                    )
            finally:
                await hub.unsubscribe(queue)

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @router.post("/alerts/test")
    async def publish_test_alert(event: Dict[str, Any]) -> Dict[str, str]:
        hub.publish(event)
        return {"status": "published"}

    @router.get("/dashboard", response_class=HTMLResponse)
    async def dashboard() -> str:
        return """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>IoT Sensor Dashboard</title></head>
<body>
<h1>IoT Sensor Dashboard</h1>
<div id="status">Connecting...</div>
<ul id="alerts"></ul>
<script>
const source = new EventSource('/alerts/stream');
source.onopen = () => document.getElementById('status').textContent = 'Connected';
source.onmessage = (message) => {
  const event = JSON.parse(message.data);
  const item = document.createElement('li');
  item.textContent = event.sensor_name + ': ' + event.value + ' ' + event.unit +
    ' (threshold ' + event.alert_threshold + ')';
  document.getElementById('alerts').prepend(item);
};
</script>
</body></html>"""

    return router


def run_notification_service(hub: NotificationHub, stop_event: threading.Event) -> None:
    broker_url = os.getenv(
        "RABBITMQ_URL", "amqp://guest:guest@localhost:5672/%2F"
    )
    queue_name = os.getenv("RABBITMQ_ALERT_QUEUE", "sensor.alerts")

    try:
        connection = pika.BlockingConnection(pika.URLParameters(broker_url))
        channel = connection.channel()
        channel.queue_declare(queue=queue_name, durable=True)
        channel.basic_qos(prefetch_count=10)

        def callback(ch, method, properties, body):
            try:
                event = json.loads(body.decode("utf-8"))
                if not isinstance(event, dict):
                    ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
                    return
                hub.publish(event)
                ch.basic_ack(delivery_tag=method.delivery_tag)
            except (json.JSONDecodeError, UnicodeDecodeError):
                ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)

        channel.basic_consume(queue=queue_name, on_message_callback=callback, auto_ack=False)
        while not stop_event.is_set():
            connection.process_data_events(time_limit=0.5)
        connection.close()
    except (pika.exceptions.AMQPError, OSError):
        logger.info("Notification service could not connect to RabbitMQ")
