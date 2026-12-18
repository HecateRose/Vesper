"""Frozen engine -> local WebSocket test double -> real audio device (silence)."""

import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from websockets.exceptions import ConnectionClosedOK
from websockets.sync.server import serve

captured = []
connections = []
finished = []
errors = []
SHORT = "第一句说完了。第二句也要听到。第三句到这里结束。"
LONG = "".join(
    f"这是第{i}句，用来检查分段朗读能否一直接到下一句。" for i in range(1, 8)
)
assert len(LONG) > 130  # Span at least two MiniMax synthesis requests.
CONVERSATION = {
    "请给我一段有好几句话的示例": LONG,
    "请给我一个简短的示例": SHORT,
    "星期五，再举个例子吧": LONG,
}


class Chat(BaseHTTPRequestHandler):
    """Deliberately make spoken a single sentence even for multi-sentence display."""

    def do_POST(self):
        assert self.path == "/v1/chat/completions"
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        question = req["messages"][-1]["content"]
        text = CONVERSATION[question]
        result = {"display": text, "spoken": text.split("。")[0] + "。"}
        if "当前是自由交谈模式" in req["messages"][0]["content"]:
            result["decision"] = "reply"
        body = json.dumps(
            {
                "choices": [
                    {"message": {"content": json.dumps(result, ensure_ascii=False)}}
                ]
            }
        ).encode("utf8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def endpoint(ws):
    number = len(connections) + 1
    connections.append(number)
    try:
        conversation(ws)
    except ConnectionClosedOK:
        if number != 2:  # Only the original cut test may abort a request.
            errors.append("Unexpected early close")
    except Exception as exc:
        errors.append(type(exc).__name__)
        raise


def conversation(ws):
    assert ws.request.path == "/ws/v1/t2a_v2"
    assert ws.request.headers["Authorization"] == "Bearer local-test"

    def send(**d):
        ws.send(json.dumps(d))

    send(event="connected_success")
    s = json.loads(ws.recv())
    assert (
        s["event"] == "task_start"
        and s["voice_setting"]["voice_id"] == "personal-voice"
    )
    assert s["audio_setting"]["format"] == "pcm"
    send(event="task_started")
    c = json.loads(ws.recv())
    assert c["event"] == "task_continue"
    captured.append(c["text"])
    for i in range(5):
        send(event="task_continued", data={"audio": "0000" * 2400}, is_final=i == 4)
        time.sleep(0.025)
    assert json.loads(ws.recv())["event"] == "task_finish"
    finished.append(c["text"])


def run(data, chat, srv):
    os.environ["VESPER_DATA"] = str(data)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
    from core import Store

    store = Store(data)
    store.cfg.update(mode="free", hotkey="", listeningMode="", proactive=False)
    provider = store.cfg["providers"][0]
    provider["url"] = f"http://127.0.0.1:{chat.server_port}/v1"
    store.enable_chat(provider)
    store.db.close()
    env = dict(os.environ, NO_PROXY="127.0.0.1,localhost", PYTHONUTF8="1")
    p = subprocess.Popen(
        [sys.argv[1]],
        stdin=-1,
        stdout=-1,
        encoding="utf8",
        env=env,
        creationflags=0x08000000,
    )
    q = queue.Queue()

    def reader():
        for line in p.stdout:
            q.put(json.loads(line))

    threading.Thread(target=reader, daemon=True).start()

    def wait(event, **match):
        while True:
            d = q.get(timeout=15)
            if d["event"] == "error":
                raise ValueError(d)
            if d["event"] == event and all(d.get(k) == v for k, v in match.items()):
                return d

    def send(**d):
        p.stdin.write(json.dumps(d) + "\n")
        p.stdin.flush()

    def heard(start, expected):
        wait("voice", playing=True)
        wait("latency")
        wait("voice", playing=False)
        chunks = captured[start:]
        assert "".join(chunks) == expected, chunks
        assert len(chunks) >= 2 if len(expected) > 130 else len(chunks) == 1
        assert finished[-len(chunks) :] == chunks, "incomplete MiniMax synthesis"
        assert not errors, errors

    try:
        cfg = wait("config")["cfg"]
        assert not cfg["listeningMode"] and cfg["active"]["chat"] == "deepseek"
        cfg["roles"][0]["voice"] = "personal-voice"
        cfg["providers"][2].update(
            url="http://127.0.0.1:" + str(srv.socket.getsockname()[1]), key="local-test"
        )
        send(op="save", cfg=cfg)
        wait("config")
        send(op="ask", text="你好")
        assert wait("reply")["spoken_text"] == "嗯，我在。"
        wait("voice", playing=True)
        print("First buffer ms:", wait("latency")["ms"])
        wait("voice", playing=False)
        assert captured == ["嗯，我在。"]
        send(op="ask", text="你好")
        wait("latency")
        start = time.monotonic()
        send(op="cut")
        wait("voice", playing=False)
        print("Stop acknowledged ms:", (time.monotonic() - start) * 1000)
        time.sleep(0.5)
        assert captured == ["嗯，我在。"] * 2
        print("PASS: native playback, 2 short replies", captured)
        assert len(connections) == 2

        send(op="auto_read", on=False)
        wait("auto_read", on=False)
        send(op="ask", text="请给我一段有好几句话的示例")
        muted = wait("reply")
        assert muted["display_text"] == LONG and muted["spoken_text"] != LONG
        wait("facts")
        send(op="config")
        saved = wait("config")["cfg"]
        assert saved["speaking"] is False
        time.sleep(0.35)
        assert len(connections) == len(captured) == 2, "Muted reply opened MiniMax"
        print("PASS: muted text reply made no TTS request")

        start = len(captured)
        send(op="read_reply", text=muted["display_text"])
        heard(start, LONG)
        send(op="config")
        assert not wait("config")["cfg"]["speaking"]
        print(
            "PASS: manual read while muted",
            len(captured) - start,
            "segments",
            len(LONG),
            "characters",
        )

        send(op="auto_read", on=True)
        wait("auto_read", on=True)
        start = len(captured)
        send(op="ask", text="请给我一个简短的示例")
        assert wait("reply")["spoken_text"] == SHORT
        heard(start, SHORT)
        print("PASS: automatic reading restored, all 3 short sentences")

        # Save a stale form while the immediate switch is on. The switch must win.
        saved["readMode"] = "full"
        send(op="save", cfg=saved)
        cfg = wait("config")["cfg"]
        assert cfg["speaking"] and cfg["readMode"] == "full"
        start = len(captured)
        send(op="ask", origin="mic", text="星期五，再举个例子吧")
        answer = wait("reply")
        assert answer["display_text"] == answer["spoken_text"] == LONG
        heard(start, LONG)
        print(
            "PASS: free-mode transcript, full automatic read",
            len(captured) - start,
            "segments",
            len(LONG),
            "characters",
        )
    finally:
        p.stdin.close()
        p.wait(10)


if __name__ == "__main__":
    folder = Path(".testdata").resolve()
    folder.mkdir(exist_ok=True)
    with (
        tempfile.TemporaryDirectory(dir=folder, prefix="voice-fixture-") as temp,
        ThreadingHTTPServer(("127.0.0.1", 0), Chat) as chat,
        serve(endpoint, "127.0.0.1", 0) as srv,
    ):
        for server in (chat, srv):
            threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            run(Path(temp), chat, srv)
        finally:
            srv.shutdown()
            chat.shutdown()
