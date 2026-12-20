"""Private object storage. All bearer credentials stay in the server process."""

import hashlib
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

import requests
from flask import abort, current_app

from . import storage

PART = 4 * 1024**2
BUCKET = "studio-videos"
_lock = threading.Lock()


def parts(key, size):
    if not re.fullmatch("[0-9a-f]{32}", key) or not 16 <= size <= storage.LIMIT:
        abort(400)
    return [
        (f"{BUCKET}/{key}/{i:03}.mp4", min(PART, size - offset))
        for i, offset in enumerate(range(0, size, PART))
    ]


def headers(config):
    with _lock:
        if config.get("STORAGE_UNTIL", 0) < time.monotonic():
            cred = config["BUCKET_LOGIN"]
            res = requests.post(
                config["AUTH_URL"] + "/auth/v1/token?grant_type=password",
                json=cred,
                headers={"apikey": config["AUTH_KEY"]},
                timeout=10,
                allow_redirects=False,
            )
            if res.status_code != 200:
                abort(503, "Armazenamento temporariamente indisponível.")
            data = res.json()
            config["STORAGE_TOKEN"] = data["access_token"]
            config["STORAGE_UNTIL"] = time.monotonic() + min(2400, int(data["expires_in"]) - 90)
        return {"Authorization": "Bearer " + config["STORAGE_TOKEN"], "apikey": config["AUTH_KEY"]}


def endpoint(operation, path, **opts):
    cfg = current_app.config
    base = cfg["AUTH_URL"] + "/storage/v1/object/"
    try:
        response = requests.request(
            "GET" if operation == "authenticated/" else "POST",
            base + operation + path,
            headers=headers(cfg),
            timeout=(7, 40),
            allow_redirects=False,
            **opts,
        )
    except requests.RequestException:
        abort(503, "Conexão com o armazenamento interrompida.")
    if response.status_code != 200:
        response.close()
        if response.status_code == 401:
            cfg["STORAGE_UNTIL"] = 0
        abort(503, "Não foi possível acessar o vídeo. Tente de novo.")
    return response


def sign(path, write=False):
    op = "upload/sign/" if write else "sign/"
    with endpoint(op, path, json={} if write else {"expiresIn": 600}) as res:
        data = res.json()
    url = data["url" if write else "signedURL"]
    if not url.startswith("/object/" + op + path + "?token=") or urlsplit(url).netloc:
        abort(502, "Endereço de arquivo inválido.")
    return current_app.config["AUTH_URL"] + "/storage/v1" + url


def links(key, size, write=False):
    files = parts(key, size)
    if len(files) == 1:
        return [sign(files[0][0], write)]
    application = current_app._get_current_object()

    def make_link(file):
        with application.app_context():
            return sign(file[0], write)

    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(make_link, files))


def grant(item):
    return {
        "chunk": PART,
        "parts": links(item["id"], item["size"], True),
        "ticket": storage.signer("bucket").dumps(item),
    }


def manifest(asset):
    return {
        "size": asset["size_bytes"],
        "sha": asset["sha"],
        "parts": links(asset["id"], asset["size_bytes"]),
    }


def confirm(ticket):
    item = storage.read("bucket", ticket)
    digest = hashlib.sha256()
    for i, (path, expected) in enumerate(parts(item["id"], item["size"])):
        with endpoint("authenticated/", path, stream=True) as stream:
            length = 0
            for block in stream.iter_content(512 * 1024):
                if not i and not length and block[4:8] != b"ftyp":
                    abort(400, "Use um arquivo MP4 ou MOV.")
                length += len(block)
                if length > expected:
                    abort(400, "Tamanho inválido.")
                digest.update(block)
            if length != expected:
                abort(400, "Transferência incompleta.")
    return {"receipt": storage.signer("receipt").dumps(dict(**item, sha=digest.hexdigest()))}
