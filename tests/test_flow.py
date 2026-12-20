import secrets
import sqlite3
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from studio.app import TZ, make
from studio.local import build, member
from worker import quota

DATA = b"\0\0\0\x18ftyp" + b"0" * 200


@pytest.fixture
def env(tmp_path):
    cfg = build(tmp_path)
    a = make(cfg)
    a.testing = True
    password = secrets.token_urlsafe(24)
    for name in ["editor", "admin"]:
        member(cfg, name, name, password)
    return a, cfg, password


class Team:
    def __init__(self, env, name="editor"):
        a, self.cfg, password = env
        self.client = a.test_client()
        self.headers = {"X-Studio": "1", "Origin": self.cfg["ORIGIN"]}
        assert self.post("login", user=name, password=password)["role"] == name

    def post(self, path, code=200, **data):
        res = self.client.post("/api/" + path, json=data, headers=self.headers)
        assert res.status_code == code, (path, res.status_code, res.data)
        return res.json

    def worker(self, path, lease="", code=200, **payload):
        res = self.client.post(
            "/api/machine/" + path,
            json=payload,
            headers={"Authorization": "Bearer " + self.cfg["WORKER"], "X-Lease": lease},
        )
        assert res.status_code == code, (res.status_code, res.data)
        return res.json

    def put(self, grant, video=DATA):
        path = urlsplit(grant["url"]).path
        receipt = self.client.put(path, data=video)
        assert receipt.status_code == 200
        assert self.client.put(path, data=video).status_code == 409
        return receipt.json

    def source(self):
        x = self.put(self.post("uploads", name="test.mp4", profile="demo", size=len(DATA)))
        r = self.post("uploads/finish", **x)
        assert self.post("uploads/finish", **x) == r
        return r["id"]

    def edit(self, key):
        jid = str(uuid.uuid4())
        args = dict(id=jid, source=key, kind="edit", plan={"velocidade": 1.2}, prompt="1.2x")
        self.post("job", **args)
        self.post("job", **args)
        return jid

    def done(self, key):
        jid = self.edit(key)
        j = self.worker("next")["job"]
        lease = j["lease"]
        assert j["id"] == jid
        grant = self.worker(
            "status/" + jid, lease, title="Edited", caption="Test", answer="Done", size=len(DATA)
        )
        r = self.put(grant)
        out = self.worker("finish/" + jid, lease, **r)
        self.worker("finish/" + jid, lease, 409, **r)
        return out["id"]


def test_login_roles(env):
    a, cfg, pwd = env
    assert a.test_client().get("/api/state").status_code == 401
    team = Team(env)
    assert team.client.get("/api/admin/activity").status_code == 403
    assert team.client.post("/api/tutorial", json={"action": "completed"}).status_code == 403
    assert team.client.post("/api/machine/next", json={}).status_code == 403
    team.post("tutorial", action="completed")
    assert team.client.get("/api/state").json["guideSeen"]
    assert len(Team(env, "admin").client.get("/api/admin/activity").json["entries"]) >= 3
    team.post("logout")
    assert team.client.get("/api/state").status_code == 401


def test_direct_video(env):
    t = Team(env)
    key = t.source()
    assert t.client.get(urlsplit(t.client.get("/api/media/" + key).location).path).data == DATA
    assert env[0].test_client().get("/api/media/" + key).status_code == 401
    assert t.client.get("/files/invalid").status_code == 403
    t.post("uploads/finish", 403, receipt="forged")
    t.post("uploads", 400, name="a.mp4", size=300 * 1024**2, profile="demo")
    assert (
        t.client.put(
            urlsplit(t.post("uploads", name="b.mp4", size=len(DATA), profile="demo")["url"]).path,
            data=b"x" * len(DATA),
        ).status_code
        == 400
    )


def test_worker_disconnect(env, monkeypatch):
    t = Team(env)
    jid = t.edit(t.source())
    j = t.worker("next")["job"]
    assert t.worker("next")["job"] is None
    t.worker("next", j["lease"], id=jid)
    import studio.app as server

    clock = server.now()
    monkeypatch.setattr(server, "now", lambda: clock + 245)
    again = t.worker("next")["job"]
    assert again["attempt"] == 2 and j["lease"] != again["lease"]
    t.worker("status/" + jid, j["lease"], 409, answer="Old")
    t.worker("status/" + jid, again["lease"], error=True, answer="Network")
    assert not t.worker("next")["job"]
    monkeypatch.setattr(server, "now", lambda: clock + 860)
    assert t.worker("next")["job"]["attempt"] == 3


def test_approval_race_and_version(env):
    t = Team(env)
    orig = t.source()
    prev = t.done(orig)
    v = t.done(prev)
    t.post("caption/" + prev, 409, previous="Test", caption="Too late")
    t.post("caption/" + v, previous="Test", caption="OK")
    when = (datetime.now(TZ) + timedelta(days=2)).strftime("%Y-%m-%dT12:00")
    args = dict(profile="demo", version=2, confirm=v, when=when, previous="Test")
    t.post("approve/" + v, 409, **args)
    args.update(previous="OK")
    other = Team(env, "admin")

    def approve(c):
        return c.client.post("/api/approve/" + v, json=args, headers=c.headers).status_code

    with ThreadPoolExecutor(2) as executor:
        assert sorted(executor.map(approve, [t, other])) == [200, 409]
    with sqlite3.connect(t.cfg["DB"]) as conn:
        assert conn.execute("SELECT mode FROM calendar").fetchall() == [("simulation",)]
    assert t.client.get(urlsplit(t.client.get("/api/media/" + orig).location).path).data == DATA
    v2 = t.done(t.source())
    t.post("approve/" + v2, 409, profile="demo", version=1, confirm=v2, when=when, previous="Test")


def test_no_subscription_no_ai(env):
    t = Team(env)
    t.post("job", id=str(uuid.uuid4()), kind="chat", prompt="test", source=t.source())
    assert not t.worker("next")["job"]
    assert not quota.allowed({})
    facts = dict(
        limitId="codex",
        spendControlReached=False,
        credits=dict(hasCredits=False, balance=0, unlimited=False),
        primary=dict(usedPercent=10),
    )
    assert quota.allowed(dict(ordinaryUsageAllowed=True, rateLimits=facts))
    facts["credits"]["hasCredits"] = True
    assert not quota.allowed(dict(ordinaryUsageAllowed=True, rateLimits=facts))


def test_isolated_teams(env, tmp_path):
    t = Team(env)
    second = make(build(tmp_path / "second", 5942))
    second.testing = True
    other = second.test_client()
    grant = t.post("uploads", profile="demo", name="a.mp4", size=len(DATA))
    assert other.put(urlsplit(grant["url"]).path, data=DATA).status_code == 403
    other.set_cookie("studio", t.client.get_cookie("studio").value)
    assert other.get("/api/state").status_code == 401


def test_loopback_media_only(monkeypatch):
    from studio.app import origin

    local = "http://127.0.0.1:5942"
    monkeypatch.setenv("STUDIO_MEDIA_ORIGIN", local)
    assert origin("STUDIO_MEDIA_ORIGIN") == local
    monkeypatch.setenv("STUDIO_ORIGIN", local)
    with pytest.raises(RuntimeError):
        origin("STUDIO_ORIGIN")
    for value in [local + "@example.org", "http://example.org", "http://127.0.0.1:80", local + "/"]:
        monkeypatch.setenv("STUDIO_MEDIA_ORIGIN", value)
        with pytest.raises(RuntimeError):
            origin("STUDIO_MEDIA_ORIGIN")


@pytest.mark.parametrize(
    "primary,secondary,ok",
    [
        (89, None, True),
        (90, None, False),
        (100, None, False),
        (89, 90, False),
        (90, 10, False),
        (10, 89, True),
        (None, 10, False),
    ],
)
def test_account_limit(monkeypatch, primary, secondary, ok):
    facts = dict(
        limitId="codex",
        spendControlReached=False,
        credits=dict(hasCredits=False, balance=0, unlimited=False),
        primary=dict(usedPercent=primary),
        secondary=None if secondary is None else dict(usedPercent=secondary),
    )
    monkeypatch.setattr(quota, "read", lambda: dict(ordinaryUsageAllowed=True, rateLimits=facts))
    if ok:
        quota.check()
    else:
        with pytest.raises(RuntimeError):
            quota.check()


def test_one_login_only(env):
    from werkzeug.security import generate_password_hash

    app, cfg, password = env
    team = Team(env, "admin")
    with sqlite3.connect(cfg["DB"]) as con:
        uid = con.execute("SELECT uid FROM members WHERE login='admin'").fetchone()[0]
    common = secrets.token_urlsafe(20)
    app.config["SHARED_ACCESS"] = dict(user="sample", uid=uid, hash=generate_password_hash(common))
    assert team.client.get("/api/me").status_code == 401
    team.post("login", 401, user="admin", password=password)
    team.post("login", 401, user="editor", password=common)
    team.post("login", 401, user="sample", password=password)
    assert team.post("login", user="sample", password=common)["shared"]
    assert team.client.get("/api/me").json["user"] == "sample"
    audit = team.client.get("/api/admin/activity").json
    assert audit["entries"][0]["actor"] == "sample"
    assert [p["login"] for p in audit["people"]] == ["sample"]
    with sqlite3.connect(cfg["DB"]) as con:
        con.execute("UPDATE members SET active=0 WHERE uid=?", (uid,))
    assert team.client.get("/api/state").status_code == 401
    team.post("login", 403, user="sample", password=common)
    with pytest.raises(RuntimeError):
        make(dict(cfg, SHARED_ACCESS={}))


def test_media_binding(tmp_path):
    from worker import notebook

    path = tmp_path / "media.json"
    link = notebook.Connection("https://example.org", "http://127.0.0.1:5942", secrets.token_urlsafe(40))
    for origin, secret in [("https://other.example", secrets.token_urlsafe(40)), (link.origin, link.token)]:
        notebook.save(
            path, dict(STUDIO_ORIGIN=origin, STUDIO_MEDIA_SECRET=secret, STUDIO_MEDIA_ROOT=str(tmp_path))
        )
        with pytest.raises(ValueError):
            notebook.start_media(link, path)


def test_storage_quota_and_download(env):
    app, cfg, _ = env
    app.config["MEDIA_MAX_BYTES"] = len(DATA)
    client = Team(env)
    key = client.source()
    grant = client.post("uploads", name="other.mp4", profile="demo", size=len(DATA))
    assert client.client.put(urlsplit(grant["url"]).path, data=DATA).status_code == 507
    path = urlsplit(client.client.get("/api/media/" + key).location).path
    partial = client.client.get(path, headers={"Range": "bytes=1-6"})
    assert partial.status_code == 206 and partial.data == DATA[1:7]
    assert client.client.get(path).data == DATA
    assert len(list(Path(cfg["MEDIA_ROOT"]).iterdir())) == 1


def test_media_path_and_source(env, monkeypatch, tmp_path):
    from studio.app import origin
    from worker.notebook import Connection

    url = "https://storage.example/studio-media/v1"
    monkeypatch.setenv("STUDIO_MEDIA_ORIGIN", url)
    assert origin("STUDIO_MEDIA_ORIGIN") == url
    Connection("https://app.example", url, "example")
    with pytest.raises(ValueError):
        Connection("https://app.example", url + "/other", "example")
    app, _, _ = env
    assert app.test_client().get("/api/source").status_code == 401
    team = Team(env)
    monkeypatch.setattr("studio.app.__file__", str(tmp_path / "app.py"))
    assert team.client.get("/api/source").status_code == 404
    (tmp_path / "release.zip").write_bytes(b"code-only")
    archive = team.client.get("/api/source")
    assert archive.data == b"code-only"
    assert archive.mimetype == "application/zip"
    assert "attachment" in archive.headers["Content-Disposition"]


def test_video_over_function_body_limit(env):
    client = Team(env)
    data = DATA + b"x" * (6 * 1024**2)
    grant = client.post("uploads", profile="demo", name="six.mp4", size=len(data))
    url = urlsplit(grant["url"]).path
    r = client.client.put(url, data=data, content_type="application/octet-stream")
    assert r.status_code == 200
    asset = client.post("uploads/finish", **r.json)
    path = urlsplit(client.client.get("/api/media/" + asset["id"] + "?download=1").location).path
    media = client.client.get(path)
    assert media.data == data
    assert "attachment" in media.headers["Content-Disposition"]
    assert client.client.get(url).status_code == 403
    assert client.client.get(path + "a").status_code == 403


def test_linked_catalog(env, monkeypatch):
    from werkzeug.security import generate_password_hash

    from studio import official

    app, cfg, _ = env
    client = Team(env, "admin")
    secret = secrets.token_hex(32)
    password = secrets.token_hex(10)
    app.config["CATALOG"] = {
        "key": secret,
        "origin": "https://example.org",
        "approval": generate_password_hash(password),
    }
    catalog_id = "a-" + "b" * 10
    assert client.client.get("/api/media/" + catalog_id).location.startswith(
        "https://example.org/media/" + catalog_id + "?t="
    )
    calls = []

    def dispatch(path, body=None, params=None):
        if path == "state":
            return dict(
                items=[
                    dict(
                        id=catalog_id,
                        boneco="demo",
                        criado_em="2026-01-10",
                        status="aprovado",
                        agendado_para="2026-01-11 10:00",
                    )
                ],
                jobs=[],
                uploads=[],
                profiles=cfg["PROFILES"],
                slots={},
                handles={},
                online=True,
                recovery=[],
                clock="2026-01-11 10:01",
            )
        calls.append((path, body))
        return {"ok": True}

    monkeypatch.setattr(official, "call", dispatch)
    st = client.client.get("/api/state").json
    assert st["official"] and st["archiveOnline"] and st["items"][0]["pendingCheck"]
    client.post("approve/" + catalog_id, code=403, live=True, approvalPassword="wrong")
    client.post("approve/" + catalog_id, code=409, approvalPassword=password)
    client.post("approve/" + "c" * 32, code=409, live=True, approvalPassword=password)
    assert not calls
    client.post("approve/" + catalog_id, live=True, approvalPassword=password)
    assert calls == [("approve/" + catalog_id, {"live": True})]
    client.post("job", id=str(uuid.uuid4()), kind="edit", source=catalog_id, prompt="ajuste")
    assert calls[-1][0] == "job"
    assert client.worker("next")["job"] is None
    client.post("logout")
    assert client.client.get("/api/media/" + catalog_id).status_code == 401
