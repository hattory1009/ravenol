from __future__ import annotations

import os
from pathlib import Path

from flask import Flask
from dotenv import load_dotenv

from .db import db
from .routes import bp as main_bp
from .schema import ensure_schema_updated
from .seed import ensure_catalog_seeded


def create_app() -> Flask:
    load_dotenv()

    app = Flask(__name__, instance_relative_config=True)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-me")

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    db_path = os.environ.get("DATABASE_PATH") or str(Path(app.instance_path) / "ravenol.sqlite3")
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_path}"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

    db.init_app(app)
    app.register_blueprint(main_bp)

    with app.app_context():
        db.create_all()
        ensure_schema_updated()
        ensure_catalog_seeded()

    return app

