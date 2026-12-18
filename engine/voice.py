"""Native MiniMax streaming, local speech and compatible cloud services."""

import base64
import io
import json
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
import requests
import sounddevice as sd
import soundfile as sf
import websocket
from core import secret, speech_parts
from duplex import EchoReference, Timing
from options import parameters


def headers(p):
    u = urlsplit(p["url"])
    if (
        u.scheme != "https"
        and not (u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1", "::1"))
    ) or u.username:
        raise ValueError("远端服务必须使用 HTTPS")
    k = secret(p)
    if not k and u.hostname in (
        "api.deepseek.com",
        "api.minimax.cn",
        "api.minimax.io",
        "api.openai.com",
    ):
        raise ValueError("请在供应商设置中填写 " + p["name"] + " 的 API Key")
    return {"Authorization": "Bearer " + k} if k else {}


def post(p, path, **kwargs):
    r = requests.post(
        p["url"].rstrip("/") + path,
        headers=headers(p),
        timeout=(8, int(p.get("timeout") or 55)),
        allow_redirects=False,
        **kwargs,
    )
    if r.status_code != 200:
        raise ValueError(f"{p['name']} 请求失败 · HTTP {r.status_code}")
    return r


def stream_chat(p, messages, token):
    # Normalise SSE and JSON-only compatible servers.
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
    ) as r:
        if "text/event-stream" not in r.headers.get("Content-Type", ""):
            return r.json()["choices"][0]["message"]["content"].strip()
        chunks = []
        for line in r.iter_lines(chunk_size=256):
            if token.is_set():
                return ""
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                break
            item = json.loads(data)
            for choice in item.get("choices", []):
                chunks.append(choice.get("delta", {}).get("content") or "")
        return "".join(chunks).strip()


def chat(p, messages):
    data = post(
        p,
        "/chat/completions",
        json={
            **parameters(p),
            "model": p["model"],
            "messages": messages,
            "stream": False,
        },
    ).json()
    return data["choices"][0]["message"]["content"].strip()


def verify_vision(p):
    """Probe the actual endpoint with a random synthetic image, never a screenshot."""
    import re
    import secrets

    from PIL import Image, ImageDraw

    colors = {
        "red": "#ff0000",
        "blue": "#0000ff",
        "yellow": "#ffff00",
        "green": "#00be00",
        "black": "#000000",
        "white": "#ffffff",
    }
    order = secrets.SystemRandom().sample(list(colors), 5)
    image = Image.new("RGB", (600, 150), "#888888")
    for i, color in enumerate(order):
        ImageDraw.Draw(image).rectangle(
            (i * 120 + 6, 15, i * 120 + 114, 135), fill=colors[color]
        )
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    data = base64.b64encode(buffer.getvalue()).decode()
    prompt = "Name the five colored blocks from left to right. Ignore the gray background. Use five English words separated by commas. Choose from red, blue, yellow, green, black, white. No extra text."
    items = [
        dict(type="text", text=prompt),
        dict(type="image_url", image_url={"url": "data:image/png;base64," + data}),
    ]
    raw = chat(p, [dict(role="user", content=items)])
    if re.findall(r"red|blue|yellow|green|black|white", raw.lower()) != order:
        raise ValueError("未正确识别测试图片，无法选用。请确认模型支持图片输入后重试。")


def obj(raw):
    raw = raw.strip()
    try:
        o = json.loads(raw[raw.index("{") : raw.rindex("}") + 1])
        if isinstance(o, dict):
            return o
    except (ValueError, TypeError):
        pass
    return {}


def wavebytes(arr, sr=16000):
    b = io.BytesIO()
    sf.write(b, arr, sr, format="WAV", subtype="PCM_16")
    return b.getvalue()


class RejectedVoice(ValueError):
    """The voice ID was rejected before text was sent."""


def check(packet):
    meta = packet.get("base_resp") or {}
    if meta.get("status_code", 0) or packet.get("event") == "task_failed":
        raise ValueError(
            "MiniMax 合成失败 · "
            + str(meta.get("status_code", "检查音色和模型"))
            + (
                " · 请刷新音色列表并检查角色专属 Voice ID"
                if "voice" in str(meta.get("status_msg", "")).lower()
                else ""
            )
        )
    return packet


def list_voices(p):
    result = check(post(p, "/v1/get_voice", json={"voice_type": "all"}).json())
    items = {}
    for group in ("system_voice", "voice_cloning", "voice_generation"):
        for item in result.get(group) or []:
            if item.get("voice_id"):
                items[item["voice_id"]] = item.get("voice_name") or item["voice_id"]
    if not items:
        raise ValueError("当前密钥未返回音色列表，可手动输入 Voice ID。")
    return items


def params(p):
    extra = parameters(p)
    options = extra.pop("voice_setting", {})
    if p.get("emotion"):
        options["emotion"] = p["emotion"]
    return dict(
        **extra,
        model=p["model"],
        voice_setting=dict(
            **options,
            voice_id=p["voice"],
            speed=float(p["speed"]),
            vol=float(p["volume"]),
            pitch=int(p["pitch"]),
        ),
        audio_setting=dict(sample_rate=24000, format="pcm", channel=1),
    )


def mini(p, text, cancel):
    # A separate connection per utterance isolates interrupted audio.
    auth = headers(p)
    url = p["url"].rstrip("/").replace("https://", "wss://").replace("http://", "ws://")
    yielded = False
    submitted = False
    try:
        ws = websocket.create_connection(url + "/ws/v1/t2a_v2", header=auth, timeout=7)
        try:

            def read():
                return check(json.loads(ws.recv()))

            if read().get("event") != "connected_success":
                raise ValueError("MiniMax 连接未就绪")
            ws.send(json.dumps(dict(event="task_start", **params(p))))
            try:
                started = read()
            except ValueError as exc:
                if "Voice ID" in str(exc):
                    raise RejectedVoice(str(exc)) from exc
                raise
            if started.get("event") != "task_started":
                raise ValueError("MiniMax 启动失败")
            if cancel.is_set():
                return
            submitted = True
            ws.send(
                json.dumps(dict(event="task_continue", text=text), ensure_ascii=False)
            )
            while not cancel.is_set():
                d = read()
                audio = (d.get("data") or {}).get("audio")
                if audio:
                    yielded = True
                    yield bytes.fromhex(audio)
                if d.get("is_final") or d.get("event") == "task_finished":
                    break
            if not cancel.is_set():
                ws.send('{"event":"task_finish"}')
            if not yielded and not cancel.is_set():
                raise ValueError("MiniMax 未返回音频")
        finally:
            ws.close(timeout=0.2)
    except (OSError, websocket.WebSocketException):
        # Never replay text to a paid endpoint if the server may have accepted it.
        if yielded or cancel.is_set() or submitted:
            raise
        body = dict(**params(p), text=text, stream=False)
        result = check(post(p, "/v1/t2a_v2", json=body).json())
        yield bytes.fromhex(result["data"]["audio"])


class Local:
    def __init__(self):
        self.cache = {}
        self.lock = threading.Lock()
        self.asr_lock = threading.Lock()

    def get(self, p):
        import sherpa_onnx as so

        path = Path(p["url"])
        key = p["kind"]
        with self.lock:
            if key in self.cache and self.cache[key][0] == path:
                return self.cache[key][1]
            if not p["url"] or not (path / "tokens.txt").is_file():
                raise ValueError("请选择包含 tokens.txt 和模型的目录")
            model = next(
                (
                    str(path / n)
                    for n in ("model.int8.onnx", "model.onnx")
                    if (path / n).is_file() and (path / n).stat().st_size > 100000
                ),
                None,
            )
            if not model:
                raise ValueError("缺少 model.onnx 文件")
            if key == "localASR":
                if p.get("language") == "en":
                    m = so.OfflineRecognizer.from_zipformer_ctc(
                        model=model, tokens=str(path / "tokens.txt"), num_threads=3
                    )
                else:
                    m = so.OfflineRecognizer.from_paraformer(
                        paraformer=model,
                        tokens=str(path / "tokens.txt"),
                        num_threads=3,
                        sample_rate=16000,
                        feature_dim=80,
                    )
            else:
                if not (path / "lexicon.txt").is_file():
                    raise ValueError("缺少 lexicon.txt")
                v = so.OfflineTtsVitsModelConfig(
                    model=model,
                    tokens=str(path / "tokens.txt"),
                    lexicon=str(path / "lexicon.txt"),
                )
                cfg = so.OfflineTtsConfig(
                    model=so.OfflineTtsModelConfig(vits=v, num_threads=4)
                )
                if not cfg.validate():
                    raise ValueError("MeloTTS 模型不完整")
                m = so.OfflineTts(cfg)
            self.cache[key] = (path, m)
            return m

    def recognize(self, p, a):
        if p["kind"] != "localASR":
            raise ValueError("仅支持内置本地语音识别")
        model = self.get(p)
        stream = model.create_stream()
        stream.accept_waveform(16000, np.asarray(a, dtype="float32"))
        with self.asr_lock:
            model.decode_stream(stream)
        return stream.result.text.strip()

    def synth(self, p, text):
        if p["kind"] == "localTTS":
            model = self.get(p)
            if not hasattr(model, "generate"):
                raise ValueError("需要语音合成模型")
            a = getattr(model, "generate")(text, sid=0, speed=float(p.get("speed", 1)))
            return np.array(a.samples, dtype="float32"), a.sample_rate
        body = {
            **parameters(p),
            "model": p["model"],
            "input": text,
            "voice": p["voice"],
            "speed": p["speed"],
            "response_format": "wav",
        }
        if p["kind"] == "customTTS":

            def repl(v):
                if isinstance(v, dict):
                    return {k: repl(x) for k, x in v.items()}
                if isinstance(v, list):
                    return list(map(repl, v))
                if isinstance(v, str):
                    return (
                        v.replace("{text}", text)
                        .replace("{voice}", p["voice"])
                        .replace("{model}", p["model"])
                    )
                return v

            r = post(
                p, "", json=repl(json.loads(p.get("template") or '{"text":"{text}"}'))
            )
            b = r.content
            if p.get("field"):
                b = r.json()
                for k in p["field"].split("."):
                    b = b[k]
                b = base64.b64decode(b)
        else:
            b = post(p, "/audio/speech", json=body).content
        return sf.read(io.BytesIO(b), dtype="float32")


class Player:
    def __init__(self, local, emit):
        self.local = local
        self.emit = emit
        self.stop = threading.Event()
        self.echo = EchoReference()
        self.timing: Timing | None = None
        self.lock = threading.RLock()
        self.busy = False

    def interrupt(self):
        with self.lock:
            if self.busy:
                self.echo.tail()
            self.stop.set()
            self.busy = False

    def say(self, p, text):
        with self.lock:
            self.interrupt()
            token = self.stop = threading.Event()
            self.busy = True
            self.echo.start(text)
            threading.Thread(
                target=self.run, args=(p.copy(), text, token), daemon=True
            ).start()

    def mini_segment(self, p, text, cancel):
        try:
            yield from mini(p, text, cancel)
        except RejectedVoice:
            # Only retry task_start rejection. After text submission or a
            # transport error, do not risk replaying paid synthesis.
            fallback = p.pop("_provider_voice", None)
            if not fallback or cancel.is_set():
                raise
            p["voice"] = fallback
            self.emit(
                "notice",
                important=True,
                text="角色音色不可用，本次改用朗读服务的音色。",
            )
            yield from mini(p, text, cancel)

    def run(self, p, text, cancel):
        start = time.monotonic()

        def output(samples, rate):
            if cancel.is_set():
                return
            with sd.OutputStream(
                samplerate=rate,
                channels=1 if samples.ndim == 1 else samples.shape[1],
                dtype="float32",
                latency="low",
            ) as stream:
                for i in range(0, len(samples), rate // 30):
                    if cancel.is_set():
                        stream.abort()
                        break
                    chunk = samples[i : i + rate // 30]
                    if i == 0 and self.timing:
                        self.timing.note("audioMs")
                    self.echo.push(chunk, rate)
                    stream.write(chunk)

        try:
            with self.lock:
                if cancel.is_set():
                    return
                self.emit("voice", playing=True)
            if p["kind"] == "sapi":
                import pythoncom
                import win32com.client

                pythoncom.CoInitialize()
                try:
                    voice = win32com.client.Dispatch("SAPI.SpVoice")
                    lang = {"en": "409", "zh-TW": "404", "zh-CN": "804"}.get(
                        p.get("language")
                    )
                    if lang:
                        voices = voice.GetVoices("Language=" + lang)
                        if voices.Count:
                            voice.Voice = voices.Item(0)
                    voice.Speak(text, 1 | 16)
                    if self.timing:
                        self.timing.note("audioMs")
                    while not voice.WaitUntilDone(40):
                        if cancel.is_set():
                            voice.Speak("", 3)
                            break
                finally:
                    pythoncom.CoUninitialize()
                return
            first = True
            for segment in speech_parts(text, 130):
                if cancel.is_set():
                    break
                if p["kind"] == "minimax":
                    # Producer is decoupled from playback so later fragments can arrive during speech.
                    import queue

                    q = queue.Queue()

                    def produce(seg, out):
                        try:
                            for data in self.mini_segment(p, seg, cancel):
                                out.put(data)
                        except Exception as e:
                            out.put(e)
                        finally:
                            out.put(None)

                    threading.Thread(
                        target=produce, args=(segment, q), daemon=True
                    ).start()
                    with sd.RawOutputStream(
                        samplerate=24000, channels=1, dtype="int16", latency="low"
                    ) as stream:
                        while not cancel.is_set():
                            try:
                                data = q.get(timeout=0.04)
                            except queue.Empty:
                                continue
                            if data is None:
                                break
                            if isinstance(data, Exception):
                                raise data
                            if first:
                                if self.timing:
                                    self.timing.note("audioMs")
                                self.emit(
                                    "latency", ms=int(1000 * (time.monotonic() - start))
                                )
                                first = False
                            for i in range(0, len(data), 1920):
                                if cancel.is_set():
                                    stream.abort()
                                    break
                                chunk = data[i : i + 1920]
                                self.echo.push(
                                    np.frombuffer(chunk, dtype="<i2").astype(np.float32)
                                    / 32768.0,
                                    24000,
                                )
                                stream.write(chunk)
                else:
                    output(*self.local.synth(p, segment))
        except Exception as e:
            if not cancel.is_set():
                self.emit(
                    "error",
                    text=str(e)
                    if isinstance(e, ValueError)
                    else "语音输出失败 · " + type(e).__name__,
                )
        finally:
            with self.lock:
                if self.stop is cancel:
                    self.echo.tail()
                    self.busy = False
                    self.emit("voice", playing=False)
