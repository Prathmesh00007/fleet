"""
dashboard/app.py — FleetOps-AI Streamlit Operational Dashboard.

Polls GET /api/v1/vehicles every 3 seconds to show:
  • Fleet status summary cards
  • Per-vehicle live telemetry metrics
  • Risk score gauges
  • Maintenance ticket log
"""

from __future__ import annotations

import os
import time
from datetime import datetime

import requests
import pandas as pd
import streamlit as st

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
POLL_INTERVAL = 3  # seconds

# ---------------------------------------------------------------------------
# Page setup
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="FleetOps-AI Dashboard",
    page_icon="🚛",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Custom CSS
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

    html, body, [class*="css"] { font-family: 'Inter', sans-serif; }

    .metric-card {
        background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
        border: 1px solid #0f3460;
        border-radius: 12px;
        padding: 16px 20px;
        margin-bottom: 8px;
    }
    .status-active      { color: #4ade80; font-weight: 600; }
    .status-inspection  { color: #fb923c; font-weight: 600; }
    .status-service     { color: #f87171; font-weight: 600; }
    .risk-high   { color: #f87171; font-size: 1.4em; font-weight: 700; }
    .risk-medium { color: #fb923c; font-size: 1.4em; font-weight: 700; }
    .risk-low    { color: #4ade80; font-size: 1.4em; font-weight: 700; }
    .section-header {
        font-size: 1.1em; font-weight: 600; color: #94a3b8;
        text-transform: uppercase; letter-spacing: 0.08em;
        margin-bottom: 8px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.image(
        "https://img.icons8.com/fluency/96/truck.png",
        width=64,
    )
    st.title("FleetOps-AI")
    st.caption("Real-time Predictive Maintenance")
    st.divider()

    status_filter = st.selectbox(
        "Filter by Status",
        ["All", "Active", "Requires Inspection", "Out of Service"],
    )
    auto_refresh = st.toggle("Auto-refresh (3s)", value=True)
    st.divider()

    backend_status_placeholder = st.empty()

# ---------------------------------------------------------------------------
# Data fetch
# ---------------------------------------------------------------------------

def fetch_vehicles(status_filter: str) -> list[dict]:
    params = {}
    if status_filter != "All":
        params["status"] = status_filter
    try:
        resp = requests.get(f"{BACKEND_URL}/api/v1/vehicles", params=params, timeout=5)
        resp.raise_for_status()
        return resp.json()
    except requests.exceptions.ConnectionError:
        return []
    except Exception:
        return []


def fetch_health() -> bool:
    try:
        resp = requests.get(f"{BACKEND_URL}/health", timeout=3)
        return resp.status_code == 200
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Rendering helpers
# ---------------------------------------------------------------------------

def status_badge(status: str) -> str:
    cls = {
        "Active": "status-active",
        "Requires Inspection": "status-inspection",
        "Out of Service": "status-service",
    }.get(status, "status-active")
    return f'<span class="{cls}">{status}</span>'


def risk_badge(r: float) -> str:
    if r >= 0.85:
        return f'<span class="risk-high">⚠ {r:.3f}</span>'
    elif r >= 0.6:
        return f'<span class="risk-medium">⚡ {r:.3f}</span>'
    else:
        return f'<span class="risk-low">✓ {r:.3f}</span>'


def render_vehicle_card(v: dict) -> None:
    lt = v.get("live_telemetry") or {}
    rpm          = lt.get("rpm", "—")
    engine_temp  = lt.get("engine_temp", "—")
    brake_temp   = lt.get("brake_temp", "—")
    oil_pressure = lt.get("oil_pressure", "—")
    op_status    = lt.get("operational_status", "—")
    ts           = lt.get("timestamp", "")

    with st.container():
        st.markdown(
            f"""<div class="metric-card">
            <b style="font-size:1.05em">{v['model']}</b>
            &nbsp;&nbsp;{status_badge(v['status'])}
            <br><small style="color:#64748b">VIN: {v['vin']}</small>
            </div>""",
            unsafe_allow_html=True,
        )
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("RPM",          f"{rpm}")
        c2.metric("Engine Temp",  f"{engine_temp} °C" if engine_temp != "—" else "—")
        c3.metric("Brake Temp",   f"{brake_temp} °C"  if brake_temp  != "—" else "—")
        c4.metric("Oil Pressure", f"{oil_pressure} PSI" if oil_pressure != "—" else "—")

        if ts:
            st.caption(f"Last update: {ts[:19].replace('T', ' ')} UTC  |  Op Status: {op_status}")


# ---------------------------------------------------------------------------
# Main dashboard
# ---------------------------------------------------------------------------

st.markdown("## 🚛 FleetOps-AI — Operational Dashboard")
st.caption(f"Backend: `{BACKEND_URL}`  |  Updated: {datetime.utcnow().strftime('%H:%M:%S')} UTC")

# Header KPI row
kpi_placeholder    = st.empty()
divider_placeholder = st.empty()

# Fleet grid
fleet_placeholder  = st.empty()

# Auto-refresh loop
if auto_refresh:
    rerun_placeholder = st.empty()


def render_dashboard() -> None:
    is_healthy = fetch_health()
    backend_status_placeholder.markdown(
        "🟢 **Backend Online**" if is_healthy else "🔴 **Backend Offline**"
    )

    vehicles = fetch_vehicles(status_filter)

    # KPI summary
    total     = len(vehicles)
    active    = sum(1 for v in vehicles if v["status"] == "Active")
    inspect   = sum(1 for v in vehicles if v["status"] == "Requires Inspection")
    oos       = sum(1 for v in vehicles if v["status"] == "Out of Service")

    with kpi_placeholder.container():
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Total Vehicles",    total)
        k2.metric("Active",            active,   delta=None)
        k3.metric("Needs Inspection",  inspect,  delta=inspect if inspect else None,  delta_color="inverse")
        k4.metric("Out of Service",    oos,      delta=oos     if oos     else None,   delta_color="inverse")

    divider_placeholder.divider()

    if not vehicles:
        fleet_placeholder.info(
            "No vehicles found. Start the simulator to begin ingesting telemetry."
        )
        return

    with fleet_placeholder.container():
        # Vehicle cards
        st.markdown('<p class="section-header">Fleet Overview</p>', unsafe_allow_html=True)
        cols = st.columns(min(len(vehicles), 2))
        for idx, v in enumerate(vehicles):
            with cols[idx % 2]:
                render_vehicle_card(v)

        st.divider()

        # Tabular summary
        st.markdown('<p class="section-header">Telemetry Table</p>', unsafe_allow_html=True)
        rows = []
        for v in vehicles:
            lt = v.get("live_telemetry") or {}
            rows.append({
                "VIN":         v["vin"],
                "Model":       v["model"],
                "Status":      v["status"],
                "Mileage":     v["mileage"],
                "RPM":         lt.get("rpm", "—"),
                "Engine °C":   lt.get("engine_temp", "—"),
                "Brake °C":    lt.get("brake_temp",  "—"),
                "Oil PSI":     lt.get("oil_pressure","—"),
                "Last Update": (lt.get("timestamp","")[:19].replace("T"," ") + " UTC")
                               if lt.get("timestamp") else "—",
            })

        df = pd.DataFrame(rows)
        st.dataframe(df, use_container_width=True, hide_index=True)


# Render once immediately
render_dashboard()

# Auto-refresh via Streamlit rerun
if auto_refresh:
    time.sleep(POLL_INTERVAL)
    st.rerun()
