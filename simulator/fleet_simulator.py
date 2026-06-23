"""
fleet_simulator.py — Multithreaded mock IoT telemetry emitter.

Simulates 5 distinct fleet vehicles, each running on its own thread.
Every iteration generates random bounded sensor metrics and POSTs them
concurrently to the FleetOps-AI backend telemetry endpoint.

Usage:
    python simulator/fleet_simulator.py [--interval SECONDS] [--url BASE_URL]
"""

from __future__ import annotations

import argparse
import random
import sys
import threading
import time
from datetime import datetime, timezone

import requests

# ---------------------------------------------------------------------------
# Fleet definitions — 5 distinct vehicles
# ---------------------------------------------------------------------------
FLEET = [
    {"vin": "1FM5K8F81HGA00001", "model": "Ford Transit 2023",      "mileage_start": 12000},
    {"vin": "2T3BFREV4JW000002", "model": "Toyota Corolla 2024",    "mileage_start": 5400},
    {"vin": "3VWFE21C04M000003", "model": "VW Passat 2022",         "mileage_start": 34200},
    {"vin": "4T1BF1FK5EU000004", "model": "Tesla Model 3 2023",     "mileage_start": 8900},
    {"vin": "5NPE24AF9FH000005", "model": "Hyundai Sonata 2024",    "mileage_start": 21000},
]

# Bounded metric ranges that match the model's expected input distribution
METRIC_RANGES = {
    "rpm":          (500,   3500),
    "engine_temp":  (70.0,  120.0),
    "brake_temp":   (40.0,  95.0),
    "oil_pressure": (20.0,  80.0),
}

# ANSI colour codes for terminal output
COLOURS = ["\033[94m", "\033[92m", "\033[93m", "\033[96m", "\033[95m"]
RESET   = "\033[0m"
RED     = "\033[91m"
GREEN   = "\033[92m"
YELLOW  = "\033[93m"

# ---------------------------------------------------------------------------
# Simulator thread
# ---------------------------------------------------------------------------

def simulate_vehicle(
    vehicle: dict,
    colour: str,
    base_url: str,
    interval: float,
    stop_event: threading.Event,
) -> None:
    """Worker thread: continuously post telemetry for one vehicle."""
    vin   = vehicle["vin"]
    model = vehicle["model"]
    mileage = vehicle["mileage_start"]
    short_vin = vin[-6:]

    session = requests.Session()
    endpoint = f"{base_url}/api/v1/telemetry"

    while not stop_event.is_set():
        # --- Generate metrics ---
        rpm         = random.randint(*METRIC_RANGES["rpm"])
        engine_temp = round(random.uniform(*METRIC_RANGES["engine_temp"]), 2)
        brake_temp  = round(random.uniform(*METRIC_RANGES["brake_temp"]),  2)
        oil_pressure = round(random.uniform(*METRIC_RANGES["oil_pressure"]), 2)
        mileage += random.randint(0, 5)  # small increment each tick

        payload = {
            "vin": vin,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "metrics": {
                "rpm": rpm,
                "engine_temp": engine_temp,
                "brake_temp": brake_temp,
                "oil_pressure": oil_pressure,
            },
            "mileage": mileage,
        }

        try:
            resp = session.post(endpoint, json=payload, timeout=5)
            data = resp.json()

            risk   = data.get("risk_score", 0.0)
            p_fail = data.get("failure_probability", 0.0)
            ticket = data.get("ticket_created", False)

            risk_colour = RED if risk >= 0.85 else (YELLOW if risk >= 0.6 else GREEN)
            ticket_str  = f"{RED}⚠ TICKET CREATED{RESET}" if ticket else ""

            print(
                f"{colour}[{short_vin}] {model[:20]:<20}{RESET} | "
                f"RPM:{rpm:4d} | Eng:{engine_temp:5.1f}°C | "
                f"Brk:{brake_temp:5.1f}°C | OilP:{oil_pressure:5.1f} | "
                f"R={risk_colour}{risk:.3f}{RESET} "
                f"P={p_fail:.3f} {ticket_str}"
            )

        except requests.exceptions.ConnectionError:
            print(
                f"{colour}[{short_vin}]{RESET} {RED}⚡ Connection refused — "
                f"is the backend running at {base_url}?{RESET}"
            )
        except Exception as exc:
            print(f"{colour}[{short_vin}]{RESET} {RED}Error: {exc}{RESET}")

        stop_event.wait(interval)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="FleetOps-AI vehicle simulator")
    parser.add_argument(
        "--interval",
        type=float,
        default=2.0,
        help="Seconds between telemetry posts per vehicle (default: 2)",
    )
    parser.add_argument(
        "--url",
        type=str,
        default="http://localhost:8000",
        help="Backend base URL (default: http://localhost:8000)",
    )
    args = parser.parse_args()

    print(
        f"\n{'='*70}\n"
        f"  FleetOps-AI Simulator  |  {len(FLEET)} vehicles  |  "
        f"interval={args.interval}s  |  target={args.url}\n"
        f"{'='*70}\n"
        f"  Press Ctrl+C to stop.\n"
        f"{'='*70}\n"
    )

    stop_event = threading.Event()
    threads: list[threading.Thread] = []

    for idx, vehicle in enumerate(FLEET):
        t = threading.Thread(
            target=simulate_vehicle,
            args=(vehicle, COLOURS[idx], args.url, args.interval, stop_event),
            daemon=True,
            name=f"sim-{vehicle['vin'][-6:]}",
        )
        threads.append(t)

    for t in threads:
        t.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print(f"\n{YELLOW}Stopping simulator …{RESET}")
        stop_event.set()
        for t in threads:
            t.join(timeout=5)
        print(f"{GREEN}Simulator stopped.{RESET}")
        sys.exit(0)


if __name__ == "__main__":
    main()
