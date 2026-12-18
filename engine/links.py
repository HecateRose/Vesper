"""MCP transports, local named pipe and Codex app-server bridge."""

import asyncio
import hashlib
import json
import os
import shutil
import subprocess
import threading
from contextlib import AsyncExitStack
from multiprocessing import AuthenticationError
from multiprocessing.connection import Client, Listener
from pathlib import Path

from core import ROOT, atomic, protect, secret, uid
from localization import local


def thread(fn, *args):
    threading.Thread(target=fn, args=args, daemon=True).start()


def endpoint():
    return r"\\.\pipe\Vesper-" + hashlib.sha256(str(ROOT).encode()).hexdigest()[:20]


def listen(app):
    token = uid() + uid()
    with Listener(endpoint(), family="AF_PIPE", authkey=token.encode()) as listener:
        atomic(ROOT / "ipc.json", {"vault": protect(token)})

        def handle(conn):
            with conn:
                try:
                    d = json.loads(conn.recv_bytes(65536))
                    res = app.external(d["name"], d["args"])
                except Exception as e:
                    res = {
                        "error": str(e)
                        if isinstance(e, ValueError)
                        else type(e).__name__
                    }
                try:
                    conn.send_bytes(json.dumps(res, ensure_ascii=False).encode())
                except OSError:
                    pass

        while True:
            try:
                thread(handle, listener.accept())
            except (OSError, EOFError, AuthenticationError):
                pass


def relay(name, **args):
    token = secret(json.loads((ROOT / "ipc.json").read_text("utf8")))
    with Client(endpoint(), family="AF_PIPE", authkey=token.encode()) as c:
        c.send_bytes(json.dumps(dict(name=name, args=args)).encode())
        if not c.poll(180):
            raise ValueError("Vesper 响应超时")
        return json.loads(c.recv_bytes())


def mcp_server():
    from mcp.server.fastmcp import FastMCP

    m = FastMCP("Vesper")

    @m.tool()
    def assistant_speak(text: str) -> dict:
        """Offer a brief message for spoken playback with local approval."""
        return relay("speak", text=text)

    @m.tool()
    def assistant_notify(text: str) -> dict:
        """Display a notification in Vesper."""
        return relay("notify", text=text)

    @m.tool()
    def assistant_ask(question: str, choices: list[str] | None = None) -> dict:
        """Ask a human a question in Vesper. Optional choices are editable suggestions."""
        return relay("ask", text=question, choices=choices)

    @m.tool()
    def screen_observe(window: int, question: str) -> dict:
        """Ask for a description of an approved HWND."""
        return relay("desktop", window=window, text=question, mode="observe")

    @m.tool()
    def screen_annotate(window: int, instruction: str) -> dict:
        """Guide a human on an approved HWND."""
        return relay("desktop", window=window, text=instruction, mode="guide")

    @m.tool()
    def desktop_task(window: int, instruction: str) -> dict:
        """Submit a bounded desktop task. Each action requires local approval."""
        return relay("desktop", window=window, text=instruction, mode="drive")

    @m.tool()
    def task_status(task_id: str) -> dict:
        """Get the status of a previously submitted Vesper task."""
        return relay("status", id=task_id)

    @m.tool()
    def task_cancel(task_id: str) -> dict:
        """Request cancellation of a Vesper task."""
        return relay("cancel", id=task_id)

    m.run(transport="stdio")


async def mcp_call(p, name="", args=None):
    import httpx
    import mcp
    from mcp.client.stdio import stdio_client
    from mcp.client.streamable_http import streamable_http_client

    async with asyncio.timeout(90), AsyncExitStack() as stack:
        if p.get("transport") == "http":
            from voice import headers

            h = await stack.enter_async_context(
                httpx.AsyncClient(headers=headers(p), timeout=70)
            )
            stream = streamable_http_client(p["url"], http_client=h)
        else:
            params = mcp.StdioServerParameters(
                command=p["url"],
                args=json.loads(p.get("args") or "[]"),
                cwd=p.get("cwd") or None,
                env={"VESPER_SERVICE_KEY": secret(p)} if p.get("vault") else None,
            )
            stream = stdio_client(params)
        r, w, *_ = await stack.enter_async_context(stream)
        ses = await stack.enter_async_context(mcp.ClientSession(r, w))
        await ses.initialize()
        tools = (await ses.list_tools()).tools
        if not name:
            return [
                dict(name=t.name, description=t.description, schema=t.inputSchema)
                for t in tools
            ]
        if name not in [t.name for t in tools]:
            raise ValueError("没有该工具")
        result = await ses.call_tool(name, args or {})
        return dict(
            error=result.isError,
            text="\n".join(t.text for t in result.content if t.type == "text")[:20000],
        )


class Codex:
    def __init__(self, app):
        self.app = app
        self.proc = None
        self.id = 0
        self.callbacks = {}
        self.tid = None
        self.turn = None
        self.cwd = ""
        self._running = False
        self.lock = threading.RLock()
        self.last = ""
        self.cancelled = False

    @property
    def running(self):
        return self._running

    @running.setter
    def running(self, on):
        if self._running != on:
            self._running = on
            if not on and hasattr(self.app, "close_codex_prompts"):
                self.app.close_codex_prompts()
            self.app.emit("task", kind="codex", active=on)

    def write(self, d):
        with self.lock:
            if self.proc is None or self.proc.stdin is None:
                raise ValueError("Codex 已断开")
            self.proc.stdin.write(json.dumps(d, ensure_ascii=False) + "\n")
            self.proc.stdin.flush()

    def rpc(self, method, params, cb):
        self.id += 1
        self.callbacks[self.id] = cb
        self.write(dict(id=self.id, method=method, params=params))

    def launch(self, work):
        exe = shutil.which("codex.exe") or shutil.which("codex")
        if not exe:
            raise ValueError("未找到 Codex CLI")
        env = os.environ.copy()
        env["NO_PROXY"] = ",".join(
            filter(None, [env.get("NO_PROXY"), "localhost,127.0.0.1,::1"])
        )
        proc = subprocess.Popen(
            [exe, "app-server", "--listen", "stdio://"],
            cwd=work,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf8",
            creationflags=0x08000000,
        )
        self.proc = proc
        self.cwd = work
        self.tid = self.turn = None
        self.callbacks = {}
        thread(self.receive, proc)

    def request(self, text):
        work = self.app.store.cfg["workspace"]
        if not work or not Path(work).is_dir():
            raise ValueError("请先选择 Codex 工作目录")
        from access import review

        review(
            self.app,
            "steer" if self.turn else "codex",
            "授权 Codex 开发任务",
            work
            + "\n"
            + text
            + "\n"
            + local(
                "允许 Codex 在此工作区内编辑文件。额外权限将另行询问。",
                self.app.store.cfg["language"],
            ),
        )
        if self.running and self.cwd != work:
            raise ValueError("请先结束旧工作区的任务")
        if self.turn:
            self.rpc(
                "turn/steer",
                dict(
                    threadId=self.tid,
                    expectedTurnId=self.turn,
                    input=[dict(type="text", text=text)],
                ),
                lambda r: self.app.progress("已追加要求。"),
            )
            return
        if self.running:
            raise ValueError("正在连接 Codex，请稍后再试")
        self.cancelled = False
        self.running = True
        self.last = ""

        def start(r):
            self.tid = r["thread"]["id"]
            atomic(self.app.store.root / "thread.json", dict(cwd=work, thread=self.tid))
            if self.cancelled:
                self.running = False
                return
            self.rpc(
                "turn/start",
                dict(threadId=self.tid, input=[dict(type="text", text=text)]),
                active,
            )

        def active(r):
            self.turn = r["turn"]["id"]
            if self.cancelled:
                self.cancel()
            else:
                self.app.reply("Codex 开始处理了。", kind="progress")

        def initialized(r):
            self.write(dict(method="initialized"))
            old = self.app.store.root / "thread.json"
            cfg = dict(cwd=work, approvalPolicy="on-request", sandbox="workspace-write")
            if (
                old.exists()
                and (prev := json.loads(old.read_text("utf8")))["cwd"] == work
            ):
                self.rpc("thread/resume", dict(**cfg, threadId=prev["thread"]), start)
            else:
                self.rpc("thread/start", cfg, start)

        try:
            if not self.proc or self.proc.poll() != None or work != self.cwd:
                if self.proc and self.proc.poll() == None:
                    self.proc.terminate()
                self.launch(work)
                self.rpc(
                    "initialize",
                    dict(
                        clientInfo=dict(name="vesper", title="Vesper", version="0.8.1"),
                        capabilities={"experimentalApi": True},
                    ),
                    initialized,
                )
            elif self.tid:
                start({"thread": {"id": self.tid}})
            else:
                raise ValueError("请重新连接 Codex")
        except Exception:
            self.running = False
            raise

    def cancel(self):
        if not self.running:
            return
        self.cancelled = True
        if hasattr(self.app, "close_codex_prompts"):
            self.app.close_codex_prompts()
        if self.turn:
            self.rpc(
                "turn/interrupt",
                dict(threadId=self.tid, turnId=self.turn),
                lambda r: None,
            )

    def approval(self, d):
        method = d["method"]
        p = d.get("params", {})
        response = {"decision": "decline"}
        try:
            if method == "item/tool/requestUserInput":
                # Cancellation must still be a ToolRequestUserInputResponse.
                response = {"answers": {}}
                questions = p["questions"]
                for index, q in enumerate(questions, 1):
                    if q.get("isSecret"):
                        self.app.emit(
                            "notice", important=True, text="请在原应用中处理私密输入。"
                        )
                        continue
                    label = f"{index}/{len(questions)} · " if len(questions) > 1 else ""
                    answer = self.app.approve(
                        "Codex 提问",
                        label + q["question"],
                        True,
                        options=q.get("options"),
                        codex=True,
                    )
                    response["answers"][q["id"]] = {"answers": [answer]}
            elif method in (
                "item/commandExecution/requestApproval",
                "item/fileChange/requestApproval",
            ):
                en = self.app.store.cfg["language"] == "en"
                is_edit = method == "item/fileChange/requestApproval"
                activity = (
                    ("Edit files" if en else "修改文件")
                    if is_edit
                    else ("Run command" if en else "执行命令")
                )
                detail = [activity + " · " + str(p.get("cwd") or self.cwd)]
                if p.get("reason"):
                    detail.append(str(p["reason"]))
                if p.get("command"):
                    detail.append(str(p["command"]))
                if p.get("grantRoot"):
                    detail.append(
                        ("Requested folder" if en else "申请写入目录")
                        + " · "
                        + str(p["grantRoot"])
                    )
                if p.get("networkApprovalContext"):
                    detail.append(
                        json.dumps(p["networkApprovalContext"], ensure_ascii=False)
                    )
                if len(detail) == 1:
                    detail.append(json.dumps(p, ensure_ascii=False))
                self.app.approve("Codex 请求授权", "\n".join(detail), codex=True)
                response = {"decision": "accept"}
            else:
                self.write(
                    {
                        "id": d["id"],
                        "error": {"code": -32601, "message": "Unsupported request"},
                    }
                )
                return
        except ValueError:
            pass
        self.write(dict(id=d["id"], result=response))

    def receive(self, proc):
        try:
            for line in proc.stdout:
                if proc != self.proc:
                    break
                d = json.loads(line)
                method = d.get("method", "")
                p = d.get("params", {})
                if (
                    "id" not in d
                    and method.startswith(("turn/", "item/"))
                    and (not self.tid or p.get("threadId") != self.tid)
                ):
                    continue
                if (
                    "id" not in d
                    and method.startswith(("turn/", "item/"))
                    and (p.get("turnId") or p.get("turn", {}).get("id")) != self.turn
                ):
                    continue
                if "id" in d:
                    if method:
                        thread(self.approval, d)
                        continue
                    cb = self.callbacks.pop(d["id"], None)
                    if "error" in d:
                        self.running = False
                        self.app.emit(
                            "error",
                            text="Codex · "
                            + d["error"].get("message", "请求失败")[:250],
                        )
                        continue
                    if cb:
                        cb(d.get("result", {}))
                elif method == "item/completed":
                    item = p["item"]
                    if item["type"] == "agentMessage":
                        self.last = item.get("text", "")
                    if item["type"] in ("commandExecution", "fileChange"):
                        self.app.emit("progress", text="Codex 正在处理命令或文件…")
                elif method == "turn/completed":
                    status = p["turn"]["status"]
                    if self.last and status == "completed":
                        from core import brief

                        self.app.store.episode(brief(self.last, "summary"))
                    self.app.reply(
                        self.last
                        if status == "completed" and self.last
                        else {
                            "interrupted": "Codex 任务已取消。",
                            "failed": "Codex 任务失败了。",
                        }.get(status, "Codex 已结束本轮。"),
                        kind="summary",
                    )
                    self.running = False
                    self.turn = None
        except Exception as e:
            self.app.error(e)
        finally:
            if self.proc == proc:
                if self.running:
                    self.app.emit("error", text="Codex 已断开，请检查 CLI 和登录状态。")
                self.running = False
                self.turn = None
                self.proc = None
