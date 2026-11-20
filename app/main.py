import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Callable, Dict, Optional

from fastapi import FastAPI

from app.database import initialize_database
from app.rabbitmq import publish_reading
from app.readings import create_readings_router
from app.sensors import create_sensor_router


def create_app(
    database_path: Optional[Path] = None,
    reading_publisher: Callable[[Dict[str, object]], None] = publish_reading,
) -> FastAPI:
    db_path = database_path or Path(
        os.getenv("DATABASE_PATH", "data/sensors.db")
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        initialize_database(db_path)
        yield

    application = FastAPI(
        title="IoT Sensor Monitoring API",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.include_router(create_sensor_router(db_path))
    application.include_router(create_readings_router(db_path, reading_publisher))

    return application


app = create_app()
