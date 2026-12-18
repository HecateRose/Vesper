"""Isolated Chrome. Make sure a transient or failed navigation cannot advance a task."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path("engine").resolve()))
import core
from upgrade_test import engine


def run(folder, case):
    store = core.Store(folder / "profile")
    store.cfg.update(
        speaking=False, proactive=False, listeningMode="", hotkey="", accessLevel="full"
    )
    provider = store.cfg["providers"][0]
    provider["url"] = "http://127.0.0.1:1/v1"
    store.enable_chat(provider)
    store.db.close()
    version = json.loads(Path("package.json").read_text("utf8"))["version"]
    with engine(version, folder / "profile") as call:
        call("config")
        proc = subprocess.Popen(
            ["node", "scripts/browser_lab.cjs", str(folder), case],
            stdout=subprocess.PIPE,
            creationflags=subprocess.CREATE_NO_WINDOW,
            encoding="utf8",
        )
        try:
            for _ in range(300):
                if (folder / "ready").exists():
                    break
                time.sleep(0.05)
            assert (folder / "ready").exists()
            start = time.monotonic()
            ans = call("reply", "ask", text="在 Orbit lab 08 里点击 YouTube")[
                "display_text"
            ]
            print(case, round(time.monotonic() - start, 3), ans, flush=True)
            time.sleep(max(0, 5.3 - (time.monotonic() - start)))
            late = call("reply", "ask", text="点了吗？")["display_text"]
            print("receipt", late, flush=True)
            again = call("reply", "ask", text="点了吗？")["display_text"]
            assert late == again
        finally:
            (folder / "end").touch()
            out = proc.communicate(timeout=15)[0]
            print(out, flush=True)
        assert out.count("LAB YouTube") == 1
        assert "未确认" in ans
        if case == "late":
            assert "LAB rendered" in out and "确认打开" in late
        else:
            assert "LAB failed" in out and "还没确认" in late
    print("PASS", case)


if __name__ == "__main__":
    for mode in ["failed", "late"]:
        with tempfile.TemporaryDirectory(dir=Path(".testdata").resolve()) as d:
            run(Path(d), mode)
