"""Session-scoped action ledger. Never store pasted text, frames or titles on disk."""

import re
import threading
import time
from collections import deque
from dataclasses import dataclass

from core import safe_note, uid


def asks_status(text):
    return bool(
        re.fullmatch(
            r"(?:(?:那个|刚刚|刚才|刚|你|到底|然后|那|现在|所以|已经|真的|到底有没有|有没有|是否|怎么|为什么|还|没|有|成功|到底)[， ,]*)*"
            r"(?:点(?:击|完|开|好|到了?|上|进去|过)?|點(?:擊|開|好|過)?|打开|打開|执行|操作|弄好|做完|做好|完成|处理好|搞定|改好|输完|输入)(?:成功|完|好)?(?:了[吗嗎没嘛么呢没有]?|没[有呀]?|了没有|过[吗嗎]|嗎|吗|到没有|没有|了没有啊|到吗|了么|了吗[呀啊])"
            r"|(?:刚才|上次|到底|上一[步次])?(?:做了什么|做了什麼|操作结果|有点吗|点了哪[个里]|点的哪[里个]|操作到哪了|任务(进度|怎么样了)|进度怎么样|进度如何|进行到哪了|到哪一步了|结果呢|为什么没点|怎么没反应|点没点|点开没|成功了吗|好了吗)"
            r"|(?:你|刚才|已经|到底|刚刚|真的|你刚才|你已经|你到底)*(?:点击|点开|点|打开|選中|点击了|點擊|點開|选中)(?:了)?[ 「“]?[a-zA-Z0-9一-鿿._ -]{1,50}[」”]?(?:了[吗嗎没嘛么]|了没有|成功了吗|成功没)"
            r"|(?:did you (?:click|open|do|finish|change|type)(?: (?:on )?(?:it|that|anything))?|is it (?:done|open)|what happened|what did you do|status|did it work)",
            text.casefold().strip(" 啊呢呀？?!！。,.，"),
            re.I,
        )
    )


def clean_label(label):
    return (
        label[:80]
        if label
        and safe_note(label)
        and not re.search(r"://|[\\/]|@|\b\d{6,}\b", label)
        else ""
    )


def error_text(error, en=False):
    if type(error) is ValueError:
        msg = str(error).strip()
        if safe_note(msg) and len(msg) <= 220:
            from localization import local

            return local(msg, "en" if en else "zh-CN")
    return (
        "The window or service could not be reached."
        if en
        else "暂时无法连接目标窗口或模型服务。"
    )


@dataclass
class Entry:
    id: str
    scope: tuple
    stamp: float
    mode: str
    state: str = "locating"
    count: int = 0
    verb: str = ""
    target: str = ""
    result: str = ""
    reason: str = ""
    start: float = 0.0
    first: int = -1
    external: bool = False
    navigation: bool = False


class Receipts:
    """Immediate status queries do not wait on the planner, approvals or user speech."""

    def __init__(self, app):
        self.app = app
        self.lock = threading.RLock()
        self.items = deque(maxlen=16)
        self.checkpoint = None

    def clear(self):
        with self.lock:
            self.items.clear()
            self.checkpoint = None

    def mark(self, row, ident, digest):
        with self.lock:
            self.checkpoint = (
                (row.scope, ident, time.monotonic(), digest)
                if row and not row.external and digest
                else None
            )

    def restore_target(self, row, ident):
        with self.lock:
            if not row or row.external or not self.checkpoint:
                return None
            scope, key, stamp, digest = self.checkpoint
            if (
                scope == row.scope == self.app.desktop_scope()
                and ident == key
                and time.monotonic() - stamp < 180
            ):
                return digest
            return None

    def begin(self, mode, external=False):
        row = Entry(
            uid(),
            self.app.desktop_scope(),
            time.monotonic(),
            mode,
            start=time.monotonic(),
            external=external,
        )
        with self.lock:
            self.items.append(row)
        self.update(row, "locating")
        return row

    def update(self, row, state, **changes):
        if row is None:
            return
        with self.lock:
            row.state = state
            row.stamp = time.monotonic()
            for k, v in changes.items():
                setattr(row, k, v)
            self.app.emit("receipt", **self.public(row))

    def posted(self, row, verb, name=""):
        if row is not None:
            self.app.timing.note("actionMs")
            self.update(
                row,
                "checking",
                count=row.count + 1,
                verb=verb,
                target=clean_label(name),
                first=row.first
                if row.first >= 0
                else int(1000 * (time.monotonic() - row.start)),
            )

    def pending(self, row, verb, name=""):
        self.update(
            row, "sending", verb=verb, target=clean_label(name), navigation=False
        )

    def finish(self, row, result, verified=False):
        state = (
            ("verified" if verified else "sent")
            if row.count
            else ("observed" if row.mode in ("observe", "guide") else "skipped")
        )
        self.update(row, state, result=str(result)[:350])

    def fail(self, row, e, cancelled=False):
        state = (
            "cancelled" if cancelled or str(e) == "操作已取消或授权超时" else "failed"
        )
        if row.state == "sending":
            state = "uncertain"
        self.update(
            row, state, reason=error_text(e, self.app.store.cfg["language"] == "en")
        )

    def last(self):
        with self.lock:
            return next(
                (
                    i
                    for i in reversed(self.items)
                    if not i.external
                    and i.scope == self.app.desktop_scope()
                    and time.monotonic() - i.stamp < 900
                ),
                None,
            )

    @staticmethod
    def public(row):
        return dict(
            id=row.id,
            state=row.state,
            mode=row.mode,
            steps=row.count,
            verb=row.verb,
            target=row.target,
            firstActionMs=row.first,
            elapsedMs=int(1000 * (time.monotonic() - row.start)),
        )

    def summary(self):
        with self.lock:
            row = self.last()
            if not row:
                return None
            d = self.public(row)
            d.pop("id")
            d["secondsAgo"] = round(time.monotonic() - row.stamp)
            # The operation may have been authorized for the selected window only.
            # Never return screenshot text or application content to a check-in.
            d.pop("target")
            return d

    def recheck_page(self):
        """A status question may confirm a delayed link in the original window."""
        import desktop
        import nativeui

        row = self.last()
        recent = self.app.recent_desktop
        if (
            row is None
            or not row.navigation
            or not recent
            or row.state != "sent"
            or row.verb != "click"
            or not row.target
            or time.monotonic() - row.stamp > 20
            or row.count != 1
            or self.app.cancel.is_set()
            or self.app.steering
        ):
            return
        h, ident, expires, _, _, scope, previous, _ = recent
        if not h or scope != row.scope or time.monotonic() >= expires:
            return

        def read():
            if (
                recent is self.app.recent_desktop
                and not self.app.cancel.is_set()
                and desktop.gui.IsWindowVisible(h)
                and not desktop.gui.IsIconic(h)
                and not desktop.cloaked(h)
                and desktop.identity(h) == ident
                and not desktop.own_window(h)
            ):
                return desktop.gui.GetWindowText(h)
            return ""

        try:
            title = read()
            if (
                not title
                or title == previous
                or not nativeui.page_caption(row.target, title)
            ):
                return
            if self.app.cancel.wait(0.16) or read() != title:
                return
        except Exception:
            return
        with self.lock:
            if (
                self.last() is not row
                or row.state != "sent"
                or self.app.steering
                or recent is not self.app.recent_desktop
                or self.app.cancel.is_set()
            ):
                return
            en = self.app.store.cfg["language"] == "en"
            message = (
                f"Clicked {row.target}. The matching page is now open."
                if en
                else f"已点击「{row.target}」，现在确认打开了对应页面。"
            )
            self.update(row, "verified", result=message, navigation=False)

    def answer(self, row=None):
        with self.lock:
            row = row or self.last()
            en = self.app.store.cfg["language"] == "en"
            if row is None:
                return (
                    "No recent action on record."
                    if en
                    else "最近没有可核对的操作记录。"
                )
            target = (
                (" " + row.target if en else "「" + row.target + "」")
                if row.target
                else ""
            )
            verb = {
                "click": ("Clicked", "已点击"),
                "double": ("Double-clicked", "已双击"),
                "write": ("Entered text in", "已输入到"),
                "type": ("Typed", "已输入"),
                "focus": ("Switched to", "已切换到"),
                "move": ("Moved the pointer to", "已移动指针至"),
                "scroll": ("Scrolled", "已滚动"),
                "press": ("Pressed", "已按键"),
                "drag": ("Dragged", "已拖动"),
            }.get(row.verb, ("Action sent", "已发出操作"))[int(not en)]
            prefix = verb + target + (". " if en else "。") if row.count else ""
            if row.state == "verified":
                return row.result or prefix + ("Verified." if en else "已核实。")
            if row.state == "observed":
                return (
                    (
                        "I only pointed it out. I didn't click."
                        if en
                        else "刚才只做了指引，没有点击。"
                    )
                    if row.mode == "guide"
                    else (
                        "I only looked, no click."
                        if en
                        else "刚才只查看了画面，没有点击。"
                    )
                )
            if row.state == "skipped":
                return row.result or ("I didn't act." if en else "没有执行操作。")
            if row.state == "uncertain":
                return (
                    "I couldn't verify that the command arrived. I won't retry."
                    if en
                    else "未能确认动作是否送达，我没有重试。"
                )
            if row.state in ("failed", "cancelled"):
                return (
                    prefix or ("No action taken. " if en else "没有执行操作。")
                ) + row.reason
            if row.state == "sent":
                if row.verb == "focus":
                    return (
                        "Could not confirm the foreground window."
                        if en
                        else "没有确认切换到目标窗口。"
                    )
                return prefix + (
                    "The result is unverified." if en else "还没确认结果。"
                )
            if row.state == "sending":
                return (
                    "Sending the action now." if en else "正在发出操作，还没收到回执。"
                )
            if self.app.approvals:
                return prefix + (
                    "Waiting for your choice." if en else "正在等你选择，尚未继续。"
                )
            if self.app.steering and self.app.steering.paused:
                return prefix + ("Paused." if en else "任务已暂停。")
            return (
                prefix + ("Checking the result." if en else "正在核对结果。")
                if prefix
                else ("Still locating the target." if en else "还没点，正在找目标。")
            )
