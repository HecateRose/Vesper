"""Permission profiles exercised through desktop and MCP entry points, without real I/O."""

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import core
import desktop
import main


@pytest.fixture
def app(tmp_path, monkeypatch):
    store = core.Store(tmp_path)
    store.enable_chat(store.cfg["providers"][0])
    store.cfg.update(
        speaking=False, services=[dict(id="local", enabled=True, url="test")]
    )
    app = main.App(store, False)
    app.events = []
    app.prompts = []
    app.emit = lambda name, **data: app.events.append((name, data))
    app.approve = lambda title, details: app.prompts.append((title, details))
    monkeypatch.setattr(desktop, "identity", lambda h: (42, 1234))
    monkeypatch.setattr(desktop.gui, "GetWindowText", lambda h: "Example")
    monkeypatch.setattr(
        desktop,
        "capture",
        lambda h: ("fixture", SimpleNamespace(shot_w=900, shot_h=600)),
    )
    monkeypatch.setattr(
        desktop,
        "capture_all",
        lambda: ("fixture", SimpleNamespace(shot_w=900, shot_h=600)),
    )
    monkeypatch.setattr(desktop, "time", SimpleNamespace(sleep=lambda n: None))
    return app


@pytest.mark.parametrize(
    "level,external,n",
    [
        ("ask", False, 3),
        ("task", False, 1),
        ("full", False, 0),
        ("full", True, 3),
        ("task", True, 3),
    ],
)
def test_two_step_task(app, monkeypatch, level, external, n):
    app.store.cfg["accessLevel"] = level
    outputs = iter(
        [
            dict(command="click 15 20"),
            dict(command="type example"),
            dict(done=True, answer="完成"),
        ]
    )
    monkeypatch.setattr(desktop, "chat", lambda *args: json.dumps(next(outputs)))
    inputs = []
    monkeypatch.setattr(
        desktop, "guarded_input", lambda h, a, m, token: inputs.append(a)
    )
    job = desktop.DesktopSession(
        app, dict(mode="drive", window="42", text="输入示例", external=external)
    )
    assert job.work() == "完成" and inputs == ["click 15 20", "type example"]
    assert len(app.prompts) == n
    if level == "task" and not external:
        assert "六步" in app.prompts[0][1]


@pytest.mark.parametrize("level,count", [("ask", 1), ("task", 1), ("full", 0)])
def test_single_capture_and_periodic_sharing_are_separate(
    app, monkeypatch, level, count
):
    app.store.cfg["accessLevel"] = level
    monkeypatch.setattr(desktop, "chat", lambda *args: '{"answer":"说明"}')
    assert (
        desktop.DesktopSession(
            app, dict(mode="observe", window="all", text="看屏")
        ).work()
        == "说明"
    )
    assert len(app.prompts) == count
    app.care.grant_for("all")
    assert len(app.prompts) == count + 1
    app.care.revoke()


@pytest.mark.parametrize("level,count", [("ask", 2), ("task", 1), ("full", 0)])
def test_outbound_mcp(app, monkeypatch, level, count):
    app.store.cfg["accessLevel"] = level

    async def tools(p, name, args):
        return dict(error=False, text="完成") if name else [{"name": "demo"}]

    monkeypatch.setattr(main, "mcp_call", tools)
    app.handle(dict(op="mcp", id="local"))
    app.handle(dict(op="mcp", id="local", name="demo"))
    assert len(app.prompts) == count
    app.store.cfg["services"][0]["disabled"] = ["demo"]
    with pytest.raises(ValueError):
        app.handle(dict(op="mcp", id="local", name="demo"))


def test_cancel_tool_releases_lock(app, monkeypatch):
    app.store.cfg["accessLevel"] = "full"
    cancelled = []

    async def tool(*args):
        try:
            app.handle(dict(op="cancel", kind="mcp"))
            await asyncio.sleep(1)
        finally:
            cancelled.append(True)

    monkeypatch.setattr(main, "mcp_call", tool)
    app.handle(dict(op="mcp", id="local", name="demo"))
    assert cancelled and not app.mcp_lock.locked()
    assert app.events == [
        ("task", {"kind": "mcp", "active": True}),
        ("task", {"kind": "mcp", "active": False}),
    ]
