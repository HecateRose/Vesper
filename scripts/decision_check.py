"""Exercise real engine dispatch with transcribed fixture input, without opening a mic."""

import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from upgrade_test import VERSION, engine

sys.path.insert(0, str(Path("engine").resolve()))


class Fixture(BaseHTTPRequestHandler):
    quiet = threading.Event()
    requests = []

    def do_POST(self):
        assert self.path == "/v1/chat/completions"
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        system = data["messages"][0]["content"]
        assert "当前是自由交谈模式" in system
        text = data["messages"][-1]["content"]
        self.requests.append(text)
        if text == "我今天很开心":
            result = {"decision": "silent"}
        elif text == "星期五，听见我刚才说什么了吗":
            assert "我今天很开心" in system
            result = {"decision": "reply", "spoken": "听见了。今天挺开心的。"}
        elif text == "星期五，换成冰蓝色":
            result = {
                "decision": "act",
                "addressed": True,
                "settings": {"accent": "blue"},
            }
        elif text == "星期五，把音量改成二":
            result = {"decision": "act", "addressed": True, "settings": {"volume": 2}}
        else:
            raise AssertionError(text)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        body = {
            "choices": [
                {"message": {"content": json.dumps(result, ensure_ascii=False)}}
            ]
        }
        self.wfile.write(json.dumps(body).encode())
        if result["decision"] == "silent":
            self.quiet.set()


def check():
    Path(".testdata").mkdir(exist_ok=True)
    with (
        tempfile.TemporaryDirectory(dir=".testdata") as dirname,
        ThreadingHTTPServer(("127.0.0.1", 0), Fixture) as server,
    ):
        root = Path(dirname).resolve()
        os.environ["VESPER_DATA"] = str(root)
        from core import Store

        threading.Thread(target=server.serve_forever, daemon=True).start()
        store = Store(root)
        store.cfg.update(
            speaking=False,
            hotkey="",
            mode="free",
            proactive=False,
            listeningMode="",
            accent="rose",
        )
        provider = store.cfg["providers"][0]
        provider["url"] = f"http://127.0.0.1:{server.server_port}/v1"
        store.enable_chat(provider)
        store.db.close()
        with engine(VERSION, root) as call:
            start = call("config")
            assert not start["listening"]
            c = start["cfg"]
            c["accessLevel"] = "full"
            choice = call("approval", "save", cfg=c)
            assert choice["permanent"] and "MCP" in choice["text"]
            c = call("config", "decision", id=choice["id"], yes=True)["cfg"]
            assert c["accessLevel"] == "full"
            sent = Fixture.quiet

            def followup(send):
                send("ask", origin="mic", text="我今天很开心")
                assert sent.wait(10)
                time.sleep(0.4)

            followup(call.send)
            call.send("ask", origin="mic", text="星期五，听见我刚才说什么了吗")
            assert call("user")["text"] == "星期五，听见我刚才说什么了吗"
            assert call("reply")["spoken_text"] == "听见了。今天挺开心的。"
            assert not call("facts")["facts"]
            saved = call("config", "ask", origin="mic", text="星期五，换成冰蓝色")
            assert saved["cfg"]["accent"] == "blue"
            call("reply")
        with engine(VERSION, root) as call:
            c = call("config")["cfg"]
            assert c["accessLevel"] == "full" and c["accent"] == "blue"
            c["accessLevel"] = "ask"
            call("config", "save", cfg=c)
            prompt = call("approval", "ask", origin="mic", text="星期五，把音量改成二")
            assert not prompt["permanent"]
            call("dismiss", "decision", id=prompt["id"], yes=True)
            result = call("config")
            assert result["cfg"]["providers"][2]["volume"] == 2
        server.shutdown()
        print(
            "PASS: 4 transcript turns, quiet, context, full access, persisted change, switched approval"
        )


if __name__ == "__main__":
    check()
