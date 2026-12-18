"""Interactive integration fixture for the local Windows desktop, with no API keys."""

import ctypes
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

import win32api
import win32con as c
import win32gui as g

ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)
import core
import desktop
import main
import nativeui


def editor(ready, handles):
    wc = g.WNDCLASS()
    wc.lpszClassName = "VesperExampleWin08"
    wc.hInstance = ctypes.windll.kernel32.GetModuleHandleW(None)
    wc.lpfnWndProc = g.DefWindowProc
    wc.hbrBackground = c.COLOR_WINDOW + 1
    cls = g.RegisterClass(wc)
    h = g.CreateWindowEx(
        c.WS_EX_TOOLWINDOW,
        cls,
        "Lab editor",
        c.WS_OVERLAPPEDWINDOW,
        680,
        288,
        560,
        300,
        0,
        0,
        wc.hInstance,
        None,
    )
    g.CreateWindowEx(
        0,
        "Static",
        "Title",
        c.WS_CHILD | c.WS_VISIBLE,
        27,
        17,
        450,
        28,
        h,
        4201,
        0,
        None,
    )
    e = g.CreateWindowEx(
        c.WS_EX_CLIENTEDGE,
        "Edit",
        "Draft",
        c.WS_CHILD | c.WS_VISIBLE | c.ES_AUTOHSCROLL,
        27,
        51,
        475,
        44,
        h,
        4202,
        0,
        None,
    )
    b = g.CreateWindowEx(
        0,
        "Button",
        "Preview",
        c.WS_CHILD | c.WS_VISIBLE | c.BS_AUTOCHECKBOX,
        27,
        130,
        168,
        54,
        h,
        4203,
        0,
        None,
    )
    g.ShowWindow(h, c.SW_SHOWNOACTIVATE)
    g.UpdateWindow(h)
    handles.extend([h, e, b])
    ready.set()
    g.PumpMessages()


def run(folder):
    root = Path(folder)
    s = core.Store(root / "profile")
    s.enable_chat(s.cfg["providers"][0])
    s.cfg.update(mode="free", speaking=False, accessLevel="full", actionSpeed="fast")
    a = main.App(s, False)
    replies = []

    def event(ev, **data):
        if ev == "reply":
            replies.append(data["display_text"])
            print("REPLY", data["display_text"], flush=True)
        if ev == "desktop_state" and data.get("paused"):
            a.cancel.set()

    a.emit = event

    def deny(*args, **kwargs):
        raise AssertionError(
            "Local UIA fixture must not need a capture or network call"
        )

    ready = threading.Event()
    handles = []
    threading.Thread(target=editor, args=(ready, handles), daemon=True).start()
    assert ready.wait(6)
    h, e, b = handles
    p = subprocess.Popen(
        ["node", "scripts/browser_lab.cjs", folder],
        creationflags=subprocess.CREATE_NO_WINDOW,
        stdout=subprocess.PIPE,
        encoding="utf8",
    )
    try:
        for _ in range(360):
            if (root / "ready").exists():
                break
            time.sleep(0.05)
        browser = next(
            row for row in desktop.windows() if row["title"].startswith("Orbit lab 08")
        )
        chrome = int(browser["id"])

        def allowed():
            return [row for row in rows() if int(row["id"]) in (h, chrome)]

        rows = desktop.windows
        with (
            patch.object(desktop, "windows", allowed),
            patch.object(desktop, "capture", deny),
            patch.object(desktop, "chat", deny),
            patch.object(main, "stream_chat", deny),
        ):
            initial = win32api.GetCursorPos()
            oldapply = nativeui.apply

            def traced(op, pattern, value=None):
                print(
                    "UIA",
                    op,
                    "state",
                    g.SendMessage(b, c.BM_GETCHECK, 0, 0),
                    flush=True,
                )
                result = oldapply(op, pattern, value)
                print(
                    "READ",
                    op,
                    result,
                    "state",
                    g.SendMessage(b, c.BM_GETCHECK, 0, 0),
                    flush=True,
                )
                return result

            nativeui.apply = traced
            a.ask(
                "在 Orbit lab 08 里点击 YouTube，然后切到 Lab editor 点击 Preview，然后在 Lab editor 窗口里把 Title 字段改成「本周总结」"
            )
            a.ask("弄好了吗？")
            print("Result", a.receipts.summary(), flush=True)
            assert initial == win32api.GetCursorPos()
            assert (
                a.receipts.last().count == 3 and a.receipts.last().state == "verified"
            )
            assert g.SendMessage(b, c.BM_GETCHECK, 0, 0) == 1
            assert g.GetWindowText(chrome).startswith("YouTube")
            assert g.GetWindowText(e) == "本周总结"
            assert replies[-2] == replies[-1]
            assert a.previous_window()[0] == h
            a.ask("在 Lab editor 窗口里把 Title 字段改成「草稿」")
            assert (
                g.GetWindowText(e) == "草稿" and a.receipts.last().state == "verified"
            )
            assert all("ProtectedText" not in n.name for n in nativeui.inspect(chrome))
            a.ask("在 Orbit lab 08 里点击 Help，然后切到 Lab editor 点击 Preview")
            assert a.receipts.last().count == 1 and a.receipts.last().state == "sent"
            assert g.SendMessage(b, c.BM_GETCHECK, 0, 0) == 1
            assert "后续窗口操作已停止" in replies[-1]
            a.ask("切到 Lab editor")
            print("FOCUS", g.GetForegroundWindow() == h, a.receipts.summary())
            assert (g.GetForegroundWindow() == h) == (
                a.receipts.last().state == "verified"
            )
    finally:
        (root / "end").touch()
        out = p.communicate(timeout=12)[0]
        print(out)
        g.PostMessage(h, c.WM_CLOSE, 0, 0)
        s.db.close()
    assert out.count("LAB YouTube") == 1 and out.count("LAB Help") == 1


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=".testdata") as d:
        run(d)
    print("PASS Chrome + Win32 editor + uncertain outcome stops next target")
