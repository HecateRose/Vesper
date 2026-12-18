"""Check the previous release against the current build using disposable profiles."""

import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = json.loads((ROOT / "package.json").read_text("utf8"))["version"]
PREVIOUS = "0.8.0"

ROLE = ("whale", "free", "测试唤醒")
NOTE = "请叫我小林"
DUMMY_KEY = "dummy-only"
VOICE_ID = "custom-voice"


@contextmanager
def engine(version, root):
    executable = Path(
        "release", f"Vesper-{version}-x64", "runtime", "VesperEngine.exe"
    ).resolve(strict=True)
    messages = queue.Queue()
    process = subprocess.Popen(
        [str(executable)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        encoding="utf8",
        env=dict(os.environ, VESPER_DATA=str(root)),
        creationflags=subprocess.CREATE_NO_WINDOW,
    )

    def read():
        for line in process.stdout:
            messages.put(json.loads(line))
        messages.put(None)

    threading.Thread(target=read, daemon=True).start()

    def send(op, **args):
        process.stdin.write(json.dumps(dict(op=op, **args)) + "\n")
        process.stdin.flush()

    def command(event, op="", **args):
        if op:
            send(op, **args)
        while True:
            message = messages.get(timeout=15)
            if message is None:
                raise RuntimeError(f"Vesper {version} exited while waiting for {event}")
            if message["event"] == "error":
                raise ValueError(message["text"])
            if message["event"] == event:
                return message

    command.send = send
    try:
        yield command
    finally:
        process.stdin.close()
        try:
            process.wait(timeout=12)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)


def read_json(path):
    return json.loads(path.read_text("utf8"))


def actual_profile(root):
    return read_json(root / "settings.json")


def check_profile(message):
    cfg = message["cfg"]
    assert cfg["profileVersion"] == 3
    assert (cfg["persona"], cfg["mode"], cfg["wake"]) == ROLE
    mini = next(provider for provider in cfg["providers"] if provider["id"] == "mini")
    assert mini["hasKey"] and mini["voice"] == VOICE_ID
    assert any(fact["note"] == NOTE for fact in message["facts"])
    return cfg


def seed(version, root):
    with engine(version, root) as call:
        cfg = call("config")["cfg"]
        cfg.update(
            persona=ROLE[0], mode=ROLE[1], wake=ROLE[2], speaking=False, hotkey=""
        )
        mini = next(
            provider for provider in cfg["providers"] if provider["id"] == "mini"
        )
        mini.update(key=DUMMY_KEY, voice=VOICE_ID)
        call("config", "save", cfg=cfg)
        call("facts", "memory", note=NOTE)
    saved = actual_profile(root)
    assert DUMMY_KEY not in str(saved)
    return saved


def migrate_04(root):
    old = seed("0.4.0", root)
    for _ in range(2):
        with engine("0.5.0", root) as call:
            cfg = check_profile(call("config"))
            assert read_json(root / "settings.before-0.5.json") == old
            result = call("reply", "ask", text="你安装在哪里")
            assert str(root) in result["display_text"]
            call("config", "save", cfg=cfg)
    return old


def migrate_06(root):
    old = actual_profile(root)
    backup = root / "settings.before-0.6.json"
    for launch in range(2):
        with engine("0.6.0", root) as call:
            cfg = check_profile(call("config"))
            assert cfg["accessLevel"] == "ask"
            assert cfg["barEnabled"] is (launch == 0)
            assert cfg["resumeListening"] is True
            assert cfg["listeningMode"] == ""
            assert read_json(backup) == old
            if launch == 0:
                result = call("bar_visibility", "bar_visibility", on=False)
                assert result["on"] is False
                assert actual_profile(root)["barEnabled"] is False
            else:
                saved = check_profile(call("config", "save", cfg=cfg))
                assert saved["barEnabled"] is False
                assert saved["listeningMode"] == ""
    assert read_json(backup) == old


def migrate_07(root):
    old = actual_profile(root)
    backup = root / "settings.before-0.7.json"
    for i in range(2):
        with engine("0.7.0", root) as call:
            cfg = check_profile(call("config"))
            assert (
                cfg["barEnabled"] == old["barEnabled"]
                and cfg["accessLevel"] == old["accessLevel"]
            )
            assert read_json(backup) == old
            if i == 0:
                cfg.update(instructions="先保留列顺序", actionSpeed="slow")
                check_profile(call("config", "save", cfg=cfg))
            else:
                assert (
                    cfg["actionSpeed"] == "slow"
                    and cfg["instructions"] == "先保留列顺序"
                )
    assert read_json(backup) == old


def migrate_full_access(root):
    """Recreate the selected non-private 0.6 toggles with dummy data, no mic."""
    with engine("0.6.0", root) as call:
        cfg = call("config")["cfg"]
        cfg.update(
            persona="friday",
            mode="free",
            careLevel="high",
            barEnabled=True,
            accessLevel="full",
            resumeListening=True,
            listeningMode="",
            showReply=False,
            proactive=True,
            companionAI=True,
            emotionalMemory=True,
            speaking=True,
            hotkey="",
            customExtension={"keep": True},
        )
        mini = next(p for p in cfg["providers"] if p["id"] == "mini")
        mini.update(key=DUMMY_KEY, voice=VOICE_ID)
        req = call("approval", "save", cfg=cfg)
        call("config", "decision", id=req["id"], yes=True)
    old = actual_profile(root)
    assert old["accessLevel"] == "full" and DUMMY_KEY not in str(old)
    backup = root / "settings.before-0.7.json"
    for launch in range(2):
        with engine("0.7.0", root) as call:
            result = call("config")
            cfg = result["cfg"]
            assert not result["listening"] and not cfg["listeningMode"]
            for key in (
                "persona",
                "mode",
                "careLevel",
                "barEnabled",
                "accessLevel",
                "resumeListening",
                "showReply",
                "proactive",
                "companionAI",
                "emotionalMemory",
                "speaking",
                "customExtension",
            ):
                assert cfg[key] == old[key], key
            assert read_json(backup) == old
            assert next(p for p in cfg["providers"] if p["id"] == "mini")["hasKey"]
            if not launch:
                cfg["actionSpeed"] = "fast"
                call("config", "save", cfg=cfg)
            else:
                assert cfg["actionSpeed"] == "fast"
    assert read_json(backup) == old
    assert (
        next(p for p in actual_profile(root)["providers"] if p["id"] == "mini")["vault"]
        == next(p for p in old["providers"] if p["id"] == "mini")["vault"]
    )


def migrate_08(root, old):
    backup = root / "settings.before-0.8.json"
    expected_backup = old
    if "liveModel" in old:
        # Patch upgrades must preserve any earlier minor-version snapshot.
        expected_backup = {"test": "preexisting-0.7-snapshot"}
        backup.write_text(json.dumps(expected_backup), "utf8")
    for launch in range(2):
        with engine(VERSION, root) as call:
            msg = call("config")
            c = check_profile(msg)
            assert not msg["listening"]
            assert c["liveModel"] == old.get("liveModel", "")
            assert c["liveProvider"] == old.get("liveProvider", "")
            assert read_json(backup) == expected_backup
            if "readMode" not in old:
                assert c["readMode"] == "summary"
                assert read_json(root / "settings.before-0.8.1.json") == old
            for k in (
                "theme",
                "speaking",
                "listeningMode",
                "accent",
                "instructions",
                "actionSpeed",
                "barEnabled",
                "accessLevel",
                "active",
                "careLevel",
                "proactive",
                "showReply",
                "customExtension",
            ):
                if k in old:
                    assert c[k] == old[k], k
            if "customExtension" in old:
                assert [r["body"] for r in msg["reminders"]] == ["取快递"]
                assert (
                    c["active"]["chat"]
                    and next(
                        p for p in c["providers"] if p["id"] == c["active"]["chat"]
                    )["verified"]
                )
                assert c["theme"] == "dark" and c["accent"] == "lilac"
            check_profile(call("config", "save", cfg=c))
    assert read_json(backup) == expected_backup
    saved = actual_profile(root)
    assert DUMMY_KEY not in str(saved)
    for key in (
        "barEnabled",
        "speaking",
        "customExtension",
        "theme",
        "accent",
        "active",
    ):
        if key in old:
            assert saved[key] == old[key], key
    assert [
        (
            p["id"],
            p.get("vault"),
            p.get("url"),
            p.get("model"),
            p.get("voice"),
            p.get("speed"),
            p.get("volume"),
            p.get("pitch"),
        )
        for p in saved["providers"]
    ] == [
        (
            p["id"],
            p.get("vault"),
            p.get("url"),
            p.get("model"),
            p.get("voice"),
            p.get("speed"),
            p.get("volume"),
            p.get("pitch"),
        )
        for p in old["providers"]
    ]


def upgrade_previous(root, source):
    from core import Store

    seed(source, root)
    with engine(source, root) as call:
        c = check_profile(call("config"))
        # The bar already used a dedicated immediate control in 0.7 and 0.8.
        # The ordinary settings form deliberately preserves its saved state.
        assert not call("bar_visibility", "bar_visibility", on=False)["on"]
        c.update(
            accent="lilac",
            barEnabled=False,
            speaking=False,
            theme="dark",
            instructions="先看数据再行动",
            customExtension={"futureFlag": [0, "保留"]},
            careLevel="high",
            accessLevel="full",
            proactive=False,
            showReply=False,
        )
        if source == PREVIOUS:
            c.update(liveModel="qa-realtime", liveProvider="openai")
        mini = next(p for p in c["providers"] if p["id"] == "mini")
        mini.update(speed=0.95, volume=1.2, pitch=1)
        request = call("approval", "save", cfg=c)
        check_profile(call("config", "decision", id=request["id"], yes=True))
        call("reply", "ask", text="五分钟后提醒我取快递")
    old = actual_profile(root)
    assert old["speaking"] is False and old["barEnabled"] is False
    assert old["customExtension"]["futureFlag"] == [0, "保留"]
    assert old["active"]["tts"] == "mini"
    # No model is contacted. Mark a known local test endpoint to verify
    # the existing image-compatibility proof survives migration unmodified.
    p = old["providers"][0]
    p["url"] = "http://127.0.0.1:17171/v1"
    p["imageProof"] = Store.fingerprint(p)
    old["active"]["chat"] = p["id"]
    (root / "settings.json").write_text(json.dumps(old, ensure_ascii=False), "utf8")
    migrate_08(root, old)
    print(
        f"PASS {source} → {VERSION} twice, snapshot, voice, audio parameters, muted, hidden bar, dummy encrypted key, chat proof, role, memory, reminder, access, theme, extensions"
    )


def main():
    test_data = Path(".testdata").resolve()
    test_data.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=test_data) as directory:
        root = Path(directory)
        os.environ["VESPER_DATA"] = str(root / "empty")
        sys.path.insert(0, str(ROOT / "engine"))
        upgrade_previous(root / "上一版数据", PREVIOUS)
        if not Path(
            "release", "Vesper-0.7.0-x64", "runtime", "VesperEngine.exe"
        ).exists():
            print("Skipping unavailable legacy releases through 0.7.0")
            return
        upgrade_previous(root / "旧版直升", "0.7.0")
        if not all(
            Path(
                "release", f"Vesper-0.{i}.0-x64", "runtime", "VesperEngine.exe"
            ).exists()
            for i in (4, 5, 6)
        ):
            print(
                "Legacy installers are archived. Previous-version migration is complete."
            )
            return
        migrate_full_access(root / "直接升级")
        print(
            "PASS 0.6 → 0.7: full access, free conversation, high companionship, hidden replies, mic off, extension, encrypted dummy key"
        )
        legacy = root / "从旧版升级"
        original_04 = migrate_04(legacy)
        migrate_06(legacy)
        migrate_07(legacy)
        migrate_08(legacy, actual_profile(legacy))
        assert read_json(legacy / "settings.before-0.5.json") == original_04
        print(
            f"PASS 0.4 → 0.5 → 0.6 → 0.7 → {VERSION}: profile, desktop defaults and hidden bar"
        )
        recent = root / "从上一版升级"
        seed("0.5.0", recent)
        migrate_06(recent)
        migrate_07(recent)
        migrate_08(recent, actual_profile(recent))
        print(
            f"PASS 0.5 → 0.6 → 0.7 → {VERSION}: profile, desktop defaults and hidden bar"
        )


if __name__ == "__main__":
    main()
