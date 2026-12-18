"""Exercise a disposable Win32 common dialog with no upload or real file access."""

import sys

sys.coinit_flags = 2
import ctypes
import os
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch
import win32con as c
import win32gui as g
import win32process
import pythoncom
import desktop
import nativeui
import core
import main

ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)
TITLE = "Vesper dialog lab 08"


def run(folder):
    p = Path(folder)
    goal = p / "Vesper trial 08.txt"
    goal.write_text("test file only", "utf8")

    def show():
        pythoncom.CoInitialize()
        try:
            g.GetOpenFileNameW(
                InitialDir=folder,
                Title=TITLE,
                Flags=c.OFN_NOCHANGEDIR
                | c.OFN_EXPLORER
                | c.OFN_FILEMUSTEXIST
                | 0x02000000,
                Filter="Text\0*.txt\0",
            )
        except g.error:
            pass
        finally:
            pythoncom.CoUninitialize()

    t = threading.Thread(target=show, daemon=True)
    t.start()
    for _ in range(100):
        h = g.FindWindow("#32770", TITLE)
        if h and win32process.GetWindowThreadProcessId(h)[1] == os.getpid():
            break
        time.sleep(0.08)
    else:
        raise ValueError("No dialog")
    s = core.Store(p / "profile")
    try:
        s.enable_chat(s.cfg["providers"][0])
        s.cfg.update(accessLevel="full", speaking=False)
        a = main.App(s, False)

        def event(e, **v):
            if e in ("reply", "error"):
                print(e, v.get("display_text", v), flush=True)
            if e == "desktop_state" and v["paused"]:
                a.cancel.set()

        a.emit = event
        time.sleep(0.7)
        rows = [r for r in desktop.windows() if int(r["id"]) == h]
        assert len(rows) == 1 and desktop.identity(h)[1] == os.getpid()
        nodes = nativeui.inspect(h)
        print(
            "Controls",
            [
                (n.kind, n.name, n.aid)
                for n in nodes
                if n.kind in ("Edit", "ComboBox", "Button")
                and n.name.startswith(
                    ("文件名", "File name", "取消", "Cancel", "打开", "Open")
                )
            ],
            flush=True,
        )
        assert any(n.name.startswith("Vesper trial 08") for n in nodes)

        def deny(*args, **kwargs):
            raise AssertionError("Only local controls allowed")

        with (
            patch.object(desktop, "windows", return_value=rows),
            patch.object(desktop, "capture", deny),
            patch.object(desktop, "chat", deny),
            patch.object(main, "stream_chat", deny),
            patch.object(desktop, "guarded_input", deny),
        ):
            a.ask("在文件名里输入「Vesper trial 08.txt」")
            assert a.receipts.last().state == "verified"
            print(
                "PASS Windows open dialog. Typed into file name, no open or save.",
                flush=True,
            )
    finally:
        if g.IsWindow(h) and win32process.GetWindowThreadProcessId(h)[1] == os.getpid():
            g.PostMessage(h, c.WM_CLOSE, 0, 0)
        t.join(3)
        s.db.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=str(Path(".testdata").resolve())) as folder:
        run(folder)
