import json
import math
import re


def parameters(p):
    """Additional provider JSON cannot change the destination, identity or payload."""
    if not 5 <= int(p.get("timeout") or 55) <= 300:
        raise ValueError("请求超时应在 5 至 300 秒之间")
    try:
        data = json.loads(p.get("extra") or "{}", parse_constant=float)
    except (TypeError, ValueError) as exc:
        raise ValueError("高级参数应为 JSON 对象") from exc
    if not isinstance(data, dict):
        raise ValueError("高级参数应为 JSON 对象")
    blocked = {
        "messages",
        "model",
        "stream",
        "input",
        "text",
        "voice",
        "voice_id",
        "audio_setting",
        "response_format",
        "event",
        "url",
        "tools",
        "tool_choice",
        "headers",
        "api_key",
        "authorization",
        "key",
        "token",
        "store",
        "callback",
        "webhook",
        "base_url",
    }

    def check(o):
        if isinstance(o, float) and not math.isfinite(o):
            raise ValueError("高级参数应为 JSON 对象")
        if isinstance(o, list):
            for v in o:
                check(v)
        if isinstance(o, dict):
            for k, v in o.items():
                if k.lower() in blocked or re.search(
                    "password|secret|api.?key|webhook|callback", k, re.I
                ):
                    raise ValueError("请移除与内置字段冲突的参数：" + k[:45])
                check(v)

    check(data)
    if "voice_setting" in data:
        opt = data["voice_setting"]
        if not isinstance(opt, dict) or set(opt) & {"vol", "speed", "pitch"}:
            raise ValueError("请使用语速、音量和音调控件")
    if p.get("kind") == "chat":
        for k, lo, hi in [
            ("temperature", 0, 2),
            ("top_p", 0, 1),
            ("max_tokens", 1, 2000000),
            ("frequency_penalty", -2, 2),
            ("presence_penalty", -2, 2),
        ]:
            if p.get(k) not in ("", None):
                n = float(p[k])
                if not lo <= n <= hi or (k == "max_tokens" and not n.is_integer()):
                    raise ValueError(f"{k} 应在 {lo} 至 {hi} 之间")
                data[k] = int(n) if k == "max_tokens" else n
    return data
