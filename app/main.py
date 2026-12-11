import os
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Callable, Dict, Optional

from fastapi import FastAPI

from app.database import initialize_database
from app.rabbitmq import publish_reading
from app.readings import create_readings_router
from app.sensors import create_sensor_router
from app.notifications import (
    NotificationHub,
    create_notification_router,
    run_notification_service,
)


def create_app(
    database_path: Optional[Path] = None,
    reading_publisher: Callable[[Dict[str, object]], None] = publish_reading,
) -> FastAPI:
    db_path = database_path or Path(
        os.getenv("DATABASE_PATH", "data/sensors.db")
    )
    notification_hub = NotificationHub()
    notification_stop = threading.Event()
    notification_thread = None

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        initialize_database(db_path)
        if os.getenv("NOTIFICATION_SERVICE", "true").lower() not in {
            "0", "false", "no", "off"
        }:
            nonlocal notification_thread
            notification_thread = threading.Thread(
                target=run_notification_service,
                args=(notification_hub, notification_stop),
                daemon=True,
                name="iot-notification-service",
            )
            notification_thread.start()
        yield
        notification_stop.set()

    application = FastAPI(
        title="IoT Sensor Monitoring API",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.include_router(create_sensor_router(db_path))
    application.include_router(create_readings_router(db_path, reading_publisher))
    application.include_router(create_notification_router(notification_hub))

    return application


app = create_app()
