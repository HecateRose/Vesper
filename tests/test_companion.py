import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import care
import core
import main
from hearing import simplify
from localization import local


def test_migrate_default_and_custom_wake(tmp_path):
    assert core.Store(tmp_path).role()["wake"] == "星期五"
    for name in ("小鲸小鲸", "大熊"):
        old = core.defaults()
        old.update(persona="whale", roles=[dict(core.WHALE, wake=name)], interval=15)
        core.atomic(tmp_path / "settings.json", old)
        s = core.Store(tmp_path)
        assert s.role()["wake"] == ("大肥鱼" if name == "小鲸小鲸" else name)
        assert s.cfg["careLevel"] == "high" and len(s.cfg["roles"]) == 2
        s.save(s.public())
        assert len(core.Store(tmp_path).cfg["roles"]) == 2
    assert simplify("大肥魚") == "大肥鱼"


@pytest.mark.parametrize("word", ["海盐芝士", "cinnamon"])
def test_recall_scoped_and_older(tmp_path, word):
    s = core.Store(tmp_path)
    s.cfg.update(workspace="Example")
    s.remember(word, project=True)
    for i in range(204):
        s.remember(f"fact {i}")
    assert word not in [x["note"] for x in s.facts()]
    assert word in s.recall("我喜欢" + word + "吗")
    key = s.facts()[3]["id"]
    note = s.facts()[3]["note"]
    s.pin(key, True)
    assert s.recall("Other")[0] == note
    s.cfg["workspace"] = "Another"
    assert word not in s.recall(word)
    s.cfg["persona"] = "whale"
    assert not s.recall("Other")
    s.cfg["persona"] = "friday"
    s.forget(key)
    assert note not in s.recall("Other")
    s.cfg["memory"] = False
    assert s.recall("fact") == []


def test_quiet_ranges():
    cfg = core.defaults()
    assert care.quiet(cfg, 23) and care.quiet(cfg, 0) and not care.quiet(cfg, 8)
    cfg.update(quietStart=9, quietEnd=12)
    assert care.quiet(cfg, 11) and not care.quiet(cfg, 12)
    cfg.update(quietStart=12)
    assert not any(care.quiet(cfg, i) for i in range(24))
    assert [care.LEVELS[k] for k in ("low", "medium", "high")] == [
        (90, 3),
        (30, 6),
        (10, 12),
    ]


@pytest.fixture
def setup(tmp_path, monkeypatch):
    s = core.Store(tmp_path)
    s.enable_chat(s.cfg["providers"][0])
    s.cfg.update(speaking=False, quietStart=0, quietEnd=0, careLevel="high")
    a = main.App(s, False)
    a.last = time.monotonic() - 5555
    a.events = []
    a.emit = lambda event, **kw: a.events.append((event, kw))
    monkeypatch.setattr(care, "available", lambda *args: True)
    monkeypatch.setattr(care.desktop, "windows", lambda: [{"id": "77"}])
    monkeypatch.setattr(
        care.desktop, "identity", lambda h: (h, 123, "created", "sample")
    )
    monkeypatch.setattr(care.gui, "GetForegroundWindow", lambda: 77)
    monkeypatch.setattr(care.gui, "IsWindowVisible", lambda h: True)
    monkeypatch.setattr(care.gui, "IsIconic", lambda h: False)
    monkeypatch.setattr(care.gui, "GetWindowText", lambda h: "sample")
    monkeypatch.setattr(
        care.desktop, "capture", lambda h: pytest.fail("unauthorized capture")
    )
    monkeypatch.setattr(care, "chat", lambda *args: pytest.fail("unexpected upload"))
    monkeypatch.setattr(a, "approve", lambda *args: None)
    return a


def test_local_only_and_throttle(setup):
    a = setup
    a.store.cfg["companionAI"] = False
    a.care.tick()
    assert not a.events
    with pytest.raises(ValueError):
        a.care.grant_for(77)
    a.store.cfg["proactive"] = True
    a.care.tick()
    assert a.events[-1][0] == "reply"
    a.care = care.Companion(a)
    a.care.tick()
    assert len(a.events) == 1
    a.store.db.execute("UPDATE care SET stamp=0,count=12")
    a.care.tick()
    assert len(a.events) == 1 and not a.last_text


@pytest.mark.parametrize(
    "reason",
    [
        "expired",
        "title",
        "provider",
        "background",
        "stop",
        "busy",
        "cancel",
        "sensitive",
        "quiet",
    ],
)
def test_grant_safety(setup, monkeypatch, reason):
    a = setup
    a.store.cfg.update(proactive=True)
    if reason == "cancel":

        def deny(*_):
            raise ValueError("no")

        monkeypatch.setattr(a, "approve", deny)
        with pytest.raises(ValueError):
            a.care.grant_for(77)
        assert a.care.grant is None
        return
    if reason == "sensitive":
        monkeypatch.setattr(care.gui, "GetWindowText", lambda h: "password")
        with pytest.raises(ValueError):
            a.care.grant_for(77)
        return
    a.care.grant_for(77)
    a.care.next_check = 0
    if reason == "expired":
        monkeypatch.setattr(care.time, "monotonic", lambda: a.care.grant.until + 1)
    elif reason == "title":
        monkeypatch.setattr(care.gui, "GetWindowText", lambda h: "another")
    elif reason == "provider":
        a.store.cfg["providers"][0]["url"] = "https://example.org"
    elif reason == "background":
        monkeypatch.setattr(care.gui, "GetForegroundWindow", lambda: 33)
    elif reason == "stop":
        a.stop()
    elif reason == "busy":
        a.busy.acquire()
    elif reason == "quiet":
        monkeypatch.setattr(care, "quiet", lambda cfg, h: True)
    a.care.tick()
    if reason in ("expired", "title", "provider", "stop"):
        assert a.care.grant is None


def test_suggestion_no_actions_storage_or_repeat(setup, monkeypatch):
    a = setup
    a.store.cfg.update(proactive=True)
    a.care.grant_for(77)
    a.care.next_check = 0
    monkeypatch.setattr(care.desktop, "capture", lambda h: ("QUJD", None))
    calls = []

    def advice(p, messages):
        calls.append(messages)
        assert messages[1]["content"][0]["image_url"]["url"].endswith("QUJD")
        return json.dumps(
            dict(tip="字体有点小，要放大吗？", command="ignored", tool="ignored")
        )

    monkeypatch.setattr(care, "chat", advice)
    a.care.tick()
    assert a.events[-1][1]["spoken_text"] == "字体有点小，要放大吗？"
    assert not a.history and not a.store.facts() and not a.last_text
    assert not a.care.inspect(a.care.grant) and len(calls) == 1


def test_dismiss_racing_upload(setup, monkeypatch):
    a = setup
    a.store.cfg.update(proactive=True)
    a.care.grant_for(77)
    a.care.next_check = 0

    def capture(h):
        a.care.revoke()
        return "QUJD", None

    monkeypatch.setattr(care.desktop, "capture", capture)
    a.care.tick()
    assert a.events[-1][0] == "watch" and a.events[-1][1]["title"] == ""


def test_language(setup):
    a = setup
    a.store.cfg["language"] = "en"
    a.ask("HELLO")
    assert a.events[-1][1]["spoken_text"] == "I'm here."
    a.ask("Remember I like jasmine tea")
    assert "jasmine" in a.store.prompt("tea")
    assert "English" in a.store.prompt("tea")
    assert local("记住了。", "zh-TW") == "記住了。"
    a.ask("pause reminders")
    assert not a.store.cfg["proactive"]
    assert not core.safe_note("密碼 hello")


def test_preference_updates(setup):
    a = setup
    a.store.auto("请叫我海星")
    a.store.auto("请叫我小熊")
    assert "海星" not in str(a.store.facts())
    assert "小熊" in a.store.prompt("我叫什么")
    a.store.remember("不要提醒我喝水")
    assert "喝水" not in care.check_in(a.store, 1, 10)
    a.ask("稍后提醒")
    assert a.care.next_check > time.monotonic() + 1790
    a.ask("停止看屏")
    assert a.care.grant is None


def test_profile_memory_isolation_before_workspace(setup):
    a = setup
    a.store.auto("这个项目使用本地音频")
    assert not a.store.facts()
    with pytest.raises(ValueError):
        a.store.remember("project info", project=True)
    a.store.cfg["workspace"] = "G:/Example"
    a.store.auto("这个项目使用本地音频")
    assert a.store.facts()[0]["scope"] == "g:/example"
    a.store.cfg["workspace"] = "G:/Other"
    assert not a.store.facts()


@pytest.mark.parametrize("session", [True, False])
def test_screen_share(setup, monkeypatch, session):
    a = setup
    seen = []

    def capture():
        seen.append("capture")
        return ("abc", None)

    monkeypatch.setattr(care.desktop, "capture_all", capture)
    monkeypatch.setattr(care, "chat", lambda *args: '{"tip":"很喜欢这个配色。"}')

    def deny(*args):
        raise ValueError("deny")

    a.approve = deny
    with pytest.raises(ValueError, match="deny"):
        a.care.grant_for("all", session)
    assert not seen and a.care.grant is None
    a.approve = lambda *args: seen.append("approve")
    a.care.grant_for("all", session)
    assert (a.care.grant.until == float("inf")) == session
    a.care.tick()
    assert seen == ["approve"]
    a.care.next_check = 0
    a.care.tick()
    assert seen == ["approve", "capture"] and not a.store.facts()
    a.care.revoke()
    a.care.next_check = 0
    a.care.tick()
    assert seen == ["approve", "capture"] and not a.care.grant


def test_companion_history(setup, monkeypatch):
    import assistant

    a = setup
    a.store.cfg.update(proactive=True, companionAI=True)
    a.store.auto("我明天要面试")
    a.history = [dict(role="user", content="刚准备好自我介绍")]

    def answer(p, m):
        assert "面试" in m[0]["content"] and "自我介绍" in m[1]["content"]
        return '{"tip":"你准备的开场白，想不想先讲给我听？"}'

    monkeypatch.setattr(assistant, "chat", answer)
    a.care.tick()
    assert "开场白" in a.history[-1]["content"] and len(a.store.facts()) == 1
