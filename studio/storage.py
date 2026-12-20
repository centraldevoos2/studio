"""Direct media transfers. Only the storage process needs access to files."""

import hashlib
import os
import shutil
import tempfile
import threading
import uuid
from pathlib import Path

from flask import Blueprint, abort, request, send_file
from flask import current_app as app
from itsdangerous import BadData, URLSafeTimedSerializer

files = Blueprint("files", __name__)
LIMIT = 290 * 1024**2
_reservation = threading.Lock()


def reserve(root, output, size):
    """Count active uploads too. A single storage process owns this directory."""
    maximum = app.config.get("MEDIA_MAX_BYTES", 0)
    floor = app.config.get("MEDIA_MIN_FREE_BYTES", 0)
    if not maximum and not floor:
        return True
    with _reservation:
        used = 0
        for path in root.iterdir():
            try:
                used += path.stat().st_size
            except FileNotFoundError:
                continue
        if (maximum and used + size > maximum) or shutil.disk_usage(root).free < floor + size:
            return False
        if hasattr(os, "posix_fallocate"):
            os.posix_fallocate(output.fileno(), 0, size)
        else:
            output.truncate(size)
        return True


def signer(purpose):
    return URLSafeTimedSerializer(
        app.config["MEDIA_SECRET"],
        salt="studio/v1/" + purpose,
        signer_kwargs={"digest_method": hashlib.sha256},
    )


def read(purpose, ticket, age=1800):
    try:
        return signer(purpose).loads(ticket, max_age=age)
    except BadData:
        abort(403)


def url(op, claims):
    return app.config["MEDIA_ORIGIN"] + "/files/" + signer(op).dumps(claims)


def upload(size, **info):
    if type(size) != int or not 16 <= size <= LIMIT:
        abort(400, "Arquivo fora do limite.")
    item = dict(id=uuid.uuid4().hex, size=size, **info)
    if app.config.get("BUCKET_LOGIN"):
        from .bucket import grant
        from .db import one

        used = one("SELECT COALESCE(SUM(size_bytes),0) AS total FROM assets")["total"]
        if used + size > app.config.get("BUCKET_MAX_BYTES", 950_000_000):
            abort(409, "Sem espaço para esta versão. Confira a capacidade no Supabase.")
        return grant(item)
    return dict(url=url("write", item))


@files.after_request
def cors(res):
    res.headers.update(
        {
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Access-Control-Allow-Origin": app.config["ORIGIN"],
            "Access-Control-Allow-Methods": "GET, HEAD, PUT",
            "Access-Control-Allow-Headers": "Content-Type, Range",
            "Referrer-Policy": "no-referrer",
        }
    )
    return res


@files.route("/files/<ticket>", methods=["GET", "PUT"])
def transfer(ticket):
    root = Path(app.config["MEDIA_ROOT"])
    if request.method != "PUT":
        item = read("read", ticket, 600)
        return send_file(
            root / item["id"],
            mimetype="video/mp4",
            conditional=True,
            as_attachment=item.get("download", False),
            download_name=item["id"] + ".mp4",
        )
    item = read("write", ticket)
    if request.content_length != item["size"] or request.content_length > LIMIT:
        abort(400)
    target = root / item["id"]
    if target.exists():
        abort(409)
    digest = hashlib.sha256()
    fd, tmp = tempfile.mkstemp(dir=root)
    try:
        with os.fdopen(fd, "wb") as output:
            if not reserve(root, output, item["size"]):
                return {"error": "Sem espaço para este vídeo. O acervo foi preservado."}, 507
            while chunk := request.stream.read(1024 * 1024):
                if output.tell() == 0 and chunk[4:8] != b"ftyp":
                    abort(400, "Use um vídeo MP4 ou MOV com cabeçalho ftyp.")
                digest.update(chunk)
                output.write(chunk)
            if output.tell() != item["size"]:
                abort(400)
            output.flush()
            os.fsync(fd)
        try:
            os.link(tmp, target)
        except FileExistsError:
            abort(409)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return dict(receipt=signer("receipt").dumps(dict(**item, sha=digest.hexdigest())))


def storage_app():
    from flask import Flask

    service = Flask(__name__, static_folder=None)
    service.config.update(
        ORIGIN=os.environ["STUDIO_ORIGIN"],
        MEDIA_SECRET=os.environ["STUDIO_MEDIA_SECRET"],
        MEDIA_ROOT=os.environ["STUDIO_MEDIA_ROOT"],
        MAX_CONTENT_LENGTH=LIMIT,
        MEDIA_MAX_BYTES=int(os.getenv("STUDIO_MEDIA_MAX_BYTES", "0")),
        MEDIA_MIN_FREE_BYTES=int(os.getenv("STUDIO_MEDIA_MIN_FREE_BYTES", "0")),
    )
    if len(service.config["MEDIA_SECRET"]) < 40 or not Path(service.config["MEDIA_ROOT"]).is_absolute():
        raise RuntimeError("Configure um segredo privado e um diretório absoluto.")
    if min(service.config["MEDIA_MAX_BYTES"], service.config["MEDIA_MIN_FREE_BYTES"]) < 0:
        raise RuntimeError("Limite inválido.")
    service.register_blueprint(files)
    return service
