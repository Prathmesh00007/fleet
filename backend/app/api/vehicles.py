"""
vehicles.py — GET /api/v1/vehicles fleet operations endpoint.

Returns all vehicle records enriched with their live Redis telemetry snapshot.
Supports optional ?status= filter.
"""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import redis.asyncio as aioredis

from backend.app.database import get_db, get_redis
from backend.app.models import Vehicle

logger = logging.getLogger(__name__)
router = APIRouter()


# ---------------------------------------------------------------------------
# Response schema
# ---------------------------------------------------------------------------

class LiveTelemetry(BaseModel):
    rpm: int | None = None
    engine_temp: float | None = None
    brake_temp: float | None = None
    oil_pressure: float | None = None
    timestamp: str | None = None
    mileage: int | None = None
    operational_status: str | None = None


class VehicleRecord(BaseModel):
    id: int
    vin: str
    model: str
    status: str
    mileage: int
    last_serviced_at: str
    live_telemetry: LiveTelemetry | None = None


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------

@router.get(
    "/vehicles",
    response_model=list[VehicleRecord],
    summary="List all vehicles with live telemetry",
)
async def list_vehicles(
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
    status: Annotated[str | None, Query(description="Filter by vehicle status")] = None,
) -> list[VehicleRecord]:
    # Query PostgreSQL
    stmt = select(Vehicle)
    if status:
        stmt = stmt.where(Vehicle.status == status)
    stmt = stmt.order_by(Vehicle.id)

    result = await db.execute(stmt)
    vehicles: list[Vehicle] = list(result.scalars().all())

    # Enrich with Redis live telemetry (pipeline for efficiency)
    records: list[VehicleRecord] = []
    for v in vehicles:
        redis_key = f"vehicle:live:{v.id}"
        raw: dict[str, str] = await redis.hgetall(redis_key)

        live: LiveTelemetry | None = None
        if raw:
            live = LiveTelemetry(
                rpm=_safe_int(raw.get("rpm")),
                engine_temp=_safe_float(raw.get("engine_temp")),
                brake_temp=_safe_float(raw.get("brake_temp")),
                oil_pressure=_safe_float(raw.get("oil_pressure")),
                timestamp=raw.get("timestamp"),
                mileage=_safe_int(raw.get("mileage")),
                operational_status=raw.get("operational_status"),
            )

        records.append(
            VehicleRecord(
                id=v.id,
                vin=v.vin,
                model=v.model,
                status=v.status,
                mileage=v.mileage,
                last_serviced_at=v.last_serviced_at.isoformat(),
                live_telemetry=live,
            )
        )

    return records


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _safe_int(val: Any) -> int | None:
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def _safe_float(val: Any) -> float | None:
    try:
        return float(val)
    except (TypeError, ValueError):
        return None
