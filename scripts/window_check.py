"""Exercise the real desktop backend against a dedicated off-screen Win32 edit control."""

import ctypes
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path("engine").resolve()))
ctypes.windll.user32.SetProcessDpiAwarenessContext(-4)
import desktop
import win32con as c
import win32gui as g

ready = threading.Event()
hw = []


def window():
    h = g.CreateWindowEx(
        c.WS_EX_TOOLWINDOW | c.WS_EX_NOACTIVATE,
        "Static",
        "Vesper QA",
        c.WS_OVERLAPPEDWINDOW,
        -28000,
        200,
        460,
        240,
        0,
        0,
        0,
        None,
    )
    g.CreateWindowEx(
        0,
        "Static",
        "VesperInput",
        c.WS_CHILD | c.WS_VISIBLE,
        20,
        12,
        160,
        35,
        h,
        4001,
        0,
        None,
    )
    e = g.CreateWindowEx(
        c.WS_EX_CLIENTEDGE,
        "Edit",
        "Testing",
        c.WS_CHILD | c.WS_VISIBLE | c.ES_AUTOHSCROLL,
        20,
        52,
        300,
        40,
        h,
        4002,
        0,
        None,
    )
    g.ShowWindow(h, c.SW_SHOWNOACTIVATE)
    g.UpdateWindow(h)
    hw.extend([h, e])
    ready.set()
    g.PumpMessages()


threading.Thread(target=window, daemon=True).start()
assert ready.wait(4)
h, e = hw
try:
    image, m = desktop.capture(h)
    print(m, len(image))
    assert m.origin_x < 0 and len(image) > 200
    from pywinauto import Desktop

    w = Desktop(backend="uia").window(handle=h).wrapper_object()
    names = [
        (x.element_info.name, x.element_info.control_type) for x in w.descendants()
    ]
    print(names)
    field = next(n for n, typ in names if typ == "Edit")
    value = "中文输入，Vesper 123。🌙"
    desktop.background(h, field, value)
    assert g.GetWindowText(e) == value
    print("PASS: UIA roundtrip")
finally:
    g.PostMessage(h, c.WM_CLOSE, 0, 0)
