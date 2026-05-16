from __future__ import annotations

from datetime import date

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import db


class Client(db.Model):
    __tablename__ = "clients"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fio: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    car_brand: Mapped[str | None] = mapped_column(String(80), nullable=True)
    car_model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    engine: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    body_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    license_plate: Mapped[str | None] = mapped_column(String(24), nullable=True, index=True)
    current_mileage: Mapped[int | None] = mapped_column(Integer, nullable=True)

    service_history: Mapped[list["ServiceHistory"]] = relationship(
        back_populates="client",
        cascade="all, delete-orphan",
        order_by="desc(ServiceHistory.service_date), desc(ServiceHistory.id)",
    )

    __table_args__ = (
        CheckConstraint("current_mileage IS NULL OR current_mileage >= 0", name="ck_clients_current_mileage_nonneg"),
    )


class Oil(db.Model):
    __tablename__ = "oils"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    oil_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # motor/transmission/...
    interval_km: Mapped[int] = mapped_column(Integer, nullable=False)
    viscosity: Mapped[str | None] = mapped_column(String(32), nullable=True)

    __table_args__ = (
        CheckConstraint("interval_km > 0", name="ck_oils_interval_positive"),
    )


class Filter(db.Model):
    __tablename__ = "filters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    filter_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)  # oil/air/cabin
    oem_number: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    applicable_engine: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    interval_km: Mapped[int] = mapped_column(Integer, nullable=False, default=10000)

    __table_args__ = (
        CheckConstraint("interval_km > 0", name="ck_filters_interval_positive"),
    )


class ServiceFilter(db.Model):
    __tablename__ = "service_filters"

    service_id: Mapped[int] = mapped_column(ForeignKey("service_history.id", ondelete="CASCADE"), primary_key=True)
    filter_id: Mapped[int] = mapped_column(ForeignKey("filters.id", ondelete="CASCADE"), primary_key=True)

    __table_args__ = (UniqueConstraint("service_id", "filter_id", name="uq_service_filter"),)


class ServiceHistory(db.Model):
    __tablename__ = "service_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("clients.id", ondelete="CASCADE"), nullable=False, index=True)
    oil_id: Mapped[int | None] = mapped_column(ForeignKey("oils.id", ondelete="SET NULL"), nullable=True, index=True)
    service_date: Mapped[date] = mapped_column(Date, nullable=False, default=date.today, index=True)
    mileage_at_service: Mapped[int] = mapped_column(Integer, nullable=False)
    next_recommended_mileage: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    master_note: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    client: Mapped[Client] = relationship(back_populates="service_history")
    oil: Mapped[Oil | None] = relationship()
    filters: Mapped[list[Filter]] = relationship(
        secondary="service_filters",
        lazy="selectin",
        order_by="Filter.filter_type, Filter.name",
    )

    __table_args__ = (
        CheckConstraint("mileage_at_service >= 0", name="ck_service_mileage_nonneg"),
        CheckConstraint("next_recommended_mileage >= mileage_at_service", name="ck_service_next_ge_current"),
    )

