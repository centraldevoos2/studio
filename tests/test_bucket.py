import hashlib
import secrets
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from flask import Flask
from werkzeug.exceptions import BadGateway, BadRequest, Conflict, Forbidden

from studio import bucket, db, storage


@pytest.fixture
def media(monkeypatch):
    app = Flask(__name__)
    app.config.update(
        MEDIA_SECRET=secrets.token_hex(32), AUTH_URL="https://example.test", BUCKET_LOGIN=True
    )
    monkeypatch.setattr(bucket, "PART", 16)
    monkeypatch.setattr(db, "one", lambda *args: {"total": 0})
    with app.app_context():
        yield app


def test_split_restore_and_receipt(media, monkeypatch):
    blocks = {}

    def fake(op, path, **opts):
        if op == "authenticated/":
            return nullcontext(SimpleNamespace(iter_content=lambda n: [blocks[path]]))
        field = "url" if op == "upload/sign/" else "signedURL"
        return nullcontext(SimpleNamespace(json=lambda: {field: f"/object/{op}{path}?token=test"}))

    monkeypatch.setattr(bucket, "endpoint", fake)
    raw = b"0000ftyp" + bytes(range(27))
    grant = storage.upload(len(raw), kind="source")
    item = storage.read("bucket", grant["ticket"])
    parts = bucket.parts(item["id"], len(raw))
    assert [n for _, n in parts] == [16, 16, 3]
    for i, (path, n) in enumerate(parts):
        assert grant["parts"][i].startswith(
            "https://example.test/storage/v1/object/upload/sign/" + path + "?"
        )
        blocks[path] = raw[i * 16 : i * 16 + n]
    receipt = storage.read("receipt", bucket.confirm(grant["ticket"])["receipt"])
    assert receipt["sha"] == hashlib.sha256(raw).hexdigest()
    assert len(bucket.manifest(dict(id=item["id"], size_bytes=len(raw), sha=receipt["sha"]))["parts"]) == 3
    with pytest.raises(Forbidden):
        bucket.confirm("other" + grant["ticket"])
    blocks[path] = b""
    with pytest.raises(BadRequest):
        bucket.confirm(grant["ticket"])
    blocks[parts[0][0]] = b"x" * 16
    with pytest.raises(BadRequest):
        bucket.confirm(grant["ticket"])


def test_origin_quota_and_key(media, monkeypatch):
    media.config["BUCKET_MAX_BYTES"] = 50
    with pytest.raises(Conflict):
        storage.upload(51)
    with pytest.raises(BadRequest):
        bucket.parts("../not-an-asset", 50)
    monkeypatch.setattr(
        bucket,
        "endpoint",
        lambda *args, **opts: nullcontext(SimpleNamespace(json=lambda: {"url": "https://invalid.test"})),
    )
    with pytest.raises(BadGateway):
        bucket.sign("video", True)
