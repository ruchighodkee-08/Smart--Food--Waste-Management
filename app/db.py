"""SQLite access layer: per-request connection, FK enforcement, file-based migrations."""
import os
import sqlite3
from datetime import datetime
from flask import current_app, g

MIGRATIONS_DIR = os.path.join(os.path.dirname(__file__), "migrations")


def _connect(path):
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def get_db():
    if "db" not in g:
        g.db = _connect(current_app.config["DATABASE"])
    return g.db


def close_db(exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def migrate(path):
    """Apply every unapplied *.sql file in app/migrations in filename order.
    To change the schema later, add e.g. 002_add_column.sql - never edit applied files."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    con = _connect(path)
    con.execute("PRAGMA journal_mode = WAL")
    con.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)")
    done = {r[0] for r in con.execute("SELECT version FROM schema_migrations")}
    for name in sorted(os.listdir(MIGRATIONS_DIR)):
        if name.endswith(".sql") and name not in done:
            with open(os.path.join(MIGRATIONS_DIR, name), encoding="utf-8") as fh:
                con.executescript(fh.read())
            con.execute("INSERT INTO schema_migrations VALUES (?, ?)", (name, datetime.now().isoformat()))
            con.commit()
    con.close()


def init_app(app):
    app.teardown_appcontext(close_db)

    @app.cli.command("init-db")
    def init_db_command():
        migrate(app.config["DATABASE"])
        print("Database ready:", app.config["DATABASE"])
