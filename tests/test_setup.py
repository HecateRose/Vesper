import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import core
import main


def test_guided(tmp_path, monkeypatch):
    store = core.Store(tmp_path)
    app = main.App(store, False)
    seen = []
    monkeypatch.setattr(app, "emit", lambda event, **kw: seen.append((event, kw)))

    def check(p):
        if core.secret(p) != "test-new":
            raise ValueError("invalid")

    monkeypatch.setattr(main, "verify_vision", check)

    def setup(id, k="", voice=""):
        app.handle(dict(op="guided", provider=id, key=k, voice=voice, seq=6))
        assert seen[-1] == ("guided", {"id": 6})

    setup("openai", "test-new")
    assert store.provider("chat")["id"] == "openai"
    setup("openai")
    with pytest.raises(ValueError):
        setup("deepseek", "test-invalid")
    assert core.Store(tmp_path).provider("chat")["id"] == "openai"
    with pytest.raises(ValueError):
        setup("mini")
    setup("mini", "sample-key", "speaker")
    assert store.provider("tts")["voice"] == "speaker"
    setup("sapi")
    assert core.Store(tmp_path).provider("tts")["id"] == "sapi"
    assert "test-new" not in str(store.public()) and "sample-key" not in str(seen)
    app.handle(dict(op="reset_bar"))
    assert seen[-1] == ("reset_bar", {})


def test_preferences(tmp_path):
    s = core.Store(tmp_path)
    assert s.cfg["dock"] == "island" and s.cfg["showReply"]
    c = s.public()
    c.update(dock="float", showReply=False)
    s.save(c)
    s = core.Store(tmp_path)
    assert s.public()["dock"] == "float" and not s.public()["showReply"]
    p = s.cfg["providers"][0].copy()
    s.cfg["providers"][0]["model"] = "changed"
    with pytest.raises(ValueError):
        s.setup_provider(p["id"], p, "", "")
    assert not s.cfg["active"]["chat"]
