"""Read-only speculative preparation while a request is still being spoken."""

import threading
import time

import desktop
import nativeui
import routing


class Preview:
    def __init__(self, app):
        self.app = app
        self.lock = threading.Lock()
        self.busy = False
        self.current = None
        self.recent = None
        self.stop = threading.Event()

    def track(self):
        """Keep just the most recent app handle, never titles or samples."""
        while not self.stop.wait(0.18):
            try:
                h = desktop.gui.GetForegroundWindow()
                if (
                    h
                    and not desktop.own_window(h)
                    and desktop.gui.IsWindowVisible(h)
                    and not desktop.cloaked(h)
                ):
                    if not self.recent or self.recent[0] != h:
                        self.recent = (h, desktop.identity(h), time.monotonic())
                    else:
                        self.recent = (h, self.recent[1], time.monotonic())
            except Exception:
                self.recent = None

    def order(self, rows):
        last = self.recent
        if not last or not desktop.own_window(desktop.gui.GetForegroundWindow()):
            return rows
        try:
            if (
                time.monotonic() - last[2] < 150
                and desktop.identity(last[0]) == last[1]
                and not desktop.cloaked(last[0])
            ):
                return sorted(rows, key=lambda r: int(r["id"]) != last[0])
        except Exception:
            pass
        return rows

    def offer(self, text, explicit):
        import situation

        app = self.app
        if app.steering or app.approvals or app.store.cfg["accessLevel"] != "full":
            return
        q = situation.name_free(text, app)
        if not explicit and q == text.strip():
            return
        mode = routing.direct(q)
        if mode not in ("drive", "guide"):
            return
        # No capture, network, clicks or key events are issued for a preview.
        with self.lock:
            if self.busy:
                return
            self.busy = True
        threading.Thread(
            target=self.warm,
            args=(q, mode, app.hearing.gen),
            name="VesperPreview",
            daemon=True,
        ).start()

    def warm(self, text, mode, generation):
        import pythoncom

        pythoncom.CoInitialize()
        try:
            _, rows = routing.pick_rows(text, self.order(desktop.windows()))
            if len(rows) != 1:
                return
            h = int(rows[0]["id"])
            ident = desktop.identity(h)
            key = routing.target_label(text, mode == "guide")
            if self.app.hearing.gen != generation or not key or desktop.cloaked(h):
                return
            matches = nativeui.candidates(nativeui.inspect(h), key)
            if (
                len(matches) == 1
                and self.app.hearing.gen == generation
                and self.app.store.cfg["accessLevel"] == "full"
            ):
                self.current = (
                    ident,
                    nativeui.key(key),
                    matches[0].signature,
                    time.monotonic() + 3,
                    generation,
                )
        except Exception:
            self.current = None
        finally:
            pythoncom.CoUninitialize()
            with self.lock:
                self.busy = False

    def match(self, ident, name):
        data = self.current
        if (
            data
            and data[3] > time.monotonic()
            and data[0] == ident
            and data[1] == nativeui.key(name)
            and self.app.hearing.gen == data[4]
        ):
            return data[2]
        return None
