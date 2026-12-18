import json
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import assistant
import core
import desktop
import main
import options
import voice


def test_upgrade_roundtrip_and_relocate(tmp_path):
    root = tmp_path / "旧版"
    root.mkdir()
    c = core.defaults()
    c.update(
        profileVersion=2,
        persona="whale",
        workspace="test",
        future={"extra": 42},
        proactive=True,
    )
    for k in ("inputDevice", "emotionalMemory", "companionAI"):
        c.pop(k)
    p = c["providers"][0]
    p["vault"] = core.protect("fixture")
    p["imageProof"] = core.Store.fingerprint(p)
    c["active"]["chat"] = p["id"]
    c["providers"][2]["voice"] = "custom"
    c["providers"][3]["voice"] = "female-tianmei"
    c["roles"][1]["wake"] = "海洋"
    c["services"] = [
        dict(id="demo", url="http://localhost", vault=core.protect("dummy"), args="[]")
    ]
    core.atomic(root / "settings.json", c)
    s = core.Store(root)
    assert json.loads((root / "settings.before-0.5.json").read_text("utf8")) == c
    assert s.provider("tts")["voice"] == "custom" and not s.cfg["companionAI"]
    assert s.cfg["providers"][3]["voice"] == core.DEFAULT_VOICE
    s.remember("项目用蓝色", project=True)
    s.pin(s.facts()[0]["id"], True)
    s.episode("项目检查完成")
    s.auto("今天我终于完成了第一版")
    s.save(s.public())
    core.atomic(root / "ipc.json", {"ignored": True})
    dest = s.relocate(tmp_path, base=root)
    assert core.resolve_root(root) == dest and not (dest / "ipc.json").exists()
    assert (root / "memory.db").is_file()
    r = core.Store(dest)
    assert s.facts() == r.facts() and len(r.facts()) == 3
    assert r.cfg["profileVersion"] == 3 and r.cfg["future"] == {"extra": 42}
    assert (
        core.secret(r.provider("chat")) == "fixture"
        and core.secret(r.cfg["services"][0]) == "dummy"
    )
    assert r.role()["wake"] == "海洋" and "vault" not in str(r.public())
    previous = r.cfg.copy()
    new = r.public()
    new["theme"] = "light"
    r.save(new)
    r.path.write_text("{", encoding="utf8")
    recovered = core.Store(dest)
    assert recovered.storage_notice and recovered.cfg == previous
    with pytest.raises(ValueError):
        r.relocate(dest, base=root)
    assert core.resolve_root(root) == dest
    core.atomic(root / "location.json", dict(path=str(tmp_path / "missing")))
    with pytest.raises(ValueError):
        core.resolve_root(root)


def test_moments(tmp_path):
    s = core.Store(tmp_path)
    for i in range(21):
        s.auto(f"我今天很开心 {i}")
    s.auto("别记我今天很开心")
    assert len(s.moments()) == 20
    assert "开心 20" in s.prompt("聊聊天") and "开心 18" not in s.prompt("聊聊天")
    s.cfg["workspace"] = "temp"
    assert not s.moments()
    s.cfg["workspace"] = ""
    s.cfg["persona"] = "whale"
    assert not s.moments()
    s.cfg["persona"] = "friday"
    s.forget(s.moments()[0]["id"])
    assert "开心 20" not in s.prompt("聊聊天")
    s.cfg["emotionalMemory"] = False
    assert "开心 19" not in s.prompt("聊聊天")
    s.db.execute("UPDATE moments SET expires='2000'")
    assert not s.moments()


@pytest.fixture
def app(tmp_path):
    store = core.Store(tmp_path)
    store.enable_chat(store.cfg["providers"][0])
    store.cfg.update(speaking=False)
    a = main.App(store, False)
    a.events = []
    a.emit = lambda ev, **kw: a.events.append((ev, kw))
    return a


def test_preferences(app):
    token = threading.Event()
    app.approve = lambda *args: token.set()
    assistant.act(app, {"theme": "dark"}, token)
    assert not app.store.cfg["speaking"]
    app.approve = lambda *args: None
    token.clear()
    for changes in (
        {"url": "bad"},
        {"volume": -1},
        {"watch": True},
        {"speaking": 1},
        {"speed": True},
    ):
        with pytest.raises(ValueError):
            assistant.act(app, changes, token)
    assistant.act(app, {"speed": 1.2, "persona": "whale", "careLevel": "high"}, token)
    assert (
        app.store.provider("tts")["speed"] == 1.2
        and app.store.cfg["persona"] == "whale"
    )
    assert "whale" in assistant.context(app)
    for q in ("你在哪", "软件在哪", "你安装在哪里", "你的配置在哪"):
        app.ask(q)
        assert "memory.db" in app.events[-1][1]["display_text"]


def test_params():
    p = {
        "kind": "chat",
        "extra": '{"thinking":{"type":"disabled"}}',
        "temperature": "0",
        "max_tokens": "300",
    }
    assert options.parameters(p) == dict(
        thinking=dict(type="disabled"), temperature=0, max_tokens=300
    )
    for extra in (
        "[]",
        '{"model":"override"}',
        '{"nested":{"headers":{}}}',
        '{"voice_setting":{"pitch":1}}',
        '{"value":1e500}',
        '{"val":NaN}',
    ):
        with pytest.raises(ValueError):
            options.parameters(dict(p, extra=extra))
    with pytest.raises(ValueError):
        options.parameters(dict(p, max_tokens=2.5))


def test_voices(monkeypatch):
    class Fake:
        def json(self):
            return {
                "system_voice": [{"voice_id": "test", "voice_name": "demo"}],
                "voice_cloning": [{"voice_id": "other"}],
            }

    monkeypatch.setattr(
        voice,
        "post",
        lambda p, path, json: (
            Fake() if path == "/v1/get_voice" and json["voice_type"] == "all" else None
        ),
    )
    assert set(voice.list_voices({})) == {"test", "other"}


def test_fullscreen_once(app, monkeypatch):
    calls = []
    monkeypatch.setattr(
        desktop,
        "capture_all",
        lambda: calls.append(1) or (_ for _ in ()).throw(ValueError("fixture")),
    )
    app.approve = lambda *a: (_ for _ in ()).throw(ValueError("deny"))
    job = desktop.DesktopSession(
        app, dict(window="all", mode="observe", text="看看全屏")
    )
    with pytest.raises(ValueError, match="deny"):
        job.work()
    assert not calls
    app.approve = lambda *a: None
    with pytest.raises(ValueError, match="fixture"):
        job.work()
    assert calls == [1] and [v[0] for v in app.events][-2:] == [
        "hide_for_capture",
        "restore_after_capture",
    ]
    assert desktop.infer_request("看看整个桌面") == ("all", "observe")
    assert desktop.infer_request("圈出全屏的按钮") == ("all", "guide")


def test_voice_preference(app):
    app.approve = lambda *args: None
    key = "Chinese (Mandarin)_Warm_Bestie"
    assistant.act(app, {"voice": key}, threading.Event())
    assert app.store.provider("tts")["voice"] == key
    with pytest.raises(ValueError):
        assistant.act(app, {"voice": "bad"}, threading.Event())
