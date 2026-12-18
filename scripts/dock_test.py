"""Place only the isolated test process's own bar beyond each work-area edge."""

import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import win32api
import win32gui as g
import win32process

ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)
exe = Path(sys.argv[1]).resolve(strict=True)
test = Path(".testdata").resolve()
test.mkdir(exist_ok=True)
for mode in ("island", "float"):
    root = Path(tempfile.mkdtemp(dir=test))
    (root / "settings.json").write_text(
        json.dumps({"dock": mode, "speaking": False, "hotkey": ""}), "utf8"
    )
    p = subprocess.Popen(
        [str(exe), "--quiet"],
        env=dict(
            os.environ,
            VESPER_DATA=str(root),
            WEBVIEW2_USER_DATA_FOLDER=str(root / "view"),
        ),
        creationflags=0x08000000,
    )
    try:
        handles = []

        def visit(h, _):
            if (
                win32process.GetWindowThreadProcessId(h)[1] == p.pid
                and g.IsWindowVisible(h)
                and g.GetWindowText(h).startswith("Vesper ")
            ):
                handles.append(h)

        for _ in range(110):
            g.EnumWindows(visit, None)
            if handles:
                break
            assert p.poll() is None, "Vesper already running or failed to start"
            time.sleep(0.15)
        assert handles, "No visible bar"
        h = handles[0]
        time.sleep(0.65)
        assert h != g.GetForegroundWindow(), "Bar took focus during quiet startup"
        pos = g.GetWindowRect(h)
        left, top, right, bottom = win32api.GetMonitorInfo(
            win32api.MonitorFromWindow(h, 2)
        )["Work"]
        print(mode, pos, (left, top, right, bottom), flush=True)
        assert left <= pos[0] < pos[2] <= right and top <= pos[1] < pos[3] <= bottom
        if mode == "island":
            assert abs(pos[0] + pos[2] - left - right) <= 1 and pos[1] - top < 40
        for x, y in [(-25000, 100), (25000, 100), (100, 25000), (100, -25000)]:
            assert win32process.GetWindowThreadProcessId(h)[1] == p.pid
            g.SetWindowPos(h, 0, x, y, 0, 0, 0x215)
            for _ in range(55):
                time.sleep(0.06)
                if g.GetWindowRect(h) == pos:
                    break
            assert g.GetWindowRect(h) == pos, (g.GetWindowRect(h), pos)
        print("Repositioned after all four edges")
        assert (root / "ipc.json").exists()
        sys.path.insert(0, str(Path("engine").resolve()))
        import links

        links.ROOT = root
        assert links.relay("notify", text="悬浮窗显示测试。")["received"]
        frames = []
        start = time.monotonic()
        while time.monotonic() - start < 8:
            x, y, r, b = g.GetWindowRect(h)
            assert x >= left and y >= top and r <= right and b <= bottom
            assert h != g.GetForegroundWindow(), "Notification took focus"
            frames.append(r - x)
            if time.monotonic() - start > 1 and (x, y, r, b) == pos:
                break
            time.sleep(0.008)
        assert max(frames) > 2 * (pos[2] - pos[0])
        assert g.GetWindowRect(h) == pos
        print(
            "Expansion width samples",
            len(set(frames)),
            "peak",
            max(frames),
            "returned, no focus change",
            flush=True,
        )
    finally:
        if p.poll() is None:
            p.terminate()
        p.wait(timeout=10)
        time.sleep(1)
