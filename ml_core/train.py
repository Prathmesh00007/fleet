"""
ml_core/train.py — Retrains the GBM model on engine_data.csv using the
current scikit-learn / LightGBM version and saves to ml_core/models/hhmodel.pkl.

The existing pkl was serialized with an older sklearn that has been
deprecated (sklearn.ensemble._gb_losses removed in sklearn 1.x).

Features used (from engine_data.csv):
  Engine rpm, Lub oil pressure, Fuel pressure, Coolant pressure,
  lub oil temp, Coolant temp

A synthetic 'Temperature_difference' feature is derived as:
  Coolant temp - lub oil temp

Target:  Engine Condition  (0 = OK, 1 = Failure)
"""

from __future__ import annotations

import pickle
from pathlib import Path

import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, roc_auc_score

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
DATA_PATH  = ROOT / "data" / "engine_data.csv"
MODEL_PATH = ROOT / "ml_core" / "models" / "hhmodel.pkl"

# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------
print(f"Loading data from {DATA_PATH} …")
df = pd.read_csv(DATA_PATH)
print(f"  Shape: {df.shape}")
print(f"  Columns: {list(df.columns)}")
print(f"  Class distribution:\n{df['Engine Condition'].value_counts()}")

# ---------------------------------------------------------------------------
# Feature engineering
# ---------------------------------------------------------------------------
df["Temperature_difference"] = df["Coolant temp"] - df["lub oil temp"]

FEATURES = [
    "Engine rpm",
    "Lub oil pressure",
    "Fuel pressure",
    "Coolant pressure",
    "lub oil temp",
    "Coolant temp",
    "Temperature_difference",
]
TARGET = "Engine Condition"

X = df[FEATURES]
y = df[TARGET]

# ---------------------------------------------------------------------------
# Train / test split
# ---------------------------------------------------------------------------
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)
print(f"\nTrain size: {len(X_train)}  |  Test size: {len(X_test)}")

# ---------------------------------------------------------------------------
# Train GradientBoostingClassifier (matches original GBM approach)
# ---------------------------------------------------------------------------
print("\nTraining GradientBoostingClassifier …")
model = GradientBoostingClassifier(
    n_estimators=200,
    learning_rate=0.1,
    max_depth=4,
    subsample=0.8,
    random_state=42,
    verbose=0,
)
model.fit(X_train, y_train)

# ---------------------------------------------------------------------------
# Evaluate
# ---------------------------------------------------------------------------
y_pred  = model.predict(X_test)
y_proba = model.predict_proba(X_test)[:, 1]

print("\n--- Classification Report ---")
print(classification_report(y_test, y_pred, target_names=["OK", "Failure"]))
print(f"ROC-AUC: {roc_auc_score(y_test, y_proba):.4f}")

# ---------------------------------------------------------------------------
# Save
# ---------------------------------------------------------------------------
MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
with open(MODEL_PATH, "wb") as f:
    pickle.dump(model, f, protocol=5)

print(f"\nModel saved to {MODEL_PATH}")
print("Done.")
