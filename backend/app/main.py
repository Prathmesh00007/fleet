"""
main.py — FastAPI application entry point.

Initialises the database on startup, mounts all API routers,
and provides a /health liveness probe.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.database import close_connections, init_db
from backend.app.api import telemetry, vehicles

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s — %(message)s",
)
logger = logging.getLogger("fleetops")

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(
    title="FleetOps-AI",
    description=(
        "Real-time vehicle fleet telemetry ingestion, ML-driven predictive maintenance, "
        "and automated dispatch — powered by LightGBM / GBM inference."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS — allow local dashboard / simulator
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------

@app.on_event("startup")
async def on_startup() -> None:
    logger.info("FleetOps-AI starting — initialising database …")
    await init_db()
    logger.info("Database ready.")


@app.on_event("shutdown")
async def on_shutdown() -> None:
    logger.info("FleetOps-AI shutting down — closing connections …")
    await close_connections()


# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------
API_PREFIX = "/api/v1"

app.include_router(telemetry.router, prefix=API_PREFIX, tags=["Telemetry"])
app.include_router(vehicles.router, prefix=API_PREFIX, tags=["Vehicles"])


# ---------------------------------------------------------------------------
# Health probe
# ---------------------------------------------------------------------------

@app.get("/health", tags=["Health"])
async def health() -> dict:
    return {"status": "ok", "service": "FleetOps-AI"}
