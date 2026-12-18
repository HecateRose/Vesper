"""Reproduce the main-window -> previous browser -> receipt sequence on Windows.

Run in a spare interactive session with no other Vesper running.
No service keys, external web pages or user profiles are used.
"""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import psutil
from pywinauto import Desktop
import win32gui as gui
import win32process

sys.path.insert(0, str(Path("engine").resolve()))
import core
import desktop
import nativeui


def until(read, sec=12):
    deadline = time.monotonic() + sec
    last = None
    while time.monotonic() < deadline:
        try:
            value = read()
            if value:
                return value
        except Exception as exc:
            last = exc
        time.sleep(0.1)
    raise TimeoutError("Expected test UI was not available") from last


def main_window(pid):
    handles = []

    def collect(h, _):
        if (
            gui.IsWindowVisible(h)
            and win32process.GetWindowThreadProcessId(h)[1] == pid
            and gui.GetWindowText(h) == "Vesper"
        ):
            handles.append(h)

    gui.EnumWindows(collect, None)
    return handles[0] if handles else 0


def run(root):
    profile = root / "profile"
    webview = root / "webview"
    store = core.Store(profile)
    store.cfg.update(
        speaking=False,
        proactive=False,
        listeningMode="",
        hotkey="",
        accessLevel="full",
        mode="free",
        barEnabled=True,
    )
    p = store.cfg["providers"][0]
    p["url"] = "http://127.0.0.1:1/v1"
    p["name"] = "本机离线测试"
    store.enable_chat(p)
    store.db.close()
    ver = json.loads(Path("package.json").read_text("utf8"))["version"]
    exe = Path("release", f"Vesper-{ver}-x64", "Vesper.exe").resolve(strict=True)
    proc = subprocess.Popen(
        [str(exe)],
        env=dict(
            os.environ, VESPER_DATA=str(profile), WEBVIEW2_USER_DATA_FOLDER=str(webview)
        ),
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    chrome = None
    try:
        main = until(lambda: main_window(proc.pid))
        window = Desktop(backend="uia").window(handle=main)

        def text():
            return [
                el.element_info.name for el in window.descendants(control_type="Text")
            ]

        def send(msg):
            if gui.GetForegroundWindow() != main:
                raise RuntimeError("Main window is no longer in the foreground")
            edit = until(
                lambda: next(
                    el
                    for el in window.descendants(control_type="Edit")
                    if el.is_visible()
                )
            )
            edit.set_edit_text(msg)
            btn = until(
                lambda: next(
                    el
                    for el in window.descendants(control_type="Button")
                    if el.is_enabled() and el.element_info.name == "发送"
                )
            )
            print(
                "composition",
                edit.get_value() == msg,
                "main focus",
                gui.GetForegroundWindow() == main,
                "visible",
                gui.IsWindowVisible(main),
                flush=True,
            )
            assert edit.get_value() == msg, "Draft value changed"
            assert gui.GetForegroundWindow() == main, "Foreground changed"
            btn.invoke()

        until(lambda: (profile / "ipc.json").exists() and "语音助手" in text())
        print("PASS main window and engine", flush=True)
        if not nativeui.focus(main):
            raise RuntimeError("Test app could not take focus")
        send("星期五，今天星期几")
        import datetime

        weekday = "星期" + "一二三四五六日"[datetime.date.today().weekday()]
        until(lambda: any(weekday in s for s in text()))
        print("PASS local day", weekday, flush=True)
        chrome = subprocess.Popen(
            ["node", "scripts/browser_lab.cjs", str(root)],
            stdout=subprocess.PIPE,
            encoding="utf8",
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        until(lambda: (root / "ready").exists())
        procs = {p.pid for p in psutil.Process(chrome.pid).children(recursive=True)}
        browser = until(
            lambda: next(
                int(x["id"])
                for x in desktop.windows()
                if x["pid"] in procs and x["title"].startswith("Orbit lab 08")
            )
        )
        assert nativeui.focus(browser)
        time.sleep(0.6)
        if gui.GetForegroundWindow() != browser:
            print("Focus left app before test", gui.GetForegroundWindow() == main)
            raise RuntimeError("External foreground change while preparing the browser")
        assert nativeui.focus(main)
        time.sleep(0.3)
        assert gui.GetForegroundWindow() == main and desktop.windows()[0]["id"] == str(
            browser
        )
        send("点击YouTube")

        def clicks():
            return sum("已点击「YouTube」" in s and "确认打开" in s for s in text())

        try:
            until(lambda: clicks() == 1)
        except TimeoutError:
            print(
                "Main status",
                {
                    "main": gui.GetForegroundWindow() == main,
                    "browser": gui.GetForegroundWindow() == browser,
                    "userTurn": "点击YouTube" in text(),
                    "paused": any("暂停" in x or "接管" in x for x in text()),
                    "count": clicks(),
                    "unchanged": gui.GetWindowText(browser).startswith("Orbit"),
                },
            )
            raise
        assert gui.GetWindowText(browser).startswith("YouTube")
        print("PASS previous browser, first readback", flush=True)
        if gui.GetForegroundWindow() == browser:
            print("Chrome activated itself after the action")
            assert nativeui.focus(main)
        send("点了吗？")
        until(lambda: clicks() == 2)
        print("PASS main-window follow-up", flush=True)
        if "--capture" in sys.argv:
            import base64

            time.sleep(0.55)
            raw, _ = desktop.capture(main)
            Path(".tools/main-receipt08.jpg").write_bytes(base64.b64decode(raw))
    finally:
        if chrome is not None:
            (root / "end").touch()
            lines = chrome.communicate(timeout=15)[0].splitlines()
            print(lines, flush=True)
        if proc.poll() is None:
            children = psutil.Process(proc.pid).children(recursive=True)
            proc.terminate()
            proc.wait(8)
            for child in children:
                try:
                    if child.name().lower() == "vesperengine.exe":
                        child.wait(8)
                except psutil.NoSuchProcess:
                    pass
            _, alive = psutil.wait_procs(children, timeout=7)
            print("WebView and engine finished", not alive, flush=True)
        time.sleep(0.4)
    assert lines.count("LAB YouTube") == 1 and "LAB Help" not in lines
    print("PASS exactly one click, two identical confirmations")


if __name__ == "__main__":
    if any(
        (p.info["name"] or "").lower() == "vesper.exe"
        for p in psutil.process_iter(["name"])
    ):
        raise SystemExit(
            "A Vesper instance is already running. Skipping this standalone desktop test."
        )
    if "--idle" in sys.argv:
        from situation import idle

        until(lambda: (idle() or 0) >= 12, sec=180)
    data = Path(".testdata").resolve()
    data.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=data) as folder:
        run(Path(folder))
