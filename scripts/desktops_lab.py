"""Check virtual desktop isolation by moving only the disposable process's own window."""

import ctypes
from ctypes import POINTER, wintypes
from pathlib import Path
import time
import sys

sys.coinit_flags = 2

import win32api
import win32con as c
import win32gui as g
import win32process
from comtypes import GUID, HRESULT, IUnknown, COMMETHOD
from comtypes.client import CreateObject

import desktop


class IVirtualDesktopManager(IUnknown):
    _iid_ = GUID("{A5CD92FF-29BE-454C-8D04-D82879FB3F1B}")
    _methods_ = [
        COMMETHOD(
            [],
            HRESULT,
            "IsWindowOnCurrentVirtualDesktop",
            (["in"], wintypes.HWND, "h"),
            (["out"], POINTER(wintypes.BOOL), "here"),
        ),
        COMMETHOD(
            [],
            HRESULT,
            "GetWindowDesktopId",
            (["in"], wintypes.HWND, "h"),
            (["out"], POINTER(GUID), "id"),
        ),
        COMMETHOD(
            [],
            HRESULT,
            "MoveWindowToDesktop",
            (["in"], wintypes.HWND, "h"),
            (["in"], POINTER(GUID), "id"),
        ),
    ]


mgr = CreateObject(
    "{AA509086-5CA9-4C25-8F95-589D3C07B48A}", interface=IVirtualDesktopManager
)


def run():
    wc = g.WNDCLASS()
    wc.lpszClassName = "VesperDisposableDesktopSample"
    wc.hInstance = ctypes.windll.kernel32.GetModuleHandleW(None)
    wc.lpfnWndProc = g.DefWindowProc
    cls = g.RegisterClass(wc)
    h = g.CreateWindowEx(
        c.WS_EX_APPWINDOW,
        cls,
        "Vesper Workspace Test",
        c.WS_OVERLAPPEDWINDOW,
        150,
        135,
        165,
        112,
        0,
        0,
        0,
        None,
    )
    g.ShowWindow(h, c.SW_SHOWNOACTIVATE)
    g.UpdateWindow(h)
    try:
        for _ in range(22):
            g.PumpWaitingMessages()
            time.sleep(0.04)
        assert (
            win32process.GetWindowThreadProcessId(h)[1]
            == win32api.GetCurrentProcessId()
        )
        here = mgr.GetWindowDesktopId(h)
        assert mgr.IsWindowOnCurrentVirtualDesktop(h)
        assert any(r["id"] == str(h) for r in desktop.windows())
        ids = {}

        def locate(w, _):
            if w == h or not g.IsWindowVisible(w):
                return
            try:
                if not mgr.IsWindowOnCurrentVirtualDesktop(w):
                    key = mgr.GetWindowDesktopId(w)
                    if key != here and key != GUID():
                        ids[str(key)] = key
            except Exception:
                pass

        g.EnumWindows(locate, None)
        print("other desktops with windows", len(ids))
        if not ids:
            print("SKIP need another virtual desktop with a window")
            return
        dest = next(iter(ids.values()))
        print("before", desktop.cloaked(h))
        mgr.MoveWindowToDesktop(h, ctypes.byref(dest))
        time.sleep(0.25)
        print("away", desktop.cloaked(h))
        assert desktop.cloaked(h) and not mgr.IsWindowOnCurrentVirtualDesktop(h)
        assert not any(r["id"] == str(h) for r in desktop.windows())
        mgr.MoveWindowToDesktop(h, ctypes.byref(here))
        time.sleep(0.25)
        assert not desktop.cloaked(h) and mgr.IsWindowOnCurrentVirtualDesktop(h)
        assert any(r["id"] == str(h) for r in desktop.windows())
        print("PASS current → other → current. No system desktop switch.")
    finally:
        g.DestroyWindow(h)


if __name__ == "__main__":
    run()
