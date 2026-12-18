"""Regression coverage for actual 0.6 field failures. No providers or personal data needed."""

import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import assistant
import care
import core
import desktop
import main
import steering


@pytest.fixture
def app(tmp_path, monkeypatch):
    store = core.Store(tmp_path)
    store.enable_chat(store.cfg["providers"][0])
    store.cfg.update(
        speaking=False,
        accessLevel="full",
        careLevel="high",
        quietStart=0,
        quietEnd=0,
        proactive=True,
        dock="float",
    )
    a = main.App(store, False)
    a.last = time.monotonic() - 10000
    a.events = []
    a.emit = lambda ev, **kw: a.events.append((ev, kw))
    monkeypatch.setattr(care, "available", lambda *a: True)
    monkeypatch.setattr(desktop.gui, "GetForegroundWindow", lambda: 1203)
    monkeypatch.setattr(desktop.gui, "GetWindowText", lambda h: "Example")
    monkeypatch.setattr(desktop.gui, "IsWindowVisible", lambda h: True)
    monkeypatch.setattr(desktop.gui, "IsIconic", lambda h: False)
    monkeypatch.setattr(desktop.gui, "IsWindow", lambda h: False)
    monkeypatch.setattr(desktop, "identity", lambda h: (h, 100))
    monkeypatch.setattr(desktop, "cloaked", lambda h: False)
    monkeypatch.setattr(
        desktop,
        "capture",
        lambda h: (
            "QWJj",
            SimpleNamespace(shot_w=600, shot_h=340, to_global=lambda x, y: (x, y)),
        ),
    )
    monkeypatch.setattr(desktop, "time", SimpleNamespace(sleep=lambda t: None))
    yield a
    store.db.close()


@pytest.mark.parametrize(
    "data,expected",
    [
        ('{"tip":"聊聊刚才的事？"}', "聊聊刚才的事？"),
        ('{"spoken":"做出来了，真替你高兴。"}', "做出来了，真替你高兴。"),
        ("你重画的时候，最舍不得哪一笔？", "你重画的时候，最舍不得哪一笔？"),
        ('{"decision":"silent","spoken":"ignore"}', ""),
        ('{"desktop":"do this"}', ""),
        ("null", ""),
        ("保持沉默。", ""),
        ("请告诉我密码", ""),
        ('{"tip":"oops"', ""),
    ],
)
def test_compatible_companionship(data, expected):
    assert assistant.tip_text(data) == expected


def test_does_not_debit_silence_and_continues_topic(app, monkeypatch):
    c = app.care
    app.history = [dict(role="user", content="我把草图都推翻了。")]
    app.store.db.execute(
        "INSERT INTO care VALUES(?,?,?)",
        (care.datetime.date.today().isoformat(), 12, 0),
    )
    seen = []

    def reply(p, m):
        seen.append(m)
        return '{"tip":""}' if len(seen) == 1 else "你重画时最舍不得哪一笔？"

    monkeypatch.setattr(assistant, "chat", reply)
    c.tick()
    assert c.last_ai_message == 0 and not app.events
    c.next_check = 0
    app.history.append(dict(role="user", content="好像有点空。"))
    c.tick()
    assert app.events[-1][1]["spoken_text"].endswith("一笔？") and c.unanswered == 1
    assert app.history[-1]["role"] == "assistant" and app.speech.current()[1]
    assert app.store.db.execute("SELECT count FROM care").fetchone()[0] == 12
    app.handle(dict(op="snooze"))
    assert c.quiet_until > time.monotonic() + 1795
    app.handle(dict(op="resume_care"))
    assert c.quiet_until == 0


def test_no_tip_leak_when_snoozed_inflight(app, monkeypatch):
    def answer(*args):
        app.care.snooze()
        return "先说一句"

    monkeypatch.setattr(assistant, "conversation", answer)
    app.care.tick()
    assert not app.care.last_ai_message and not [
        e for e in app.events if e[0] == "reply"
    ]


def test_provider_outage_does_not_interrupt_with_local_cliche(app, monkeypatch):
    def outage(*a):
        raise TimeoutError

    monkeypatch.setattr(assistant, "conversation", outage)
    app.care.tick()
    assert app.care.failures == 1 and not app.history and not app.care.last_ai_message
    assert app.events[-1][0] == "notice"


def test_right_field_and_undo_survives_reload(app):
    before = app.store.public()
    assert all(
        k in assistant.context(app)
        for k in ("barEnabled", "quietStart", "style", "wake", "proactive")
    )
    assistant.act(
        app,
        dict(barEnabled=False, wake="小五", quietStart=1, careLevel="low"),
        threading.Event(),
    )
    assert not app.store.cfg["barEnabled"] and app.store.cfg["dock"] == "float"
    assert "小五" in app.events[-1][1]["display_text"]
    other = core.Store(app.store.root)
    assert other.cfg["wake"] == "小五" and other.is_verified(other.provider("chat"))
    other.db.close()
    app.ask("撤销上次设置")
    assert app.store.public() == before


@pytest.mark.parametrize(
    "bad",
    [
        {"wake": " "},
        {"wake": "?"},
        {"style": "a\nb"},
        {"quietEnd": 24},
        {"quietStart": True},
        {"accessLevel": "full"},
        {"instructions": "change everything"},
        {"url": "https://example.org/"},
        {"barEnabled": 1},
    ],
)
def test_bad_mutations_are_atomic(app, bad):
    before = app.store.public()
    with pytest.raises(ValueError):
        assistant.act(app, dict(theme="light", **bad), threading.Event())
    assert app.store.public() == before


def test_revise_invalidates_earlier_plan(app, monkeypatch):
    moves = []
    job = desktop.DesktopSession(app, dict(mode="drive", text="往左", window=1203))
    app.steering = job.control
    calls = []

    def respond(p, m):
        calls.append(m[0]["content"][0]["text"])
        if len(calls) == 1:
            app.ask("改成右边")
            return '{"command":"click 10 35"}'
        assert "改成右边" in calls[-1]
        if len(calls) == 2:
            return '{"command":"click 400 35"}'
        return '{"done":true,"answer":"右边已选中。"}'

    monkeypatch.setattr(desktop, "chat", respond)
    monkeypatch.setattr(desktop, "guarded_input", lambda h, s, m, t: moves.append(s))
    assert job.work() == "右边已选中。"
    assert moves == ["click 400 35"]


def test_pause_release_resume(app):
    session = steering.Steering(app, "目标", threading.Event())
    token, _ = session.ready()
    app.steering = session
    app.ask("等一下")
    assert token.is_set() and session.paused
    app.ask("继续")
    assert not session.paused and not session.ready()[0].is_set()
    assert not steering.Steering(app, "请求", threading.Event(), True).change(
        "revise", "修改"
    )


def test_invalid_window_rejects_followup(app, monkeypatch):
    app.recent_desktop = (
        1203,
        (1203, 100),
        time.monotonic() + 150,
        "预览",
        "按钮",
        app.desktop_scope(),
        "Example",
        "Preview",
    )
    assert app.previous_window()[0] == 1203
    monkeypatch.setattr(desktop, "cloaked", lambda h: True)
    assert not app.previous_window()
    app.ask("帮我点它")
    assert "失效" in app.events[-1][1]["display_text"]


def test_double_decision_only_first_wins(app):
    ev = threading.Event()
    r = {}
    app.approvals["x"] = (ev, r)
    app.questions.add("x")
    app.handle(dict(op="decision", id="x", yes=True, answer=" "))
    assert not ev.is_set()
    app.handle(dict(op="decision", id="x", yes=False))
    app.handle(dict(op="decision", id="x", yes=True, answer="a"))
    assert ev.is_set() and r["yes"] is False


def test_target_bound_until_reidentified(app, monkeypatch):
    active = [True]
    marker = SimpleNamespace(poll=lambda: None, terminate=lambda: active.clear())
    monkeypatch.setattr(desktop, "mark", lambda *a: marker)
    monkeypatch.setattr(desktop, "control_names", lambda h: [["Button", "Preview"]])
    monkeypatch.setattr(desktop, "locate_control", lambda *args, **kwargs: (110, 200))
    results = iter(
        [
            dict(x=210, y=244, control="Preview", answer="左下方"),
            dict(control="Preview", answer="预览"),
            dict(done=True, answer="已打开"),
        ]
    )
    monkeypatch.setattr(desktop, "chat", lambda *args: json.dumps(next(results)))
    presses = []
    monkeypatch.setattr(
        desktop, "background", lambda h, k, v: presses.append((h, k, v))
    )
    app.desktop(dict(window=1203, mode="guide", text="指出 Preview"))
    assert app.marker is marker
    app.ask("帮我点它")
    assert presses == [(1203, "Preview", None)] and not active


def test_upgrade_without_overwriting_snapshot(tmp_path):
    cfg = core.defaults()
    del cfg["actionSpeed"]
    del cfg["instructions"]
    cfg["customData"] = {"keep": 1}
    core.atomic(tmp_path / "settings.json", cfg)
    for i in range(2):
        store = core.Store(tmp_path)
        assert store.public()["customData"] == {"keep": 1}
        store.save(store.public())
        store.db.close()
    assert json.loads((tmp_path / "settings.before-0.7.json").read_text("utf8")) == cfg


@pytest.mark.parametrize(
    "q,seconds",
    [
        ("星期五，十分钟后提醒我喝水", 600),
        ("明天下午三点半提醒我散步", 91800),
        ("今天14:25提醒我看稿", 1500),
        ("二十五分鐘後提醒我找人", 1500),
        ("Remind me in 3 minutes to stretch", 180),
    ],
)
def test_reminder_time(q, seconds):
    import datetime

    import reminders

    now = datetime.datetime(2026, 12, 17, 14)
    assert reminders.parse(q, now)[0] == int((now.timestamp() + seconds) * 1000)
    assert reminders.parse("我说的那个十分钟后提醒我只是个例子") is None
    assert reminders.parse("十分钟后提醒我输入密码") is None
    assert reminders.parse("今天下午一点提醒我看电影", now) is None


def test_timer_persists_and_can_be_snoozed(app, monkeypatch):
    import reminders

    a = app.reminders
    app.ask("两分钟后提醒我看稿")
    row = a.items()[0]
    assert row["body"] == "看稿" and not row["ringing"]
    now = time.time() + 130
    monkeypatch.setattr(reminders, "time", SimpleNamespace(time=lambda: now))
    clone = reminders.Reminders(app)
    clone.tick()
    assert clone.items()[0]["ringing"]
    clone.handle(row["id"], "later")
    assert clone.items()[0]["due"] == int(now * 1000) + 600000
    clone.handle(row["id"], "done")
    assert not a.items()


def test_voice_correction_holds_pending_click(app, monkeypatch):
    """A fast visual plan may finish before a slow free-mode direction decision."""
    import voice

    first = threading.Event()
    spoken = threading.Event()
    release = threading.Event()
    posted = threading.Event()
    moves = []
    calls = []
    app.store.cfg.update(mode="free")

    def respond(p, m):
        calls.append(m[0]["content"][0]["text"])
        if len(calls) == 1:
            first.set()
            assert spoken.wait(3)
            return '{"command":"click 10 35"}'
        if len(calls) == 2:
            return '{"command":"click 400 35"}'
        return '{"done":true,"answer":"右边已选中。"}'

    def classify(*args):
        spoken.set()
        assert release.wait(4)
        return '{"direction":"revise"}'

    def post(h, action, m, t):
        moves.append(action)
        posted.set()

    monkeypatch.setattr(voice, "chat", classify)
    monkeypatch.setattr(desktop, "chat", respond)
    monkeypatch.setattr(desktop, "guarded_input", post)
    work = threading.Thread(
        target=app.desktop,
        args=(dict(mode="drive", text="点击左边", window=1203),),
        daemon=True,
    )
    work.start()
    assert first.wait(3)
    app.dispatch(dict(op="ask", origin="mic", text="等等，改成右边"))
    try:
        assert spoken.wait(3)
        assert not posted.wait(0.25), (
            "The previous plan was executed during speech classification."
        )
    finally:
        release.set()
        work.join(4)
    assert not work.is_alive()
    assert moves == ["click 400 35"] and "改成右边" in calls[1]


@pytest.mark.parametrize("verdict", ["ignore", "pause", "cancel", "invalid"])
def test_classified_voice_interleaving(app, monkeypatch, verdict):
    import voice

    app.steering = c = steering.Steering(app, "原任务", threading.Event())
    token, _ = c.ready()
    monkeypatch.setattr(voice, "chat", lambda *args: json.dumps({"direction": verdict}))
    app.ask("我再看看这里是什么", free=True)
    assert token.superseded() is (verdict != "ignore")
    assert c.paused is (verdict in ("pause", "invalid"))
    assert not c.pending


def test_mid_utterance_holds_until_decoded(app):
    c = steering.Steering(app, "旧目标", threading.Event())
    app.steering = c
    app.hearing = SimpleNamespace(mid_utterance=True)
    token, _ = c.ready()
    complete = threading.Event()

    def wait():
        assert not token.superseded()
        complete.set()

    t = threading.Thread(target=wait, daemon=True)
    t.start()
    assert not complete.wait(0.08)
    key = c.hold()
    app.hearing.mid_utterance = False
    assert not complete.wait(0.08)
    c.release(key)
    assert complete.wait(2)
    t.join(1)
    assert any(e[1].get("note") == "listen" for e in app.events)


def test_manual_revise_supersedes_slow_voice(app, monkeypatch):
    import voice

    c = steering.Steering(app, "旧目标", threading.Event())
    app.steering = c

    def lag(*args):
        c.change("revise", "新目标")
        assert not c.pending
        return '{"direction":"cancel"}'

    monkeypatch.setattr(voice, "chat", lag)
    c.listen("等等，取消一下")
    assert c.goal == "新目标" and not c.stop.is_set() and not c.pending


def test_classifier_loss_pauses_instead_of_sending_old_plan(app, monkeypatch):
    import voice

    app.steering = c = steering.Steering(app, "原目标", threading.Event())

    def unavailable(*a):
        raise TimeoutError()

    monkeypatch.setattr(voice, "chat", unavailable)
    with pytest.raises(TimeoutError):
        c.listen("等会儿，改一下")
    assert c.paused and not c.pending


def test_codex_questions_with_choices_and_partial_cancellation(app):
    results = []
    app.codex.write = results.append
    events = []

    def select(name, **d):
        if name != "approval":
            return
        events.append(d)
        if len(events) == 1:
            app.handle(dict(op="decision", id=d["id"], yes=True, answer="先查构建"))
        else:
            app.handle(dict(op="decision", id=d["id"], yes=False))

    app.emit = select
    app.codex.approval(
        {
            "id": 5,
            "method": "item/tool/requestUserInput",
            "params": {
                "questions": [
                    {
                        "id": "first",
                        "question": "先检查哪一项？",
                        "options": [
                            dict(label="先查构建", description="确认安装结果"),
                            dict(label="先看日志"),
                        ],
                    },
                    {"id": "second", "question": "添加备注吗？"},
                ]
            },
        }
    )
    assert len(events) == 2 and "1/2" in events[0]["text"]
    assert events[0]["options"][0] == {
        "label": "先查构建",
        "description": "确认安装结果",
    }
    assert results == [
        {"id": 5, "result": {"answers": {"first": {"answers": ["先查构建"]}}}}
    ]


def test_codex_cancel_retires_only_its_prompts(app):
    result = []
    prompts = []
    app.codex.write = result.append
    app.codex.running = True
    app.emit = lambda name, **d: prompts.append(d) if name == "approval" else None
    foreign = threading.Event()
    app.approvals["other"] = (foreign, {})
    t = threading.Thread(
        target=app.codex.approval,
        args=(
            {
                "id": 9,
                "method": "item/tool/requestUserInput",
                "params": {"questions": [{"id": "one", "question": "是否继续？"}]},
            },
        ),
        daemon=True,
    )
    t.start()
    deadline = time.monotonic() + 2
    while not prompts and time.monotonic() < deadline:
        time.sleep(0.01)
    assert prompts
    app.codex.cancel()
    t.join(2)
    assert not t.is_alive() and not foreign.is_set()
    assert result == [dict(id=9, result={"answers": {}})]


def test_mcp_choices_are_editable_and_not_automatic(app):
    captured = []

    def select(name, **d):
        if name == "approval":
            captured.append(d)
            app.handle(
                dict(op="decision", id=d["id"], yes=True, answer="先看日志，再查构建")
            )

    app.emit = select
    result = app.external(
        "ask", dict(text="先做什么？", choices=["先查构建", "先看日志", "", 1])
    )
    assert [v["label"] for v in captured[0]["options"]] == ["先查构建", "先看日志"]
    assert result["answer"] == "先看日志，再查构建"


def test_codex_permissions_remain_specific(app):
    seen = []
    results = []
    app.codex.write = results.append

    def respond(name, **data):
        if name == "approval":
            seen.append(data["text"])
            app.handle(dict(op="decision", id=data["id"], yes=False))

    app.emit = respond
    app.codex.approval(
        dict(
            id=13,
            method="item/commandExecution/requestApproval",
            params={
                "command": "npm run build",
                "reason": "测试构建",
                "cwd": "C:/Example",
                "threadId": "internal",
            },
        )
    )
    assert (
        "npm run build" in seen[0]
        and "C:/Example" in seen[0]
        and "internal" not in seen[0]
    )
    assert results[0]["result"]["decision"] == "decline"


def test_failed_draft_does_not_unseat_active_provider(app, monkeypatch):
    draft = app.store.public()["providers"][0]
    before = app.store.path.read_bytes()
    chosen = app.store.provider("chat")
    draft.update(key="synthetic-test-draft", model="other")

    def fail(p):
        assert core.secret(p) == "synthetic-test-draft"
        raise ValueError("vision failure")

    monkeypatch.setattr(main, "verify_vision", fail)
    with pytest.raises(ValueError):
        app.handle(dict(op="verify_draft", id=draft["id"], draft=draft))
    assert app.store.path.read_bytes() == before
    assert app.store.provider("chat") == chosen
    assert app.events[-1][0] == "verified_end"


def test_verify_one_provider_and_no_other_settings(app, monkeypatch):
    draft = app.store.public()["providers"][1]
    draft.update(key="synthetic-test-draft", model="other")

    def ok(p):
        assert core.secret(p) == "synthetic-test-draft" and p["model"] == "other"

    monkeypatch.setattr(main, "verify_vision", ok)
    old = app.store.public()
    app.handle(dict(op="verify_draft", id=draft["id"], draft=draft))
    saved = core.Store(app.store.root)
    assert saved.public()["active"]["chat"] == draft["id"]
    assert (
        saved.is_verified(saved.provider("chat"))
        and saved.provider("chat")["model"] == "other"
    )
    assert "synthetic-test-draft" not in str(app.events) + saved.path.read_text("utf8")
    assert saved.public()["providers"][0] == old["providers"][0]
    assert saved.cfg["roles"] == old["roles"]
    assert any(k == "config" and v["verifiedId"] == draft["id"] for k, v in app.events)
    saved.db.close()


def test_verification_rejects_old_active_model_change(app, monkeypatch):
    trial = app.store.public()["providers"][1]
    monkeypatch.setattr(
        main,
        "verify_vision",
        lambda p: app.store.cfg["providers"][1].update(model="later"),
    )
    with pytest.raises(ValueError):
        app.handle(dict(op="verify_draft", id=trial["id"], draft=trial))
    assert app.store.cfg["providers"][1]["model"] == "later"
    assert app.store.provider("chat")["id"] != "openai"


def test_preview_voice_without_mutating_settings(app, monkeypatch):
    import voice

    c = app.store.public()
    mini = next(p for p in c["providers"] if p["id"] == "mini")
    mini.update(key="a-synthetic-key")
    app.store.save(c)
    saved = app.store.path.read_bytes()
    draft = next(p for p in app.store.public()["providers"] if p["id"] == "mini")
    draft.update(voice="preview", speed=1.2)
    played = []
    monkeypatch.setattr(app.player, "say", lambda p, text: played.append(p))
    monkeypatch.setattr(voice, "list_voices", lambda p: {"a": "text"})
    app.handle(dict(op="test", id="mini", draft=draft))
    app.handle(dict(op="voices", id="mini", draft=draft))
    assert played[0]["voice"] == "preview" and played[0]["speed"] == 1.2
    assert core.secret(played[0]) == "a-synthetic-key"
    assert app.store.path.read_bytes() == saved
    assert app.events[-1][1]["items"] == {"a": "text"}
    assert not core.secret(
        app.store.trial(dict(draft, url="https://example.org"), "mini")
    )
    assert not core.secret(app.store.trial(dict(draft, clearKey=True), "mini"))
    assert not core.secret(app.store.trial(dict(draft, id="new"), "new"))
    with pytest.raises(ValueError):
        app.store.trial(dict(draft, speed=5), "mini")
    with pytest.raises(ValueError):
        app.store.trial(draft, "another")


def test_missing_drive_is_reported_before_creating_any_profile(tmp_path):
    import os
    import subprocess

    core.atomic(tmp_path / "location.json", {"path": str(tmp_path / "does-not-exist")})
    cmd = [sys.executable, str(Path(main.__file__).resolve())]
    result = subprocess.run(
        cmd,
        env=dict(os.environ, VESPER_DATA=str(tmp_path), PYTHONIOENCODING="utf8"),
        input="",
        encoding="utf8",
        capture_output=True,
        timeout=12,
    )
    assert (
        result.returncode == 1 and json.loads(result.stdout)["event"] == "storage_error"
    )
    assert not (tmp_path / "settings.json").exists()
    assert not (tmp_path / "memory.db").exists()
