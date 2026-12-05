import logging
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import pika
from pydantic import BaseModel, Field, ValidationError

from app.database import initialize_database, save_reading
from app.events import AlertPublishError, build_threshold_event, publish_alert


logger = logging.getLogger(__name__)
DEFAULT_ALERT_QUEUE = "sensor.alerts"


class ReadingMessage(BaseModel):
    reading_id: str = Field(min_length=1)
    sensor_id: str = Field(min_length=1)
    sensor_name: str = Field(min_length=1)
    sensor_type: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    measured_at: datetime
    value: float = Field(allow_inf_nan=False)
    alert_threshold: float = Field(allow_inf_nan=False)


class InvalidReadingMessage(ValueError):
    pass


def parse_reading(body: bytes) -> ReadingMessage:
    try:
        return ReadingMessage.model_validate_json(body)
    except ValidationError as exc:
        raise InvalidReadingMessage("Invalid reading message") from exc


def _utc_iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def handle_delivery(
    database_path: Path,
    channel: Any,
    method: Any,
    _properties: Any,
    body: bytes,
    alert_queue_name: str = DEFAULT_ALERT_QUEUE,
) -> None:
    try:
        reading = parse_reading(body)
    except InvalidReadingMessage:
        logger.exception("Rejecting invalid reading message")
        channel.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
        return

    is_alert = reading.value > reading.alert_threshold
    try:
        save_reading(
            database_path,
            reading_id=reading.reading_id,
            sensor_id=reading.sensor_id,
            sensor_name=reading.sensor_name,
            sensor_type=reading.sensor_type,
            unit=reading.unit,
            measured_at=_utc_iso(reading.measured_at),
            value=reading.value,
            alert_threshold=reading.alert_threshold,
            is_alert=is_alert,
        )
    except sqlite3.Error:
        logger.exception("Could not save reading; asking RabbitMQ to retry")
        channel.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
        return

    if is_alert:
        try:
            publish_alert(
                channel,
                build_threshold_event(reading),
                alert_queue_name,
            )
        except AlertPublishError:
            logger.exception("Could not publish alert event; asking RabbitMQ to retry")
            channel.basic_nack(delivery_tag=method.delivery_tag, requeue=True)
            return

    channel.basic_ack(delivery_tag=method.delivery_tag)


def run_worker(
    database_path: Optional[Path] = None,
    rabbitmq_url: Optional[str] = None,
    queue_name: Optional[str] = None,
    alert_queue_name: Optional[str] = None,
) -> None:
    db_path = database_path or Path(
        os.getenv("DATABASE_PATH", "data/sensors.db")
    )
    broker_url = rabbitmq_url or os.getenv(
        "RABBITMQ_URL", "amqp://guest:guest@localhost:5672/%2F"
    )
    queue = queue_name or os.getenv("RABBITMQ_QUEUE", "sensor.readings")
    alert_queue = alert_queue_name or os.getenv(
        "RABBITMQ_ALERT_QUEUE", DEFAULT_ALERT_QUEUE
    )

    initialize_database(db_path)
    connection = pika.BlockingConnection(pika.URLParameters(broker_url))
    try:
        channel = connection.channel()
        channel.queue_declare(queue=queue, durable=True)
        channel.queue_declare(queue=alert_queue, durable=True)
        channel.confirm_delivery()
        channel.basic_qos(prefetch_count=1)
        channel.basic_consume(
            queue=queue,
            on_message_callback=lambda ch, method, properties, body: handle_delivery(
                db_path, ch, method, properties, body, alert_queue
            ),
            auto_ack=False,
        )
        logger.info("Worker listening on queue %s", queue)
        channel.start_consuming()
    finally:
        if connection.is_open:
            connection.close()


if __name__ == "__main__":
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    run_worker()
