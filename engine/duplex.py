"""Local incremental recognition, echo reference and end-of-speech timing."""

import re
import threading
import time
from difflib import SequenceMatcher

import numpy as np


class EchoReference:
    """Bounded reference for PCM we actually submitted to the output device.

    Match the mic block at unknown playback delay, estimate gain, and subtract
    the correlated part. Residual voice passes through to the VAD. SAPI has no
    PCM callback, so the text check is retained as a second line of defence.
    """

    def __init__(self):
        self.lock = threading.Lock()
        self.ref = np.empty(0, np.float32)
        self.until = 0.0
        self.last_pcm = 0.0
        self.gain = None
        self.words = ""

    def start(self, text):
        with self.lock:
            self.words = text
            self.gain = None
            self.until = time.monotonic() + 2.0
            self.ref = np.empty(0, np.float32)

    def tail(self):
        with self.lock:
            self.until = time.monotonic() + 1.3

    def push(self, samples, rate):
        a = np.asarray(samples, dtype=np.float32)
        if a.ndim > 1:
            a = a.mean(axis=1)
        if rate != 16000:
            a = np.interp(
                np.arange(0, len(a), rate / 16000), np.arange(len(a)), a
            ).astype(np.float32)
        with self.lock:
            now = time.monotonic()
            if now - self.last_pcm > 1.0:
                self.gain = None
                self.ref = np.empty(0, np.float32)
            self.ref = np.concatenate((self.ref, a))[-16000:]
            self.last_pcm = now
            self.until = now + 1.35

    def filter(self, mic):
        with self.lock:
            ref = self.ref
            known = self.gain
            fresh = time.monotonic() - self.last_pcm < 1.1
        if not fresh or len(ref) < len(mic):
            return mic, False
        power = float(mic @ mic)
        if power < 1e-7:
            return mic, False
        hits = np.correlate(ref, mic, "valid")
        sums = np.cumsum(
            np.concatenate((np.zeros(1, np.float32), ref * ref)), dtype=np.float64
        )
        energy = sums[len(mic) :] - sums[: -len(mic)]
        ratio = np.square(hits) / np.maximum(energy * power, 1e-10)
        i = int(ratio.argmax())
        if ratio[i] < 0.34 or energy[i] < 0.00001:
            return mic, False
        gain = float(hits[i] / energy[i])
        if ratio[i] > 0.96:
            with self.lock:
                if self.last_pcm and len(self.ref):
                    self.gain = gain
        elif known is not None and abs(gain - known) < abs(known) * 0.48:
            # During double talk the isolated echo is a better estimate
            # than projecting the near-end voice onto the output signal.
            gain = 0.85 * known + 0.15 * gain
        clean = mic - ref[i : i + len(mic)] * gain
        if ratio[i] > 0.985:
            return np.zeros_like(mic), True
        return clean, True

    def repeats(self, text, playing):
        with self.lock:
            if not playing and time.monotonic() > self.until:
                return False
            spoken = self.words

        def plain(s):
            return re.sub(r"[\W_]", "", s.lower())

        a, b = plain(text), plain(spoken)
        if len(a) < 3 or not b:
            return False
        if a in b:
            return True
        return len(a) >= 5 and SequenceMatcher(None, a, b).ratio() >= 0.78


class Partial:
    """Only the latest preview is useful. Final recognition always wins.

    A pause candidate can be reused only if no subsequent block has crossed
    the noise floor. Previews never authorize tools or enter conversation history.
    """

    def __init__(self, hearing):
        self.hearing = hearing
        self.condition = threading.Condition()
        self.next = None
        self.reset()

    def reset(self):
        with self.condition:
            self.next = None
            self.utterance = getattr(self, "utterance", 0) + 1
            self.changed = 0
            self.candidate = None
            self.last_request = 0
            self.last_text = ""
            self.last_voice = 0.0
            self.before_pause = False
            self.asked = False

    def feed(self, frames, gen, voiced, silent, level, noise, pushed):
        if not frames or voiced < 2:
            return
        with self.condition:
            if level > min(0.002, max(0.00058, noise * 1.38)):
                self.changed += 1
                self.last_voice = time.monotonic()
                self.candidate = None
                self.before_pause = False
            if voiced < 5 or len(frames) < 8:
                return
            short_pause = silent >= 4 and not self.before_pause
            if not short_pause and (silent or len(frames) - self.last_request < 14):
                return
            if short_pause:
                self.before_pause = True
            self.last_request = len(frames)
            self.next = (
                gen,
                self.utterance,
                self.changed,
                np.concatenate(frames),
                short_pause,
                pushed,
            )
            self.condition.notify()

    def ends(self, silent):
        """Give an incomplete correction a few extra blocks to continue.

        Steering is already held from the first voiced frame. Standalone
        'stop' never uses this extended window.
        """
        if silent < 10:
            return False
        if silent >= 21:
            return True
        with self.condition:
            words = re.sub(
                r"[，。！？, .?!]", "", self.candidate or self.last_text or ""
            ).lower()
        return words not in {
            "等等",
            "等一下",
            "等下",
            "先等等",
            "等一等",
            "不对",
            "我是说",
            "改成",
            "wait",
            "holdon",
            "imean",
            "changeto",
        }

    def finish(self):
        with self.condition:
            candidate = self.candidate
            state = dict(
                _end=self.last_voice or time.monotonic(), early=candidate or ""
            )
            visible = bool(self.last_text)
            self.reset()
        if visible:
            self.hearing.app.emit("partial", text="")
        return state

    def run(self):
        from hearing import builtin, normalize

        h = self.hearing
        while True:
            with self.condition:
                while self.next is None:
                    self.condition.wait()
                gen, turn, index, a, pause, pushed = self.next
                self.next = None
            if gen != h.gen or h.pending.unfinished_tasks:
                continue
            try:
                cfg = h.app.store.cfg
                text = h.app.local.recognize(
                    builtin(cfg["language"]), normalize(a)
                ).strip()
                with self.condition:
                    if gen != h.gen or turn != self.utterance or not text:
                        continue
                    if pause and self.changed == index:
                        self.candidate = text
                    allowed = (
                        pushed
                        or cfg.get("mode") != "wake"
                        or time.monotonic() < h.armed
                    )
                    if not allowed or h.app.player.echo.repeats(
                        text, h.app.player.busy
                    ):
                        continue
                    if text != self.last_text:
                        self.last_text = text
                        h.app.emit("partial", text=text[-135:])
                        if getattr(h.app, "preview", None):
                            h.app.preview.offer(
                                text, pushed or cfg.get("mode") != "free"
                            )
            except Exception:
                # A transient speculative decode cannot turn off final ASR.
                continue


class Timing:
    def __init__(self, emit):
        self.emit = emit
        self.lock = threading.Lock()
        self.end = 0.0
        self.points = {}

    def begin(self, source=0.0):
        with self.lock:
            self.end = source or time.monotonic()
            self.points = {}

    def note(self, name):
        with self.lock:
            if name in self.points or not self.end or time.monotonic() - self.end > 90:
                return
            self.points[name] = int(1000 * max(0, time.monotonic() - self.end))
            self.emit("timing", **self.points)
