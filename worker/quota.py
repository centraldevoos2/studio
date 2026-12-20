"""Only the Studio worker uses this wrapper. No keys, credit purchases or resets."""

import json
import os
import shutil
import subprocess
import threading
from pathlib import Path

STOP_AT = 90
WAIT = "Franquia do ChatGPT indisponível ou perto do limite. O pedido será retomado automaticamente."


def allowed(response):
    if response.get("ordinaryUsageAllowed") is not True:
        return False
    limits = response.get("rateLimits") or {}
    if (
        limits.get("limitId") != "codex"
        or limits.get("spendControlReached") is not False
        or limits.get("rateLimitReachedType")
    ):
        return False
    # Never use a metered wallet or a pay-per-use plan.
    credits = limits.get("credits") or {}
    if (
        credits.get("unlimited") is not False
        or credits.get("hasCredits") is not False
        or float(credits.get("balance", -1)) != 0
    ):
        return False
    windows = [limits.get("primary")]
    if limits.get("secondary") is not None:
        windows.append(limits["secondary"])
    return all(
        isinstance(w, dict)
        and type(w.get("usedPercent")) in (int, float)
        and 0 <= w["usedPercent"] < STOP_AT
        for w in windows
    )


def check():
    try:
        if allowed(read()):
            return
    except Exception:
        pass
    raise RuntimeError(WAIT)


def read():
    env = clean_env()
    messages = [
        {
            "id": 1,
            "method": "initialize",
            "params": {"clientInfo": {"name": "studio_local", "title": "Studio", "version": "1.0"}},
        },
        {"method": "initialized"},
        {"id": 2, "method": "account/rateLimits/read", "params": {}},
    ]
    cwd = Path(__file__).resolve().parent
    exe = (
        shutil.which("codex.exe")
        or shutil.which("codex")
        or str(Path.home() / "AppData/Local/Programs/OpenAI/Codex/bin/codex.exe")
    )
    if not Path(exe).is_file():
        return {}
    with subprocess.Popen(
        [exe, "app-server", "--listen", "stdio://"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        cwd=cwd,
        env=env,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as proc:

        def send(msg):
            proc.stdin.write(json.dumps(msg).encode() + b"\n")
            proc.stdin.flush()

        alarm = threading.Timer(22, proc.kill)
        alarm.start()
        try:
            send(messages[0])
            for line in proc.stdout:
                obj = json.loads(line)
                if obj.get("id") == 1:
                    send(messages[1])
                    send(messages[2])
                if obj.get("id") == 2:
                    return obj.get("result", {})
        finally:
            alarm.cancel()
            proc.stdin.close()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    return {}


def clean_env():
    safe = {
        "SYSTEMROOT",
        "WINDIR",
        "TEMP",
        "TMP",
        "TMPDIR",
        "HOME",
        "USERPROFILE",
        "APPDATA",
        "LOCALAPPDATA",
        "PATH",
        "PATHEXT",
        "LANG",
        "COMSPEC",
        "PROGRAMFILES",
        "PROGRAMDATA",
        "HOMEDRIVE",
        "HOMEPATH",
    }
    return {k: v for k, v in os.environ.items() if k.upper() in safe}


def ask(prompt, frame):
    import tempfile

    exe = shutil.which("codex.exe") or shutil.which("codex")
    if not exe:
        raise RuntimeError(WAIT)
    with tempfile.TemporaryDirectory() as folder:
        options = dict(cwd=folder, env=clean_env(), capture_output=True)
        account = subprocess.run([exe, "login", "status"], **options, timeout=15)
        if (
            account.returncode
            or b"logged in using chatgpt" not in (account.stdout + account.stderr).lower()
        ):
            raise RuntimeError(WAIT)
        result = Path(folder) / "output.txt"
        cmd = [
            exe,
            "exec",
            "--ignore-user-config",
            "--ephemeral",
            "--model",
            os.environ.get("STUDIO_MODEL", "gpt-6.1-terra"),
            "--skip-git-repo-check",
            "--sandbox",
            "read-only",
            "-c",
            "features.shell_tool=false",
            "-c",
            'web_search="disabled"',
            "-c",
            'model_provider="openai"',
            "--output-last-message",
            str(result),
            "--image",
            str(frame.resolve()),
            "-",
        ]
        check()
        proc = subprocess.run(cmd, input=prompt.encode("utf8"), timeout=360, **options)
        if proc.returncode or not result.is_file():
            raise RuntimeError("A sessão local não concluiu a análise.")
        return result.read_text("utf8")
