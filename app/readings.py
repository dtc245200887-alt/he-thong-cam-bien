import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Path as ApiPath, Query, status
from pydantic import BaseModel

from app.database import find_sensor, get_latest_reading, list_readings


class QueueUnavailable(Exception):
    pass


class ReadingRequest(BaseModel):
    value: float
    measured_at: Optional[datetime] = None


class ReadingResponse(BaseModel):
    reading_id: str
    sensor_id: str
    sensor_name: str
    sensor_type: str
    unit: str
    measured_at: datetime
    value: float
    alert_threshold: float
    is_alert: bool


def to_utc_iso(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def create_readings_router(
    database_path: Path,
    reading_publisher: Callable[[Dict[str, object]], None],
) -> APIRouter:
    router = APIRouter()

    @router.post(
        "/sensors/{sensor_id}/readings",
        status_code=status.HTTP_202_ACCEPTED,
    )
    def receive_reading(
        reading: ReadingRequest,
        sensor_id: str = ApiPath(...),
    ) -> Dict[str, str]:
        try:
            sensor = find_sensor(database_path, sensor_id)
        except sqlite3.Error as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not look up sensor",
            ) from exc

        if sensor is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Sensor not found",
            )

        measured_at = reading.measured_at or datetime.now(timezone.utc)
        message = {
            "reading_id": str(uuid4()),
            "sensor_id": sensor["sensor_id"],
            "sensor_name": sensor["name"],
            "sensor_type": sensor["sensor_type"],
            "unit": sensor["unit"],
            "measured_at": to_utc_iso(measured_at),
            "value": reading.value,
            "alert_threshold": sensor["alert_threshold"],
        }
        try:
            reading_publisher(message)
        except QueueUnavailable as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Reading could not be queued; retry the request",
            ) from exc
        return {"status": "queued", "reading_id": message["reading_id"]}

    def reading_dict(row):
        return {
            "reading_id": row["reading_id"],
            "sensor_id": row["sensor_id"],
            "sensor_name": row["sensor_name"],
            "sensor_type": row["sensor_type"],
            "unit": row["unit"],
            "measured_at": row["measured_at"],
            "value": row["value"],
            "alert_threshold": row["alert_threshold"],
            "is_alert": bool(row["is_alert"]),
        }

    @router.get(
        "/sensors/{sensor_id}/readings/latest",
        response_model=ReadingResponse,
    )
    def latest_reading(sensor_id: str = ApiPath(...)) -> Dict[str, object]:
        try:
            sensor = find_sensor(database_path, sensor_id)
            if sensor is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Sensor not found",
                )
            reading = get_latest_reading(database_path, sensor_id)
        except sqlite3.Error as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not read latest reading",
            ) from exc
        if reading is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Reading not found",
            )
        return reading_dict(reading)

    @router.get(
        "/sensors/{sensor_id}/readings",
        response_model=list[ReadingResponse],
    )
    def readings_for_sensor(
        sensor_id: str = ApiPath(...),
        limit: int = Query(default=100, ge=1, le=1000),
        offset: int = Query(default=0, ge=0),
    ) -> list[Dict[str, object]]:
        try:
            sensor = find_sensor(database_path, sensor_id)
            if sensor is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Sensor not found",
                )
            rows = list_readings(
                database_path,
                sensor_id,
                limit=limit,
                offset=offset,
            )
        except sqlite3.Error as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not list readings",
            ) from exc
        return [reading_dict(row) for row in rows]

    @router.get("/readings", response_model=list[ReadingResponse])
    def all_readings(
        limit: int = Query(default=100, ge=1, le=1000),
        offset: int = Query(default=0, ge=0),
    ) -> list[Dict[str, object]]:
        try:
            rows = list_readings(database_path, limit=limit, offset=offset)
        except sqlite3.Error as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not list readings",
            ) from exc
        return [reading_dict(row) for row in rows]

    return router
