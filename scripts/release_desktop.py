"""Verify a staged engine can control an isolated browser without a provider."""

import sys
import json
from pathlib import Path
import tempfile
import subprocess
import time
from upgrade_test import engine

sys.path.insert(0, str(Path("engine").resolve()))
import core


def run(root):
    version = json.loads(Path("package.json").read_text("utf8"))["version"]
    store = core.Store(root / "profile")
    store.cfg.update(
        speaking=False, proactive=False, listeningMode="", hotkey="", accessLevel="full"
    )
    # No live service in this fixture. The peer is deliberately absent.
    provider = store.cfg["providers"][0]
    provider["url"] = "http://127.0.0.1:1/v1"
    store.enable_chat(provider)
    store.db.close()
    process = subprocess.Popen(
        ["node", "scripts/browser_lab.cjs", str(root)],
        stdout=subprocess.PIPE,
        encoding="utf8",
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        for _ in range(300):
            if (root / "ready").exists():
                break
            time.sleep(0.05)
        assert (root / "ready").exists()
        with engine(version, root / "profile") as call:
            msg = call("config")
            assert (msg["cfg"]["theme"], msg["cfg"]["accent"]) == ("light", "blue")
            assert call("reply", "ask", text="星期五")["spoken_text"] == "嗯，我在。"
            assert "星期" in call("reply", "ask", text="今天星期几")["display_text"]
            answer = call("reply", "ask", text="在 Orbit lab 08 里点击 YouTube")[
                "display_text"
            ]
            print("Browser", answer, flush=True)
            assert "YouTube" in answer and "确认打开" in answer
            again = call("reply", "ask", text="点了吗？")["display_text"]
            assert again == answer
            call("facts", "memory", note="喜欢柠檬茶")
            question = call("approval", "ask", text="忘记关于柠檬茶的记忆")
            assert question["input"] and len(question["options"]) == 1
            assert "柠檬茶" in question["options"][0]["label"]
            call(
                "reply",
                "decision",
                id=question["id"],
                yes=True,
                answer=question["options"][0]["label"],
            )
            assert not call("facts", "memory", query="柠檬茶")["facts"]
    finally:
        (root / "end").touch()
        lines = process.communicate(timeout=15)[0].splitlines()
        print(lines)
    assert lines.count("LAB YouTube") == 1 and not "LAB Help" in lines
    print(
        "PASS staged engine, role, time, one local click, follow-up and selected memory removal"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=str(Path(".testdata").resolve())) as folder:
        run(Path(folder))
