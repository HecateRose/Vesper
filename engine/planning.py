"""Cancellable streaming planner. A complete decision can run before EOF.
A command never crosses an observation boundary without a fresh target.
"""

import json
import queue
import threading

from freefall.stream_guard import Delta, StreamGuard
from options import parameters
from voice import post


def one_object(buf):
    clean = buf.lstrip()
    if clean.startswith("\x60\x60\x60"):
        clean = clean.partition("\n")[2].lstrip()
    if not clean.startswith("{"):
        return ""
    try:
        value, end = json.JSONDecoder().raw_decode(clean)
    except (ValueError, RecursionError):
        return ""
    if value and isinstance(value, dict):
        return clean[:end]
    return ""


def read(p, messages, token):
    with post(
        p,
        "/chat/completions",
        json={
            **parameters(p),
            "model": p["model"],
            "messages": messages,
            "stream": p.get("stream", True),
        },
        stream=True,
    ) as response:
        if "text/event-stream" not in response.headers.get("Content-Type", ""):
            return response.json()["choices"][0]["message"]["content"].strip()
        guard = StreamGuard()
        for line in response.iter_lines(chunk_size=64):
            if token.is_set():
                return ""
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                break
            message = json.loads(data)
            for choice in message.get("choices", []):
                if choice.get("index", 0) != 0:
                    continue
                delta = choice.get("delta", {})
                s = delta.get("content") or ""
                if not s:
                    continue
                if "offset" in delta and type(delta["offset"]) is int:
                    s = Delta(s, delta["offset"], int(delta.get("attempt", 0)))
                guard.feed(s)
                if guard.diverged or len(guard.text) > 32768:
                    raise ValueError("模型指令流不一致，已停止。")
                result = one_object(guard.text)
                if result and not guard.missing:
                    return result
        if guard.missing or not one_object(guard.text):
            raise ValueError("模型没有返回完整指令，已停止。")
        return one_object(guard.text)


def chat(provider, messages):
    from voice import chat as plain_chat

    token = provider.get("_revision")
    if token is None:
        return plain_chat(provider, messages)
    if token.is_set():
        return ""
    # Make cancellation independent from a stalled HTTP read. The worker has
    # no action/approval callbacks and can never dispatch stale results.
    q = queue.Queue(1)

    def receive():
        try:
            q.put(read(provider, messages, token))
        except Exception as error:
            q.put(error)

    threading.Thread(target=receive, name="VesperPlanner", daemon=True).start()
    while not token.is_set():
        try:
            response = q.get(timeout=0.045)
            if isinstance(response, BaseException):
                raise response
            return response
        except queue.Empty:
            pass
    return ""
