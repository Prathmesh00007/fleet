# ─────────────────────────────────────────────────────────────────────────────
# FleetOps-AI Backend Image
# ─────────────────────────────────────────────────────────────────────────────
FROM python:3.11-slim

WORKDIR /app

# System deps for asyncpg / LightGBM
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev libgomp1 && \
    rm -rf /var/lib/apt/lists/*

# Install Python dependencies first (cache layer)
COPY backend/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Copy application source
COPY backend/ /app/backend/
COPY ml_core/  /app/ml_core/

# Expose FastAPI port
EXPOSE 8000

# Run with uvicorn (single worker for now — scale with gunicorn in prod)
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
