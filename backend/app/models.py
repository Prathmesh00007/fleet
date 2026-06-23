"""
models.py — SQLAlchemy ORM models matching the PRD relational schema.
"""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    ForeignKey,
    Integer,
    Numeric,
    String,
    TIMESTAMP,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database import Base


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    vin: Mapped[str] = mapped_column(String(17), unique=True, nullable=False, index=True)
    model: Mapped[str] = mapped_column(String(50), nullable=False)
    # Active | Requires Inspection | Out of Service
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Active")
    mileage: Mapped[int] = mapped_column(Integer, nullable=False)
    last_serviced_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, default=datetime.utcnow
    )

    telemetry_logs: Mapped[list["TelemetryLog"]] = relationship(
        "TelemetryLog", back_populates="vehicle", lazy="select"
    )
    maintenance_tickets: Mapped[list["MaintenanceTicket"]] = relationship(
        "MaintenanceTicket", back_populates="vehicle", lazy="select"
    )

    def __repr__(self) -> str:
        return f"<Vehicle vin={self.vin} status={self.status}>"


class TelemetryLog(Base):
    __tablename__ = "telemetry_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    vehicle_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("vehicles.id"), nullable=False, index=True
    )
    timestamp: Mapped[datetime] = mapped_column(TIMESTAMP, nullable=False)
    rpm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    engine_temp: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    brake_temp: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)
    oil_pressure: Mapped[float | None] = mapped_column(Numeric(5, 2), nullable=True)

    vehicle: Mapped["Vehicle"] = relationship("Vehicle", back_populates="telemetry_logs")

    def __repr__(self) -> str:
        return f"<TelemetryLog vehicle_id={self.vehicle_id} ts={self.timestamp}>"


class MaintenanceTicket(Base):
    __tablename__ = "maintenance_tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    vehicle_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("vehicles.id"), nullable=False, index=True
    )
    # Pending | Dispatched | Resolved
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Pending")
    failure_probability: Mapped[float | None] = mapped_column(Numeric(4, 3), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, default=datetime.utcnow
    )
    resolved_at: Mapped[datetime | None] = mapped_column(TIMESTAMP, nullable=True)

    vehicle: Mapped["Vehicle"] = relationship(
        "Vehicle", back_populates="maintenance_tickets"
    )

    def __repr__(self) -> str:
        return f"<MaintenanceTicket vehicle_id={self.vehicle_id} status={self.status}>"
