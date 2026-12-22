"""Acces strict read-only la baza SQLite a scannerului."""
from contextlib import contextmanager
from pathlib import Path

from flask import Flask
from sqlalchemy import event

import app.models  # noqa: F401  (inregistreaza toate modelele)
from app.extensions import db


class DatabaseNotFoundError(RuntimeError):
    """Fisierul bazei de date nu exista."""


def create_readonly_app(db_path):
    """Aplicatie Flask minimala, fara rute si fara scrieri, legata la baza in mod read-only."""
    path = Path(db_path).expanduser().resolve()
    if not path.is_file():
        raise DatabaseNotFoundError(f"Baza de date nu exista: {path}")

    flask_app = Flask("scan_prod_mcp")
    flask_app.config.update(
        SQLALCHEMY_DATABASE_URI=f"sqlite:///file:{path.as_posix()}?mode=ro&uri=true",
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )
    db.init_app(flask_app)
    with flask_app.app_context():
        @event.listens_for(db.engine, "connect")
        def _query_only(dbapi_connection, _record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA query_only = ON")
            cursor.close()
    return flask_app


@contextmanager
def read_session(flask_app):
    """Context pentru un apel de tool: sesiune proaspata, inchisa la final, fara commit."""
    with flask_app.app_context():
        try:
            yield db.session
        finally:
            db.session.rollback()
            db.session.remove()
