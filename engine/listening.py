"""Opt-in continuous listening and a bounded queue for speech awaiting a decision."""

import threading
import time
from collections import deque


def restore(cfg):
    return (
        cfg.get("resumeListening") is True
        and cfg.get("mode") in ("free", "wake")
        and cfg.get("listeningMode") == cfg["mode"]
    )


def remember(store, on):
    with store.lock:
        c = store.cfg
        new = (
            c["mode"]
            if on and c.get("resumeListening") is True and c["mode"] in ("free", "wake")
            else ""
        )
        previous = c.get("listeningMode", "")
        if previous != new:
            c["listeningMode"] = new
            try:
                store.persist()
            except Exception:
                c["listeningMode"] = previous
                raise


class SpeechQueue:
    """Coalesce adjacent utterances, invalidate stale turns on pause or profile change."""

    def __init__(self, app):
        self.app = app
        self.epoch = 0
        self.lock = threading.RLock()
        self.ambient = deque(maxlen=4)
        self.waiting = deque(maxlen=8)
        self.running = False
        self.last_reply = 0.0
        self.last_error = -100.0
        self.token = None
        self.owns_busy = False

    def reset(self):
        with self.lock:
            self.epoch += 1
            self.ambient.clear()
            self.waiting.clear()
            self.last_reply = 0.0
            if self.token is not None:
                self.token.set()
                self.token = None

    def current(self):
        with self.lock:
            now = time.monotonic()
            while self.ambient and now - self.ambient[0][0] >= 45:
                self.ambient.popleft()
            return [q for _, q in self.ambient], bool(
                self.last_reply and now - self.last_reply < 30
            )

    def submit(self, text):
        with self.lock:
            self.waiting.append((time.monotonic(), text[:2000]))
            if self.running:
                if self.token is not None:
                    self.token.set()
                return
            self.running = True
        while True:
            with self.lock:
                if not self.waiting:
                    self.running = False
                    return
                epoch = self.epoch
                batch = [(t, q) for t, q in self.waiting if time.monotonic() - t < 12]
                self.waiting.clear()
            if not batch:
                continue
            if not self.app.busy.acquire(timeout=0.25):
                with self.lock:
                    if self.epoch == epoch:
                        tail = list(self.waiting)
                        self.waiting.clear()
                        self.waiting.extend(
                            (stamp, q)
                            for stamp, q in batch + tail
                            if time.monotonic() - stamp < 12
                        )
                continue
            # Network latency in ambient speech must not block typing or preferences.
            self.app.busy.release()
            try:
                with self.lock:
                    if self.epoch != epoch:
                        continue
                    token = self.token = threading.Event()
                    text = " ".join(q for _, q in batch)
                self.app.converse(text, token, free=True)
            except Exception as exc:
                if self.epoch == epoch and time.monotonic() - self.last_error > 30:
                    self.last_error = time.monotonic()
                    self.app.error(exc)
            finally:
                with self.lock:
                    self.token = None
                    if self.owns_busy:
                        self.owns_busy = False
                        self.app.busy.release()

    def choose(self, text, result, token):
        with self.lock:
            if token.is_set() or self.waiting:
                if self.waiting and self.token is token:
                    self.ambient.append((time.monotonic(), text[:360]))
                return False
            if result["decision"] == "silent":
                self.ambient.append((time.monotonic(), text[:360]))
                return False
            if not self.app.busy.acquire(False):
                return False
            self.owns_busy = True
            self.app.cancel = token
            self.ambient.clear()
            self.last_reply = time.monotonic()
            self.token = None
            return True
