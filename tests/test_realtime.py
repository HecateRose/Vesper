"""Run the real websocket-client against a local GA-style protocol fixture."""

import base64
import io
import json
import threading
import time
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image, ImageDraw

import core
import desktop
import main
import realtime

server = pytest.importorskip("websockets.sync.server")


def frame(color):
    canvas = Image.new("RGB", (640, 480), "white")
    ImageDraw.Draw(canvas).rectangle((270, 200, 370, 280), fill=color)
    out = io.BytesIO()
    canvas.save(out, format="JPEG", quality=94)
    return base64.b64encode(out.getvalue()).decode(), (640, 480)


def eventually(check, seconds=5):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if check():
            return
        time.sleep(0.025)
    assert check()


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    packets = []
    paths = []
    events = []
    reset = []
    state = SimpleNamespace(bad=False, blank=False, visible=True, stall=False, turn=0)

    def serve(ws):
        paths.append(ws.request.path)
        try:
            for text in ws:
                packet = json.loads(text)
                packets.append(packet)
                if packet["type"] == "session.update":
                    session = packet["session"]
                    assert session["audio"]["input"]["turn_detection"] is None
                    if state.bad:
                        session["audio"]["input"]["turn_detection"] = {
                            "type": "server_vad"
                        }
                    if state.blank:
                        session = {}
                    ws.send(json.dumps({"type": "session.updated", "session": session}))
                if packet["type"] == "response.create" and not state.stall:
                    tag = packet["response"]["metadata"]["vesper_turn"]
                    for ident, answer in (
                        ("0", "STALE"),
                        (tag, '{"decision":"reply","display":"好。"}'),
                    ):
                        ws.send(
                            json.dumps(
                                dict(
                                    type="response.done",
                                    response={
                                        "status": "completed",
                                        "metadata": {"vesper_turn": ident},
                                        "output": [
                                            {
                                                "content": [
                                                    {
                                                        "type": "output_text",
                                                        "text": answer,
                                                    }
                                                ]
                                            }
                                        ],
                                    },
                                )
                            )
                        )
        except __import__("websockets").exceptions.ConnectionClosed:
            pass

    with server.serve(serve, "127.0.0.1", 0) as ws:
        port = ws.socket.getsockname()[1]
        thread = threading.Thread(target=ws.serve_forever, daemon=True)
        thread.start()
        store = core.Store(tmp_path)
        provider = store.cfg["providers"][0]
        provider.update(url=f"http://127.0.0.1:{port}/v1")
        store.enable_chat(provider)
        store.cfg.update(liveModel="lab-model-08", mode="free", speaking=False)
        a = main.App(store, False)
        a.hearing = SimpleNamespace(
            listen=True, reset_stream=lambda: reset.append(1), gen=1
        )
        a.approve = lambda *x: events.append(("approve", x))
        a.emit = lambda ev, **d: events.append((ev, d))
        monkeypatch.setattr(desktop, "identity", lambda h: (h, 1, "lab"))
        monkeypatch.setattr(desktop, "windows", lambda: [{"id": "781", "title": "Lab"}])
        monkeypatch.setattr(desktop, "cloaked", lambda h: False)
        monkeypatch.setattr(desktop.gui, "GetWindowText", lambda h: "Lab")
        monkeypatch.setattr(
            desktop.gui, "IsWindowVisible", lambda h: state.visible and h == 781
        )
        monkeypatch.setattr(desktop.gui, "IsIconic", lambda h: False)
        monkeypatch.setattr(
            desktop, "capture", lambda h: frame(("white", "black", "red")[state.turn])
        )
        try:
            yield a, events, packets, paths, state, reset
        finally:
            a.live_session.close()
            ws.shutdown()
            thread.join(4)
            store.db.close()


def test_socket(fixture):
    a, events, packets, paths, state, reset = fixture
    a.live_session.start("auto")
    ch = a.live_session.current
    assert ch and ch.valid()
    assert paths == ["/v1/realtime?model=lab-model-08"] and len(reset) == 1
    assert [k for k, _ in events] == ["approve", "realtime"]

    def count(t):
        return sum(1 for d in packets if d["type"] == t)

    eventually(lambda: count("conversation.item.create") == 1)
    for _ in range(4):
        ch.add(np.zeros(640, dtype=np.float32))
    ch.push({"type": "input_audio_buffer.commit"})
    text = ch.decide("test", "你好", threading.Event())
    assert "好" in text and "STALE" not in text
    assert (
        count("input_audio_buffer.append") == 4
        and count("input_audio_buffer.commit") == 1
    )
    assert all(
        len(base64.b64decode(d["audio"])) == 1920 for d in packets if "audio" in d
    )
    state.turn = 1
    eventually(lambda: count("conversation.item.create") == 2)
    images = [p["item"] for p in packets if p["type"] == "conversation.item.create"]
    assert "变化局部" in images[1]["content"][0]["text"]
    state.turn = 2
    eventually(lambda: count("conversation.item.delete") == 2)
    assert count("conversation.item.create") == 3
    assert {
        p["item_id"] for p in packets if p["type"] == "conversation.item.delete"
    } == {i["id"] for i in images}
    state.stall = True
    token = threading.Event()
    result = []
    t = threading.Thread(target=lambda: result.append(ch.decide("p", "q", token)))
    t.start()
    eventually(lambda: count("response.create") == 2)
    token.set()
    t.join(1)
    assert result == [""]
    eventually(lambda: count("response.cancel") == 1)
    a.handle({"op": "realtime"})
    assert len(reset) == 2 and a.live_session.current is None and not ch.valid()
    n = len(packets)
    ch.add(np.zeros(640, dtype=np.float32))
    time.sleep(0.2)
    assert len(packets) == n and events[-1][1]["active"] is False


@pytest.mark.parametrize("mode", ["bad", "blank"])
def test_fail_closed(fixture, mode):
    a, events, packets, paths, state, reset = fixture
    setattr(state, mode, True)
    with pytest.raises(ValueError, match="协商失败"):
        a.live_session.start("781")
    assert len(packets) == 1 and a.live_session.current is None and not reset


def test_minimized(fixture):
    a, events, packets, paths, state, reset = fixture
    a.live_session.start("781")
    channel = a.live_session.current
    state.visible = False
    channel.add(np.zeros(640, dtype=np.float32))
    eventually(lambda: not a.live_session.current)
    assert not any(x["type"] == "input_audio_buffer.append" for x in packets)
    assert any(e == "notice" and "中断" in v["text"] for e, v in events)
