"""Offline-only team. No access to production credentials."""

import getpass
import json
import os
import secrets
import sqlite3
import sys
import uuid
from pathlib import Path

from waitress import serve
from werkzeug.security import generate_password_hash

from .app import make
from .db import initialize


def build(path, port=5941):
    path = Path(path).resolve()
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    database = path / "local.sqlite"
    if not database.exists():
        initialize(database)
    secret = path / "local.json"
    if not secret.exists():
        with secret.open("x", encoding="utf8") as f:
            json.dump(
                dict(
                    WORKER=secrets.token_urlsafe(48),
                    MEDIA_SECRET=secrets.token_urlsafe(48),
                    PROFILES={"demo": "Perfil de teste"},
                ),
                f,
            )
        secret.chmod(0o600)
    (path / "media").mkdir(exist_ok=True)
    url = f"http://127.0.0.1:{port}"
    return dict(
        CLOUD=False,
        ORIGIN=url,
        DB=str(database),
        MEDIA_ROOT=str(path / "media"),
        MEDIA_ORIGIN=url,
        **json.loads(secret.read_text("utf8")),
    )


def member(config, user, role, password):
    if not user.strip() or role not in ("admin", "editor") or len(password) < 12:
        raise ValueError("Informe usuário, função e senha com ao menos 12 caracteres.")
    with sqlite3.connect(config["DB"]) as con:
        con.execute(
            "INSERT INTO members(uid,login,role,local_hash) VALUES(?,?,?,?)",
            (uuid.uuid4().hex, user.lower(), role, generate_password_hash(password)),
        )


if __name__ == "__main__":
    if os.getenv("VERCEL"):
        sys.exit("Somente no computador.")
    config = build(Path.home() / ".studio-local")
    if sys.argv[1:2] == ["add"] and len(sys.argv) == 4:
        member(config, sys.argv[2], sys.argv[3], getpass.getpass("Senha privada: "))
    elif sys.argv[1:] == ["serve"]:
        serve(make(config), host="127.0.0.1", port=5941)
    else:
        sys.exit("Use add USUARIO admin|editor ou serve.")
