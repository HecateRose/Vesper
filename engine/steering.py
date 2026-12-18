"""One in-flight window task. A correction invalidates all unexecuted plans."""

import re
import threading
import time


def direction(text):
    line = text.casefold().strip(" ，,。！？!?.")
    if line in (
        "暂停",
        "等一下",
        "等等",
        "等一等",
        "先等等",
        "等下",
        "先停一下",
        "暂停一下",
        "先暂停",
        "暫停",
        "hold on",
        "wait",
        "pause",
    ):
        return "pause"
    if line in (
        "继续",
        "继续吧",
        "继续操作",
        "接着做",
        "繼續",
        "go on",
        "resume",
        "continue",
    ):
        return "resume"
    if line in (
        "取消",
        "停止操作",
        "取消任务",
        "停止任务",
        "算了",
        "不用了",
        "别做了",
        "别点了",
        "不要点击",
        "不要点了",
        "别再点了",
        "停止点击",
        "取消操作",
        "stop clicking",
        "取消任務",
        "cancel",
        "stop task",
    ):
        return "cancel"
    return "revise"


def refers_back(text):
    text = re.sub(r"^(?:星期五|大肥鱼|Friday|Vesper)[， ,]*", "", text, flags=re.I)
    return bool(
        re.search(
            r"^(那|就|再|顺便|然[后後]|接着|幫我|帮我)?(帮我|请|你|替我)?(点它|点一下它|点这个|点击它|帮我做[吧。！]?$|替我做[吧。！]?$|改成|选中它|打开它|把它|點它|點這個|移到|挪到|再标一次|再指一次|圈一下它|点一下吧|来操作|来做)|(?:点|开|选|标|圈).{0,4}刚[才刚](的|那个)|\b(do (that|it)|click (there|it|that)|move it|change it|show (that|it) again)\b",
            text.strip(),
            re.I,
        )
    )


def prior_action(text):
    return "guide" if re.search("标|圈|指一|show", text, re.I) else "drive"


class Revision:
    def __init__(self, controller, number):
        self.controller = controller
        self.number = number

    def is_set(self):
        return self.controller.stop.is_set() or self.stale()

    def stale(self):
        return self.number != self.controller.number

    def superseded(self):
        return not self.controller.settled(self.number)


class Steering:
    def __init__(self, app, goal, stop, external=False):
        self.app = app
        self.stop = stop
        self.goal = goal
        self.original = goal
        self.title = ""
        self.external = external
        self.number = 0
        self.paused = False
        self.changed = threading.Condition()
        self.step = 0
        self.latest_voice = 0
        self.pending = set()
        self.note = ""

    def hold(self):
        with self.changed:
            key = (self.number, object())
            self.pending.add(key)
            return key

    def release(self, key):
        with self.changed:
            self.pending.discard(key)
            self.changed.notify_all()

    def settled(self, number):
        """Wait only at step boundaries, never between mouse/key down and up."""
        with self.changed:
            start = time.monotonic()
            shown = False
            hearing = getattr(self.app, "hearing", None)
            while self.pending or getattr(hearing, "mid_utterance", False):
                if self.stop.is_set() or self.number != number:
                    return False
                if not shown:
                    self.status("listen")
                    shown = True
                if time.monotonic() - start > 35:
                    # Never carry out an old plan on a timed-out correction.
                    self.change("pause")
                    return False
                self.changed.wait(0.04)
            current = not self.stop.is_set() and self.number == number
            if current and shown:
                self.status(self.note)
            return current

    def status(self, note=""):
        if note != "listen":
            self.note = note
        self.app.emit(
            "desktop_state",
            paused=self.paused,
            step=self.step,
            goal=self.goal[:150],
            note=note,
            external=self.external,
            title=self.title[:80],
        )

    def change(self, command, text=""):
        with self.changed:
            if self.stop.is_set():
                return False
            if command == "cancel":
                self.stop.set()
                self.changed.notify_all()
                return True
            if command == "revise" and (self.external or not text.strip()):
                return False
            if command not in ("revise", "pause", "resume"):
                return False
            if command == "revise":
                self.goal = text.strip()[:1200]
            self.number += 1
            self.pending.clear()
            self.latest_voice += 1
            self.paused = command == "pause"
            self.changed.notify_all()
            self.status()
            return True

    def ready(self):
        with self.changed:
            start = time.monotonic()
            while self.paused and not self.stop.is_set():
                if time.monotonic() - start > 180:
                    self.stop.set()
                    raise ValueError("操作已暂停三分钟，当前任务已结束。")
                self.changed.wait(0.15)
            if self.stop.is_set():
                raise ValueError("已取消当前任务")
            return Revision(self, self.number), self.goal

    def listen(self, text):
        with self.changed:
            self.latest_voice += 1
            serial = self.latest_voice
            key = self.hold()
        try:
            return self.classify(text, serial)
        except Exception:
            # No action based on a guess if the correction could not be classified.
            with self.changed:
                if serial == self.latest_voice and self.app.steering is self:
                    self.change("pause")
            raise
        finally:
            self.release(key)

    def classify(self, text, serial):
        from voice import chat, obj

        hearing = getattr(self.app, "hearing", None)
        generation = getattr(hearing, "gen", None)
        raw = chat(
            self.app.store.provider("chat"),
            [
                {
                    "role": "system",
                    "content": '当前正在完成一个桌面任务。请判断这句人声是否明确要求你暂停、继续、取消或修正当前工作。对旁人说话、自言自语、内容不明确、与任务无关都选 ignore。只返回 JSON {"direction":"pause/resume/cancel/revise/ignore"}，不执行任何动作。',
                },
                {
                    "role": "user",
                    "content": "进行中的任务："
                    + self.goal[:260]
                    + "\n刚听到的话："
                    + text[:650],
                },
            ],
        )
        selected = obj(raw).get("direction")
        with self.changed:
            if (
                serial != self.latest_voice
                or self.app.steering is not self
                or self.stop.is_set()
                or selected == "ignore"
            ):
                return
            if (
                generation != getattr(hearing, "gen", None)
                or selected not in ("pause", "resume", "cancel", "revise")
                or (self.external and selected == "revise")
            ):
                self.change("pause")
                return
            if self.change(selected, text):
                self.app.emit("user", text=text)
