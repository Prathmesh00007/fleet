# FleetOps-AI

> Real-time vehicle fleet telemetry ingestion, ML-driven predictive maintenance, and automated dispatch — powered by GBM inference.

## Architecture

```
[Fleet Simulator]
      │ (POST JSON Telemetry)
      ▼
[FastAPI Backend :8000] ──(async write)──► [Redis :6379 — Live State Cache]
      │
      ├──► [GBM Inference → P_fail → Risk Score R]
      │
      ▼
[PostgreSQL :5432] ◄──(transaction)── [State Machine (R ≥ 0.85)]
                                              │
                                              ▼
                                   [Mock Dispatch Webhook :9000]

[Streamlit Dashboard :8501] ──(polls GET /api/v1/vehicles)──► Live Fleet View
```

## Quick Start

### 1. Start Infrastructure (Docker)
```bash
docker-compose up -d
```
This starts PostgreSQL 15, Redis 7, the FastAPI backend, and the mock dispatch webhook.

### 2. Run the Backend Locally (alternative to Docker)
```bash
cd fleet/
pip install -r backend/requirements.txt
uvicorn backend.app.main:app --reload --port 8000
```

### 3. Run the Fleet Simulator
```bash
pip install requests
python simulator/fleet_simulator.py --interval 2 --url http://localhost:8000
```

### 4. Run the Dashboard
```bash
pip install -r dashboard/requirements.txt
streamlit run dashboard/app.py
```
Open http://localhost:8501

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/v1/telemetry` | Ingest a telemetry frame |
| `GET`  | `/api/v1/vehicles`  | List all vehicles + live telemetry |
| `GET`  | `/api/v1/vehicles?status=Requires+Inspection` | Filtered fleet view |
| `GET`  | `/health` | Liveness probe |
| `GET`  | `/docs`   | Swagger UI |

### Telemetry Payload
```json
{
  "vin": "1FM5K8F81HGGXXXXX",
  "timestamp": "2026-06-23T21:30:00Z",
  "metrics": {
    "rpm": 3200,
    "engine_temp": 102.5,
    "brake_temp": 85.0,
    "oil_pressure": 45.2
  },
  "mileage": 45200
}
```

## ML Inference

The system uses a pre-trained GBM binary classifier (`ml_core/models/hhmodel.pkl`) to compute failure probability $P_{fail}$.

A composite **Risk Score R** is then calculated:

$$R = 0.7 \cdot P_{fail} + 0.3 \cdot \left(\frac{M_{current} - M_{last}}{10000}\right)$$

If **R ≥ 0.85**, the automation state machine:
1. Sets vehicle status → `Requires Inspection`
2. Creates a `MaintenanceTicket` (status: `Pending`)
3. POSTs to the dispatch webhook
4. Marks vehicle as `offline` in Redis

## Project Structure

```
fleet/
├── ML-Based-Vehicle-Predictive-Maintenance-System-with-Real-Time-Visualization/
│   └── (original ML project — hhmodel.pkl, engine_data.csv, app.py)
├── ml_core/
│   └── models/hhmodel.pkl          ← trained GBM model
├── data/
│   └── engine_data.csv
├── backend/
│   ├── app/
│   │   ├── main.py                 ← FastAPI entry point
│   │   ├── models.py               ← SQLAlchemy ORM
│   │   ├── database.py             ← Async DB + Redis connections
│   │   ├── api/
│   │   │   ├── telemetry.py        ← POST /api/v1/telemetry
│   │   │   └── vehicles.py         ← GET /api/v1/vehicles
│   │   └── core/
│   │       ├── inference.py        ← ML inference pipeline
│   │       └── state_machine.py    ← Automation + dispatch logic
│   └── requirements.txt
├── simulator/
│   └── fleet_simulator.py          ← Multithreaded IoT emitter
├── dashboard/
│   └── app.py                      ← Streamlit operational dashboard
├── docker-compose.yml
├── Dockerfile
└── .env                            ← Local dev environment variables
```

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `DATABASE_URL` | `postgresql+asyncpg://fleetops:fleetops@localhost:5432/fleetops` | Async PostgreSQL DSN |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis connection URL |
| `DISPATCH_WEBHOOK_URL` | `http://localhost:9000/dispatch` | Mock dispatch webhook |
| `MODEL_PATH` | `ml_core/models/hhmodel.pkl` | Path to trained model |
