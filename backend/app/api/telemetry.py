"""
telemetry.py — POST /api/v1/telemetry ingestion endpoint.

Pipeline per incoming frame:
  1. Upsert vehicle record (by VIN) in PostgreSQL
  2. Append telemetry row to telemetry_logs
  3. Cache latest state in Redis hash  vehicle:live:{vehicle_id}
  4. Run ML inference → P_fail and Risk Score R
  5. Run state-machine automation (if R ≥ 0.85)
  6. Return 202 Accepted
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import redis.asyncio as aioredis

from backend.app.database import get_db, get_redis
from backend.app.models import TelemetryLog, Vehicle
from backend.app.core.inference import run_inference_pipeline
from backend.app.core.state_machine import evaluate_and_dispatch

logger = logging.getLogger(__name__)
router = APIRouter()

# Stored at service time — initial mileage-at-last-service cache key
# Redis key: vehicle:service_mileage:{vehicle_id}  (int, set once on registration)
_SERVICE_MILEAGE_KEY = "vehicle:service_mileage:{vehicle_id}"


# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------

class TelemetryMetrics(BaseModel):
    rpm: int = Field(..., ge=0, le=10_000, description="Engine RPM")
    engine_temp: float = Field(..., description="Engine temperature (°C)")
    brake_temp: float = Field(..., description="Brake temperature (°C)")
    oil_pressure: float = Field(..., ge=0, description="Oil pressure (PSI)")


class TelemetryPayload(BaseModel):
    vin: str = Field(..., min_length=17, max_length=17, description="Vehicle VIN (17 chars)")
    timestamp: datetime
    metrics: TelemetryMetrics
    mileage: int = Field(..., ge=0)


class TelemetryResponse(BaseModel):
    status: str
    vehicle_id: int
    risk_score: float
    failure_probability: float
    ticket_created: bool


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------

@router.post(
    "/telemetry",
    response_model=TelemetryResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Ingest a vehicle telemetry frame",
    tags=["Telemetry"],
)
async def ingest_telemetry(
    payload: TelemetryPayload,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
) -> TelemetryResponse:

    # ------------------------------------------------------------------
    # 1. Upsert vehicle by VIN
    # ------------------------------------------------------------------
    result = await db.execute(select(Vehicle).where(Vehicle.vin == payload.vin))
    vehicle: Vehicle | None = result.scalar_one_or_none()

    is_new = vehicle is None
    if is_new:
        vehicle = Vehicle(
            vin=payload.vin,
            model="Fleet Vehicle",
            status="Active",
            mileage=payload.mileage,
            last_serviced_at=datetime.utcnow(),
        )
        db.add(vehicle)
        await db.flush()  # populates vehicle.id
        # Persist the initial service mileage in Redis for risk score calculation
        svc_key = _SERVICE_MILEAGE_KEY.format(vehicle_id=vehicle.id)
        await redis.set(svc_key, payload.mileage)
        logger.info("Registered new vehicle VIN=%s id=%s", payload.vin, vehicle.id)
    else:
        vehicle.mileage = payload.mileage

    # Retrieve mileage at last service (defaults to 0 if not found)
    svc_key = _SERVICE_MILEAGE_KEY.format(vehicle_id=vehicle.id)
    raw_svc_mileage = await redis.get(svc_key)
    mileage_at_service = int(raw_svc_mileage) if raw_svc_mileage else 0

    # ------------------------------------------------------------------
    # 2. Append telemetry log row
    # ------------------------------------------------------------------
    log_entry = TelemetryLog(
        vehicle_id=vehicle.id,
        timestamp=payload.timestamp,
        rpm=payload.metrics.rpm,
        engine_temp=payload.metrics.engine_temp,
        brake_temp=payload.metrics.brake_temp,
        oil_pressure=payload.metrics.oil_pressure,
    )
    db.add(log_entry)

    # ------------------------------------------------------------------
    # 3. Update Redis live cache  vehicle:live:{vehicle_id}
    # ------------------------------------------------------------------
    redis_key = f"vehicle:live:{vehicle.id}"
    live_data = {
        "rpm": str(payload.metrics.rpm),
        "engine_temp": str(payload.metrics.engine_temp),
        "brake_temp": str(payload.metrics.brake_temp),
        "oil_pressure": str(payload.metrics.oil_pressure),
        "timestamp": payload.timestamp.isoformat(),
        "mileage": str(payload.mileage),
        "operational_status": "online",
    }
    redis.hset(redis_key, mapping=live_data)
    await redis.expire(redis_key, 300)  # 5-minute TTL

    # ------------------------------------------------------------------
    # 4. ML Inference → P_fail and Risk Score R
    # ------------------------------------------------------------------
    try:
        p_fail, risk_score = run_inference_pipeline(
            rpm=payload.metrics.rpm,
            engine_temp=payload.metrics.engine_temp,
            brake_temp=payload.metrics.brake_temp,
            oil_pressure=payload.metrics.oil_pressure,
            mileage_current=payload.mileage,
            mileage_last_serviced=mileage_at_service,
        )
    except FileNotFoundError as exc:
        logger.error("Model not loaded: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="ML model unavailable. Ensure hhmodel.pkl is in ml_core/models/.",
        )

    # ------------------------------------------------------------------
    # 5. State-machine automation (threshold θ = 0.85)
    # ------------------------------------------------------------------
    ticket_created = await evaluate_and_dispatch(
        risk_score=risk_score,
        p_fail=p_fail,
        vehicle_id=vehicle.id,
        vin=payload.vin,
        db=db,
        redis=redis,
    )

    logger.info(
        "Telemetry processed VIN=%s R=%.4f P_fail=%.4f ticket=%s",
        payload.vin,
        risk_score,
        p_fail,
        ticket_created,
    )

    return TelemetryResponse(
        status="processed",
        vehicle_id=vehicle.id,
        risk_score=round(risk_score, 4),
        failure_probability=round(p_fail, 4),
        ticket_created=ticket_created,
    )
