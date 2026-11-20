import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Path as ApiPath, status
from pydantic import BaseModel

from app.database import find_sensor


class QueueUnavailable(Exception):
    pass


class ReadingRequest(BaseModel):
    value: float
    measured_at: Optional[datetime] = None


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

    return router
