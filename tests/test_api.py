from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.rabbitmq import QueueUnavailable


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path / "sensors.db", lambda message: None)
    with TestClient(app) as test_client:
        yield test_client


def register_sensor(client):
    response = client.post(
        "/sensors",
        json={
            "name": "Room temperature",
            "sensor_type": "temperature",
            "unit": "C",
            "alert_threshold": 30,
        },
    )
    assert response.status_code == 201
    return response.json()


def test_register_sensor_and_queue_reading(tmp_path):
    sent_messages = []
    app = create_app(tmp_path / "sensors.db", sent_messages.append)
    with TestClient(app) as client:
        sensors = [register_sensor(client), register_sensor(client)]
        responses = [
            client.post(
                "/sensors/{}/readings".format(sensor["sensor_id"]),
                json={"value": 27.1 + index},
            )
            for index, sensor in enumerate(sensors)
        ]

    assert [response.status_code for response in responses] == [202, 202]
    assert [message["sensor_id"] for message in sent_messages] == [
        sensor["sensor_id"] for sensor in sensors
    ]
    assert sent_messages[0]["value"] == 27.1
    assert sent_messages[0]["alert_threshold"] == 30


def test_reading_for_unknown_sensor_returns_404(client):
    response = client.post(
        "/sensors/not-registered/readings",
        json={"value": 21.5},
    )
    assert response.status_code == 404


def test_queue_failure_returns_503(tmp_path):
    def fail_publish(_message):
        raise QueueUnavailable("broker unavailable")

    app = create_app(tmp_path / "sensors.db", fail_publish)
    with TestClient(app) as client:
        sensor = register_sensor(client)
        response = client.post(
            "/sensors/{}/readings".format(sensor["sensor_id"]),
            json={"value": 31.2},
        )
    assert response.status_code == 503


def test_reading_includes_sensor_threshold_and_utc_timestamp(tmp_path):
    sent_messages = []
    database_path = tmp_path / "sensors.db"
    app = create_app(database_path, sent_messages.append)
    with TestClient(app) as client:
        sensor = register_sensor(client)
        response = client.post(
            "/sensors/{}/readings".format(sensor["sensor_id"]),
            json={
                "value": 22.4,
                "measured_at": "2026-01-02T03:04:05+07:00",
            },
        )

    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    assert sent_messages[0]["sensor_id"] == sensor["sensor_id"]
    assert sent_messages[0]["alert_threshold"] == 30
    assert sent_messages[0]["measured_at"] == datetime(
        2026, 1, 1, 20, 4, 5, tzinfo=timezone.utc
    ).isoformat()
