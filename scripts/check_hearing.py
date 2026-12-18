"""Offline audio check. Synthesize to file only, never open the real microphone."""

import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import soundfile as sf
import win32com.client

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import hearing
import voice


class End(BaseException):
    pass


def free_talk(local, audio, rate):
    blocks = iter(audio.reshape(-1, rate // 25))

    class Device:
        def __init__(self, **kw):
            assert kw["samplerate"] == rate

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, n):
            b = next(blocks, None)
            if b is None:
                raise End
            return b.reshape(-1, 1), False

    results = []
    app = SimpleNamespace(
        local=local,
        store=SimpleNamespace(cfg={"language": "zh-CN", "mode": "free"}),
        emit=lambda *a, **k: None,
        player=SimpleNamespace(busy=False),
        dispatch=results.append,
    )
    with (
        patch.object(hearing.threading.Thread, "start"),
        patch.object(
            hearing, "source", return_value={"name": "fake", "rate": rate, "index": 123}
        ),
        patch.object(hearing.sd, "InputStream", Device),
    ):
        mic = hearing.Hearing(app)
        mic.toggle(True)
        try:
            mic.audio()
        except End:
            pass
        get = mic.pending.get

        def next_task():
            if mic.pending.empty():
                raise End
            return get()

        with patch.object(mic.pending, "get", next_task):
            try:
                mic.decode()
            except End:
                pass
    return "".join(d["text"] for d in results)


def check():
    local = voice.Local()
    with tempfile.TemporaryDirectory() as temp:
        path = str(Path(temp) / "sample.wav")
        speaker = win32com.client.Dispatch("SAPI.SpVoice")
        speaker.Voice = next(
            v for v in speaker.GetVoices() if "Huihui" in v.GetDescription()
        )
        stream = win32com.client.Dispatch("SAPI.SpFileStream")
        stream.Open(path, 3, False)
        try:
            speaker.AudioOutputStream = stream
            speaker.Speak("你好，今天的测试已经完成。", 16)
        finally:
            stream.Close()
        a, sr = sf.read(path)
        for rate in (44100, 48000):
            n = rate // 25
            audio = np.interp(
                np.arange(int(len(a) * rate / sr)) * sr / rate, np.arange(len(a)), a
            )
            audio = audio * 0.0025 / np.sqrt(np.mean(audio**2))
            audio = np.pad(audio, (n * 6, n * 20 + (-len(audio)) % n))
            frames = [hearing.samples(f) for f in audio.reshape(-1, n)]
            heard = local.recognize(
                hearing.builtin(), hearing.normalize(np.concatenate(frames))
            )
            live = free_talk(local, audio, rate)
            print(rate, heard, "VAD", live)
            assert "测试" in live and "完成" in live
            assert "测试" in heard and "完成" in heard


if __name__ == "__main__":
    check()
