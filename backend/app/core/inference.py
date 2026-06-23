"""
inference.py — Loads the serialized GBM model and computes:
  • P_fail  : raw binary failure probability from the model
  • R       : composite Risk Score (PRD §5 formula)

Feature mapping from PRD telemetry → model's 7-feature schema:
  rpm           → Engine rpm
  oil_pressure  → Lub oil pressure
  engine_temp   → Coolant temp        (closest thermal proxy)
  brake_temp    → lub oil temp        (closest thermal proxy)
  derived       → Temperature_difference  (engine_temp - brake_temp)
  sampled       → Fuel pressure       (uniform from training range)
  sampled       → Coolant pressure    (uniform from training range)
"""

from __future__ import annotations

import os
import pickle
import random
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Model loading (singleton)
# ---------------------------------------------------------------------------
def _resolve_model_path() -> Path:
    """Resolve the model path from env var or sensible defaults."""
    env_path = os.getenv("MODEL_PATH")
    if env_path:
        return Path(env_path)
    # Try project root relative to CWD first (local dev with `uvicorn` from root)
    cwd_relative = Path.cwd() / "ml_core" / "models" / "hhmodel.pkl"
    if cwd_relative.exists():
        return cwd_relative
    # Fall back to __file__-relative (4 levels up: core → app → backend → fleet)
    return Path(__file__).resolve().parents[3] / "ml_core" / "models" / "hhmodel.pkl"


_MODEL_PATH = _resolve_model_path()

_model: Any = None  # lazy singleton


def _load_model() -> Any:
    global _model
    if _model is None:
        if not _MODEL_PATH.exists():
            raise FileNotFoundError(
                f"Model file not found at {_MODEL_PATH}. "
                "Ensure hhmodel.pkl is placed in ml_core/models/."
            )
        with open(_MODEL_PATH, "rb") as f:
            _model = pickle.load(f)
    return _model


# ---------------------------------------------------------------------------
# Training-data feature ranges (for sampling missing fields)
# ---------------------------------------------------------------------------
_FEATURE_RANGES = {
    "Engine rpm": (61.0, 2239.0),
    "Lub oil pressure": (0.003384, 7.265566),
    "Fuel pressure": (0.003187, 21.138326),
    "Coolant pressure": (0.002483, 7.478505),
    "lub oil temp": (71.321974, 89.580796),
    "Coolant temp": (61.673325, 195.527912),
    "Temperature_difference": (-22.669427, 119.008526),
}

# Ordered feature list matching the model's training schema
_FEATURE_ORDER = [
    "Engine rpm",
    "Lub oil pressure",
    "Fuel pressure",
    "Coolant pressure",
    "lub oil temp",
    "Coolant temp",
    "Temperature_difference",
]

# PRD constants
_W1 = 0.7
_W2 = 0.3
_MILEAGE_INTERVAL = 10_000.0


def build_feature_vector(
    rpm: float,
    engine_temp: float,
    brake_temp: float,
    oil_pressure: float,
) -> pd.DataFrame:
    """
    Map the 4 PRD telemetry fields to the model's 7-feature schema.
    Missing fields (Fuel pressure, Coolant pressure) are sampled uniformly
    from their empirical training-data ranges.
    """
    temp_diff = float(engine_temp) - float(brake_temp)
    features = {
        "Engine rpm": float(rpm),
        "Lub oil pressure": float(oil_pressure),
        "Fuel pressure": random.uniform(*_FEATURE_RANGES["Fuel pressure"]),
        "Coolant pressure": random.uniform(*_FEATURE_RANGES["Coolant pressure"]),
        "lub oil temp": float(brake_temp),
        "Coolant temp": float(engine_temp),
        "Temperature_difference": temp_diff,
    }
    return pd.DataFrame([features])[_FEATURE_ORDER]


def compute_failure_probability(
    rpm: float,
    engine_temp: float,
    brake_temp: float,
    oil_pressure: float,
) -> float:
    """Return P_fail ∈ [0, 1] from the trained model."""
    model = _load_model()
    df = build_feature_vector(rpm, engine_temp, brake_temp, oil_pressure)
    proba: np.ndarray = model.predict_proba(df)
    # Column 1 = probability of class 1 (failure)
    return float(proba[0, 1])


def compute_risk_score(
    p_fail: float,
    mileage_current: int,
    mileage_last_serviced: int,
) -> float:
    """
    R = w1 * P_fail + w2 * ((M_current - M_last) / M_interval)

    Clamped to [0, 1] so it stays interpretable as a probability-like score.
    """
    mileage_ratio = (mileage_current - mileage_last_serviced) / _MILEAGE_INTERVAL
    r = _W1 * p_fail + _W2 * mileage_ratio
    return float(np.clip(r, 0.0, 1.0))


def run_inference_pipeline(
    rpm: float,
    engine_temp: float,
    brake_temp: float,
    oil_pressure: float,
    mileage_current: int,
    mileage_last_serviced: int,
) -> tuple[float, float]:
    """
    Convenience wrapper.

    Returns
    -------
    (p_fail, risk_score) : tuple[float, float]
    """
    p_fail = compute_failure_probability(rpm, engine_temp, brake_temp, oil_pressure)
    risk_score = compute_risk_score(p_fail, mileage_current, mileage_last_serviced)
    return p_fail, risk_score
