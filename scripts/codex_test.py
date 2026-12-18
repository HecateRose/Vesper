"""Run installed Codex CLI against a loopback Responses fixture, isolated from user config."""

import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path("engine").resolve()))
from core import Store
from links import Codex

gate = threading.Event()
calls = 0


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *a):
        print(a)

    def do_POST(self):
        global calls
        print("POST", self.path)
        data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        calls += 1
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()

        def packet(name, **kwargs):
            self.wfile.write(
                (
                    "event: "
                    + name
                    + "\ndata: "
                    + json.dumps(dict(type=name, **kwargs))
                    + "\n\n"
                ).encode()
            )
            self.wfile.flush()

        packet("response.created", response={"id": "resp_vesper"})
        if b"Wait a minute" in data:
            gate.wait(10)
            return
        item = dict(
            id=f"msg_test_{calls}",
            type="message",
            role="assistant",
            content=[dict(type="output_text", text="Vesper fixture ok.")],
        )
        packet(
            "response.output_item.added", output_index=0, item=dict(item, content=[])
        )
        packet("response.output_item.done", output_index=0, item=item)
        packet(
            "response.completed",
            response=dict(id="resp_vesper", status="completed", output=[item]),
        )


class Demo:
    def __init__(self, root):
        self.store = Store(root)
        self.store.cfg["workspace"] = str(root)
        self.messages = []

    def approve(self, *a):
        return True

    def emit(self, e, **d):
        print(e, d)
        self.messages.append(e)

    def error(self, e):
        print("error", repr(e))
        self.messages.append("error")

    def reply(self, t, **kw):
        print("reply", t)
        self.messages.append(t)

    def progress(self, t):
        print("progress", t)


def until(fn):
    for i in range(1100):
        if fn():
            return
        time.sleep(0.1)
    raise TimeoutError("fixture timeout")


srv = ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
threading.Thread(target=srv.serve_forever, daemon=True).start()
root = Path(tempfile.mkdtemp(dir=".testdata")).resolve()
home = root / "codex"
home.mkdir()
os.environ["NO_PROXY"] = "localhost,127.0.0.1"
os.environ["CODEX_HOME"] = str(home)
(home / "config.toml").write_text(f"""model_provider = "fixture"
model = "gpt-5.4"
[features]
plugins=false
remote_plugin=false
shell_snapshot=false
[model_providers.fixture]
name = "local fixture"
base_url = "http://127.0.0.1:{srv.server_port}/v1"
wire_api = "responses"
requires_openai_auth = false
""")
import subprocess

original = subprocess.Popen


def logproc(*a, **kw):
    kw["stderr"] = open(root / "debug.log", "w")
    return original(*a, **kw)


subprocess.Popen = logproc
os.environ["RUST_LOG"] = "codex_core=info,codex_api=debug"
a = Demo(root)
c = Codex(a)
try:
    for q in ["Say OK without tools", "Say OK again", "Wait a minute"]:
        c.request(q)
        if q.startswith("Wait"):
            until(lambda: c.turn is not None or "error" in a.messages)
            c.cancel()
        until(lambda: not c.running)
        if "error" in a.messages:
            raise RuntimeError("codex failure")
    assert (
        sum("fixture ok" in m for m in a.messages) >= 2
        and "Codex 任务已取消。" in a.messages
    )
    print("PASS", calls)
finally:
    gate.set()
    if c.proc:
        c.proc.terminate()
    srv.shutdown()
