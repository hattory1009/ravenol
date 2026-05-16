from __future__ import annotations

from .db import db
from .models import Filter, Oil
from .seed_data.filters_data import FILTERS_CATALOG
from .seed_data.oils_data import OILS_CATALOG


def ensure_catalog_seeded() -> None:
    _seed_oils()
    _seed_filters()
    db.session.commit()


def _seed_oils() -> None:
    existing = {row[0] for row in db.session.query(Oil.name).all()}
    for item in OILS_CATALOG:
        name = item["name"].strip()
        if name in existing:
            continue
        db.session.add(
            Oil(
                name=name,
                oil_type=item["type"],
                interval_km=int(item["interval"]),
                viscosity=(item.get("viscosity") or "").strip() or None,
            )
        )


def _seed_filters() -> None:
    existing = {(r[0], r[1]) for r in db.session.query(Filter.name, Filter.oem_number).all()}
    for item in FILTERS_CATALOG:
        name = item["name"].strip()
        oem = (item.get("oem") or "").strip() or None
        key = (name, oem)
        if key in existing:
            continue
        db.session.add(
            Filter(
                name=name,
                filter_type=item["type"],
                oem_number=oem,
                applicable_engine=(item.get("engine") or "").strip() or None,
                interval_km=int(item["interval"]),
            )
        )

