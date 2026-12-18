"""Exercise actual question/response dispatch without credentials or a live microphone."""

import json
import threading

import assistant
import core
import main
import pytest
import voice


@pytest.fixture
def app(tmp_path, monkeypatch):
    store = core.Store(tmp_path)
    store.cfg.update(mode="free", speaking=False, accessLevel="full", barEnabled=False)
    store.cfg["active"]["tts"] = "sapi"
    store.enable_chat(store.cfg["providers"][0])
    app = main.App(store, False)
    app.events = []
    app.emit = lambda ev, **d: app.events.append((ev, d))
    app.heard = []
    monkeypatch.setattr(app.player, "say", lambda p, t: app.heard.append(t))
    monkeypatch.setattr(
        main, "stream_chat", lambda *args: pytest.fail("unexpected model")
    )
    try:
        yield app
    finally:
        store.db.close()


def test_muted_preview_individual_and_immediate_switch(app):
    draft = app.store.public()
    app.handle(dict(op="test", id="sapi"))
    app.ask("你好")
    assert app.heard == ["你好，我是 Vesper。听得到吗？"]
    app.handle(dict(op="read_reply", text="听第一句。第二句也要读。第三句也要。"))
    assert app.heard[-1] == "听第一句。第二句也要读。第三句也要。"
    assert not app.store.cfg["speaking"]
    app.handle(dict(op="auto_read", on=True))
    app.ask("你好")
    assert app.heard[-1] == "嗯，我在。"
    draft["readMode"] = "full"
    app.handle(dict(op="save", cfg=draft))
    saved = json.loads(app.store.path.read_text("utf-8"))
    assert saved["speaking"] and saved["readMode"] == "full" and not saved["barEnabled"]
    app.player.busy = True
    app.handle(dict(op="auto_read", on=False))
    assert not app.player.busy and not app.store.cfg["speaking"]


def test_switch_does_not_mute_on_failed_save(app, monkeypatch):
    app.store.cfg["speaking"] = True
    app.player.busy = True
    monkeypatch.setattr(app.store, "persist", lambda: (_ for _ in ()).throw(OSError()))
    with pytest.raises(OSError):
        app.handle(dict(op="auto_read", on=False))
    assert app.store.cfg["speaking"] and app.player.busy
    with pytest.raises(ValueError):
        app.handle(dict(op="auto_read", on=1))


@pytest.mark.parametrize("origin", ["mic", "push", "text"])
@pytest.mark.parametrize("mode", ["full", "summary"])
def test_whole_short_reply_even_with_one_sentence_spoken(
    app, monkeypatch, origin, mode
):
    app.store.cfg.update(speaking=True, readMode=mode)
    prose = "先吃饭。一起散步吧。然后回家。"
    monkeypatch.setattr(
        main,
        "stream_chat",
        lambda *args: json.dumps(
            dict(decision="reply", spoken="先吃饭。", display=prose)
        ),
    )
    app.handle(dict(op="ask", text="今天想做什么", origin=origin))
    assert app.heard == [prose]
    assert app.last_text == prose


def test_long_read_mode_and_status_are_independent(app, monkeypatch):
    prose = "一会儿我们去公园散步。" * 18 + "最后一起回家。"
    monkeypatch.setattr(
        main,
        "stream_chat",
        lambda *args: json.dumps(
            dict(decision="reply", spoken="去散步。", display=prose)
        ),
    )
    app.store.cfg.update(speaking=True, limit=22)
    app.ask("今天想做什么")
    assert app.heard == ["去散步。"]
    app.store.cfg["readMode"] = "full"
    app.ask("那明天呢", free=True)
    assert app.heard[-1] == prose
    assert "".join(core.speech_parts(app.heard[-1], 130)) == prose
    app.reply(prose, "操作已完成。", kind="desktop")
    assert app.heard[-1] == "操作已完成。"


def test_readable_text_excludes_code_logs_and_paths():
    value = (
        "**先看这里。**（不要着急）\n"
        + "\x60\x60\x60python\nprint(123)\n\x60\x60\x60\n"
        + r"看[详情](https://example.com)。地址 C:\notes\test.txt。"
        + "\n最后再见。"
    )
    out = core.readable_reply(value)
    assert "不要着急" in out and out.endswith("最后再见。") and "详情" in out
    assert not any(word in out for word in ("https", "123", "notes", "python"))


def test_migration_preserves_off_and_exact_snapshot(tmp_path):
    old = core.defaults()
    old.pop("readMode")
    old.pop("limit")
    old.update(speaking=False, barEnabled=False, future={"flag": True})
    core.atomic(tmp_path / "settings.json", old)
    s = core.Store(tmp_path)
    try:
        s.save(s.public())
        assert not s.cfg["speaking"] and not s.cfg["barEnabled"]
        assert (
            s.cfg["limit"] == 45
            and s.cfg["readMode"] == "summary"
            and s.cfg["future"] == old["future"]
        )
        assert (
            json.loads((tmp_path / "settings.before-0.8.1.json").read_text("utf8"))
            == old
        )
    finally:
        s.db.close()


def test_role_fallback_only_before_text_submission(monkeypatch):
    events = []
    calls = []
    player = voice.Player(None, lambda *a, **d: events.append((a, d)))

    def mini(p, text, cancel):
        calls.append(p["voice"])
        if p["voice"] == "legacy":
            raise voice.RejectedVoice("Voice ID")
        yield b"ok"

    monkeypatch.setattr(voice, "mini", mini)
    p = {"voice": "legacy", "_provider_voice": "current"}
    assert list(player.mini_segment(p, "test", threading.Event())) == [b"ok"]
    assert calls == ["legacy", "current"] and len(events) == 1

    def midstream(p, text, cancel):
        calls.append(p["voice"])
        yield b"ok"
        raise ValueError("Voice ID")

    monkeypatch.setattr(voice, "mini", midstream)
    with pytest.raises(ValueError):
        list(
            player.mini_segment(
                {"voice": "legacy", "_provider_voice": "current"},
                "test",
                threading.Event(),
            )
        )
    assert calls == ["legacy", "current", "legacy"]


def test_assistant_settings_are_separate():
    assert assistant.explicit_preferences("关闭自动朗读回复") == {"speaking": False}
    assert assistant.explicit_preferences("把长回复改成完整朗读") == {
        "readMode": "full"
    }
    assert assistant.explicit_preferences("长回复只读摘要") == {"readMode": "summary"}
    assert not assistant.explicit_preferences("为什么关闭自动朗读回复")


def test_read_mode_is_a_preference_and_never_a_desktop_command(app, monkeypatch):
    monkeypatch.setattr(app, "desktop", lambda *a, **kw: pytest.fail("wrong action"))
    app.ask("把长回复改成完整朗读")
    assert app.store.cfg["readMode"] == "full" and not app.store.cfg["speaking"]
    app.ask("打开自动朗读回复")
    assert app.store.cfg["speaking"] and app.store.cfg["readMode"] == "full"
    app.ask("关闭自动朗读回复")
    assert not app.store.cfg["speaking"] and not app.player.busy
