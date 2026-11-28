import json
import sqlite3

import pytest

from app.database import initialize_database
from app.worker import handle_delivery


class FakeChannel:
    def __init__(self):
        self.acked = []
        self.nacked = []

    def basic_ack(self, *, delivery_tag):
        self.acked.append(delivery_tag)

    def basic_nack(self, *, delivery_tag, requeue):
        self.nacked.append((delivery_tag, requeue))


class FakeMethod:
    delivery_tag = 17


def reading_message(value=31.5, threshold=30):
    return {
        "reading_id": "reading-123",
        "sensor_id": "sensor-123",
        "sensor_name": "Room temperature",
        "sensor_type": "temperature",
        "unit": "C",
        "measured_at": "2026-11-28T03:00:00+00:00",
        "value": value,
        "alert_threshold": threshold,
    }


@pytest.mark.parametrize(
    ("value", "expected_alert"),
    [(29.9, 0), (30, 0), (30.1, 1)],
)
def test_worker_persists_reading_and_checks_threshold(
    tmp_path, value, expected_alert
):
    database_path = tmp_path / "sensors.db"
    initialize_database(database_path)
    channel = FakeChannel()

    handle_delivery(
        database_path,
        channel,
        FakeMethod(),
        None,
        json.dumps(reading_message(value=value)).encode(),
    )

    with sqlite3.connect(database_path) as connection:
        row = connection.execute(
            "SELECT value, alert_threshold, is_alert FROM readings "
            "WHERE reading_id = ?",
            ("reading-123",),
        ).fetchone()

    assert row == (value, 30, expected_alert)
    assert channel.acked == [17]
    assert channel.nacked == []


def test_worker_rejects_malformed_message_without_requeue(tmp_path):
    database_path = tmp_path / "sensors.db"
    initialize_database(database_path)
    channel = FakeChannel()

    handle_delivery(
        database_path,
        channel,
        FakeMethod(),
        None,
        b'{"value": "not a complete reading"}',
    )

    assert channel.acked == []
    assert channel.nacked == [(17, False)]


def test_worker_handles_redelivery_without_duplicate_rows(tmp_path):
    database_path = tmp_path / "sensors.db"
    initialize_database(database_path)
    body = json.dumps(reading_message()).encode()

    for delivery_tag in (17, 18):
        channel = FakeChannel()
        method = FakeMethod()
        method.delivery_tag = delivery_tag
        handle_delivery(database_path, channel, method, None, body)
        assert channel.acked == [delivery_tag]

    with sqlite3.connect(database_path) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM readings WHERE reading_id = ?",
            ("reading-123",),
        ).fetchone()[0]

    assert count == 1


def test_worker_requeues_when_database_is_unavailable(tmp_path):
    database_path = tmp_path / "database-directory"
    database_path.mkdir()
    channel = FakeChannel()

    handle_delivery(
        database_path,
        channel,
        FakeMethod(),
        None,
        json.dumps(reading_message()).encode(),
    )

    assert channel.acked == []
    assert channel.nacked == [(17, True)]

