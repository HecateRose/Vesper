"""Microphone state machine tests using in-memory device blocks only."""

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import hearing


class StopLoop(BaseException):
    pass


@pytest.fixture
def mic(monkeypatch):
    events = []
    a = SimpleNamespace(
        store=SimpleNamespace(
            cfg={"language": "zh-CN", "mode": "free", "inputDevice": "usb"}
        ),
        emit=lambda ev, **kw: events.append((ev, kw)),
        dispatch=lambda d: events.append(("dispatch", d)),
        local=SimpleNamespace(recognize=lambda p, a: "识别成功"),
        player=SimpleNamespace(busy=False, interrupt=lambda: None),
    )
    monkeypatch.setattr(hearing.threading.Thread, "start", lambda *args: None)
    monkeypatch.setattr(hearing, "builtin", lambda *args: {})
    monkeypatch.setattr(
        hearing,
        "inputs",
        lambda: [dict(id="usb", name="fake", index=4, rate=48000, default=False)],
    )
    m = hearing.Hearing(a)
    m.events = events
    monkeypatch.setattr(
        hearing.time, "sleep", lambda *args: (_ for _ in ()).throw(StopLoop())
    )
    return m


def stream(m, monkeypatch, trigger=None, amplitude=None):
    class Input:
        def __init__(self, device, samplerate, channels, dtype, blocksize):
            assert (device, samplerate, channels, blocksize) == (4, 48000, 1, 1920)
            self.n = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, n):
            self.n += 1
            if trigger:
                trigger(self.n)
            if self.n > 125:
                raise StopLoop()
            level = (
                amplitude(self.n)
                if amplitude
                else (0.003 if 10 <= self.n <= 40 else 0.0001)
            )
            return (np.sin(np.arange(n) / 12) * level).reshape(-1, 1), False

    monkeypatch.setattr(hearing.sd, "InputStream", Input)
    with pytest.raises(StopLoop):
        m.audio()
    assert not [x for x in m.events if x[0] == "error"]


def decode(m, monkeypatch):
    original = m.pending.get

    def read():
        if m.pending.empty():
            raise StopLoop()
        return original()

    monkeypatch.setattr(m.pending, "get", read)
    with pytest.raises(StopLoop):
        m.decode()


def test_probe(mic, monkeypatch):
    mic.probe("usb")
    stream(mic, monkeypatch)
    assert mic.pending.qsize() == 1
    assert len(mic.pending.queue[0][0]) == 80000
    decode(mic, monkeypatch)
    assert mic.events[-1] == ("probe", dict(active=False, text="识别成功"))
    assert not any(e == "dispatch" for e, _ in mic.events)


def test_free_talk(mic, monkeypatch):
    mic.toggle(True)
    stream(mic, monkeypatch)
    assert mic.pending.qsize() == 1
    decode(mic, monkeypatch)
    assert mic.events[-1] == (
        "dispatch",
        dict(op="ask", origin="mic", text="识别成功", generation=mic.gen),
    )


def test_probe_cancel(mic, monkeypatch):
    mic.probe("usb")
    stream(mic, monkeypatch, lambda i: mic.toggle(False) if i == 25 else None)
    assert mic.pending.empty() and not mic.testing
    mic.probe("usb")
    stream(mic, monkeypatch)
    mic.toggle(False)
    decode(mic, monkeypatch)
    assert not any(
        e == "dispatch" or d.get("text") == "识别成功" for e, d in mic.events
    )


def test_missing_device(mic, monkeypatch):
    mic.probe("absent")
    monkeypatch.setattr(
        hearing.sd,
        "InputStream",
        lambda **kw: pytest.fail("no fallback to an unexpected device"),
    )
    with pytest.raises(StopLoop):
        mic.audio()
    assert not mic.testing and any(
        e == "error" and "找不到" in d["text"] for e, d in mic.events
    )


def test_explicit_push_while_free_listening(mic, monkeypatch):
    mic.toggle(True)

    def button(i):
        if i == 8:
            mic.push(True)
        if i == 40:
            mic.push(False)

    stream(mic, monkeypatch, button)
    decode(mic, monkeypatch)
    data = [d for e, d in mic.events if e == "dispatch"]
    assert len(data) == 1 and data[0]["origin"] == "push" and mic.listen


def test_distant_speech_does_not_cut_synthesis(mic, monkeypatch):
    mic.app.player.busy = True
    mic.app.player.interrupt = lambda: pytest.fail("unsolicited interruption")
    mic.toggle(True)
    stream(mic, monkeypatch)
    assert mic.pending.empty()


def test_wake_mode_unrelated_audio_stays_local(mic, monkeypatch):
    mic.app.store.cfg.update(mode="wake", wake="星期五")
    mic.toggle(True)
    stream(mic, monkeypatch)
    decode(mic, monkeypatch)
    assert not any(e == "dispatch" for e, _ in mic.events)


def test_question_dictation_only_fills_draft(mic, monkeypatch):
    mic.toggle(True)
    mic.dictate("prompt7", True)

    def button(i):
        if i == 44:
            mic.dictate("prompt7", False)

    stream(mic, monkeypatch, button)
    decode(mic, monkeypatch)
    assert not [d for ev, d in mic.events if ev == "dispatch"]
    assert [d for ev, d in mic.events if ev == "dictation"][-1] == dict(
        id="prompt7", status="done", text="识别成功"
    )
    assert mic.listen and not mic.dictating


def test_dropped_question_does_not_dispatch(mic, monkeypatch):
    mic.dictate("prompt7", True)

    def button(i):
        if i == 26:
            mic.toggle(False)

    stream(mic, monkeypatch, button)
    assert not mic.dictating and not mic.talk
    assert not [d for ev, d in mic.events if ev == "dispatch"]


def test_hold_covers_pending_and_expired_transcripts(mic, monkeypatch):
    mic.toggle(True)
    stream(mic, monkeypatch)
    assert mic.mid_utterance
    mic.toggle(False)
    decode(mic, monkeypatch)
    assert not mic.mid_utterance


@pytest.mark.parametrize("clear", [True, False])
def test_unaddressed_noise_or_voice_cannot_cut_playback(mic, monkeypatch, clear):
    mic.app.player.busy = True
    mic.app.player.interrupt = lambda: pytest.fail("premature interrupt")
    mic.toggle(True)

    def volume(i):
        loud = 6 <= i <= 24 if clear else i in (6, 8, 10, 12, 14)
        return 0.025 if loud else 0

    mic.app.local.recognize = lambda p, a: "我在和别人说话" if clear else ""
    stream(mic, monkeypatch, amplitude=volume)
    decode(mic, monkeypatch)
    assert mic.app.player.busy
    assert bool([x for x in mic.events if x[0] == "dispatch"]) == clear
