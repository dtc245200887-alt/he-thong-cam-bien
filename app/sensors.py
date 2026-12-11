import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict
from uuid import uuid4

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.database import list_sensors, register_sensor


class SensorRegistration(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    sensor_type: str = Field(min_length=1, max_length=50)
    unit: str = Field(min_length=1, max_length=20)
    alert_threshold: float


class SensorResponse(SensorRegistration):
    sensor_id: str
    created_at: datetime


def create_sensor_router(database_path: Path) -> APIRouter:
    router = APIRouter()

    @router.post(
        "/sensors",
        response_model=SensorResponse,
        status_code=status.HTTP_201_CREATED,
    )
    def create_sensor(sensor: SensorRegistration) -> Dict[str, object]:
        sensor_id = str(uuid4())
        created_at = datetime.now(timezone.utc)
        try:
            register_sensor(
                database_path,
                sensor_id=sensor_id,
                name=sensor.name,
                sensor_type=sensor.sensor_type,
                unit=sensor.unit,
                alert_threshold=sensor.alert_threshold,
                created_at=created_at.isoformat(),
            )
        except sqlite3.Error as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not register sensor",
            ) from exc
        return {
            **sensor.model_dump(),
            "sensor_id": sensor_id,
            "created_at": created_at,
        }

    @router.get("/sensors", response_model=list[SensorResponse])
    def get_sensors() -> list[Dict[str, object]]:
        try:
            rows = list_sensors(database_path)
        except sqlite3.Error as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not list sensors",
            ) from exc
        return [
            {
                "sensor_id": row["sensor_id"],
                "name": row["name"],
                "sensor_type": row["sensor_type"],
                "unit": row["unit"],
                "alert_threshold": row["alert_threshold"],
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    return router
