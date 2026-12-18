"""Check that a packaged Vesper keeps its native bar hidden across a restart."""

import csv
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import win32gui
import win32process

NO_WINDOW = subprocess.CREATE_NO_WINDOW
BAR_TITLE = "Vesper · Voice"
SETTLE_SECONDS = 8


def vesper_is_running(executable):
    names = {"vesper.exe", executable.name.casefold()}
    processes = subprocess.check_output(
        ["tasklist.exe", "/FO", "CSV", "/NH"],
        creationflags=NO_WINDOW,
    )
    # Image names are compared as ASCII. Process paths and unrelated user data
    # are not needed.
    return any(
        row and row[0].casefold() in names
        for row in csv.reader(processes.decode("ascii", "replace").splitlines())
    )


def observe(process, duration, stage):
    """Continuously check the existing bar HWND so a missing UI cannot pass."""
    end = time.monotonic() + duration
    bar_seen = False
    while time.monotonic() < end:
        assert process.poll() is None, "Vesper exited during " + stage
        bars = []

        def collect(handle, _):
            if (
                win32process.GetWindowThreadProcessId(handle)[1] == process.pid
                and win32gui.GetWindowText(handle) == BAR_TITLE
            ):
                bars.append(handle)

        win32gui.EnumWindows(collect, None)
        bar_seen |= bool(bars)
        assert not any(map(win32gui.IsWindowVisible, bars)), "Visible bar during " + stage
        time.sleep(0.025)
    assert bar_seen, "No native bar window found during " + stage


def check_launch(executable, profile, relay):
    if vesper_is_running(executable):
        return False
    ipc = profile / "ipc.json"
    ipc.unlink(missing_ok=True)
    process = subprocess.Popen(
        [str(executable), "--quiet"],
        env=dict(
            os.environ,
            VESPER_DATA=str(profile),
            WEBVIEW2_USER_DATA_FOLDER=str(profile / "view"),
        ),
        creationflags=NO_WINDOW,
    )
    try:
        observe(process, SETTLE_SECONDS, "quiet startup")
        deadline = time.monotonic() + 12
        while not ipc.exists():
            assert time.monotonic() < deadline, "Isolated Vesper IPC did not start"
            observe(process, 0.15, "IPC startup")
        result = relay("notify", text="隐藏悬浮窗测试")
        assert result.get("received") is True, result
        observe(process, SETTLE_SECONDS, "notification")
        saved = json.loads((profile / "settings.json").read_text("utf8"))
        assert saved["barEnabled"] is False, "Hidden preference changed on disk"
        return True
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=10)


def main():
    executable = Path(sys.argv[1]).resolve(strict=True)
    if vesper_is_running(executable):
        print("SKIP: Vesper is already running")
        return
    test_data = Path(".testdata").resolve()
    test_data.mkdir(exist_ok=True)
    # WebView2 may keep an ephemeral file open momentarily after the host exits.
    with tempfile.TemporaryDirectory(dir=test_data, ignore_cleanup_errors=True) as temp:
        profile = Path(temp)
        (profile / "settings.json").write_text(
            json.dumps(
                {
                    "barEnabled": False,
                    "dock": "island",
                    "speaking": False,
                    "hotkey": "",
                    "mode": "push",
                }
            ),
            encoding="utf8",
        )
        # Resolve the project's module, then explicitly send only to this
        # test profile's authenticated pipe.
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
        os.environ["VESPER_DATA"] = str(profile)
        from links import relay

        for stage in ("first launch", "restart"):
            if not check_launch(executable, profile, relay):
                print("SKIP: another Vesper instance started before " + stage)
                return
            print("PASS: bar stayed hidden after " + stage + " and notification")


if __name__ == "__main__":
    main()
