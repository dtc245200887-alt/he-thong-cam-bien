import json
from typing import Any, Dict

import pika


class AlertPublishError(Exception):
    pass


def build_threshold_event(reading: Any) -> Dict[str, Any]:
    return {
        "event_id": reading.reading_id,
        "event_type": "sensor.threshold_exceeded",
        "reading_id": reading.reading_id,
        "sensor_id": reading.sensor_id,
        "sensor_name": reading.sensor_name,
        "sensor_type": reading.sensor_type,
        "unit": reading.unit,
        "measured_at": reading.measured_at.isoformat(),
        "value": reading.value,
        "alert_threshold": reading.alert_threshold,
    }


def publish_alert(channel: Any, event: Dict[str, Any], queue_name: str) -> None:
    try:
        accepted = channel.basic_publish(
            exchange="",
            routing_key=queue_name,
            body=json.dumps(event, ensure_ascii=False),
            properties=pika.BasicProperties(
                content_type="application/json",
                delivery_mode=pika.DeliveryMode.Persistent,
                message_id=event["event_id"],
                type=event["event_type"],
            ),
            mandatory=True,
        )
        if accepted is False:
            raise AlertPublishError("RabbitMQ did not confirm the alert event")
    except AlertPublishError:
        raise
    except (pika.exceptions.AMQPError, OSError) as exc:
        raise AlertPublishError("Could not publish alert event") from exc
