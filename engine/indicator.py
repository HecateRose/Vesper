"""A click-through per-task pointer. UI Automation does not need the OS cursor."""

from contextlib import contextmanager
from ctypes import byref, windll, wintypes
from typing import Any, cast

import win32api
import win32con as wc
import win32gui as gui


@contextmanager
def pointer(h, point):
    x, y = map(round, point)
    view = 0
    try:
        try:
            hit = gui.WindowFromPoint((x, y))
            if gui.GetAncestor(hit, 2) == h:
                view = gui.CreateWindowEx(
                    wc.WS_EX_LAYERED
                    | wc.WS_EX_TRANSPARENT
                    | wc.WS_EX_TOPMOST
                    | wc.WS_EX_TOOLWINDOW
                    | wc.WS_EX_NOACTIVATE,
                    "Static",
                    "",
                    wc.WS_POPUP,
                    x - 6,
                    y - 6,
                    38,
                    44,
                    0,
                    0,
                    0,
                    None,
                )
                key = win32api.RGB(1, 1, 1)
                gui.SetLayeredWindowAttributes(view, key, 255, wc.LWA_COLORKEY)
                gui.ShowWindow(view, wc.SW_SHOWNOACTIVATE)
                gui.UpdateWindow(view)
                dc = gui.GetDC(view)
                bg = gui.CreateSolidBrush(key)
                brush = gui.CreateSolidBrush(win32api.RGB(22, 132, 235))
                pen = gui.CreatePen(wc.PS_SOLID, 2, win32api.RGB(255, 255, 255))
                prev = gui.SelectObject(dc, cast(Any, brush))
                old = gui.SelectObject(dc, cast(Any, pen))
                try:
                    windll.user32.FillRect(
                        dc, byref(wintypes.RECT(0, 0, 38, 44)), int(cast(Any, bg))
                    )
                    gui.Polygon(
                        dc,
                        [
                            (6, 6),
                            (29, 24),
                            (19, 25),
                            (25, 36),
                            (19, 39),
                            (13, 27),
                            (6, 33),
                        ],
                    )
                finally:
                    gui.SelectObject(dc, prev)
                    gui.SelectObject(dc, old)
                    gui.ReleaseDC(view, dc)
                    for obj in (brush, pen, bg):
                        gui.DeleteObject(obj)
        except Exception:
            pass
        yield bool(view)
    finally:
        if view and gui.IsWindow(view):
            gui.DestroyWindow(view)
