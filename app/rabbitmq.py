import json
import os
from typing import Any, Dict

import pika

from app.readings import QueueUnavailable


def publish_reading(message: Dict[str, Any]) -> None:
    rabbitmq_url = os.getenv(
        "RABBITMQ_URL", "amqp://guest:guest@localhost:5672/%2F"
    )
    queue_name = os.getenv("RABBITMQ_QUEUE", "sensor.readings")

    try:
        connection = pika.BlockingConnection(pika.URLParameters(rabbitmq_url))
        try:
            channel = connection.channel()
            channel.queue_declare(queue=queue_name, durable=True)
            channel.confirm_delivery()
            accepted = channel.basic_publish(
                exchange="",
                routing_key=queue_name,
                body=json.dumps(message, ensure_ascii=False),
                properties=pika.BasicProperties(
                    content_type="application/json",
                    delivery_mode=pika.DeliveryMode.Persistent,
                ),
                mandatory=True,
            )
            if not accepted:
                raise QueueUnavailable("RabbitMQ did not confirm the message")
        finally:
            if connection.is_open:
                connection.close()
    except (pika.exceptions.AMQPError, OSError) as exc:
        raise QueueUnavailable("Could not publish reading to RabbitMQ") from exc
