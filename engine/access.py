"""Vesper-local grant rules. Other apps retain their own permissions."""

TASK = frozenset({"preferences", "desktop_step", "discover", "steer"})
FULL = TASK | {"desktop", "screen_once", "tool", "codex"}


def permits(cfg, capability, *, external=False):
    if external:
        return False
    level = cfg.get("accessLevel")
    return (level == "full" and capability in FULL) or (
        level == "task" and capability in TASK
    )


def review(app, capability, title, text, *, external=False):
    if not permits(app.store.cfg, capability, external=external):
        return app.approve(title, text)
    return ""


def confirm_full(app):
    lang = app.store.cfg["language"]
    if lang == "en":
        return app.approve(
            "Enable full access?",
            "Vesper can send one-time screenshots to the chat provider, click, type, change preferences, run enabled MCP tools and delegate Codex tasks without asking again. Speech, media or model mistakes could expose private content or change files. Your choice persists. Double-press Esc to stop. External requests and ongoing sharing require separate consent.",
        )
    return app.approve(
        "启用完全访问？",
        "Vesper 将直接截取并发送单次窗口或全屏画面，点击、输入、修改偏好、使用已启用的 MCP 工具和派发 Codex 任务。误识别人声、媒体或模型判断失误可能泄露隐私或修改文件。重启后仍生效。双击 Esc 可紧急停止。持续共享和外部请求仍需单独授权。",
    )
