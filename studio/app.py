import hashlib
import hmac
import json
import os
import re
import secrets
import time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import requests
from flask import Flask, abort, g, jsonify, redirect, request, send_file
from flask import current_app as app
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash

from . import bucket, db, official, storage
from .db import one, rows, run

TZ = ZoneInfo("America/Sao_Paulo")


def now():
    return int(time.time())


def stamp(at=None):
    return datetime.fromtimestamp(now() if at is None else at, TZ).strftime("%Y-%m-%d %H:%M:%S")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def require(ok, code=400, msg="Confira os dados enviados."):
    if not ok:
        abort(code, msg)


def text(key, limit=2000, empty=False):
    value = g.data.get(key)
    require(
        isinstance(value, str) and len(value) <= limit and "\x00" not in value and (empty or value.strip())
    )
    return value.strip()


def audit(event, item="", detail=""):
    run(
        "INSERT INTO audit VALUES((SELECT COALESCE(MAX(id),0)+1 FROM audit),?,?,?,?,?)",
        g.user["login"],
        event,
        item,
        detail,
        stamp(),
    )


def asset(key):
    row = one("SELECT * FROM assets WHERE id=?", key)
    require(row, 404, "Arquivo não encontrado.")
    return row


def describe(a):
    if not a["version"]:
        return {k: a[k] for k in ("id", "name", "profile", "stamp", "size_bytes")}
    return dict(
        id=a["id"],
        titulo=a["name"],
        size_bytes=a["size_bytes"],
        boneco=a["profile"],
        criado_em=a["stamp"],
        versao=a["version"],
        status=a["status"],
        legenda=a["caption"],
        studio_parent=a["parent"],
        studio_family=a["family"],
        agendado_para=a["slot"],
    )


def shared_access():
    access = app.config.get("SHARED_ACCESS")
    if access:
        require(g.user and g.user["uid"] == access["uid"], 403)
        g.user["login"] = access["user"]


def account():
    return dict(
        user=g.user["login"], role=g.user["role"], setup=False, shared=bool(app.config.get("SHARED_ACCESS"))
    )


def before():
    if not app.config["CLOUD"] and request.host not in (
        urlsplit(app.config["ORIGIN"]).netloc,
        "localhost" if app.testing else "",
    ):
        abort(403)
    if not request.path.startswith("/api/"):
        return
    if request.method == "OPTIONS":
        abort(405)
    request.max_content_length = 65536
    if request.content_length and request.content_length > 65536:
        abort(413)
    g.data = request.get_json() if request.method == "POST" else {}
    require(isinstance(g.data, dict))
    if request.path.startswith("/api/machine/"):
        expected = app.config.get("WORKER")
        require(
            expected
            and hmac.compare_digest(request.headers.get("Authorization", ""), "Bearer " + expected),
            403,
        )
        g.user = dict(login="notebook")
        return
    if request.method == "POST":
        require(
            request.headers.get("Origin") == app.config["ORIGIN"]
            and request.headers.get("X-Studio") == "1",
            403,
        )
    if request.endpoint == "login":
        return
    g.session = session_id(request.cookies.get("studio", ""))
    g.user = one(
        "SELECT m.* FROM members m JOIN sessions s ON s.member=m.uid WHERE s.digest=? AND m.active=1 AND s.expires>?",
        g.session,
        now(),
    )
    require(g.user, 401, "Entre novamente.")
    shared_access()


def session_id(sid):
    access = app.config.get("SHARED_ACCESS")
    return digest(access["hash"] + ":" + sid) if access else digest(sid)


def login():
    user = text("user", 200).lower()
    password = g.data.get("password")
    require(isinstance(password, str) and 1 <= len(password) <= 512)
    access = app.config.get("SHARED_ACCESS")
    if access:
        require(
            user == access["user"] and check_password_hash(access["hash"], password),
            401,
            "Confira o usuário e a senha.",
        )
        g.user = one("SELECT * FROM members WHERE uid=? AND active=1", access["uid"])
        shared_access()
    elif app.config["CLOUD"]:
        try:
            result = requests.post(
                app.config["AUTH_URL"] + "/auth/v1/token?grant_type=password",
                json=dict(email=user, password=password),
                headers={"apikey": app.config["AUTH_KEY"]},
                timeout=7,
                allow_redirects=False,
            )
            require(result.status_code == 200, 401, "Acesso indisponível.")
            identity = result.json()["user"]
            require(identity.get("email_confirmed_at") and identity["email"].lower() == user, 403)
            g.user = one("SELECT * FROM members WHERE uid=? AND active=1", identity["id"])
        except (requests.RequestException, ValueError, KeyError):
            abort(503, "Autenticação indisponível.")
    else:
        g.user = one("SELECT * FROM members WHERE login=? AND active=1", user)
        require(
            g.user and g.user["local_hash"] and check_password_hash(g.user["local_hash"], password),
            401,
            "Confira o usuário e a senha.",
        )
    require(g.user, 403, "Usuário sem vínculo com esta equipe.")
    sid = secrets.token_urlsafe(40)
    run("DELETE FROM sessions WHERE expires<=?", now())
    run("INSERT INTO sessions VALUES(?,?,?)", session_id(sid), g.user["uid"], now() + 3600)
    run("UPDATE members SET last_login=? WHERE uid=?", stamp(), g.user["uid"])
    audit("Entrada")
    resp = jsonify(account())
    resp.set_cookie(
        "studio", sid, secure=app.config["CLOUD"], httponly=True, samesite="Strict", max_age=3600
    )
    return resp


def make(config):
    root = Path(__file__).resolve().parents[1] / "public"
    a = Flask(__name__, static_folder=str(root), static_url_path="")
    a.config.update(config)
    link = config.get("CATALOG")
    if link is not None and (
        not isinstance(link, dict)
        or not config.get("BUCKET_LOGIN")
        or not re.fullmatch("https://[a-zA-Z0-9.-]+", link.get("origin", ""))
        or len(link.get("key", "")) < 48
        or (link.get("approval") and not link["approval"].startswith("scrypt:"))
    ):
        raise RuntimeError("Confira o vínculo do catálogo.")
    if config.get("BUCKET_LOGIN") is not None:
        credentials = config["BUCKET_LOGIN"]
        if (
            not config["CLOUD"]
            or config["MEDIA_ORIGIN"] != config["AUTH_URL"]
            or not isinstance(credentials, dict)
            or set(credentials) != {"email", "password"}
            or not all(isinstance(x, str) and x for x in credentials.values())
        ):
            raise RuntimeError("Confira o acesso ao armazenamento privado.")
    access = config.get("SHARED_ACCESS")
    if access is not None and not (
        isinstance(access, dict)
        and set(access) == {"uid", "user", "hash"}
        and all(isinstance(v, str) and v.strip() for v in access.values())
        and re.fullmatch(r"[a-z0-9._-]{3,64}", access["user"])
        and access["hash"].startswith("scrypt:")
    ):
        raise RuntimeError("Configuração de acesso único inválida.")
    if (
        not config.get("PROFILES")
        or not isinstance(config["PROFILES"], dict)
        or not all(
            isinstance(name, str) and name.strip() and re.fullmatch("[a-z0-9_-]{1,64}", key)
            for key, name in config["PROFILES"].items()
        )
    ):
        raise RuntimeError("Configure os perfis da equipe.")
    if not a.config["CLOUD"]:
        if os.getenv("VERCEL") or urlsplit(a.config["ORIGIN"]).hostname != "127.0.0.1":
            raise RuntimeError("Modo local apenas no notebook.")
        a.register_blueprint(storage.files)
    for key in ("WORKER", "MEDIA_SECRET"):
        if len(a.config.get(key, "")) < 40:
            raise RuntimeError("Segredo de instalação inválido.")
    if a.config["WORKER"] == a.config["MEDIA_SECRET"]:
        raise RuntimeError("Use segredos diferentes.")
    a.before_request(before)
    a.after_request(db.finish)
    a.teardown_request(db.close)
    a.post("/api/login")(login)
    a.get("/api/me")(account)

    @a.errorhandler(HTTPException)
    def failure(exc):
        return dict(error=exc.description), exc.code

    @a.after_request
    def headers(res):
        parsed_media = urlsplit(a.config["MEDIA_ORIGIN"])
        media = f"{parsed_media.scheme}://{parsed_media.netloc}"
        if a.config.get("CATALOG"):
            media += " " + a.config["CATALOG"]["origin"]
        res.headers.update(
            {
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": f"default-src 'self'; media-src 'self' blob: {media}; connect-src 'self' {media}; style-src 'self' 'unsafe-inline'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'",
            }
        )
        return res

    @a.get("/")
    def index():
        return redirect("/index.html") if config["CLOUD"] else a.send_static_file("index.html")

    @a.get("/api/source")
    def source_code():
        archive = Path(__file__).with_name("release.zip")
        require(archive.is_file(), 404, "Esta instalação não inclui o pacote de código.")
        return send_file(
            archive,
            as_attachment=True,
            download_name="studio-source.zip",
            mimetype="application/zip",
            conditional=True,
        )

    @a.post("/api/logout")
    def logout():
        run("DELETE FROM sessions WHERE digest=?", g.session)
        audit("Saída")
        resp = jsonify({})
        resp.delete_cookie("studio")
        return resp

    @a.post("/api/tutorial")
    def tutorial():
        action = text("action")
        require(action in ("completed", "skipped"))
        run("UPDATE members SET seen=1 WHERE uid=?", g.user["uid"])
        audit("Tutorial", detail=action)
        return {}

    @a.get("/api/state")
    def state():
        media = rows("SELECT * FROM assets ORDER BY stamp DESC,version DESC")
        jobs = rows(
            "SELECT j.*,m.login FROM jobs j JOIN members m ON j.author=m.uid ORDER BY created DESC LIMIT 250"
        )
        node = one("SELECT pulse,assisted FROM node WHERE id=1")
        online = node["pulse"] > now() - 75
        for j in jobs:
            if j["stage"] == "Fila" and j["plan"] == "null" and not (online and node["assisted"]):
                j["answer"] = "Aguardando conexão do editor com IA."
            for key in ["lease", "meta", "plan"]:
                j.pop(key)
            j.update(
                author=j.pop("login"),
                stamp=j["created"],
                next=stamp(j["due"]) if j["stage"] == "Aguardando" else None,
            )
        slots = {
            k: (datetime.now(TZ) + timedelta(days=1)).strftime("%Y-%m-%d 12:00") for k in config["PROFILES"]
        }
        result = dict(
            profiles=config["PROFILES"],
            handles={},
            slots=slots,
            guideSeen=bool(g.user["seen"]),
            sourceAvailable=Path(__file__).with_name("release.zip").is_file(),
            storageLimit=a.config.get("BUCKET_MAX_BYTES", 950_000_000),
            storageUsed=sum(v["size_bytes"] for v in media),
            partSize=bucket.PART if config.get("BUCKET_LOGIN") else 0,
            remoteMedia=config["MEDIA_ORIGIN"].startswith("https://"),
            clock=stamp()[:16],
            items=[describe(m) for m in media if m["version"]],
            uploads=[describe(m) for m in media if not m["version"]],
            jobs=jobs,
            online=online,
            assisted=bool(online and node["assisted"]),
        )

        return official.merged(result)

    @a.get("/api/admin/activity")
    def activity():
        require(g.user["role"] == "admin", 403)
        if official.enabled() and request.args.get("origin") == "catalog":
            return official.call(
                "admin/activity",
                params={k: request.args.get(k, "") for k in ("user", "event", "before", "day")},
            )
        people = rows("SELECT login,role,last_login,active FROM members ORDER BY login")
        if app.config.get("SHARED_ACCESS"):
            people = [
                dict(login=g.user["login"], role=g.user["role"], last_login=g.user["last_login"], active=1)
            ]
        q = request.args
        conditions = ["id<?"]
        args = [q.get("before", type=int) or 2**63 - 1]
        for f, col in [("user", "actor"), ("event", "event"), ("day", "substr(stamp,1,10)")]:
            if q.get(f):
                conditions.append(col + "=?")
                args.append(q[f])
        entries = rows(
            "SELECT * FROM audit WHERE " + " AND ".join(conditions) + " ORDER BY id DESC LIMIT 51", *args
        )
        return dict(
            entries=entries[:50],
            more=len(entries) > 50,
            people=people,
            actors=[i["actor"] for i in rows("SELECT DISTINCT actor FROM audit")],
            events=[i["event"] for i in rows("SELECT DISTINCT event FROM audit")],
        )

    @a.post("/api/uploads")
    def begin():
        profile = text("profile")
        name = text("name", 220)
        require(profile in config["PROFILES"] and name.lower().endswith((".mp4", ".mov")))
        require(type(g.data.get("size")) is int and g.data["size"] <= 280 * 1024**2, 400)
        return storage.upload(
            g.data.get("size"), kind="source", author=g.user["uid"], name=name, profile=profile
        )

    @a.post("/api/uploads/finish")
    def finish():
        x = storage.read("receipt", text("receipt", 4096))
        require(x["kind"] == "source" and x["author"] == g.user["uid"], 403)
        if not one("SELECT id FROM assets WHERE id=?", x["id"]):
            run(
                "INSERT INTO assets(id,profile,name,stamp,sha,size_bytes,family,version,caption,status) VALUES(?,?,?,?,?,?,?,0,'','original')",
                x["id"],
                x["profile"],
                x["name"],
                stamp(),
                x["sha"],
                x["size"],
                x["id"],
            )
            audit("Envio", x["id"], x["name"])
        return dict(id=x["id"])

    @a.post("/api/check-part")
    def check_part():
        require(config.get("BUCKET_LOGIN"), 404)
        item = storage.read("bucket", text("ticket", 4096))
        require(item["kind"] == "source" and item["author"] == g.user["uid"], 403)
        files = bucket.parts(item["id"], item["size"])
        index = g.data.get("index")
        require(type(index) is int and 0 <= index < len(files))
        path, expected = files[index]
        if "db" in g:
            g.pop("db").close()
        with bucket.endpoint("authenticated/", path, stream=True) as r:
            h = hashlib.sha256()
            size = 0
            for block in r.iter_content(512 * 1024):
                size += len(block)
                require(size <= expected)
                h.update(block)
        require(size == expected)
        return dict(sha=h.hexdigest())

    @a.post("/api/confirm-transfer")
    @a.post("/api/machine/confirm-transfer")
    def check_transfer():
        require(config.get("BUCKET_LOGIN"), 404)
        ticket = text("ticket", 4096)
        item = storage.read("bucket", ticket)
        if request.path.startswith("/api/machine/"):
            require(item["kind"] == "output", 403)
        else:
            require(item["kind"] == "source" and item["author"] == g.user["uid"], 403)
        # Do not hold a Postgres session throughout a potentially large transfer.
        if "db" in g:
            g.pop("db").close()
        return bucket.confirm(ticket)

    @a.get("/api/parts/<key>")
    def parts(key):
        require(config.get("BUCKET_LOGIN"), 404)
        return bucket.manifest(asset(key))

    @a.get("/api/media/<key>")
    def media(key):
        if official.remote(key):
            return official.media(key)
        if config.get("BUCKET_LOGIN"):
            v = asset(key)
            download = request.args.get("download") == "1"
            require(
                v["size_bytes"] <= bucket.PART or (not download and request.args.get("poster") == "1"),
                409,
                "Abra a versão completa pelo painel.",
            )
            path = bucket.parts(v["id"], v["size_bytes"])[0][0]
            return redirect(bucket.sign(path) + ("&download=studio.mp4" if download else ""))
        return redirect(
            storage.url("read", dict(id=asset(key)["id"], download=request.args.get("download") == "1"))
        )

    @a.post("/api/view/<key>")
    def view(key):
        if official.remote(key):
            return official.call("view/" + key, {})
        audit("Visualização", asset(key)["id"])
        return {}

    @a.post("/api/job")
    def job():
        key = text("id")
        require(re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", key))
        kind = text("kind")
        if official.enabled() and (kind == "create" or official.remote(g.data.get("source"))):
            require(kind in ("create", "chat", "edit"))
            return official.call("job", g.data)
        require(kind in ("edit", "chat"))
        v = asset(text("source"))
        prompt = text("prompt", 1900)
        plan = g.data.get("plan")
        if plan is not None:
            require(
                kind == "edit"
                and isinstance(plan, dict)
                and set(plan) <= set(["headline", "modelo", "inicio", "fim", "velocidade", "volume_db"])
            )
        params = (g.user["uid"], v["id"], kind, prompt, json.dumps(plan, sort_keys=True))
        old = one("SELECT author,source,kind,prompt,plan FROM jobs WHERE id=?", key)
        if old:
            require(tuple(old.values()) == params, 409)
            return dict(id=key)
        if kind == "edit":
            editable(v)
        run(
            "INSERT INTO jobs(id,author,source,kind,prompt,plan,created,stage) VALUES(?,?,?,?,?,?,?,'Fila')",
            key,
            *params,
            stamp(),
        )
        audit("Edição" if kind == "edit" else "Sugestão", key)
        return dict(id=key)

    @a.post("/api/retry/<key>")
    def retry(key):
        if official.enabled() and g.data.get("catalog") is True:
            require(re.fullmatch("[a-f0-9-]{32,40}", key))
            return official.call("retry/" + key, {})
        j = one("SELECT * FROM jobs WHERE id=?", key)
        require(j and j["stage"] in ("Aguardando", "Pausado"), 409)
        if j["kind"] == "edit":
            editable(asset(j["source"]), key)
        run("UPDATE jobs SET stage='Fila',due=0 WHERE id=?", key)
        audit("Retomada", key)
        return {}

    @a.post("/api/prepare/<key>")
    def prepare(key):
        require(official.enabled(), 404)
        v = asset(key)
        require(
            not one("SELECT id FROM jobs WHERE source=? AND stage NOT IN ('Pronto','Pausado')", key), 409
        )
        result = official.prepare(v)
        audit("Preparou revisão", key, result["id"])
        return result

    @a.post("/api/<any(caption,approve):action>/<key>")
    def review(action, key):
        if official.remote(key):
            return official.review(action, key)
        if official.enabled() and action == "approve":
            abort(409, "Primeiro envie a versão para a revisão oficial.")
        v = asset(key)
        require(
            v["status"] == "revisar" and v["caption"] == g.data.get("previous"),
            409,
            "A versão ou a legenda mudou. Atualize a tela.",
        )
        editable(v)
        if action == "caption":
            run("UPDATE assets SET caption=? WHERE id=?", text("caption", 4000), key)
            audit("Legenda", key)
            return {}
        require(
            v["caption"]
            and g.data.get("confirm") == key
            and g.data.get("version") == v["version"]
            and text("profile") == v["profile"]
        )
        try:
            slot = datetime.strptime(text("when"), "%Y-%m-%dT%H:%M").replace(tzinfo=TZ)
        except ValueError:
            abort(400)
        require(slot > datetime.now(TZ), 400, "Escolha um horário no futuro.")
        when = slot.strftime("%Y-%m-%d %H:%M")
        require(
            not one(
                "SELECT asset FROM calendar WHERE profile=? AND (slot=? OR sha=?)",
                v["profile"],
                when,
                v["sha"],
            ),
            409,
            "Horário ou vídeo já reservado.",
        )
        run(
            "INSERT INTO calendar VALUES(?,?,?,?,?,?,?,'simulation')",
            key,
            v["family"],
            v["profile"],
            when,
            v["sha"],
            v["caption"],
            g.user["uid"],
        )
        run("UPDATE assets SET status='aprovado',slot=? WHERE id=?", when, key)
        audit("Agenda simulada", key, when)
        return dict(simulation=True)

    machine(a)
    return a


def editable(v, exclude=""):
    require(not one("SELECT asset FROM calendar WHERE family=?", v["family"]), 409, "Família já agendada.")
    require(
        not one(
            "SELECT id FROM jobs WHERE source IN (SELECT id FROM assets WHERE family=?) AND kind='edit' AND stage IN ('Fila','Editando','Aguardando') AND id<>?",
            v["family"],
            exclude,
        ),
        409,
        "Já existe edição em curso.",
    )


def active(key):
    j = one("SELECT * FROM jobs WHERE id=?", key)
    require(
        j
        and j["stage"] == "Editando"
        and j["due"] > now()
        and hmac.compare_digest(j["lease"], digest(request.headers.get("X-Lease", ""))),
        409,
        "Reserva expirada.",
    )
    return j


def machine(a):
    @a.post("/api/machine/next")
    def take():
        run("UPDATE node SET pulse=? WHERE id=1", now())
        if g.data.get("id"):
            j = active(text("id"))
            run("UPDATE jobs SET due=? WHERE id=?", now() + 240, j["id"])
            return {}
        if one("SELECT id FROM jobs WHERE stage='Editando' AND due>?", now()):
            return dict(job=None)
        run("UPDATE node SET assisted=? WHERE id=1", int(g.data.get("assisted") is True))
        extra = "" if g.data.get("assisted") is True else " AND plan<>'null'"
        j = one(
            "SELECT * FROM jobs WHERE stage IN ('Fila','Editando','Aguardando') AND due<=?"
            + extra
            + " ORDER BY created,id LIMIT 1",
            now(),
        )
        if not j:
            return dict(job=None)
        token = secrets.token_urlsafe(32)
        run(
            "UPDATE jobs SET stage='Editando',attempt=attempt+1,due=?,lease=?,meta=NULL WHERE id=?",
            now() + 240,
            digest(token),
            j["id"],
        )
        v = asset(j["source"])
        audit("Reserva", j["id"])
        history = rows(
            "SELECT prompt,answer FROM jobs WHERE source=? AND stage='Pronto' ORDER BY created DESC LIMIT 4",
            v["id"],
        )
        return dict(
            job=dict(
                id=j["id"],
                attempt=j["attempt"] + 1,
                lease=token,
                kind=j["kind"],
                prompt=j["prompt"],
                plan=json.loads(j["plan"]),
                profile=v["profile"],
                source=v["id"],
                sha=v["sha"],
                title=v["name"],
                caption=v["caption"],
                history=history[::-1],
            )
        )

    @a.post("/api/machine/source/<key>")
    def source(key):
        j = active(key)
        if a.config.get("BUCKET_LOGIN"):
            return bucket.manifest(asset(j["source"]))
        return dict(url=storage.url("read", dict(id=j["source"])))

    @a.post("/api/machine/status/<key>")
    def status(key):
        j = active(key)
        answer = text("answer")
        if g.data.get("error"):
            stage = "Pausado" if g.data.get("manual") else "Aguardando"
            due = now() + 60 * [2, 10, 30, 120][min(j["attempt"] - 1, 3)]
            run("UPDATE jobs SET stage=?,answer=?,due=?,lease=NULL WHERE id=?", stage, answer, due, key)
            audit(stage, key)
            return {}
        if j["kind"] == "chat":
            run("UPDATE jobs SET stage='Pronto',answer=?,lease=NULL WHERE id=?", answer, key)
            audit("Sugestão pronta", key)
            return {}
        meta = dict(title=text("title", 140), caption=text("caption", 4000, True), answer=answer)
        run("UPDATE jobs SET meta=? WHERE id=?", json.dumps(meta), key)
        return storage.upload(g.data.get("size"), kind="output", job=key, reservation=j["lease"])

    @a.post("/api/machine/finish/<key>")
    def done(key):
        j = active(key)
        x = storage.read("receipt", text("receipt", 4096))
        require(
            j["meta"] and x["kind"] == "output" and x["job"] == key and x["reservation"] == j["lease"], 409
        )
        meta = json.loads(j["meta"])
        v = asset(j["source"])
        version = one("SELECT max(version) AS v FROM assets WHERE family=?", v["family"])["v"] + 1
        run("UPDATE assets SET status='arquivado' WHERE family=? AND status='revisar'", v["family"])
        run(
            "INSERT INTO assets(id,profile,name,stamp,sha,size_bytes,parent,family,version,caption,status) VALUES(?,?,?,?,?,?,?,?,?,?,'revisar')",
            x["id"],
            v["profile"],
            meta["title"],
            stamp(),
            x["sha"],
            x["size"],
            v["id"],
            v["family"],
            version,
            meta["caption"],
        )
        run(
            "UPDATE jobs SET stage='Pronto',answer=?,result=?,lease=NULL,meta=NULL WHERE id=?",
            meta["answer"],
            x["id"],
            key,
        )
        audit("Versão pronta", x["id"])
        return dict(id=x["id"])


def origin(key):
    value = os.environ[key]
    if key == "STUDIO_MEDIA_ORIGIN" and value == "http://127.0.0.1:5942":
        return value
    if key == "STUDIO_MEDIA_ORIGIN" and value.endswith("/studio-media/v1"):
        if re.fullmatch(r"https://[A-Za-z0-9.-]+(:[0-9]+)?/studio-media/v1", value):
            return value
    parsed = urlsplit(value)
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(:[0-9]+)?", value) or not parsed.hostname:
        raise RuntimeError("Endereço HTTPS inválido.")
    return value


def cloud():
    return make(
        dict(
            CLOUD=True,
            CATALOG=json.loads(os.environ.get("STUDIO_CATALOG", "null")),
            BUCKET_MAX_BYTES=int(os.environ.get("STUDIO_BUCKET_MAX_BYTES", "950000000")),
            BUCKET_LOGIN=json.loads(os.environ.get("STUDIO_BUCKET_LOGIN", "null")),
            SHARED_ACCESS=json.loads(os.environ.get("STUDIO_SHARED_ACCESS", "null")),
            ORIGIN=origin("STUDIO_ORIGIN"),
            AUTH_URL=origin("SUPABASE_URL"),
            AUTH_KEY=os.environ["SUPABASE_PUBLISHABLE_KEY"],
            DATABASE_URL=os.environ["STUDIO_DATABASE_URL"],
            MEDIA_ORIGIN=origin("STUDIO_MEDIA_ORIGIN"),
            MEDIA_SECRET=os.environ["STUDIO_MEDIA_SECRET"],
            WORKER=os.environ["STUDIO_WORKER"],
            PROFILES=json.loads(os.environ["STUDIO_PROFILES"]),
        )
    )
