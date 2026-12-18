"""The two desktop reports from 0.7 and the continuous interaction path."""

import datetime as dt
import io
import base64
import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
import pytest
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import assistant
import core
import desktop
import duplex
import frames
import main
import nativeui
import planning
import realtime
import receipts
import routing
import situation
from freefall.stream_guard import Delta, StreamGuard


@pytest.fixture
def app(tmp_path, monkeypatch):
    s = core.Store(tmp_path)
    s.enable_chat(s.cfg["providers"][0])
    s.cfg.update(
        mode="free",
        speaking=False,
        accessLevel="full",
        proactive=True,
        careLevel="high",
    )
    a = main.App(s, False)
    a.events = []
    a.emit = lambda e, **d: a.events.append((e, d))
    monkeypatch.setattr(
        situation,
        "local_now",
        lambda: dt.datetime(
            2026, 12, 17, 17, 18, 4, tzinfo=dt.timezone(dt.timedelta(hours=8))
        ),
    )
    yield a
    s.db.close()


def last(app):
    return [d["display_text"] for e, d in app.events if e == "reply"][-1]


def test_date_incident(app, monkeypatch):
    def fail(*a):
        pytest.fail("clock should be local")

    monkeypatch.setattr(main, "stream_chat", fail)
    app.history = [
        dict(role="assistant", content="周五五点多，这一周差不多可以收尾了。")
    ]
    app.ask("今天是周五？不是周四吗")
    assert "星期四" in last(app) and "错" in last(app)
    app.ask("星期五，现在几点？", True)
    assert "17:18" in last(app)
    assert "星期四" in assistant.context(app) and "+0800" in assistant.companion_prompt(
        app
    )
    assert "2026-12-18 星期五" in assistant.companion_prompt(app)
    app.ask("明天星期几")
    assert "星期五" in last(app)
    app.store.cfg["language"] = "en"
    app.ask("What day is it?")
    assert "Thursday" in last(app)


@pytest.mark.parametrize(
    "tip",
    [
        "今天是星期五，快周末了！",
        "周五五点多，怎么还在工作？",
        "Vesper 认错挺干脆，不过今天是周四。",
        "今天12月18日。",
        "Today is Friday.",
        "Friday said something.",
    ],
)
def test_bad_care(app, monkeypatch, tip):
    monkeypatch.setattr(assistant, "chat", lambda *a: json.dumps(dict(tip=tip)))
    assert not assistant.conversation(app, "")


def test_lookup_memory_and_tools(app, monkeypatch):
    app.store.remember("喜欢蜂蜜")
    app.reminders.request("五分钟后提醒我喝茶")
    assert situation.lookup(app, "agenda")["next"][0]["topic"] == "喝茶"
    assert "喝茶" not in situation.facts(app)
    assert situation.lookup(app, "delete") is None
    calls = []

    def model(p, m):
        calls.append(m)
        if len(calls) == 1:
            return '{"lookup":"memory","query":"蜂蜜"}'
        assert "喜欢蜂蜜" in m[-1]["content"]
        return '{"tip":"新口味要不要搭点蜂蜜？"}'

    monkeypatch.setattr(assistant, "chat", model)
    assert "蜂蜜" in assistant.conversation(app, "")
    assert len(calls) == 2
    app.store.cfg.update(memory=False)
    assert situation.lookup(app, "memory") is None


def test_lookup_no_escalation(app, monkeypatch):
    answers = iter(['{"lookup":"calendar"}', '{"desktop":{"mode":"drive"}}'])
    monkeypatch.setattr(main, "stream_chat", lambda *a: next(answers))
    monkeypatch.setattr(app, "desktop", lambda *a: pytest.fail("No actions in lookup"))
    app.ask("核对这个节日是在什么时候")
    assert "没查到" in last(app)


@pytest.mark.parametrize(
    "q",
    [
        "点击YouTube",
        "点击 YouTube",
        "请点一下 YouTube 链接",
        "帮我点击YouTube按钮",
        "點擊YouTube",
        "click on YouTube",
        "在浏览器里点击 YouTube",
        "点选YouTube",
        "点开YouTube",
    ],
)
def test_direct_click(q):
    assert routing.direct(q) == "drive" and routing.target_label(q) == "YouTube"


@pytest.mark.parametrize(
    "q",
    [
        "不要点击YouTube",
        "别帮我点击YouTube",
        "我点击YouTube会怎样？",
        "怎么点击YouTube",
        "点击YouTube是什么意思",
        "点击YouTube了吗？",
        "你觉得点击YouTube有必要吗",
        "点了吗？",
        "如果点击会怎样",
        "don't click YouTube",
        "请介绍一下YouTube",
    ],
)
def test_not_a_request(q):
    assert not routing.direct(q)


@pytest.mark.parametrize(
    "q",
    [
        "点了吗？",
        "你刚才点了吗",
        "点击了吗",
        "你点开了没有",
        "点了没？",
        "打开了吗",
        "操作到哪了",
        "刚才做了什么",
        "到底点没点",
        "Did you click it?",
        "is it done?",
    ],
)
def test_question(q):
    assert receipts.asks_status(q)


def test_status_mid_task_never_revises(app):
    import steering

    row = app.receipts.begin("drive")
    control = app.steering = steering.Steering(app, "点击YouTube", app.cancel)
    app.ask("点了吗？")
    assert "还没点" in last(app)
    app.receipts.posted(row, "click", "YouTube")
    app.ask("点了吗？", True)
    assert "YouTube" in last(app) and "核对" in last(app)
    assert control.number == 0 and not app.cancel.is_set()
    app.receipts.finish(row, "已点击「YouTube」，确认打开。", True)
    app.steering = None
    app.ask("点了吗？")
    assert "确认打开" in last(app) and app.receipts.last().count == 1
    app.store.cfg["persona"] = "whale"
    assert not app.receipts.last()
    app.store.cfg["persona"] = "friday"
    row.stamp -= 901
    assert app.receipts.summary() is None


def test_no_window_and_ambiguous(app, monkeypatch):
    monkeypatch.setattr(desktop, "windows", lambda: [])
    with pytest.raises(ValueError):
        app.ask("点击YouTube")
    assert "窗口" in last(app)
    app.ask("点了吗")
    assert "没有执行" in last(app)
    rows = [
        dict(id=str(i), title=f"{n} - Google Chrome") for i, n in enumerate(("A", "B"))
    ]
    monkeypatch.setattr(app, "approve", lambda *a, **k: k["options"][1])
    assert routing.choose_window(app, "在浏览器里点击YouTube", rows) == "1"
    assert (
        routing.choose_window(
            app, "点击YouTube", [rows[0], dict(id="t", title="YouTube")]
        )
        == "0"
    )
    monkeypatch.setattr(app, "approve", lambda *a, **k: "invalid")
    with pytest.raises(ValueError):
        routing.choose_window(app, "在浏览器里点击YouTube", rows)


def test_segments():
    assert len(routing.segments("点击播放，然后切到记事本窗口点击帮助")) == 2
    assert len(routing.segments("输入“然后切到网页”")) == 1


def test_not_verified_unless_confirmed(app):
    row = app.receipts.begin("drive")
    app.receipts.pending(row, "click", "Try")
    app.receipts.fail(row, ValueError("unexpected"))
    assert row.state == "uncertain" and "未能确认" in app.receipts.answer()
    row = app.receipts.begin("drive")
    app.receipts.posted(row, "click", "Try")
    app.receipts.finish(row, "应该成功了")
    assert row.state == "sent" and "还没确认" in app.receipts.answer()
    assert "Try" not in str(app.receipts.summary())


def shot(seq, rect=None):
    image = Image.new("RGB", (650, 400), "white")
    if rect:
        ImageDraw.Draw(image).rectangle(rect, fill="navy")
    f = io.BytesIO()
    image.save(f, "JPEG")
    return frames.sample(
        lambda: (
            base64.b64encode(f.getvalue()).decode(),
            desktop.Mapping(650, 400, -1200, 170, 1300, 800),
        ),
        seq,
    )


def test_change_rect():
    a = shot(1)
    b = shot(2, (500, 287, 634, 348))
    assert frames.change(a, b)
    assert not frames.change(a, b, (100, 100))
    assert frames.change(a, b, (540, 300))
    box, data = frames.patch(a, b)
    assert box[0] <= 500 and box[2] >= 634 and data
    assert frames.patch(a, a) is None
    assert a.mapping.to_shot(*a.mapping.to_global(621, 322)) == (621, 322)


def test_bounded_feed():
    a = shot(1)
    stop = threading.Event()
    feed = frames.FrameFeed(
        lambda: (a.image, a.mapping), lambda: True, lambda: None, stop, 0.025
    )
    try:
        first = feed.fresh()
        now = time.perf_counter()
        latest = feed.fresh(now)
        assert latest.seq > first.seq and latest.stamp >= now
        assert len(feed.queue) == 1 and feed.changes == 1
        stop.set()
        with pytest.raises(ValueError):
            feed.fresh(now + 1)
    finally:
        feed.close()
    assert not feed.thread.is_alive()


def test_stream_ends_at_first_complete_json(monkeypatch):
    class Response:
        headers = {"Content-Type": "text/event-stream"}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def iter_lines(self, **kw):
            for pos, s in [
                (0, '{"command":'),
                (0, '{"command":'),
                (11, '"click 4 10"}'),
            ]:
                yield (
                    b"data: "
                    + json.dumps(
                        dict(choices=[dict(delta=dict(content=s, offset=pos))])
                    ).encode()
                )
            pytest.fail("Must not wait for EOF or consume a second command")

    monkeypatch.setattr(planning, "post", lambda *a, **k: Response())
    assert (
        json.loads(planning.read(dict(model="fixture"), [], threading.Event()))[
            "command"
        ]
        == "click 4 10"
    )
    guard = StreamGuard()
    assert not guard.feed(Delta("ok", 2)) and guard.feed(Delta("ab", 0)) == "abok"
    assert not guard.feed(Delta("b", 0, 1)) and guard.diverged


def test_echo_and_residual():
    echo = duplex.EchoReference()
    echo.start("已点击按钮，正在核对结果。")
    rng = np.random.default_rng(922)
    ref = rng.normal(0, 0.1, 9000).astype(np.float32)
    echo.push(ref, 16000)
    mic = ref[2345 : 2345 + 640] * 0.4
    clean, matched = echo.filter(mic)
    assert matched and not clean.any()
    user = rng.normal(0, 0.02, 640).astype(np.float32)
    clean, matched = echo.filter(mic + user)
    assert matched and np.corrcoef(clean, user)[0, 1] > 0.95
    assert echo.repeats("正在核对结果", True) and not echo.repeats("先等等", True)
    assert len(base64.b64decode(realtime.pcm(mic))) == 1920


def test_partial_never_commits_on_late_sound():
    m = SimpleNamespace(app=SimpleNamespace(emit=lambda *a, **k: None))
    p = duplex.Partial(m)
    p.candidate = "点击红色"
    p.feed([np.zeros(640)] * 18, 1, 10, 0, 0.002, 0.0003, False)
    assert not p.finish()["early"]
    p.candidate = "点击蓝色"
    p.feed([np.zeros(640)] * 18, 1, 10, 7, 0.0002, 0.0003, False)
    assert p.finish()["early"] == "点击蓝色"


def test_exact_window_write():
    assert routing.write_spec("在备注里输入「你好」") == ("备注", "你好")
    assert not routing.write_spec("在备注里输入「你好」然后按回车")
    nodes = [
        nativeui.Target("Edit", "AA", (0, 0, 20, 20), None),
        nativeui.Target("Hyperlink", "AA", (0, 0, 20, 20), None),
    ]
    assert nativeui.candidates(nodes, "aA", True) == nodes[:1]
    assert nativeui.candidates(nodes, "aA") == nodes[1:]


def test_migrate_08(tmp_path):
    fresh = core.defaults()
    assert fresh["theme"] == "light" and fresh["accent"] == "blue"
    cfg = dict(fresh, theme="dark", accent="rose", futureSettings={"future": ["x"]})
    del cfg["liveModel"]
    core.atomic(tmp_path / "settings.json", cfg)
    s = core.Store(tmp_path)
    s.save(s.public())
    s.db.close()
    backup = json.loads((tmp_path / "settings.before-0.8.json").read_text("utf8"))
    s = core.Store(tmp_path)
    assert (s.cfg["theme"], s.cfg["accent"]) == ("dark", "rose")
    assert backup == cfg and s.cfg["futureSettings"] == cfg["futureSettings"]
    s.db.close()


@pytest.mark.parametrize(
    "text",
    [
        "不要帮我点 YouTube",
        "别帮我输入账号",
        "如果点击这个会怎样",
        "不要点击 YouTube",
        "怎么点击按钮",
        "don't click Help",
    ],
)
def test_negation_never_drives_a_window(app, monkeypatch, text):
    monkeypatch.setattr(main, "stream_chat", lambda *a: '{"desktop":{"mode":"drive"}}')
    monkeypatch.setattr(
        app, "desktop", lambda *a, **kw: pytest.fail("Should not drive")
    )
    app.ask(text)
    assert "没有操作" in last(app)


@pytest.mark.parametrize(
    "text",
    ["把悬浮球改成灵动岛", "把唤醒词改成小五", "把主动程度改成低", "把麦克风改成外置"],
)
def test_settings_not_automatically_sent_to_desktop(text):
    assert routing.direct(text) == ""


def test_explain_checkin_and_forget(app, monkeypatch):
    import time

    app.care.sources = {"chat", "memory", "calendar"}
    app.care.source_stamp = time.monotonic()
    app.ask("你为什么提这件事？")
    assert "本机时间" in last(app) and "授权画面" not in last(app)
    app.store.remember("喜欢蜂蜜")
    app.store.remember("花茶里放蜂蜜")
    monkeypatch.setattr(
        app, "approve", lambda *a, **k: next(n for n in k["options"] if "花茶" in n)
    )
    app.ask("忘记关于蜂蜜的记忆")
    assert [x["note"] for x in app.store.facts()] == ["喜欢蜂蜜"]
    assert not app.history and not app.care.sources
    key = app.store.facts()[0]["id"]
    app.store.cfg.update(persona="whale")
    with pytest.raises(ValueError):
        app.store.forget(key)
    app.store.cfg.update(persona="friday")
    assert any(x["id"] == key for x in app.store.facts())


def test_prompt_sources(app, monkeypatch):
    app.store.remember("我喜欢蜂蜜")
    app.history = [dict(role="user", content="蜂蜜很好吃")]
    trace = set()
    ctx = situation.provided.set(trace)
    monkeypatch.setattr(
        assistant, "chat", lambda *args: '{"tip":"你觉得花茶配蜂蜜怎么样？"}'
    )
    try:
        assistant.conversation(app, "")
        assert trace == {"chat", "memory", "activity", "calendar"}
    finally:
        situation.provided.reset(ctx)
    assert not situation.provided.get()


def test_reversal_evidence_scope(app):
    row = app.receipts.begin("drive")
    app.receipts.mark(row, ("doc",), b"state")
    assert not app.receipts.restore_target(row, ("other",))
    assert app.receipts.restore_target(row, ("doc",)) == b"state"
    app.store.cfg.update(persona="whale")
    assert not app.receipts.restore_target(row, ("doc",))


def test_segment_pause_and_address():
    import hearing

    assert hearing.wake_address("嘿，星期五，现在几点了", "星期五")
    assert not hearing.wake_address("今天是星期五", "星期五")
    assert not hearing.wake_address("星期五下午见", "星期五")
    p = duplex.Partial(None)
    p.candidate = "等等"
    assert not p.ends(10) and p.ends(21)
    p.candidate = "停止"
    assert p.ends(10)


def test_async_toggle_single_dispatch():
    class Control:
        def __init__(self):
            self.changes = 0
            self.reads = 0

        def Toggle(self):
            self.changes += 1

        @property
        def CurrentToggleState(self):
            self.reads += 1
            return int(self.reads >= 3)

    c = Control()
    assert nativeui.apply("Toggle", c) and c.changes == 1


def test_persona_name_is_not_a_date(app):
    app.ask("星期五")
    assert last(app) == "嗯，我在。"
    app.ask("星期五，那今天周几？")
    assert "星期四" in last(app)
    app.ask("今天是星期五吗？")
    assert "星期四" in last(app)
    app.store.cfg["wake"] = "小五"
    app.ask("小五")
    assert last(app) == "嗯，我在。"


def test_file_dialog_deduplicated():
    items = [
        nativeui.Target("ComboBox", "文件名(N):", (0, 0, 105, 30), None, "1148"),
        nativeui.Target("Edit", "文件名(N):", (2, 2, 100, 28), None, "1148"),
    ]
    assert nativeui.candidates(items, "文件名", True) == items[1:]
    items.append(nativeui.Target("Edit", "文件名(N):", (2, 35, 100, 55), None, "1149"))
    assert len(nativeui.candidates(items, "文件名", True)) == 2
    assert nativeui.spoken_label("文件名(N):") == "文件名"


def test_quoted_continuations():
    assert (
        len(
            routing.segments(
                "点击帮助，然后切到 Lab editor 窗口里把 Title 字段改成「本周总结」"
            )
        )
        == 2
    )
    assert len(routing.segments("在备注里输入「然后切到浏览器点击保存」")) == 1
    assert len(routing.segments("在备注里输入文字，然后切到浏览器点击保存")) == 1
    assert len(routing.segments("在备注里输入「然后切到浏览器点击保存")) == 1


def test_status_with_caption(app, monkeypatch):
    row = app.receipts.begin("drive")
    app.receipts.posted(row, "click", "YouTube")
    app.receipts.finish(row, "已打开 YouTube。", True)
    monkeypatch.setattr(app, "desktop", lambda *a, **k: pytest.fail("No second click"))
    app.ask("你点击YouTube了吗？")
    assert last(app) == "已打开 YouTube。"


@pytest.mark.parametrize(
    "q",
    [
        "把主动关心调成低，然后把唤醒词改成小五。",
        "请把唤醒词改成小五，同时把主动程度调到低",
        "把主动关心调成低然后把唤醒词改成小五",
        "把唤醒词换成「小五」、主动程度设为低",
    ],
)
def test_exact_compound_and_undo(app, monkeypatch, q):
    monkeypatch.setattr(
        main,
        "stream_chat",
        lambda *args: pytest.fail("explicit preferences should work offline"),
    )
    app.ask(q)
    assert app.store.cfg["careLevel"] == "low" and app.store.cfg["wake"] == "小五"
    assert "主动程度" in last(app) and "小五" in last(app)
    app.ask("撤销上次设置")
    assert app.store.cfg["careLevel"] == "high" and not app.store.cfg["wake"]


def test_exact_after_model_positive(app, monkeypatch):
    q = "星期五，帮我把主动关心调成低，然后把唤醒词改成小五。"
    values = iter(
        [
            '{"decision":"silent"}',
            '{"decision":"act","addressed":true,"settings":{"wake":"小五"}}',
        ]
    )
    monkeypatch.setattr(main, "stream_chat", lambda *a: next(values))
    app.ask(q, True)
    assert app.store.cfg["careLevel"] == "high" and not app.store.cfg["wake"]
    app.ask(q, True)
    assert app.store.cfg["careLevel"] == "low" and app.store.cfg["wake"] == "小五"


def test_explicit_preference_edges():
    assert assistant.explicit_preferences("帮我把悬浮窗关掉") == {"barEnabled": False}
    assert assistant.explicit_preferences("主题换成浅色，配色设为天蓝色") == {
        "theme": "light",
        "accent": "blue",
    }
    for q in (
        "不要帮我关掉悬浮窗",
        "听说他想把唤醒词改成小五",
        "唤醒词改成小五可以吗",
        "如果把主动程度调成低",
        "把唤醒词改成小五，然后删文件",
    ):
        assert not assistant.explicit_preferences(q)


@pytest.mark.parametrize(
    "caption",
    [
        "Loading https://www.youtube.com/",
        "Loading YouTube - Google Chrome",
        "https://youtube.com/videos",
        "www.youtube.com - Google Chrome",
        "youtube.com",
        "YouTube 404 Not Found",
        "ERR_NAME_NOT_RESOLVED YouTube",
        "Can't reach YouTube - Error",
        "正在加载 YouTube",
        "YouTube 打不开",
        "YouTube 無法存取",
        "MyYouTubeApp",
    ],
)
def test_loading_or_failed_page_is_not_evidence(caption):
    assert not nativeui.page_caption("YouTube", caption)


@pytest.mark.parametrize(
    "caption",
    [
        "YouTube",
        "YouTube - Google Chrome",
        "YouTube · Orbit lab 08",
        "(5) YouTube — Mozilla Firefox",
    ],
)
def test_recognize_destination_caption(caption):
    assert nativeui.page_caption("youtube", caption)


def pending_link(app, monkeypatch):
    row = app.receipts.begin("drive")
    app.receipts.posted(row, "click", "YouTube")
    row.navigation = True
    app.receipts.finish(row, "尚未确认")
    app.recent_desktop = (
        121,
        (121, 84),
        time.monotonic() + 180,
        "点击YouTube",
        "尚未确认",
        app.desktop_scope(),
        "Orbit lab 08",
        "",
    )
    monkeypatch.setattr(desktop, "identity", lambda h: (h, 84))
    monkeypatch.setattr(desktop, "cloaked", lambda h: False)
    monkeypatch.setattr(desktop, "own_window", lambda h: False)
    monkeypatch.setattr(desktop.gui, "IsIconic", lambda h: False)
    monkeypatch.setattr(desktop.gui, "IsWindowVisible", lambda h: True)
    monkeypatch.setattr(
        desktop.gui, "GetWindowText", lambda h: "YouTube - Google Chrome"
    )
    monkeypatch.setattr(
        desktop, "capture", lambda *_: pytest.fail("status cannot take screenshots")
    )
    monkeypatch.setattr(
        nativeui, "apply", lambda *_: pytest.fail("status cannot click")
    )
    return row


def test_late_page_verify_only_on_followup(app, monkeypatch):
    row = pending_link(app, monkeypatch)
    app.ask("点了吗？")
    assert row.state == "verified" and "确认打开" in last(app)
    old = last(app)
    app.ask("点了吗")
    assert last(app) == old and row.count == 1


@pytest.mark.parametrize(
    "reason",
    [
        "stop",
        "expired",
        "changed",
        "loading",
        "cloaked",
        "minimized",
        "new window",
        "different app",
        "busy",
        "several",
        "cancel",
        "title changed",
        "revoked",
    ],
)
def test_late_page_must_still_be_the_original(app, monkeypatch, reason):
    row = pending_link(app, monkeypatch)
    if reason == "stop":
        app.recent_desktop = None
    if reason == "expired":
        row.stamp -= 21
    if reason == "changed":
        monkeypatch.setattr(desktop, "identity", lambda h: (h, 92))
    if reason == "loading":
        monkeypatch.setattr(
            desktop.gui, "GetWindowText", lambda h: "Loading https://www.youtube.com/"
        )
    if reason == "cloaked":
        monkeypatch.setattr(desktop, "cloaked", lambda h: True)
    if reason == "minimized":
        monkeypatch.setattr(desktop.gui, "IsIconic", lambda h: True)
    if reason == "new window":
        app.receipts.begin("drive")
    if reason == "different app":
        app.store.cfg["persona"] = "whale"
    if reason == "busy":
        app.steering = object()
    if reason == "several":
        row.count = 2
    if reason == "cancel":
        app.cancel.set()
    if reason == "title changed":
        titles = iter(("YouTube", "New tab"))
        monkeypatch.setattr(desktop.gui, "GetWindowText", lambda h: next(titles))
    if reason == "revoked":
        monkeypatch.setattr(
            app.cancel, "wait", lambda _: setattr(app, "recent_desktop", None)
        )
    app.receipts.recheck_page()
    assert row.state == "sent"
