"""Rate-limited local check-ins and opt-in, temporary, read-only window sharing."""

import ctypes
import datetime
import hashlib
import re
import time
from collections import deque
from dataclasses import dataclass
from difflib import SequenceMatcher

import desktop
import situation
import win32api
import win32gui as gui
from core import brief, safe_note
from voice import chat

# Local-only reminders keep a separate daily quota. AI turns use an observation
# interval and a minimum gap between delivered messages, in seconds.
PACE = {"low": (300, 900), "medium": (75, 240), "high": (20, 75)}
LEVELS = {"low": (90, 3), "medium": (30, 6), "high": (10, 12)}
SENSITIVE = re.compile(
    r"密码|密碼|登录|登入|银行|銀行|支付|验证码|驗證碼|隐私|隱私|会议|會議|password|sign in|log in|payment|banking|private browsing|incognito|zoom|teams|meet",
    re.I,
)


@dataclass(frozen=True)
class Grant:
    window: int
    identity: tuple
    title: str
    provider: str
    until: float


def available(full=False):
    state = ctypes.c_int()
    if ctypes.windll.shell32.SHQueryUserNotificationState(
        ctypes.byref(state)
    ) != 0 or state.value not in ((3, 5) if full else (5,)):
        return False
    idle = (win32api.GetTickCount() - win32api.GetLastInputInfo()) & 0xFFFFFFFF
    return 800 <= idle < 300_000


def quiet(cfg, h):
    a, b = cfg["quietStart"], cfg["quietEnd"]
    return a <= h < b if a <= b else h >= a or h < b


def local_tip(role, lang, count, hour):
    if lang == "en":
        tips = [
            "Take a moment to look away from the screen.",
            "Good time for a sip of water.",
            "Stretch your shoulders for a moment?",
            "Would a short break help?",
        ]
        if hour >= 22 or hour < 6:
            return "It's late. Want to wrap up for today?"
        return tips[count % len(tips)]
    whale = role == "whale"
    tips = (
        [
            "主人，陪本鱼看看远处吧。",
            "本鱼提醒一下，该喝水啦。",
            "主人，肩膀放松一点。",
            "本鱼想歇一会儿，一起吗？",
        ]
        if whale
        else [
            "眼睛休息一下，看看远处吧。",
            "忙了一会儿，喝口水吧。",
            "肩膀放松一下，慢慢来。",
            "要不要停两分钟，再继续？",
        ]
    )
    if hour >= 22 or hour < 6:
        return "主人，夜深了，别太累啦。" if whale else "时间不早了，要不要收个尾？"
    return tips[count % len(tips)]


def check_in(store, count, hour):
    cfg = store.cfg
    if not cfg["memory"]:
        return local_tip(cfg["persona"], cfg["language"], count, hour)
    # Never quote private notes. Recognize only explicit local reminder preferences.
    blocked = set()
    for fact in store.facts():
        note = fact["note"].casefold()
        if not re.search("不要|不想|别|別|don't|do not|never", note) or not re.search(
            "提醒|remind", note
        ):
            continue
        for i, pattern in enumerate(
            (
                "眼|屏幕|螢幕|eye|screen",
                "喝水|水分|water|drink",
                "肩|伸展|stretch|shoulder",
                "休息|歇|break|睡|晚|sleep|late",
            )
        ):
            if re.search(pattern, note):
                blocked.add(i)
    if (hour >= 22 or hour < 6) and 3 in blocked:
        return ""
    for i in range(count, count + 4):
        if i % 4 not in blocked:
            return local_tip(cfg["persona"], cfg["language"], i, hour)
    return ""


class Companion:
    def __init__(self, app):
        self.app = app
        self.grant = None
        self.next_check = 0
        self.last_image = ""
        self.last_tip = ""
        self.recent_tips = deque(maxlen=5)
        self.screen_tip = ""
        self.screen_time = 0.0
        self.quiet_until = 0.0
        self.last_ai_message = 0.0
        self.last_context = ""
        self.unanswered = 0
        self.failures = 0
        self.epoch = 0
        self.source_stamp = 0.0
        self.sources = set()

    def snooze(self):
        self.epoch += 1
        self.quiet_until = time.monotonic() + 1800
        self.next_check = max(self.next_check, self.quiet_until)
        self.app.emit("companion_pause", until=int((time.time() + 1800) * 1000))

    def resume(self):
        self.quiet_until = 0.0
        self.next_check = 0.0
        self.unanswered = 0
        self.app.emit("companion_pause", until=0)

    def reset_context(self):
        self.epoch += 1
        self.sources = set()
        self.source_stamp = 0.0
        self.recent_tips.clear()
        self.screen_tip = ""
        self.last_tip = ""
        self.last_context = ""
        self.unanswered = 0

    def explain(self):
        en = self.app.store.cfg["language"] == "en"
        if not self.sources or time.monotonic() - self.source_stamp > 900:
            return (
                "No recent check-in to explain."
                if en
                else "最近没有可核对来源的主动问候。"
            )
        labels = {
            "screen": ("the shared screen", "授权画面"),
            "chat": ("recent chat", "近期对话"),
            "memory": ("saved memories", "已保存的记忆"),
            "agenda": ("reminders", "提醒"),
            "operation": ("action status", "操作状态"),
            "activity": ("device activity", "设备活动"),
            "calendar": ("local time", "本机时间"),
            "local": ("a local check-in", "本机问候模板"),
        }
        names = [
            values[0 if en else 1]
            for name, values in labels.items()
            if name in self.sources
        ]
        return (
            ("That check-in had access to " + ", ".join(names) + ".")
            if en
            else ("那次问候能参考的有" + "、".join(names) + "。")
        )

    def engage(self):
        self.unanswered = 0

    def followup(self):
        if (
            self.grant
            and self.valid(self.grant)
            and time.monotonic() - self.screen_time < 180
        ):
            return self.screen_tip
        return ""

    def revoke(self):
        self.epoch += 1
        self.grant = None
        self.screen_tip = ""
        self.last_image = ""
        self.app.emit("watch", title="", until=0)

    def grant_for(self, window, session=False):
        if getattr(getattr(self.app, "live_session", None), "current", None):
            raise ValueError("请先结束实时共享。")
        a = self.app
        if window == "all":
            p = a.store.provider("chat")
            epoch = self.epoch
            seconds, gap = PACE[a.store.cfg["careLevel"]]
            en = a.store.cfg["language"] == "en"
            scope = "All displays" if en else "全部显示器"
            warning = (
                f"All screens, notifications and private messages may be sent to the provider below for 30 minutes. Changed screens may be sent every {seconds}s. Spoken check-ins are at least {gap}s apart. No daily cap. Charges may apply. Stop sharing at any time."
                if en
                else f"将定期截取所有显示器的画面，包括其他应用、通知和隐私内容，发送给下方服务。授权 30 分钟，每 {seconds} 秒可发送一次有变化的画面，主动发言间隔至少 {gap} 秒，无每日上限。可能计费。可随时停止看屏。"
            )
            if session:
                warning = warning.replace("30 分钟", "至本次退出或手动停止").replace(
                    "for 30 minutes", "until you stop sharing or quit"
                )
            a.approve(
                ("Until you quit" if en else "全屏观察 · 直到退出")
                if session
                else "授权主动看屏 · 30 分钟",
                scope + "\n" + p["url"] + " · " + p["model"] + "\n" + warning,
            )
            if epoch != self.epoch or a.store.fingerprint(p) != a.store.fingerprint(
                a.store.provider("chat")
            ):
                raise ValueError("窗口或配置已变化，请重新授权")
            self.epoch += 1
            self.grant = Grant(
                0,
                (),
                scope,
                a.store.fingerprint(p),
                float("inf") if session else time.monotonic() + 1800,
            )
            self.next_check = time.monotonic() + min(seconds, 20)
            self.screen_tip = ""
            self.last_image = ""
            a.emit(
                "watch",
                title=scope,
                until=0 if session else int((time.time() + 1800) * 1000),
            )
            return
        if not a.store.cfg["proactive"]:
            raise ValueError("请先开启主动关心并保存")
        if not any(w["id"] == str(window) for w in desktop.windows()):
            raise ValueError("请重新选择窗口")
        p = a.store.provider("chat")
        h = int(window)
        ident = desktop.identity(h)
        title = gui.GetWindowText(h)
        if not title or SENSITIVE.search(title):
            raise ValueError("请勿共享敏感窗口")
        epoch = self.epoch
        seconds, gap = PACE[a.store.cfg["careLevel"]]
        summary = f"Share screenshots only while this window is in front. May send a changed image every {seconds}s. Check-ins are at least {gap}s apart. No daily cap. Charges may apply. Hide sensitive data. A title change ends access."
        a.approve(
            "授权主动看屏 · 30 分钟",
            f"{title} · PID {ident[1]}\n{p['url']} · {p['model']}\n{summary}"
            if a.store.cfg["language"] == "en"
            else f"{title} · PID {ident[1]}\n{p['url']} · {p['model']}\n仅当前台为此窗口时，允许自动发送窗口截图。每 {seconds} 秒可发送一次有变化的画面，主动发言间隔至少 {gap} 秒，无每日上限。可能产生费用，请隐藏敏感信息。标题改变即停止。",
        )
        if (
            epoch != self.epoch
            or ident != desktop.identity(h)
            or title != gui.GetWindowText(h)
            or a.store.fingerprint(p) != a.store.fingerprint(a.store.provider("chat"))
        ):
            raise ValueError("窗口或配置已变化，请重新授权")
        self.epoch += 1
        self.grant = Grant(
            h, ident, title, a.store.fingerprint(p), time.monotonic() + 1800
        )
        self.next_check = time.monotonic() + min(seconds, 20)
        self.screen_tip = ""
        self.last_image = ""
        a.emit("watch", title=title, until=int((time.time() + 1800) * 1000))

    def valid(self, g):
        try:
            return (
                self.grant is g
                and time.monotonic() < g.until
                and (
                    not g.window
                    or (
                        desktop.identity(g.window) == g.identity
                        and gui.GetWindowText(g.window) == g.title
                    )
                )
                and self.app.store.fingerprint(self.app.store.provider("chat"))
                == g.provider
            )
        except Exception:
            return False

    def visible(self, g):
        if not g.window:
            return self.valid(g)
        return (
            self.valid(g)
            and gui.GetForegroundWindow() == g.window
            and gui.IsWindowVisible(g.window)
            and not gui.IsIconic(g.window)
        )

    def ready(self):
        a = self.app
        return not (
            a.busy.locked()
            or a.approvals
            or a.reminders.ringing
            or a.player.busy
            or a.codex.running
            or getattr(getattr(a, "hearing", None), "testing", False)
            or getattr(getattr(a, "hearing", None), "talk", False)
            or getattr(getattr(a, "hearing", None), "speaking", False)
        )

    def inspect(self, g):
        a = self.app
        if not self.visible(g):
            return ""
        if desktop.own_window(gui.GetForegroundWindow()):
            from assistant import conversation

            return (
                conversation(a, self.last_tip)
                if a.store.cfg["proactive"] and a.store.cfg["companionAI"]
                else ""
            )
        image, _ = desktop.capture(g.window) if g.window else desktop.capture_all()
        digest = hashlib.sha256(image.encode()).hexdigest()
        if digest == self.last_image:
            return ""
        p = a.store.provider("chat")
        from assistant import companion_prompt, tip_text

        situation.include("screen")
        prompt = companion_prompt(a, self.last_tip, True)
        if self.screen_tip:
            prompt += " 上次与你一起看到的内容只供参考：" + self.screen_tip
        if (
            not self.visible(g)
            or not self.ready()
            or a.store.fingerprint(p) != g.provider
        ):
            return ""
        messages = [
            dict(role="system", content=prompt),
            dict(
                role="user",
                content=[
                    dict(
                        type="image_url",
                        image_url={"url": "data:image/jpeg;base64," + image},
                    )
                ],
            ),
        ]
        raw = situation.follow_tool(
            a,
            chat(p, messages),
            messages,
            lambda msgs: chat(p, msgs),
            lambda: self.visible(g) and self.ready(),
        )
        if not self.visible(g):
            return ""
        self.last_image = digest
        tip = tip_text(raw)
        if (
            not isinstance(tip, str)
            or not safe_note(tip)
            or not tip.strip()
            or re.search(
                r"https?://|\b(?:powershell|cmd\.exe|sudo|curl)\b|请.*(?:密码|密钥)|enter your password",
                tip,
                re.I,
            )
            or not self.visible(g)
        ):
            return ""
        return brief(tip, budget=a.store.cfg.get("limit", 45))

    def tick(self):
        a = self.app
        c = a.store.cfg
        g = self.grant
        if g and ((g.window and not c["proactive"]) or not self.valid(g)):
            self.revoke()
            return
        t = datetime.datetime.now()
        clock = time.monotonic()
        if (
            (not c["proactive"] and not g)
            or quiet(c, t.hour)
            or clock < max(self.next_check, self.quiet_until)
            or not self.ready()
        ):
            return
        use_ai = bool(g or (c.get("companionAI") and c["active"].get("chat")))
        last = a.last
        day = t.date().isoformat()
        count = 0
        if use_ai:
            step, gap = PACE[c["careLevel"]]
            if clock - last < min(step, 45) or clock - self.last_ai_message < gap:
                return
        else:
            minutes, limit = LEVELS[c["careLevel"]]
            step = gap = minutes * 60
            if clock - last < gap:
                return
            with a.store.lock:
                row = a.store.db.execute(
                    "SELECT count,stamp FROM care WHERE day=?", (day,)
                ).fetchone()
                count, stamp = row or (0, 0)
            if count >= limit or time.time() - stamp < gap:
                return
        foreground = gui.GetForegroundWindow()
        if (
            not foreground
            or SENSITIVE.search(gui.GetWindowText(foreground))
            or not (available(True) if g and not g.window else available())
            or (g and not self.visible(g))
        ):
            return
        epoch = self.epoch
        sources = set()
        trace = situation.provided.set(sources)
        self.next_check = clock + step
        try:
            if g:
                tip = self.inspect(g)
            elif use_ai:
                # Avoid repeatedly asking the same question of an unchanged conversation.
                context = hashlib.sha256(
                    str(
                        (
                            a.history[-6:],
                            a.store.role()["id"],
                            int(time.time() // (step * 3)),
                        )
                    ).encode()
                ).hexdigest()
                if context == self.last_context:
                    return
                from assistant import conversation

                tip = conversation(a, self.last_tip)
                self.last_context = context
            else:
                sources.update(("local", "calendar"))
                tip = check_in(a.store, count, t.hour)
            self.failures = 0
        except Exception:
            if not use_ai:
                raise
            if epoch != self.epoch:
                return
            self.failures += 1
            self.next_check = clock + min(600, step * 2 ** min(4, self.failures))
            if self.failures == 1:
                a.emit(
                    "notice",
                    important=True,
                    text="主动陪伴暂时无法连接模型，稍后自动重试。",
                )
            return
        finally:
            situation.provided.reset(trace)
        if (
            not tip
            or situation.contradicts_today(tip)
            or situation.own_review(tip)
            or any(
                SequenceMatcher(None, tip, old).ratio() > 0.76
                for old in self.recent_tips
            )
            or self.epoch != epoch
            or a.last != last
            or not self.ready()
            or (not c["proactive"] and not g)
            or (g and not self.visible(g))
            or quiet(c, datetime.datetime.now().hour)
        ):
            return
        self.sources = sources
        self.source_stamp = time.monotonic()
        self.last_tip = tip
        self.recent_tips.append(tip)
        if use_ai:
            self.last_ai_message = time.monotonic()
            self.unanswered += 1
            # Quiet users still get company, with more breathing room after two unacknowledged messages.
            self.next_check = self.last_ai_message + gap * min(
                4, max(1, self.unanswered - 1)
            )
            if g and "screen" in sources:
                self.screen_tip = tip
                self.screen_time = self.last_ai_message
            else:
                a.history = (a.history + [dict(role="assistant", content=tip)])[-12:]
            with a.speech.lock:
                a.speech.last_reply = time.monotonic()
            if hasattr(a, "hearing") and getattr(a.hearing, "listen", False):
                a.hearing.armed = time.monotonic() + 25
        else:
            with a.store.lock, a.store.db:
                a.store.db.execute("DELETE FROM care WHERE day<>?", (day,))
                a.store.db.execute(
                    "INSERT OR REPLACE INTO care VALUES(?,?,?)",
                    (day, count + 1, int(time.time())),
                )
        a.reply(tip, kind="care")

    def run(self):
        while True:
            time.sleep(10)
            try:
                self.tick()
            except Exception as e:
                if self.grant:
                    self.revoke()
                self.app.error(e)
