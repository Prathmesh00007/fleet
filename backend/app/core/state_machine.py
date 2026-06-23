"""
state_machine.py — Closed-loop automation logic.

Evaluates the computed Risk Score R against threshold θ = 0.85.
If triggered:
  1. Updates vehicle status → 'Requires Inspection' (DB transaction)
  2. Inserts a MaintenanceTicket with status='Pending'
  3. POSTs to the Mock Dispatch Webhook (fire-and-forget)
  4. Updates Redis live state to reflect offline / inspection status
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime

import httpx
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
import redis.asyncio as aioredis

from backend.app.models import MaintenanceTicket, Vehicle

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
RISK_THRESHOLD: float = 0.85

DISPATCH_WEBHOOK_URL: str = os.getenv(
    "DISPATCH_WEBHOOK_URL", "http://localhost:9000/dispatch"
)

# ---------------------------------------------------------------------------
# Public entry-point
# ---------------------------------------------------------------------------

async def evaluate_and_dispatch(
    risk_score: float,
    p_fail: float,
    vehicle_id: int,
    vin: str,
    db: AsyncSession,
    redis: aioredis.Redis,
) -> bool:
    """
    Core state-machine logic.

    Returns True if a maintenance ticket was created, False otherwise.
    """
    if risk_score < RISK_THRESHOLD:
        return False

    logger.warning(
        "Risk threshold exceeded — vehicle_id=%s vin=%s R=%.4f P_fail=%.4f",
        vehicle_id,
        vin,
        risk_score,
        p_fail,
    )

    async with db.begin_nested():
        # 1. Update vehicle status
        await db.execute(
            update(Vehicle)
            .where(Vehicle.id == vehicle_id)
            .values(status="Requires Inspection")
        )

        # 2. Insert maintenance ticket
        ticket = MaintenanceTicket(
            vehicle_id=vehicle_id,
            status="Pending",
            failure_probability=round(p_fail, 3),
            created_at=datetime.utcnow(),
        )
        db.add(ticket)

    # 3. Async dispatch webhook (fire-and-forget — failures are logged, not raised)
    dispatch_payload = {
        "vehicle_id": vehicle_id,
        "vin": vin,
        "risk_score": round(risk_score, 4),
        "failure_probability": round(p_fail, 4),
        "action": "schedule_inspection",
        "dispatched_at": datetime.utcnow().isoformat(),
    }
    await _fire_dispatch_webhook(dispatch_payload)

    # 4. Update Redis live state
    redis_key = f"vehicle:live:{vehicle_id}"
    await redis.hset(redis_key, mapping={"operational_status": "offline"})

    return True


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

async def _fire_dispatch_webhook(payload: dict) -> None:
    """POST the dispatch payload to the mock webhook. Non-fatal on failure."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            response = await client.post(
                DISPATCH_WEBHOOK_URL,
                json=payload,
                headers={"Content-Type": "application/json"},
            )
            logger.info(
                "Dispatch webhook responded %s for vehicle_id=%s",
                response.status_code,
                payload.get("vehicle_id"),
            )
    except httpx.RequestError as exc:
        # Mock server may not be running — log and continue
        logger.warning(
            "Dispatch webhook unreachable (%s). Payload: %s",
            exc,
            json.dumps(payload),
        )
