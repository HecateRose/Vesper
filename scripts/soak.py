"""Measure frozen engine responsiveness over a bounded session without microphone or model access."""

import datetime
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import win32process

base = Path(sys.argv[1]).resolve()
duration = float(sys.argv[2]) if len(sys.argv) > 2 else 300
testdir = Path(".testdata")
testdir.mkdir(exist_ok=True)
env = dict(os.environ, VESPER_DATA=str(Path(tempfile.mkdtemp(dir=testdir)).resolve()))
p = subprocess.Popen(
    [str(base)],
    stdin=-1,
    stdout=-1,
    encoding="utf-8",
    env=env,
    creationflags=0x08000000,
)
q = queue.Queue()


def read():
    for line in p.stdout:
        try:
            q.put(json.loads(line))
        except ValueError:
            continue


threading.Thread(target=read, daemon=True).start()


def send(**d):
    p.stdin.write(json.dumps(d) + "\n")
    p.stdin.flush()


def wait(name):
    while True:
        d = q.get(timeout=15)
        if d["event"] == "error":
            raise RuntimeError(d["text"])
        if d["event"] == name:
            return d


try:
    c = wait("config")["cfg"]
    c.update(speaking=False, hotkey="", mode="push", proactive=False)
    send(op="save", cfg=c)
    wait("config")
    wait("notice")
    start = time.monotonic()
    n = 0
    while True:
        t = time.monotonic()
        if n % 15 == 0:
            send(op="asr_check")
            assert "内置" in wait("notice")["text"]
        n += 1
        t = time.monotonic()
        send(op="ask", text="你好")
        assert wait("reply")["spoken_text"] == "嗯，我在。"
        elapsed = time.monotonic() - start
        info = win32process.GetProcessMemoryInfo(int(p._handle))
        print(
            json.dumps(
                dict(
                    time=datetime.datetime.now().isoformat(timespec="seconds"),
                    elapsed=round(elapsed, 1),
                    latency_ms=round((time.monotonic() - t) * 1000, 1),
                    rss=info["WorkingSetSize"],
                )
            ),
            flush=True,
        )
        if elapsed >= duration:
            break
        time.sleep(min(60, duration - elapsed))
finally:
    p.stdin.close()
    p.wait(15)
