"""Optional UI and media smoke test. Only loopback, synthetic video and no model calls."""

import hashlib
import secrets
import subprocess
import threading

import pytest
from werkzeug.serving import WSGIRequestHandler, make_server

from studio.app import make
from studio.local import build, member
from studio.storage import storage_app
from worker import notebook


class Quiet(WSGIRequestHandler):
    def log(self, *args, **kwargs):
        pass


@pytest.mark.parametrize("split", [False, True])
def test_render_in_browser(tmp_path, monkeypatch, split):
    pw = pytest.importorskip("playwright.sync_api")
    cfg = build(tmp_path)
    password = secrets.token_urlsafe(20)
    member(cfg, "qa", "admin", password)
    app = make(cfg)
    server = make_server("127.0.0.1", 0, app, threaded=True, request_handler=Quiet)
    origin = "http://127.0.0.1:" + str(server.server_port)
    monkeypatch.setenv("STUDIO_ORIGIN", origin)
    monkeypatch.setenv("STUDIO_MEDIA_SECRET", cfg["MEDIA_SECRET"])
    monkeypatch.setenv("STUDIO_MEDIA_ROOT", str(tmp_path / "media"))
    files = storage_app()
    if split:
        from contextlib import nullcontext
        from types import SimpleNamespace

        from flask import abort, request

        from studio import bucket, storage

        files.after_request(storage.cors)
        data = {}
        failed = set()
        cfg["BUCKET_LOGIN"] = True
        app.config["BUCKET_LOGIN"] = True
        monkeypatch.setattr(bucket, "PART", 65536)

        @files.route("/storage/v1/object/upload/sign/<path:path>", methods=["PUT"])
        @files.route("/storage/v1/object/sign/<path:path>", methods=["GET"])
        def handle(path):
            if request.method == "GET":
                return data[path], 200, {"Content-Type": "video/mp4"}
            if path in data:
                abort(409)
            if path.endswith("/001.mp4") and not failed:
                failed.add(path)
                abort(503)
            data[path] = request.data
            if path.endswith("/000.mp4") and len(data) == 1:
                abort(503)
            return {}

        def endpoint(op, path, **opts):
            if op == "authenticated/":
                if path not in data:
                    abort(503)
                return nullcontext(SimpleNamespace(iter_content=lambda n: [data[path]]))
            name = "url" if op == "upload/sign/" else "signedURL"
            return nullcontext(SimpleNamespace(json=lambda: {name: f"/object/{op}{path}?token=test"}))

        monkeypatch.setattr(bucket, "endpoint", endpoint)
    store = make_server("127.0.0.1", 0, files, threaded=True, request_handler=Quiet)
    remote = "http://127.0.0.1:" + str(store.server_port)
    app.config["AUTH_URL"] = remote
    threading.Thread(target=store.serve_forever, daemon=True).start()
    app.config.update(ORIGIN=origin, MEDIA_ORIGIN=remote)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(notebook.quota, "ask", lambda *_: pytest.fail("Unexpected model call"))
    notebook.setup(notebook.Connection(origin, remote, cfg["WORKER"]), tmp_path / "agent")
    media = tmp_path / "test.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=270x480:rate=30:duration=3.6",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=3.6",
            "-c:v",
            "libx264",
            "-c:a",
            "aac",
            str(media),
        ],
        check=True,
    )
    if split:
        with media.open("ab") as out:
            out.write((65536).to_bytes(4, "big") + b"free" + bytes(65528))
    sha = hashlib.sha256(media.read_bytes()).hexdigest()
    try:
        with pw.sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome")
            page = browser.new_page(viewport={"width": 390, "height": 844})
            page.set_default_timeout(5000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith((origin + "/", remote + "/"))
                    else route.abort()
                ),
            )
            page.goto(origin)
            page.fill("[name=user]", "qa")
            page.fill("[name=password]", password)
            page.click("#signin button")
            page.click("#skipTour")
            page.click("#upload")
            page.set_input_files("input[type=file]", media)
            page.click("#up button")
            page.click('[data-tab="Ajustes"]')
            if split:
                page.wait_for_selector("a[data-download]:visible")
                assert failed
            page.select_option("[name=speed]", "1.2")
            page.fill("[name=gain]", "-2")
            page.click("#adjust button")
            page.wait_for_selector(".bubble.mine")
            assert notebook.run_one()
            page.set_viewport_size(dict(width=1366, height=900))
            page.reload()
            page.click(".card")
            page.locator("video.player").evaluate("""v=>new Promise((resolve,reject)=>{
                if(v.readyState >= 1) return resolve()
                v.addEventListener('loadedmetadata',()=>resolve(),{once:true})
                v.addEventListener('error',()=>reject(new Error('video error')),{once:true})
                setTimeout(()=>reject(new Error('media timeout')),5000)
            })""")
            assert abs(page.locator("video.player").evaluate("(v)=>v.duration") - 3) < 0.18
            with page.expect_download() as dl:
                page.locator("a[download], a[href*='download=1']").filter(has_text="Baixar vídeo").click()
            assert dl.value.path().stat().st_size > 1024
            page.click('[data-tab="Legenda"]')
            page.fill("[name=caption]", "Legenda de teste")
            page.click("#legend button")
            page.wait_for_selector('#toast:text-is("Legenda salva.")')
            page.click('[data-tab="Aprovar"]')
            page.check("#approve input[type=checkbox]")
            page.click("#approve button")
            page.wait_for_selector(".card .status:text-is('Aprovado')")
            page.click("[data-view=audit]")
            page.wait_for_selector("#activity article")
            assert not errors, errors
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            browser.close()
        result = next(notebook.work.glob("*/video.mp4"))
        duration, audio, video = notebook.probe(result)
        assert abs(duration - 3) < 0.18 and abs(float(audio["duration"]) - float(video["duration"])) < 0.09
        if split:
            original = next(iter(data)).rsplit("/", 1)[0]
            assert (
                hashlib.sha256(
                    b"".join(data[k] for k in sorted(data) if k.startswith(original))
                ).hexdigest()
                == sha
            )
        else:
            assert any(
                sha == hashlib.sha256(v.read_bytes()).hexdigest() for v in (tmp_path / "media").iterdir()
            )
    finally:
        store.shutdown()
        store.server_close()
        server.shutdown()
        server.server_close()
