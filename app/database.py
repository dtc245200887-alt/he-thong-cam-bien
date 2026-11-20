import sqlite3
from pathlib import Path
from typing import Optional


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
