"""Optional link to an existing catalog. The catalog owns the only live calendar."""

import hashlib
import re

import requests
from flask import abort, current_app, g, redirect, request
from itsdangerous import URLSafeTimedSerializer
from werkzeug.security import check_password_hash

from . import bucket


def enabled():
    return bool(current_app.config.get("CATALOG"))


def remote(key):
    return enabled() and isinstance(key, str) and bool(re.fullmatch(r"(?:a|u)-[a-f0-9]{8,40}", key))


def call(path, body=None, params=None):
    cfg = current_app.config["CATALOG"]
    try:
        r = requests.request(
            "POST" if body is not None else "GET",
            cfg["origin"] + "/" + path,
            headers={"X-Studio-Link": cfg["key"]},
            json=body,
            params=params,
            timeout=(6, 90 if path == "import-version" else 20),
            allow_redirects=False,
        )
        result = r.json()
        if not isinstance(result, dict):
            raise ValueError()
    except (requests.RequestException, ValueError):
        abort(503, "Acervo indisponível. Confira o estado antes de repetir.")
    if r.status_code != 200:
        abort(
            r.status_code if r.status_code in (400, 403, 404, 409, 413, 429) else 503,
            result.get("error", "Confira a conexão com o acervo."),
        )
    return result


def media(key):
    cfg = current_app.config["CATALOG"]
    signer = URLSafeTimedSerializer(
        cfg["key"], salt="studio-catalog-v1", signer_kwargs={"digest_method": hashlib.sha256}
    )
    download = request.args.get("download") == "1"
    ticket = signer.dumps([key, download])
    return redirect(cfg["origin"] + "/media/" + key + "?t=" + ticket + ("&download=1" if download else ""))


def merged(local):
    if not enabled():
        return local
    catalog = call("state")
    if set(catalog["profiles"]) != set(current_app.config["PROFILES"]):
        abort(503, "Confira os perfis da instalação.")
    converted = {x["studio_source"]: x["id"] for x in catalog["items"] if x.get("studio_source")}
    for v in catalog["items"] + catalog["uploads"]:
        v["catalog"] = True
        if v.get("status") == "aprovado" and (
            v.get("hold") or (v.get("agendado_para") or "") <= catalog["clock"]
        ):
            v["pendingCheck"] = True
    # Samples and local jobs remain accessible in a separate view.
    samples = [
        x
        for x in local["items"] + local["uploads"]
        if (x.get("boneco") or x.get("profile")) not in catalog["profiles"]
    ]
    for x in samples:
        x["sample"] = True
    for j in catalog["jobs"]:
        j["catalog"] = True
    for j in local["jobs"]:
        if j.get("result") in converted:
            j["result"] = converted[j["result"]]
    local.update(
        official=True,
        approvalLock=bool(current_app.config["CATALOG"].get("approval")),
        archiveOnline=bool(catalog["online"]),
        samples=samples,
        **{k: catalog[k] for k in ("profiles", "slots", "handles", "recovery", "clock")},
    )
    local["items"] = [
        v for v in local["items"] if not v.get("sample") and v["id"] not in converted
    ] + catalog["items"]
    local["uploads"] = [v for v in local["uploads"] if not v.get("sample")] + catalog["uploads"]
    local["items"].sort(key=lambda v: v["criado_em"], reverse=True)
    local["jobs"] = sorted(
        [j for j in local["jobs"] if j.get("profile") in catalog["profiles"]] + catalog["jobs"],
        key=lambda j: j["stamp"],
        reverse=True,
    )
    return local


def review(action, key):
    data = dict(g.data)
    if action == "approve":
        lock = current_app.config["CATALOG"].get("approval")
        secret = data.pop("approvalPassword", "")
        if lock and (
            not isinstance(secret, str) or len(secret) > 200 or not check_password_hash(lock, secret)
        ):
            abort(403, "Confira a senha de aprovação.")
        if data.get("live") is not True:
            abort(409, "Atualize o painel antes de aprovar.")
    return call(action + "/" + key, data)


def prepare(asset):
    if (
        asset["status"] != "revisar"
        or asset["profile"] not in current_app.config["PROFILES"]
        or g.data.get("confirm") != asset["id"]
        or asset["caption"] != g.data.get("previous")
    ):
        abort(409, "Atualize a versão.")
    return call(
        "import-version",
        dict(
            asset=asset["id"],
            family=asset["family"],
            profile=asset["profile"],
            title=asset["name"],
            caption=asset["caption"],
            **bucket.manifest(asset),
        ),
    )
