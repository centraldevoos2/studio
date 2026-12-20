import pytest

from worker import encoder
from worker.notebook import Replan


@pytest.mark.parametrize("device,codec", [("nvidia", "h264_nvenc"), ("intel", "h264_qsv")])
def test_gpu_retry_keeps_parameters(monkeypatch, device, codec):
    monkeypatch.setenv("STUDIO_ENCODER", device)
    monkeypatch.delenv("STUDIO_GPU_FFMPEG", raising=False)
    calls = []

    def fake(cmd, timeout):
        calls.append(cmd)
        if len(calls) == 1:
            raise Replan("unavailable")

    encoder.render(["ffmpeg", "-i", "original.mp4"], ["out.mp4"], fake, Replan, "2")
    assert len(calls) == 2 and codec in calls[0] and "libx264" in calls[1]
    assert all(cmd[1:3] == ["-i", "original.mp4"] and cmd[-1] == "out.mp4" for cmd in calls)


def test_cpu_default(monkeypatch):
    monkeypatch.delenv("STUDIO_ENCODER", raising=False)
    monkeypatch.setenv("STUDIO_GPU_FFMPEG", "unexpected")
    calls = []
    encoder.render(["ffmpeg"], ["out.mp4"], lambda cmd, _: calls.append(cmd), Replan, "4")
    assert len(calls) == 1 and "libx264" in calls[0]
    with pytest.raises(ValueError):
        encoder.binary("nvidia")
