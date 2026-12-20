"""Optional local H.264 encoders. Never take device or binary settings from jobs."""

import logging
import os
import subprocess
from pathlib import Path


def options(device, threads="4"):
    settings = {
        "cpu": ["libx264", "-crf", "19", "-threads", threads, "-preset", "veryfast"],
        "nvidia": ["h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "19", "-b:v", "0"],
        "intel": ["h264_qsv", "-global_quality", "19"],
    }
    if device not in settings:
        raise ValueError("STUDIO_ENCODER deve ser cpu, nvidia ou intel.")
    return ["-c:v", *settings[device], "-pix_fmt", "nv12" if device == "intel" else "yuv420p"]


def binary(device):
    custom = os.environ.get("STUDIO_GPU_FFMPEG") if device != "cpu" else None
    if custom and (
        not Path(custom).is_absolute()
        or not Path(custom).is_file()
        or Path(custom).stem.lower() != "ffmpeg"
    ):
        raise ValueError("Confira o caminho absoluto de STUDIO_GPU_FFMPEG.")
    return custom or "ffmpeg"


def render(cmd, tail, run, replan, threads):
    device = os.getenv("STUDIO_ENCODER", "cpu").lower()
    if device in {"nvidia", "intel"}:
        try:
            run([binary(device), *cmd[1:], *options(device), *tail], 1800)
            logging.info("Encoder local: %s", device)
            return
        except (replan, ValueError, OSError, subprocess.TimeoutExpired):
            logging.warning("Encoder %s indisponível. Repetindo com CPU.", device)
    run([*cmd, *options("cpu", threads), *tail], 1800)
    logging.info("Encoder local: cpu")


def check(device):
    try:
        result = subprocess.run(
            [
                binary(device),
                "-hide_banner",
                "-loglevel",
                "error",
                "-nostdin",
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=720x1280:rate=30:duration=0.5",
                *options(device),
                "-f",
                "null",
                "-",
            ],
            timeout=30,
            capture_output=True,
        )
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return "falha ao iniciar, confira a instalação e o caminho"
    if result.returncode == 0:
        return "OK"
    return "indisponível · " + result.stderr.decode("utf8", "replace").split("\n")[0][:220]


if __name__ == "__main__":
    for name in ("cpu", "nvidia", "intel"):
        print(name, check(name))
