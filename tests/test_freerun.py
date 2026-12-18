"""Integration checks for speech decisions and persisted interaction preferences."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import access
import core
import main


class FakeHearing:
    def __init__(self, app):
        self.listen = False
        self.testing = False
        self.gen = 0
        self.toggles = []

    def toggle(self, on):
        self.gen += 1
        self.listen = on
        self.toggles.append(on)


@pytest.fixture
def app(tmp_path, monkeypatch):
    store = core.Store(tmp_path)
    store.enable_chat(store.cfg["providers"][0])
    store.cfg.update(mode="free", speaking=False)
    app = main.App(store, live=False)
    app.hearing = FakeHearing(app)
    app.events = []
    app.interrupts = []
    monkeypatch.setattr(
        app, "emit", lambda name, **fields: app.events.append((name, fields))
    )
    monkeypatch.setattr(app.player, "interrupt", lambda: app.interrupts.append(True))
    monkeypatch.setattr(
        main, "stream_chat", lambda *args: pytest.fail("unmocked model")
    )
    return app


def hear(app, text, **fields):
    app.handle(dict(op="ask", text=text, origin="mic", **fields))


def get_events(app, name):
    return [fields for event, fields in app.events if event == name]


@pytest.mark.parametrize(
    "text", ["你好", "记住我偏好猫", "帮我点一下", "让 Codex 处理这个项目"]
)
def test_free_input_does_not_execute_shortcuts_or_interrupt_when_silent(
    app, monkeypatch, text
):
    turns = []
    monkeypatch.setattr(
        main,
        "stream_chat",
        lambda p, m, token: turns.append(m) or '{"decision":"silent"}',
    )
    monkeypatch.setattr(
        app, "desktop", lambda *a, **k: pytest.fail("unexpected desktop action")
    )
    monkeypatch.setattr(
        app.codex, "request", lambda *a: pytest.fail("unexpected Codex task")
    )
    monkeypatch.setattr(
        app.store, "auto", lambda *a: pytest.fail("silent speech was sent to memory")
    )
    hear(app, text)
    assert turns[0][-1] == dict(role="user", content=text)
    assert app.speech.current()[0] == [text]
    assert not app.events and not app.interrupts and not app.history
    assert not app.store.facts()


def test_short_context_expires_and_reply_starts_conversation(app, monkeypatch):
    import listening

    now = [100.0]
    monkeypatch.setattr(listening.time, "monotonic", lambda: now[0])
    calls = []
    replies = iter(
        [
            '{"decision":"silent"}',
            '{"decision":"reply","display":"第二个。","spoken":"第二个。"}',
            '{"decision":"silent"}',
        ]
    )

    def model(provider, messages, token):
        calls.append(messages)
        return next(replies)

    monkeypatch.setattr(main, "stream_chat", model)
    hear(app, "左边和右边都差不多")
    now[0] += 3
    hear(app, "星期五，你建议哪个？")
    assert "左边和右边都差不多" in calls[1][0]["content"]
    assert "刚与用户互动过：否" in calls[1][0]["content"]
    assert get_events(app, "reply")[0]["spoken_text"] == "第二个。"
    assert app.interrupts == [True]
    assert len(app.history) == 2
    now[0] += 1
    hear(app, "嗯")
    assert "刚与用户互动过：是" in calls[2][0]["content"]
    assert app.speech.current() == (["嗯"], True)
    now[0] += 46
    assert app.speech.current() == ([], False)


def test_model_can_choose_addressed_desktop_action(app, monkeypatch):
    calls = []
    monkeypatch.setattr(
        main,
        "stream_chat",
        lambda *args: (
            '{"decision":"act","addressed":true,"desktop":{"mode":"observe"}}'
        ),
    )
    monkeypatch.setattr(app, "desktop", lambda d, **kw: calls.append((d, kw)))
    hear(app, "星期五，帮我看看当前窗口")
    assert calls == [
        (
            dict(window="auto", mode="observe", text="星期五，帮我看看当前窗口"),
            {"owned": True},
        )
    ]
    assert not get_events(app, "reply")


def test_pausing_listening_blocks_late_transcription_and_model_output(app, monkeypatch):
    app.handle(dict(op="listen", on=True))
    old_generation = app.hearing.gen

    def model(p, m, token):
        app.handle(dict(op="listen", on=False))
        assert token.is_set()
        return '{"decision":"act","addressed":true,"desktop":{"mode":"drive"}}'

    monkeypatch.setattr(main, "stream_chat", model)
    monkeypatch.setattr(app, "desktop", lambda *a, **kw: pytest.fail("late action"))
    hear(app, "听这句")
    assert not app.events and not app.interrupts and not app.history
    monkeypatch.setattr(
        main, "stream_chat", lambda *args: pytest.fail("late transcript")
    )
    hear(app, "未送出的转写", generation=old_generation)
    assert app.speech.current() == ([], False)
    assert not app.hearing.listen


@pytest.mark.parametrize("origin", ["push", "keyboard"])
def test_explicit_input_keeps_normal_chat(app, monkeypatch, origin):
    def model(p, msgs, token):
        assert "当前是自由交谈模式" not in msgs[0]["content"]
        return '{"display":"正常回复","spoken":"正常回复"}'

    monkeypatch.setattr(main, "stream_chat", model)
    app.handle(dict(op="ask", text="推荐一本科幻书？", origin=origin))
    assert get_events(app, "reply")[0]["spoken_text"] == "正常回复"


def test_resume_reopens_only_explicit_matching_listening(app, monkeypatch):
    monkeypatch.setattr(main, "Hearing", FakeHearing)
    monkeypatch.setattr(main, "thread", lambda *a: None)
    app.store.persist()

    def reopened():
        return main.App(core.Store(app.store.root), live=True)

    assert reopened().hearing.toggles == []
    app.handle(dict(op="listen", on=True))
    assert reopened().hearing.toggles == [True]
    app.stop(exiting=True)
    assert reopened().hearing.toggles == [True]
    app.handle(dict(op="listen", on=False))
    assert reopened().hearing.toggles == []
    app.handle(dict(op="listen", on=True))
    app.handle(dict(op="save", cfg=dict(app.store.public(), resumeListening=False)))
    assert reopened().hearing.toggles == []
    app.handle(
        dict(op="save", cfg=dict(app.store.public(), mode="wake", resumeListening=True))
    )
    assert reopened().hearing.toggles == []


def test_bar_visibility_survives_reopen_and_settings_save(app):
    stale = app.store.public()
    app.handle(dict(op="bar_visibility", on=False))
    assert get_events(app, "bar_visibility") == [{"on": False}]
    app.handle(dict(op="save", cfg=stale))
    assert core.Store(app.store.root).cfg["barEnabled"] is False
    app.handle(dict(op="bar_visibility", on=True))
    assert core.Store(app.store.root).cfg["barEnabled"] is True


def test_access_levels_and_full_opt_in(app, monkeypatch):
    checks = []

    def approve(title, body):
        checks.append(title)
        return ""

    monkeypatch.setattr(app, "approve", approve)
    for level, expected_prompts in (
        ("ask", ["preferences", "desktop_step", "tool", "external"]),
        ("task", ["tool", "external"]),
        ("full", ["external"]),
    ):
        app.handle(dict(op="save", cfg=dict(app.store.public(), accessLevel=level)))
        assert bool(checks) == (level == "full")
        checks.clear()
        for capability in ("preferences", "desktop_step", "tool"):
            access.review(app, capability, capability, "")
        access.review(app, "tool", "external", "", external=True)
        assert checks == expected_prompts
        checks.clear()


def test_declined_full_access_does_not_persist(app, monkeypatch):
    def deny(*args):
        raise ValueError("denied")

    monkeypatch.setattr(app, "approve", deny)
    with pytest.raises(ValueError, match="denied"):
        app.handle(dict(op="save", cfg=dict(app.store.public(), accessLevel="full")))
    assert app.store.cfg["accessLevel"] == "ask"
    assert core.Store(app.store.root).cfg["accessLevel"] == "ask"


def test_interrupted_speech_keeps_context_but_not_stale_actions(app, monkeypatch):
    calls = []

    def answer(p, m, token):
        calls.append(m)
        if len(calls) == 1:
            hear(app, "星期五，你怎么看？")
            assert token.is_set()
            return '{"decision":"act","addressed":true,"codex":"old task"}'
        return '{"decision":"reply","spoken":"第二个更清楚。"}'

    monkeypatch.setattr(main, "stream_chat", answer)
    monkeypatch.setattr(app.codex, "request", lambda *a: pytest.fail("stale action"))
    hear(app, "这里有两个标题")
    assert len(calls) == 2 and "这里有两个标题" in calls[1][0]["content"]
    assert len(get_events(app, "reply")) == 1 and len(app.history) == 2


def test_free_command_local(app, monkeypatch):
    monkeypatch.setattr(
        main,
        "stream_chat",
        lambda *args: '{"decision":"act","addressed":true,"local":"remember"}',
    )
    hear(app, "星期五，记住我喜欢桂花")
    assert app.store.facts()[0]["note"] == "我喜欢桂花"


def test_direct_dialogue_has_priority_over_ambient_model(app, monkeypatch):
    def answer(p, m, token):
        if "当前是自由交谈模式" in m[0]["content"]:
            app.ask("这句是我打的")
            return '{"decision":"reply","spoken":"过期"}'
        return '{"spoken":"收到。"}'

    monkeypatch.setattr(main, "stream_chat", answer)
    hear(app, "随口一句")
    assert [d["spoken_text"] for d in get_events(app, "reply")] == ["收到。"]
    assert not app.busy.locked()


@pytest.mark.parametrize("mode", ["wake", "free"])
def test_saved_session_is_cleared_on_pause_or_device_change(app, mode):
    from listening import restore

    app.store.cfg["mode"] = mode
    app.listening(True)
    assert restore(core.Store(app.store.root).cfg)
    c = app.store.public()
    c["accent"] = "lilac"
    app.save_preferences(c)
    assert app.hearing.listen and restore(core.Store(app.store.root).cfg)
    c = app.store.public()
    c["inputDevice"] = "new"
    app.save_preferences(c)
    assert not app.hearing.listen and not restore(core.Store(app.store.root).cfg)
    app.listening(True)
    app.stop()
    assert not restore(core.Store(app.store.root).cfg)


def test_remote_preference_cannot_raise_privileges(app, monkeypatch):
    app.store.cfg["accessLevel"] = "task"
    monkeypatch.setattr(
        main,
        "stream_chat",
        lambda *args: (
            '{"decision":"act","addressed":true,"settings":{"accessLevel":"full"}}'
        ),
    )
    hear(app, "测试模型权限")
    assert app.store.cfg["accessLevel"] == "task" and get_events(app, "error")
