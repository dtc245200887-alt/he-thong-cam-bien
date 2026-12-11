import sqlite3
from pathlib import Path
from typing import List, Optional


def connect(database_path: Path) -> sqlite3.Connection:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(database_path), timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database(database_path: Path) -> None:
    with connect(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS sensors (
                sensor_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                sensor_type TEXT NOT NULL,
                unit TEXT NOT NULL,
                alert_threshold REAL NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS readings (
                reading_id TEXT PRIMARY KEY,
                sensor_id TEXT NOT NULL,
                sensor_name TEXT NOT NULL,
                sensor_type TEXT NOT NULL,
                unit TEXT NOT NULL,
                measured_at TEXT NOT NULL,
                value REAL NOT NULL,
                alert_threshold REAL NOT NULL,
                is_alert INTEGER NOT NULL CHECK (is_alert IN (0, 1))
            )
            """
        )


def register_sensor(
    database_path: Path,
    *,
    sensor_id: str,
    name: str,
    sensor_type: str,
    unit: str,
    alert_threshold: float,
    created_at: str,
) -> None:
    with connect(database_path) as connection:
        connection.execute(
            """
            INSERT INTO sensors (
                sensor_id, name, sensor_type, unit, alert_threshold, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (sensor_id, name, sensor_type, unit, alert_threshold, created_at),
        )


def find_sensor(database_path: Path, sensor_id: str) -> Optional[sqlite3.Row]:
    with connect(database_path) as connection:
        return connection.execute(
            """
            SELECT sensor_id, name, sensor_type, unit, alert_threshold, created_at
            FROM sensors
            WHERE sensor_id = ?
            """,
            (sensor_id,),
        ).fetchone()


def save_reading(
    database_path: Path,
    *,
    reading_id: str,
    sensor_id: str,
    sensor_name: str,
    sensor_type: str,
    unit: str,
    measured_at: str,
    value: float,
    alert_threshold: float,
    is_alert: bool,
) -> None:
    with connect(database_path) as connection:
        connection.execute(
            """
            INSERT INTO readings (
                reading_id, sensor_id, sensor_name, sensor_type, unit,
                measured_at, value, alert_threshold, is_alert
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(reading_id) DO NOTHING
            """,
            (
                reading_id,
                sensor_id,
                sensor_name,
                sensor_type,
                unit,
                measured_at,
                value,
                alert_threshold,
                int(is_alert),
            ),
        )


def list_sensors(database_path: Path) -> List[sqlite3.Row]:
    with connect(database_path) as connection:
        return connection.execute(
            """
            SELECT sensor_id, name, sensor_type, unit, alert_threshold, created_at
            FROM sensors
            ORDER BY created_at ASC
            """
        ).fetchall()


def list_readings(
    database_path: Path,
    sensor_id: Optional[str] = None,
    *,
    limit: int = 100,
    offset: int = 0,
) -> List[sqlite3.Row]:
    if limit < 1:
        limit = 1
    if offset < 0:
        offset = 0

    with connect(database_path) as connection:
        if sensor_id is None:
            return connection.execute(
                """
                SELECT reading_id, sensor_id, sensor_name, sensor_type, unit,
                       measured_at, value, alert_threshold, is_alert
                FROM readings
                ORDER BY measured_at DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        return connection.execute(
            """
            SELECT reading_id, sensor_id, sensor_name, sensor_type, unit,
                   measured_at, value, alert_threshold, is_alert
            FROM readings
            WHERE sensor_id = ?
            ORDER BY measured_at DESC
            LIMIT ? OFFSET ?
            """,
            (sensor_id, limit, offset),
        ).fetchall()


def get_latest_reading(
    database_path: Path,
    sensor_id: str,
) -> Optional[sqlite3.Row]:
    with connect(database_path) as connection:
        return connection.execute(
            """
            SELECT reading_id, sensor_id, sensor_name, sensor_type, unit,
                   measured_at, value, alert_threshold, is_alert
            FROM readings
            WHERE sensor_id = ?
            ORDER BY measured_at DESC
            LIMIT 1
            """,
            (sensor_id,),
        ).fetchone()
