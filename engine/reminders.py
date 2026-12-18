"""Personal, single-use reminders. Only the user can supply the time and message."""

import datetime as dt
import re
import time

from core import safe_note, uid

DIGITS = "零一二三四五六七八九"
UNIT = {
    "秒": 1,
    "分钟": 60,
    "分": 60,
    "小时": 3600,
    "鐘頭": 3600,
    "小時": 3600,
    "分鐘": 60,
}


def number(value):
    value = value.replace("两", "二").replace("兩", "二")
    if value.isdigit() and len(value) < 6:
        return int(value)
    if len(value) == 1 and value in DIGITS:
        return DIGITS.index(value)
    m = re.fullmatch(r"([一二三四五六七八九]?)十([一二三四五六七八九]?)", value)
    if m:
        return 10 * (DIGITS.index(m[1]) or 1) + DIGITS.index(m[2])
    return -1


def parse(text, now=None):
    now = dt.datetime.now() if now is None else now
    q = re.sub(
        r"^(?:星期五|大肥鱼|大肥魚|Friday|Vesper)?[，, ]*(?:请|請|麻烦|帮我|幫我)?[，, ]*",
        "",
        text.strip(),
        flags=re.I,
    )
    q = q.strip("。！! ")
    relative = re.fullmatch(
        r"([0-9零一二两兩三四五六七八九十]+)(秒|分钟|分鐘|分|小时|小時|鐘頭)(?:之?[后後])[，, ]*(?:请|請|帮我|幫我)?提醒我[，, ]*(.+)",
        q,
    )
    english = re.fullmatch(
        r"remind me in (\d+) (seconds?|minutes?|hours?) (?:to )?(.+)", q, re.I
    )
    match = relative or english
    if match:
        n, scale, msg = match.groups()
        seconds = number(n) * (
            UNIT[scale] if relative else {"s": 1, "m": 60, "h": 3600}[scale[0].lower()]
        )
        if not 1 <= seconds <= 7 * 86400:
            return None
        target = now + dt.timedelta(seconds=seconds)
    else:
        clock = re.fullmatch(
            r"(今天|明天)?(早上|上午|中午|下午|晚上)?([零一二两兩三四五六七八九十0-9]+)(?:点|點|:|：)(半|[0-9零一二两兩三四五六七八九十]+)?分?[，, ]*提醒我[，, ]*(.+)",
            q,
        )
        if not clock:
            return None
        day, part, h, m, msg = clock.groups()
        hour = number(h)
        minute = 30 if m == "半" else number(m or "0")
        if not 0 <= hour < 24 or not 0 <= minute < 60:
            return None
        if part in ("下午", "晚上", "中午") and hour < 12:
            hour += 12
        if part in ("上午", "早上") and hour == 12:
            hour = 0
        target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if day == "明天":
            target += dt.timedelta(days=1)
        elif target <= now:
            if day == "今天":
                return None
            target += dt.timedelta(days=1)
    msg = msg.strip()
    if not msg or len(msg) > 140 or not safe_note(msg):
        return None
    return int(target.timestamp() * 1000), msg


class Reminders:
    def __init__(self, app):
        self.app = app
        self.store = app.store
        self.ringing = set()
        with self.store.lock, self.store.db:
            self.store.db.execute(
                "CREATE TABLE IF NOT EXISTS reminders(id TEXT PRIMARY KEY,due INTEGER,body TEXT)"
            )

    def items(self):
        with self.store.lock:
            return [
                dict(id=i, due=d, body=b, ringing=i in self.ringing)
                for i, d, b in self.store.db.execute(
                    "SELECT id,due,body FROM reminders ORDER BY due"
                )
            ]

    def sync(self):
        self.app.emit("reminders", items=self.items())

    def request(self, text):
        en = self.store.cfg["language"] == "en"
        parsed = parse(text)
        if not parsed:
            return self.app.reply(
                "Try “Remind me in 10 minutes to check the oven.”"
                if en
                else "请告诉我时间和内容，比如十分钟后提醒我看烤箱。"
            )
        due, body = parsed
        with self.store.lock, self.store.db:
            if len(self.items()) >= 50:
                raise ValueError("提醒已满，请先清理旧提醒")
            self.store.db.execute(
                "INSERT INTO reminders VALUES (?,?,?)", (uid(), due, body)
            )
        self.sync()
        when = dt.datetime.fromtimestamp(due / 1000).strftime("%m-%d %H:%M:%S")
        return self.app.reply(
            f"{when} · {body}",
            ("Reminder set for " if en else "记下了，")
            + when[6:]
            + ("." if en else "提醒你。"),
            kind="summary",
        )

    def handle(self, identifier, action):
        with self.store.lock, self.store.db:
            if action == "later":
                if identifier not in self.ringing:
                    return
                self.store.db.execute(
                    "UPDATE reminders SET due=? WHERE id=?",
                    (int(time.time() * 1000) + 600000, identifier),
                )
            elif action == "done":
                self.store.db.execute("DELETE FROM reminders WHERE id=?", (identifier,))
            else:
                return
            self.ringing.discard(identifier)
        self.sync()

    def tick(self):
        now = int(time.time() * 1000)
        with self.store.lock:
            due = [
                r
                for r in self.items()
                if r["due"] <= now and r["id"] not in self.ringing
            ]
            if not due:
                return
            self.ringing.update(r["id"] for r in due)
        self.sync()
        self.app.emit("reminder_due")
        from care import quiet

        cfg = self.store.cfg
        if (
            cfg["speaking"]
            and not quiet(cfg, dt.datetime.now().hour)
            and not self.app.player.busy
            and not self.app.approvals
            and not self.app.busy.locked()
        ):
            msg = ("Reminder. " if cfg["language"] == "en" else "时间到了。") + str(
                due[0]["body"]
            )
            self.app.reply(msg, kind="reminder")

    def run(self):
        while True:
            time.sleep(0.65)
            try:
                self.tick()
            except Exception as e:
                self.app.error(e)
                time.sleep(30)
