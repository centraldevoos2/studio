import sqlite3
from pathlib import Path

from flask import current_app as app
from flask import g, request


def initialize(path):
    migration = Path(__file__).resolve().parents[1] / "supabase/migrations/0001_studio.sql"
    sql = (
        migration.read_text("utf8")
        .split("SET LOCAL search_path TO studio_private;")[1]
        .split("ALTER TABLE")[0]
    )
    with sqlite3.connect(path) as db:
        db.executescript("BEGIN;\n" + sql + "\nCOMMIT;")


def connect():
    if "db" not in g:
        if app.config["CLOUD"]:
            import psycopg
            from psycopg.rows import dict_row

            g.db = psycopg.connect(
                app.config["DATABASE_URL"],
                sslmode="require",
                connect_timeout=7,
                prepare_threshold=None,
                row_factory=dict_row,
            )
            g.db.execute("SET LOCAL ROLE studio_runtime")
            g.db.execute("SET LOCAL search_path TO studio_private")
            g.db.execute("SET LOCAL statement_timeout='8s'")
            if request.method == "POST":
                g.db.execute("SELECT id FROM node WHERE id=1 FOR UPDATE")
        else:
            g.db = sqlite3.connect(app.config["DB"], timeout=8)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys=ON")
            g.db.execute("BEGIN IMMEDIATE" if request.method == "POST" else "BEGIN")
    return g.db


def run(sql, *args):
    return connect().execute(sql.replace("?", "%s") if app.config["CLOUD"] else sql, args)


def one(sql, *args):
    row = run(sql, *args).fetchone()
    return dict(row) if row else None


def rows(sql, *args):
    return list(map(dict, run(sql, *args).fetchall()))


def finish(resp):
    if "db" in g:
        if resp.status_code < 400:
            g.db.commit()
        else:
            g.db.rollback()
    return resp


def close(exc):
    if "db" in g:
        g.db.close()
