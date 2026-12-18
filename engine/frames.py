"""Bounded, task-local latest-frame feed. Never persists an image."""

import base64
import hashlib
import io
import threading
import time
from collections import deque
from dataclasses import dataclass

from PIL import Image, ImageChops


@dataclass
class Frame:
    seq: int
    stamp: float
    image: str
    mapping: object
    digest: bytes

    def pixels(self):
        return Image.open(io.BytesIO(base64.b64decode(self.image))).convert("RGB")


def change(before, after, point=None):
    """Ignore compression noise and changes far from a proposed coordinate."""
    if before.mapping != after.mapping:
        return True
    if before.digest == after.digest:
        return False
    try:
        left, right = before.pixels(), after.pixels()
        if left.size != right.size:
            return True
        if point is None:
            left.thumbnail((400, 250))
            right.thumbnail((400, 250))
        else:
            x, y = point
            rect = (
                max(0, x - 52),
                max(0, y - 34),
                min(left.width, x + 53),
                min(left.height, y + 35),
            )
            left, right = left.crop(rect), right.crop(rect)
        hist = ImageChops.difference(left, right).convert("L").histogram()
        return sum(hist[22:]) > max(12, sum(hist) * (0.025 if point else 0.0015))
    except (ValueError, OSError):
        return True


def patch(before, after):
    """Return an annotated changed rectangle or None when a full frame is needed."""
    if before.mapping != after.mapping or before.digest == after.digest:
        return None
    try:
        a, b = before.pixels(), after.pixels()
        if a.size != b.size:
            return None
        w, h = b.size
        box = (
            ImageChops.difference(a, b)
            .convert("L")
            .point([0] * 29 + [255] * 227)
            .getbbox()
        )
        if not box:
            return None
        l, t, r, d = box
        l, t, r, d = max(0, l - 56), max(0, t - 48), min(w, r + 56), min(h, d + 48)
        if (r - l) * (d - t) > 0.56 * w * h:
            return None
        out = io.BytesIO()
        b.crop((l, t, r, d)).save(out, "JPEG", quality=90)
        return (l, t, r, d), base64.b64encode(out.getvalue()).decode()
    except (ValueError, OSError):
        return None


def sample(source, seq):
    start = time.perf_counter()
    image, mapping = source()
    return Frame(
        seq,
        start,
        image,
        mapping,
        hashlib.blake2s(image.encode("ascii"), digest_size=16).digest(),
    )


class FrameFeed:
    """Pixel work is independent from model inference. Expired plans never use a held image."""

    def __init__(self, source, active, allowed, stop, interval=0.26):
        self.source = source
        self.active = active
        self.allowed = allowed
        self.stop = stop
        self.interval = interval
        self.queue = deque(maxlen=4)
        self.close_event = threading.Event()
        self.wake = threading.Event()
        self.condition = threading.Condition()
        self.error = None
        self.seq = self.changes = 0
        self.thread = None

    def start(self):
        if self.thread is None:
            self.thread = threading.Thread(
                target=self.pump, name="VesperFrames", daemon=True
            )
            self.thread.start()

    def pump(self):
        try:
            while not self.close_event.is_set() and not self.stop.is_set():
                if self.active():
                    self.allowed()
                    frame = sample(self.source, self.seq + 1)
                    self.allowed()
                    with self.condition:
                        self.seq = frame.seq
                        if (
                            not self.queue
                            or self.queue[-1].digest != frame.digest
                            or self.queue[-1].mapping != frame.mapping
                        ):
                            self.changes += 1
                            self.queue.append(frame)
                        else:
                            frame.image = self.queue[-1].image
                            self.queue[-1] = frame
                        self.condition.notify_all()
                self.wake.wait(self.interval)
                self.wake.clear()
        except Exception as e:
            with self.condition:
                self.error = e
                self.condition.notify_all()

    def fresh(self, since=0.0, timeout=3.5):
        self.start()
        end = time.perf_counter() + timeout
        with self.condition:
            if self.queue and self.queue[-1].stamp > since and not self.error:
                return self.queue[-1]
            self.wake.set()
            while (
                time.perf_counter() < end
                and not self.stop.is_set()
                and not self.close_event.is_set()
            ):
                if self.error:
                    raise self.error
                if self.queue and self.queue[-1].stamp > since:
                    return self.queue[-1]
                self.condition.wait(0.04)
        raise ValueError("没收到新的窗口画面，已停止操作。")

    def settled(self, before, posted, revision):
        """Wait briefly for an actual redraw. A timeout is never evidence of success."""
        until = posted + 1.65
        latest = self.fresh(posted)
        while time.perf_counter() < until and not revision.is_set():
            changed = change(before, latest)
            if changed and latest.stamp >= posted + 0.12:
                break
            if self.stop.wait(0.09):
                break
            latest = self.fresh(time.perf_counter() - 0.035)
        return latest

    def close(self):
        self.close_event.set()
        self.wake.set()
        with self.condition:
            self.condition.notify_all()
        if self.thread:
            self.thread.join(0.45)
        self.queue.clear()
