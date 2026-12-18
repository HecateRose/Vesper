import asyncio
import json
import queue
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import core
import desktop
import main
import pytest
import voice
from core import Store, brief, response, secret
from links import mcp_call


def test_privacy(tmp_path):
    s = Store(tmp_path)
    c = s.public()
    c["providers"][0]["key"] = "example-fake"
    s.save(c)
    assert secret(s.cfg["providers"][0]) == "example-fake"
    assert "example-fake" not in s.path.read_text("utf8") + json.dumps(s.public())
    c = s.public()
    c["providers"][0]["url"] = "https://example.org"
    s.save(c)
    assert not secret(s.cfg["providers"][0])


def test_memory(tmp_path):
    s = Store(tmp_path)
    s.auto("我喜欢音乐")
    s.auto("我喜欢音乐")
    assert len(s.facts()) == 1
    s.cfg["workspace"] = "A"
    s.episode("完成任务")
    s.remember("仅在 A", "本次", True)
    assert len(s.facts()) == 3
    s.cfg["workspace"] = "B"
    assert len(s.facts()) == 1
    s.cfg["roles"].append(dict(id="else"))
    s.cfg["persona"] = "else"
    assert not s.facts()
    s.cfg["persona"] = "friday"
    with pytest.raises(ValueError):
        s.remember("密码 123456")
    s.forget(s.facts()[0]["id"])
    assert not Store(tmp_path).facts()


def test_concise():
    assert brief("你好。第二句。第三句。") == "你好。第二句。"
    assert "失败" in brief("处理了十个文件。还有两个测试失败。")
    assert len(brief("解释" * 400)) <= 45
    assert (
        brief(
            "（摆尾）主人，搞定了！\n" + chr(96) * 3 + "python\nprint(34)" + chr(96) * 3
        )
        == "主人，搞定了！"
    )
    assert "失败" in response("测试失败了。", "全部通过。")["spoken_text"]
    assert "https" not in brief("详情 https://example.org/x")
    assert "整段" in brief("整段" * 400, detail=True)
    assert "".join(core.speech_parts("你" * 336)) == "你" * 336


def test_roles(tmp_path):
    for ext in [".json", ".png"]:
        p = tmp_path / ("r" + ext)
        main.export_card(core.WHALE, str(p))
        role = main.card(str(p))
        assert role["name"] == core.WHALE["name"] and "本鱼" in role["description"]


def test_minimax(monkeypatch):
    log = []

    class Socket:
        def __init__(self):
            self.steps = iter(
                [
                    {"event": "connected_success"},
                    {"event": "task_started"},
                    {"data": {"audio": "aabb"}},
                    {"data": {"audio": "ccdd"}, "is_final": True},
                ]
            )

        def recv(self):
            return json.dumps(next(self.steps))

        def send(self, s):
            log.append(json.loads(s))

        def close(self, **kw):
            pass

    def connect(url, header, timeout):
        assert (
            url == "wss://api.minimax.cn/ws/v1/t2a_v2"
            and header["Authorization"] == "Bearer fake"
        )
        return Socket()

    monkeypatch.setattr(voice.websocket, "create_connection", connect)
    p = core.defaults()["providers"][2]
    p["vault"] = core.protect("fake")
    assert b"".join(voice.mini(p, "你好", threading.Event())).hex() == "aabbccdd"
    assert [e["event"] for e in log] == ["task_start", "task_continue", "task_finish"]
    assert log[0]["audio_setting"]["format"] == "pcm"


def test_minimax_cancel(monkeypatch):
    t = threading.Event()
    t.set()

    class Socket:
        def __init__(self):
            self.steps = iter(
                [{"event": "connected_success"}, {"event": "task_started"}]
            )

        def recv(self):
            return json.dumps(next(self.steps))

        def send(self, s):
            assert json.loads(s)["event"] != "task_continue"

        def close(self, **kw):
            pass

    monkeypatch.setattr(voice.websocket, "create_connection", lambda *a, **kw: Socket())
    p = core.defaults()["providers"][2]
    p["vault"] = core.protect("fake")
    assert list(voice.mini(p, "不朗读", t)) == []


def test_bridge_approval(tmp_path):
    app = main.App(Store(tmp_path), False)
    events = queue.Queue()
    app.emit = lambda event, **kw: events.put((event, kw))
    result = []
    t = threading.Thread(target=lambda: result.append(app.approve("a", "b", True)))
    t.start()
    typ, d = events.get(timeout=2)
    assert typ == "approval"
    app.handle(dict(op="decision", id=d["id"], yes=True, answer="ok"))
    t.join(2)
    assert result == ["ok"]


def test_no_off_target_input(monkeypatch):
    monkeypatch.setattr(desktop.gui, "GetForegroundWindow", lambda: 120)
    monkeypatch.setattr(desktop.gui, "SetForegroundWindow", lambda h: None)
    with pytest.raises(ValueError):
        desktop.guarded_input(
            10,
            "click 20 20",
            desktop.Mapping(200, 200, 0, 0, 200, 200),
            threading.Event(),
        )


def test_chat(tmp_path, monkeypatch):
    app = main.App(Store(tmp_path), False)
    events = []
    app.store.cfg["speaking"] = False
    app.emit = lambda e, **kw: events.append((e, kw))
    monkeypatch.setattr(
        main,
        "stream_chat",
        lambda *a: json.dumps(
            {"display": "测试报告" * 100, "spoken": "两个测试没过。"}
        ),
    )
    app.store.enable_chat(app.store.cfg["providers"][0])
    app.ask("检查下")
    d = next(v for k, v in events if k == "reply")
    assert d["spoken_text"] == "两个测试没过。" and len(d["display_text"]) == 400


def test_stream(monkeypatch):
    class R:
        headers = {"Content-Type": "text/event-stream"}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def iter_lines(self, **kw):
            for ch in ["好", "的"]:
                yield (
                    "data: " + json.dumps({"choices": [{"delta": {"content": ch}}]})
                ).encode()
            yield b"data: [DONE]"

    monkeypatch.setattr(voice, "post", lambda *a, **kw: R())
    assert voice.stream_chat(dict(model="test"), [], threading.Event()) == "好的"


def test_mcp_client(tmp_path):
    f = tmp_path / "test_server.py"
    f.write_text(
        "from mcp.server.fastmcp import FastMCP\ns=FastMCP('test')\n@s.tool()\ndef double(n:int)->int:return 2*n\ns.run()",
        encoding="utf8",
    )
    p = dict(url=sys.executable, args=json.dumps([str(f)]))
    assert asyncio.run(mcp_call(p))[0]["name"] == "double"
    assert "42" in asyncio.run(mcp_call(p, "double", {"n": 21}))["text"]


def test_spoken_reply_dispatches_role_voice(tmp_path, monkeypatch):
    s = Store(tmp_path)
    app = main.App(s, False)
    s.cfg["providers"][2]["vault"] = core.protect("fixture")
    s.role()["voice"] = "voice-for-role"
    audio = []
    monkeypatch.setattr(app.player, "say", lambda p, t: audio.append((p["voice"], t)))
    monkeypatch.setattr(
        main,
        "stream_chat",
        lambda *args: json.dumps({"spoken": "都好了。", "display": "完整结果" * 200}),
    )
    app.store.enable_chat(app.store.cfg["providers"][0])
    app.ask("情况怎么样")
    assert audio == [("voice-for-role", "都好了。")]
    assert app.last_text == "完整结果" * 200
    s.role()["voice"] = ""
    s.cfg["active"]["tts"] = "sapi"
    app.ask("你好")
    assert audio[-1] == ("", "嗯，我在。")


def test_voice_budget(tmp_path, monkeypatch):
    app = main.App(Store(tmp_path), False)
    app.store.cfg.update(limit=22, speaking=True)
    app.store.cfg["active"]["tts"] = "sapi"
    output = []
    monkeypatch.setattr(app.player, "say", lambda p, t: output.append(t))
    app.reply("事情已经处理完了。还有另外一件不需要你处理的事情也做完了。")
    assert output == ["事情已经处理完了。"]


def test_minimax_http_fallback_only_before_billing(monkeypatch):
    calls = []

    def blocked(*args, **kw):
        raise OSError()

    def post(p, path, **kw):
        calls.append((path, kw["json"]))

        class R:
            def json(self):
                return {"base_resp": {"status_code": 0}, "data": {"audio": "00112233"}}

        return R()

    monkeypatch.setattr(voice.websocket, "create_connection", blocked)
    monkeypatch.setattr(voice, "post", post)
    p = core.defaults()["providers"][2]
    p["vault"] = core.protect("local-fixture")
    assert list(voice.mini(p, "好", threading.Event())) == [b"\x00\x11\x22\x33"]
    assert (
        len(calls) == 1
        and calls[0][0] == "/v1/t2a_v2"
        and calls[0][1]["stream"] == False
    )

    class Connection:
        def __init__(self):
            self.messages = iter(["connected_success", "task_started"])

        def recv(self):
            result = next(self.messages, None)
            if not result:
                raise OSError("disconnected")
            return json.dumps(dict(event=result))

        def send(self, message):
            pass

        def close(self, **kw):
            pass

    monkeypatch.setattr(
        voice.websocket, "create_connection", lambda *a, **kw: Connection()
    )
    with pytest.raises(OSError):
        list(voice.mini(p, "请不要重复计费", threading.Event()))
    assert len(calls) == 1


def test_permission_denial_prevents_capture(tmp_path, monkeypatch):
    app = main.App(Store(tmp_path), False)

    def denied(*a):
        raise ValueError("拒绝")

    monkeypatch.setattr(desktop, "identity", lambda h: (h, 1, "s", "fixture"))
    monkeypatch.setattr(desktop.gui, "GetWindowText", lambda h: "测试")
    app.store.enable_chat(app.store.cfg["providers"][0])
    monkeypatch.setattr(app, "approve", denied)
    monkeypatch.setattr(
        desktop, "capture", lambda h: pytest.fail("read without approval")
    )
    with pytest.raises(ValueError, match="拒绝"):
        app.desktop({"window": 1, "text": "看看", "mode": "observe"})
    assert not app.busy.locked()


def test_cancellation_before_pending_approval(tmp_path):
    app = main.App(Store(tmp_path), False)
    events = queue.Queue()
    app.emit = lambda event, **d: events.put(event)

    def ask():
        try:
            app.approve("确认", "本地测试")
        except ValueError:
            events.put("denied")

    t = threading.Thread(target=ask)
    t.start()
    assert events.get(timeout=2) == "approval"
    app.stop()
    t.join(2)
    assert not t.is_alive() and "denied" in events.queue
    assert not app.approvals


def test_untrusted_endpoint_and_auto_memory():
    for url in [
        "http://external.invalid",
        "file:///audio",
        "https://user@host.invalid",
    ]:
        with pytest.raises(ValueError):
            voice.headers(dict(url=url))
    assert voice.headers(dict(url="http://127.0.0.1:11434/v1")) == {}
    assert not core.safe_note("我的密码是 apple")
    assert not core.safe_note("api_key=do-not-save")


def test_budget_all_modes():
    for n in (22, 45, 70):
        for s in [
            "完成。",
            "测试过了。" + "更多说明。" * 100,
            "经检查，任务失败了。",
            "录音 " + "long" * 40,
            "",
            "x" * 501,
        ]:
            assert len(brief(s, budget=n)) <= n
    for t in ("请稍等。", "命令已完成。", "需要你确认。"):
        assert brief(t) == t


def test_two_slots_and_no_asr_provider(tmp_path):
    s = Store(tmp_path)
    assert set(s.public()["active"]) == {"chat", "tts"}
    assert not any(
        p["kind"] in ("asr", "localASR", "vision") for p in s.cfg["providers"]
    )
    with pytest.raises(ValueError):
        s.provider("chat")
    with pytest.raises(ValueError):
        s.provider("vision")
    cfg = s.public()
    cfg["active"]["chat"] = "deepseek"
    cfg["providers"][0].update(verified=True, imageProof="fake")
    with pytest.raises(ValueError):
        s.save(cfg)


def test_image_gate_denies_text_only(tmp_path, monkeypatch):
    s = Store(tmp_path)
    p = s.cfg["providers"][0]
    s.enable_chat(p)
    monkeypatch.setattr(voice, "chat", lambda *a: "This model only accepts text")
    app = main.App(s, False)
    with pytest.raises(ValueError, match="测试图片"):
        app.handle({"op": "test", "id": p["id"]})
    with pytest.raises(ValueError):
        s.provider("chat")
    assert not Store(tmp_path).public()["providers"][0]["verified"]


@pytest.mark.parametrize("field", ["url", "model", "key"])
def test_proof_expiry(tmp_path, field):
    s = Store(tmp_path)
    s.enable_chat(s.cfg["providers"][0])
    assert Store(tmp_path).provider("chat")["id"] == "deepseek"
    c = s.public()
    c["providers"][0][field] = "changed"
    s.save(c)
    assert not s.public()["providers"][0]["verified"]
    with pytest.raises(ValueError):
        s.provider("chat")


def test_migrate_from_four_slots(tmp_path):
    c = core.defaults()
    c["active"] = {"chat": "deepseek", "vision": "openai", "asr": "old", "tts": "intl"}
    c["providers"][1]["kind"] = "vision"
    c["providers"][1]["vault"] = core.protect("old-example")
    c["providers"].append(core.preset("old", "Old API", "asr", "https://invalid.test"))
    core.atomic(tmp_path / "settings.json", c)
    s = Store(tmp_path)
    assert len(s.cfg["active"]) == 2 and s.cfg["active"]["tts"] == "intl"
    assert (tmp_path / "settings.v1.json").exists()
    assert s.cfg["providers"][1]["kind"] == "chat"
    assert secret(s.cfg["providers"][1]) == "old-example"
    assert not any(p["kind"] == "asr" for p in s.cfg["providers"])
