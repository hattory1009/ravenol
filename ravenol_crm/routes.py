from __future__ import annotations

from datetime import date, datetime

from functools import wraps

from flask import Blueprint, flash, jsonify, redirect, render_template, request, session, url_for
from sqlalchemy import and_, func, or_, select

from .db import db
from .models import Client, Filter, Oil, ServiceHistory


bp = Blueprint("main", __name__)

APP_PASSWORD = "ravenol2026"


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if session.get("auth") is True:
            return fn(*args, **kwargs)
        return redirect(url_for("main.login", next=request.path))

    return wrapper


@bp.before_app_request
def _protect_all_routes():
    # allow static and auth endpoints
    if request.path.startswith("/static/"):
        return None
    if request.endpoint in {"main.login", "main.login_post"}:
        return None
    if session.get("auth") is True:
        return None
    # allow health check style root? requirement: вход по паролю — защищаем всё
    if request.endpoint is None:
        return None
    return redirect(url_for("main.login", next=request.path))


@bp.get("/login")
def login():
    return render_template("login.html", next=(request.args.get("next") or "/"))


@bp.post("/login")
def login_post():
    password = request.form.get("password") or ""
    if password == APP_PASSWORD:
        session["auth"] = True
        dest = request.form.get("next") or "/"
        return redirect(dest)
    flash("Неверный пароль.", "danger")
    return redirect(url_for("main.login", next=(request.form.get("next") or "/")))


@bp.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("main.login"))


def _parse_int(value: str | None) -> int | None:
    if value is None:
        return None
    value = value.strip()
    if value == "":
        return None
    try:
        return int(value)
    except ValueError:
        return None


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


@bp.get("/")
@login_required
def dashboard():
    q = (request.args.get("q") or "").strip()

    recent_clients = db.session.execute(select(Client).order_by(Client.id.desc()).limit(10)).scalars().all()

    # latest service per client (by max(id) is ok here because insert order == chronology for this app)
    latest_service_sq = (
        select(ServiceHistory.client_id, func.max(ServiceHistory.id).label("latest_id"))
        .group_by(ServiceHistory.client_id)
        .subquery()
    )

    latest_services = (
        db.session.execute(
            select(ServiceHistory, Client)
            .join(latest_service_sq, ServiceHistory.id == latest_service_sq.c.latest_id)
            .join(Client, Client.id == ServiceHistory.client_id)
        )
        .all()
    )

    soon = [
        {"client": client, "service": service}
        for (service, client) in latest_services
        if client.current_mileage is not None
        and service.next_recommended_mileage <= int(client.current_mileage) + 1000
    ]
    soon.sort(key=lambda x: x["service"].next_recommended_mileage)
    soon = soon[:20]

    search_results: list[Client] = []
    if q:
        like = f"%{q}%"
        search_results = (
            db.session.execute(
                select(Client)
                .where(or_(Client.fio.ilike(like), Client.license_plate.ilike(like)))
                .order_by(Client.fio.asc())
                .limit(50)
            )
            .scalars()
            .all()
        )

    return render_template(
        "dashboard.html",
        q=q,
        recent_clients=recent_clients,
        soon=soon,
        search_results=search_results,
    )


@bp.get("/clients")
@login_required
def clients_list():
    q = (request.args.get("q") or "").strip()
    stmt = select(Client).order_by(Client.fio.asc(), Client.id.desc())
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Client.fio.ilike(like), Client.license_plate.ilike(like)))
    clients = db.session.execute(stmt.limit(200)).scalars().all()
    return render_template("clients_list.html", clients=clients, q=q)


@bp.get("/clients/new")
@login_required
def client_new():
    return render_template(
        "client_form.html",
        form_mode="new",
        client=None,
        service_date=date.today().isoformat(),
    )


@bp.post("/clients/new")
@login_required
def client_create():
    fio = (request.form.get("fio") or "").strip()
    if not fio:
        flash("ФИО обязательно.", "danger")
        return redirect(url_for("main.client_new"))

    client = Client(
        fio=fio,
        phone=(request.form.get("phone") or "").strip() or None,
        car_brand=(request.form.get("car_brand") or "").strip() or None,
        car_model=(request.form.get("car_model") or "").strip() or None,
        engine=(request.form.get("engine") or "").strip() or None,
        body_type=(request.form.get("body_type") or "").strip() or None,
        year=_parse_int(request.form.get("year")),
        license_plate=(request.form.get("license_plate") or "").strip().upper() or None,
        current_mileage=_parse_int(request.form.get("current_mileage")),
    )
    if client.current_mileage is None:
        flash("Текущий пробег обязателен (целое число).", "danger")
        return redirect(url_for("main.client_new"))

    oil_id = _parse_int(request.form.get("oil_id"))
    oil = db.session.get(Oil, oil_id) if oil_id else None
    if oil is None:
        flash("Выберите масло.", "danger")
        return redirect(url_for("main.client_new"))

    service_date_val = _parse_date(request.form.get("service_date")) or date.today()
    master_note = (request.form.get("master_note") or "").strip() or None
    filter_ids = request.form.getlist("filter_ids")
    selected_filters: list[Filter] = []
    if filter_ids:
        int_ids = [int(x) for x in filter_ids if str(x).isdigit()]
        if int_ids:
            selected_filters = (
                db.session.execute(select(Filter).where(Filter.id.in_(int_ids)).order_by(Filter.filter_type.asc(), Filter.name.asc()))
                .scalars()
                .all()
            )

    client.service_history.append(
        ServiceHistory(
            oil=oil,
            service_date=service_date_val,
            mileage_at_service=int(client.current_mileage),
            next_recommended_mileage=int(client.current_mileage) + int(oil.interval_km),
            filters=selected_filters,
            master_note=master_note,
        )
    )

    db.session.add(client)
    db.session.commit()
    flash("Клиент создан и замена зафиксирована.", "success")
    return redirect(url_for("main.client_profile", client_id=client.id))


@bp.get("/clients/<int:client_id>")
@login_required
def client_profile(client_id: int):
    client = db.session.get(Client, client_id)
    if client is None:
        flash("Клиент не найден.", "warning")
        return redirect(url_for("main.clients_list"))
    return render_template("client_profile.html", client=client)


@bp.get("/clients/<int:client_id>/edit")
@login_required
def client_edit(client_id: int):
    client = db.session.get(Client, client_id)
    if client is None:
        flash("Клиент не найден.", "warning")
        return redirect(url_for("main.clients_list"))

    return render_template(
        "client_form.html",
        form_mode="edit_only",
        client=client,
        service_date=date.today().isoformat(),
    )


@bp.post("/clients/<int:client_id>/edit")
@login_required
def client_update_only(client_id: int):
    client = db.session.get(Client, client_id)
    if client is None:
        flash("Клиент не найден.", "warning")
        return redirect(url_for("main.clients_list"))

    fio = (request.form.get("fio") or "").strip()
    if not fio:
        flash("ФИО обязательно.", "danger")
        return redirect(url_for("main.client_edit", client_id=client_id))

    current_mileage = _parse_int(request.form.get("current_mileage"))
    if current_mileage is None:
        flash("Текущий пробег обязателен (целое число).", "danger")
        return redirect(url_for("main.client_edit", client_id=client_id))

    client.fio = fio
    client.phone = (request.form.get("phone") or "").strip() or None
    client.car_brand = (request.form.get("car_brand") or "").strip() or None
    client.car_model = (request.form.get("car_model") or "").strip() or None
    client.engine = (request.form.get("engine") or "").strip() or None
    client.body_type = (request.form.get("body_type") or "").strip() or None
    client.year = _parse_int(request.form.get("year"))
    client.license_plate = (request.form.get("license_plate") or "").strip().upper() or None
    client.current_mileage = current_mileage

    db.session.commit()
    flash("Данные клиента сохранены. История замен без изменений.", "success")
    return redirect(url_for("main.client_profile", client_id=client_id))


@bp.get("/clients/<int:client_id>/service/new")
@login_required
def client_service_new(client_id: int):
    client = db.session.get(Client, client_id)
    if client is None:
        flash("Клиент не найден.", "warning")
        return redirect(url_for("main.clients_list"))
    return render_template(
        "client_form.html",
        form_mode="service",
        client=client,
        service_date=date.today().isoformat(),
    )


@bp.post("/clients/<int:client_id>/service/new")
@login_required
def client_add_service(client_id: int):
    client = db.session.get(Client, client_id)
    if client is None:
        flash("Клиент не найден.", "warning")
        return redirect(url_for("main.clients_list"))

    current_mileage = _parse_int(request.form.get("current_mileage"))
    if current_mileage is None:
        flash("Укажите пробег на визите (целое число).", "danger")
        return redirect(url_for("main.client_service_new", client_id=client_id))

    oil_id = _parse_int(request.form.get("oil_id"))
    oil = db.session.get(Oil, oil_id) if oil_id else None
    if oil is None:
        flash("Выберите жидкость из каталога.", "danger")
        return redirect(url_for("main.client_service_new", client_id=client_id))

    client.current_mileage = current_mileage

    service_date_val = _parse_date(request.form.get("service_date")) or date.today()
    master_note = (request.form.get("master_note") or "").strip() or None
    filter_ids = request.form.getlist("filter_ids")
    selected_filters: list[Filter] = []
    if filter_ids:
        int_ids = [int(x) for x in filter_ids if str(x).isdigit()]
        if int_ids:
            selected_filters = (
                db.session.execute(select(Filter).where(Filter.id.in_(int_ids)).order_by(Filter.filter_type.asc(), Filter.name.asc()))
                .scalars()
                .all()
            )

    db.session.add(
        ServiceHistory(
            client=client,
            oil=oil,
            service_date=service_date_val,
            mileage_at_service=int(current_mileage),
            next_recommended_mileage=int(current_mileage) + int(oil.interval_km),
            filters=selected_filters,
            master_note=master_note,
        )
    )

    db.session.commit()
    flash("Замена добавлена в историю.", "success")
    return redirect(url_for("main.client_profile", client_id=client_id))


@bp.post("/clients/<int:client_id>/delete")
@login_required
def client_delete(client_id: int):
    client = db.session.get(Client, client_id)
    if client is None:
        flash("Клиент не найден.", "warning")
        return redirect(url_for("main.clients_list"))
    db.session.delete(client)
    db.session.commit()
    flash("Клиент удалён.", "success")
    return redirect(url_for("main.clients_list"))


@bp.get("/admin/oils")
@login_required
def admin_oils():
    oils = db.session.execute(select(Oil).order_by(Oil.oil_type.asc(), Oil.viscosity.asc().nulls_last(), Oil.name.asc())).scalars().all()
    return render_template("admin_oils.html", oils=oils)


@bp.post("/admin/oils")
@login_required
def admin_oils_add():
    name = (request.form.get("name") or "").strip()
    oil_type = (request.form.get("oil_type") or "").strip()
    interval_km = _parse_int(request.form.get("interval_km"))
    viscosity = (request.form.get("viscosity") or "").strip() or None

    if not name or not oil_type or not interval_km:
        flash("Заполните: название, тип, интервал (км).", "danger")
        return redirect(url_for("main.admin_oils"))

    existing = db.session.execute(select(Oil).where(Oil.name == name)).scalar_one_or_none()
    if existing:
        flash("Такое масло уже есть в каталоге.", "warning")
        return redirect(url_for("main.admin_oils"))

    db.session.add(Oil(name=name, oil_type=oil_type, interval_km=int(interval_km), viscosity=viscosity))
    db.session.commit()
    flash("Масло добавлено.", "success")
    return redirect(url_for("main.admin_oils"))


@bp.get("/admin/oils/<int:oil_id>/edit")
@login_required
def admin_oil_edit(oil_id: int):
    oil = db.session.get(Oil, oil_id)
    if oil is None:
        flash("Позиция не найдена.", "warning")
        return redirect(url_for("main.admin_oils"))
    return render_template("admin_oil_edit.html", oil=oil)


@bp.post("/admin/oils/<int:oil_id>/edit")
@login_required
def admin_oil_edit_post(oil_id: int):
    oil = db.session.get(Oil, oil_id)
    if oil is None:
        flash("Позиция не найдена.", "warning")
        return redirect(url_for("main.admin_oils"))

    name = (request.form.get("name") or "").strip()
    oil_type = (request.form.get("oil_type") or "").strip()
    interval_km = _parse_int(request.form.get("interval_km"))
    viscosity = (request.form.get("viscosity") or "").strip() or None

    if not name or not oil_type or not interval_km:
        flash("Заполните: название, тип, интервал (км).", "danger")
        return redirect(url_for("main.admin_oil_edit", oil_id=oil_id))

    dup = db.session.execute(select(Oil).where(and_(Oil.name == name, Oil.id != oil_id))).scalars().first()
    if dup:
        flash("Такое название уже есть в каталоге.", "warning")
        return redirect(url_for("main.admin_oil_edit", oil_id=oil_id))

    oil.name = name
    oil.oil_type = oil_type
    oil.interval_km = int(interval_km)
    oil.viscosity = viscosity
    db.session.commit()
    flash("Позиция обновлена.", "success")
    return redirect(url_for("main.admin_oils"))


@bp.get("/admin/filters")
@login_required
def admin_filters():
    filters = db.session.execute(select(Filter).order_by(Filter.filter_type.asc(), Filter.name.asc())).scalars().all()
    return render_template("admin_filters.html", filters=filters)


@bp.post("/admin/filters")
@login_required
def admin_filters_add():
    name = (request.form.get("name") or "").strip()
    filter_type = (request.form.get("filter_type") or "").strip()
    oem_number = (request.form.get("oem_number") or "").strip() or None
    applicable_engine = (request.form.get("applicable_engine") or "").strip() or None
    interval_km = _parse_int(request.form.get("interval_km"))

    if not name or not filter_type or not interval_km:
        flash("Заполните: название, тип, интервал (км).", "danger")
        return redirect(url_for("main.admin_filters"))

    db.session.add(
        Filter(
            name=name,
            filter_type=filter_type,
            oem_number=oem_number,
            applicable_engine=applicable_engine,
            interval_km=int(interval_km),
        )
    )
    db.session.commit()
    flash("Фильтр добавлен.", "success")
    return redirect(url_for("main.admin_filters"))


@bp.get("/api/filters")
@login_required
def api_filters():
    filter_type = (request.args.get("type") or "").strip()
    engine = (request.args.get("engine") or "").strip()
    q = (request.args.get("q") or "").strip()

    stmt = select(Filter)
    conds = []
    if filter_type:
        conds.append(Filter.filter_type == filter_type)
    if engine:
        conds.append(or_(Filter.applicable_engine.is_(None), Filter.applicable_engine.ilike(f"%{engine}%")))
    if q:
        like = f"%{q}%"
        conds.append(or_(Filter.oem_number.ilike(like), Filter.name.ilike(like)))
    if conds:
        stmt = stmt.where(and_(*conds))
    limit = _parse_int(request.args.get("limit"))
    if limit is None or limit < 1 or limit > 500:
        limit = 500
    stmt = stmt.order_by(Filter.filter_type.asc(), Filter.name.asc()).limit(limit)

    rows = db.session.execute(stmt).scalars().all()
    return jsonify(
        [
            {
                "id": f.id,
                "name": f.name,
                "filter_type": f.filter_type,
                "oem_number": f.oem_number,
                "applicable_engine": f.applicable_engine,
                "interval_km": f.interval_km,
            }
            for f in rows
        ]
    )


@bp.get("/api/oils")
@login_required
def api_oils():
    oil_type = (request.args.get("type") or "").strip()
    q = (request.args.get("q") or "").strip()

    stmt = select(Oil)
    conds = []
    if oil_type:
        conds.append(Oil.oil_type == oil_type)
    if q:
        like = f"%{q}%"
        conds.append(or_(Oil.name.ilike(like), Oil.viscosity.ilike(like)))
    if conds:
        stmt = stmt.where(and_(*conds))
    stmt = stmt.order_by(Oil.viscosity.asc().nulls_last(), Oil.name.asc()).limit(300)

    rows = db.session.execute(stmt).scalars().all()
    return jsonify(
        [
            {
                "id": o.id,
                "name": o.name,
                "oil_type": o.oil_type,
                "interval_km": o.interval_km,
                "viscosity": o.viscosity,
            }
            for o in rows
        ]
    )

