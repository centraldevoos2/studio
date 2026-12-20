"""Direct media transfers. Only the storage process needs access to files."""

import hashlib
import os
import tempfile
import uuid
from pathlib import Path

from flask import Blueprint, abort, request, send_file
from flask import current_app as app
from itsdangerous import BadData, URLSafeTimedSerializer

files = Blueprint("files", __name__)
LIMIT = 290 * 1024**2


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
    return dict(url=url("write", dict(id=uuid.uuid4().hex, size=size, **info)))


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
    digest = hashlib.sha256()
    fd, tmp = tempfile.mkstemp(dir=root)
    try:
        with os.fdopen(fd, "wb") as output:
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
    )
    if len(service.config["MEDIA_SECRET"]) < 40 or not Path(service.config["MEDIA_ROOT"]).is_absolute():
        raise RuntimeError("Configure um segredo privado e um diretório absoluto.")
    service.register_blueprint(files)
    return service
