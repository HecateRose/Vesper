"""Exercise a frozen engine, DPAPI, IPC, MCP server and local compatible chat."""

import asyncio
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path("engine").resolve()))
from links import mcp_call

base = Path(sys.argv[1]).resolve()
env = os.environ.copy()
data = tempfile.mkdtemp(dir=".testdata")
os.environ["VESPER_DATA"] = env["VESPER_DATA"] = str(Path(data).resolve())


class Local(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert self.headers["Authorization"] == "Bearer fixture"
        assert self.path == "/v1/chat/completions"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        if isinstance(body["messages"][0]["content"], list):
            import base64
            import io

            from PIL import Image

            b = body["messages"][0]["content"][1]["image_url"]["url"].split(",")[1]
            im = Image.open(io.BytesIO(base64.b64decode(b)))
            names = {
                (255, 0, 0): "red",
                (0, 0, 255): "blue",
                (255, 255, 0): "yellow",
                (0, 190, 0): "green",
                (0, 0, 0): "black",
                (255, 255, 255): "white",
            }
            colors = ",".join(names[im.getpixel((i * 120 + 60, 75))] for i in range(5))
            self.wfile.write(
                json.dumps(dict(choices=[dict(message=dict(content=colors))])).encode()
            )
            return
        v = {
            "spoken": "检查完了，两个测试没过。",
            "display": "完整报告：" + "测试" * 200,
        }
        self.wfile.write(
            json.dumps(
                dict(choices=[dict(message=dict(content=json.dumps(v)))])
            ).encode()
        )


srv = ThreadingHTTPServer(("127.0.0.1", 0), Local)
threading.Thread(target=srv.serve_forever, daemon=True).start()
p = subprocess.Popen([str(base)], stdin=-1, stdout=-1, encoding="utf8", env=env)
q = queue.Queue()


def read():
    for line in p.stdout:
        try:
            q.put(json.loads(line))
        except Exception:
            print("invalid line", line[:100])


threading.Thread(target=read, daemon=True).start()


def send(op, **kwargs):
    p.stdin.write(json.dumps(dict(op=op, **kwargs)) + "\n")
    p.stdin.flush()


def wait(event):
    while True:
        d = q.get(timeout=25)
        if d["event"] == "error":
            raise ValueError(d)
        if d["event"] == event:
            return d


try:
    c = wait("config")["cfg"]
    c["speaking"] = False
    c["providers"][0].update(
        url="http://127.0.0.1:" + str(srv.server_port) + "/v1", key="fixture"
    )
    send("save", cfg=c)
    assert wait("config")["cfg"]["providers"][0]["hasKey"]
    send("config")
    proposal = wait("config")["cfg"]["providers"][0]
    proposal["model"] = "trial-vision"
    send("verify_draft", id="deepseek", draft=proposal)
    assert wait("config")["verifiedId"] == "deepseek"
    assert wait("verified_end")["id"] == "deepseek"
    send("test", id="deepseek")
    checked = wait("config")["cfg"]
    assert checked["active"] == {"chat": "deepseek", "tts": "mini"}
    assert checked["providers"][0]["verified"]
    send("ask", text="检查一下")
    r = wait("reply")
    print("short", r["spoken_text"], "display", len(r["display_text"]))
    assert len(r["display_text"]) > 300
    wait("facts")
    send("ask", text="记住我喜欢喝茶")
    wait("reply")
    send("config")
    send("memory")
    assert wait("facts")["facts"]
    send("windows")
    print("windows enumerated", len(wait("windows")["windows"]))
    send("asr_check")
    assert "内置" in wait("notice")["text"]
    print("PASS: built-in ASR, image verification")
    # stdio clients inherit only a small whitelist, pass explicit test data through a child harness
    import mcp.client.stdio

    mcp.client.stdio.DEFAULT_INHERITED_ENV_VARS.append("VESPER_DATA")
    m = dict(url=str(base), args='["--mcp"]')
    tools = asyncio.run(mcp_call(m))
    print([t["name"] for t in tools])
    assert len(tools) == 8
    res = asyncio.run(mcp_call(m, "assistant_notify", dict(text="测试")))
    print("notify", res)
    assert not res["error"]
    assert "测试" in wait("notice")["text"]

    async def ask_with_choices():
        job = asyncio.create_task(
            mcp_call(
                m,
                "assistant_ask",
                dict(question="哪个优先？", choices=["音频", "画面"]),
            )
        )
        event = await asyncio.to_thread(wait, "approval")
        assert event["input"] and [item["label"] for item in event["options"]] == [
            "音频",
            "画面",
        ]
        send("decision", id=event["id"], yes=True, answer="先试音频，再看画面")
        ans = await job
        assert (
            not ans["error"]
            and json.loads(ans["text"])["answer"] == "先试音频，再看画面"
        )

    asyncio.run(ask_with_choices())
    print("PASS: interactive MCP question, suggestions and edited response")
    print("PASS")
finally:
    p.stdin.close()
    p.wait(10)
    srv.shutdown()
