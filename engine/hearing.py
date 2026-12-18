"""Push to talk and opt-in hands-free capture. Idle wake detection is always local."""

import collections
import ctypes
import queue
import re
import threading
import time

import numpy as np
import sounddevice as sd
from duplex import Partial


def builtin(language="zh-CN"):
    import sys
    from pathlib import Path

    path = (
        Path(sys.executable).parent / "asr"
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parents[1] / ".cache" / "asr"
    )
    if language == "en":
        path = path.with_name("asr-en")
    if not (path / "tokens.txt").exists() or not (path / "model.int8.onnx").exists():
        raise ValueError("内置语音组件不完整，请重新解压或安装。")
    return dict(kind="localASR", url=str(path), language=language)


def key(v):
    return bool(ctypes.windll.user32.GetAsyncKeyState(v) & 0x8000)


def simplify(s):
    return (
        re.sub(r"[^\w]", "", s)
        .lower()
        .replace("大肥魚", "大肥鱼")
        .replace("大飞鱼", "大肥鱼")
        .replace("大肥于", "大肥鱼")
        .replace("星期伍", "星期五")
        .replace("小京", "小鲸")
        .replace("小金", "小鲸")
        .replace("小精", "小鲸")
    )


def wake_address(text, word):
    if not word:
        return False
    line = simplify(text)
    m = re.match(r"^(?:嗨|嘿|喂|你好|哈喽|hi|hello|hey)?" + re.escape(word), line)
    if not m:
        return False
    tail = line[m.end() :]
    if word in ("星期五", "friday") and re.match(
        r"^(?:上午|中午|下午|晚上|早上|早晨|那天|的|之前|以后|之后|见|morning|afternoon|evening|night|is|was|we)",
        tail,
    ):
        return False
    return True


def inputs():
    devices = sd.query_devices()
    default = sd.default.device[0]
    result = []
    for i, d in enumerate(devices):
        if not d["max_input_channels"]:
            continue
        host = sd.query_hostapis(d["hostapi"])["name"]
        if host not in ("Windows WASAPI", "MME") and i != default:
            continue
        if i == 0 and default != 0:
            continue
        name = d["name"]
        key = host + "|" + name
        if any(x["id"] == key for x in result):
            key += str(i)
        result.append(
            dict(
                id=key,
                index=i,
                name=name,
                host=host,
                rate=int(d["default_samplerate"]),
                default=i == default,
            )
        )
    return sorted(
        result, key=lambda x: (not x["default"], x["host"] != "Windows WASAPI")
    )


def source(device):
    choices = inputs()
    match = next(
        (x for x in choices if (x["id"] == device if device else x["default"])), None
    )
    if not match:
        raise ValueError("找不到所选麦克风，请在语音页重新选择。")
    return match


def samples(a):
    # Exactly 40 ms per block. Native rates avoid unsupported 16 kHz capture.
    a = np.asarray(a, dtype=np.float32).ravel()
    if len(a) != 640:
        a = np.interp(np.arange(640) * len(a) / 640, np.arange(len(a)), a).astype(
            np.float32
        )
    return a - a.mean()


def normalize(a):
    peak = float(np.max(np.abs(a)))
    return np.clip(a * min(35, 0.8 / max(peak, 0.001)), -1, 1).astype(np.float32)


class Hearing:
    def __init__(self, app):
        self.app = app
        self.testing = False
        self.test_device = ""
        self.dictating = ""
        self.speaking = False
        self.listen = False
        self.talk = False
        self.armed = 0
        self.last = 0
        self.pending = queue.Queue(2)
        self.gen = 0
        self.partial = Partial(self)
        for f in [self.keys, self.audio, self.decode, self.partial.run]:
            threading.Thread(target=f, daemon=True).start()

    @property
    def mid_utterance(self):
        # Keep the window task waiting across the hand-off from VAD to ASR to dispatch.
        return self.speaking or self.talk or bool(self.pending.unfinished_tasks)

    def keys(self):
        held = esc = False
        last = -1
        while True:
            time.sleep(0.025)
            now = time.monotonic()
            k = key(119)
            if self.app.store.cfg.get("hotkey") == "F8" and held != k:
                self.push(k)
            held = k
            e = key(27)
            if e and not esc:
                if now - last < 0.8:
                    self.app.stop()
                    last = -1
                else:
                    last = now
            esc = e

    def dictate(self, question, on):
        if on:
            if self.talk or self.testing or self.dictating:
                raise ValueError("请先结束当前录音")
            self.gen += 1
            self.dictating = question
            self.push(True)
            self.app.emit("dictation", id=question, status="recording")
        elif self.dictating == question:
            self.talk = False
            self.app.emit("dictation", id=question, status="processing")

    def finish_draft(self, question, text=""):
        if self.dictating == question:
            self.dictating = ""
            self.talk = False
            self.app.emit("dictation", id=question, status="done", text=text)

    def push(self, on):
        if on:
            if not self.listen:
                self.warm_model()
            if self.testing:
                self.toggle(False)
            self.app.player.interrupt()
            self.app.emit("voice", playing=False)
        self.talk = on

    def probe(self, device):
        self.toggle(False)
        self.test_device = device
        self.testing = True
        self.app.emit(
            "probe", active=True, text="请说一句话，5 秒后在这里显示识别结果。"
        )

    def reset_stream(self):
        """Never bridge audio or recognition work across a sharing boundary."""
        if self.testing or self.dictating:
            return
        self.gen += 1
        if hasattr(self, "partial"):
            self.partial.finish()

    def warm_model(self):
        """Overlap local recognizer startup with listening, without recording."""
        if not hasattr(self.app.local, "get"):
            return
        language = self.app.store.cfg["language"]

        def load():
            try:
                self.app.local.get(builtin(language))
            except Exception:
                # Let the normal recognizer report a missing model on its next use.
                return

        threading.Thread(target=load, daemon=True, name="VesperASRWarm").start()

    def toggle(self, on):
        if self.dictating:
            self.finish_draft(self.dictating)
        if self.testing:
            self.app.emit("probe", active=False, text="试说已停止")
        self.testing = False
        self.gen += 1
        self.listen = on
        if on:
            self.warm_model()
        if hasattr(self, "partial"):
            if self.partial.last_text:
                self.app.emit("partial", text="")
            self.partial.reset()
        if not on and getattr(self.app, "live_session", None):
            self.app.live_session.close()
        self.armed = 0
        if not on:
            self.talk = False
        self.app.emit("mic", on=on)

    def audio(self):
        while True:
            if self.dictating and not self.talk:
                self.finish_draft(self.dictating)
            if not (self.listen or self.talk or self.testing):
                time.sleep(0.04)
                continue
            gen = self.gen
            try:
                builtin(self.app.store.cfg["language"])
                pre = collections.deque(maxlen=7)
                live_turn = None
                frames = []
                silent = voiced = 0
                pushed = False
                noise = 0.00032
                levels = collections.deque(maxlen=75)
                probe = self.testing
                draft = self.dictating
                if gen != self.gen:
                    continue
                device = source(
                    self.test_device
                    if probe
                    else self.app.store.cfg.get("inputDevice", "")
                )
                rate = device["rate"]
                size = round(rate * 0.04)
                quiet_blocks = 0
                with sd.InputStream(
                    device=device["index"],
                    samplerate=rate,
                    channels=1,
                    dtype="float32",
                    blocksize=size,
                ) as stream:
                    if gen != self.gen:
                        continue
                    self.app.emit("capture", on=True, device=device["name"])
                    while gen == self.gen:
                        a = samples(stream.read(size)[0][:, 0])
                        if gen != self.gen:
                            break
                        player = self.app.player
                        echo = False
                        if not (probe or draft) and getattr(player, "echo", None):
                            a, echo = player.echo.filter(a)
                        level = float(np.sqrt(np.mean(a * a)))
                        if time.monotonic() - self.last > 0.075:
                            self.app.emit("level", value=min(1, level * 65))
                            self.last = time.monotonic()
                        if draft:
                            if self.talk and len(frames) < 375:
                                frames.append(a)
                                continue
                            self.talk = False
                            if (
                                len(frames) >= 3
                                and not self.pending.full()
                                and gen == self.gen
                            ):
                                self.pending.put_nowait(
                                    (np.concatenate(frames), gen, False, False, draft)
                                )
                            else:
                                self.finish_draft(draft)
                            # No free-mode audio until this local draft has completed.
                            while self.dictating == draft and gen == self.gen:
                                time.sleep(0.04)
                            break
                        if probe:
                            frames.append(a)
                            if len(frames) >= 125:
                                if gen == self.gen:
                                    self.testing = False
                                    self.pending.put_nowait(
                                        (np.concatenate(frames), gen, False, True)
                                    )
                                break
                            continue
                        quiet_blocks = quiet_blocks + 1 if level < 0.0006 else 0
                        if quiet_blocks == 100:
                            self.app.emit(
                                "notice",
                                important=True,
                                text="麦克风几乎没有声音，请检查静音或在语音页切换设备。",
                            )
                        threshold = max(
                            0.0012,
                            noise * 2.5,
                            (0.006 if echo else 0.01) if player.busy else 0,
                        )
                        if not self.app.player.busy and not self.talk:
                            levels.append(level)
                            if len(levels) >= 25 and len(levels) % 5 == 0:
                                noise = min(0.02, sorted(levels)[len(levels) // 8])
                        speech = level > threshold
                        if not frames and not speech:
                            noise = min(0.02, noise * 0.98 + level * 0.02)
                        self.speaking = self.talk or speech or bool(frames)
                        if self.talk:
                            pushed = True
                        if self.talk or speech:
                            if not frames:
                                if (
                                    self.listen
                                    and not self.talk
                                    and not getattr(self.app, "approvals", {})
                                    and getattr(self.app, "live_session", None)
                                ):
                                    live_turn = self.app.live_session.current
                                    if live_turn:
                                        for chunk in pre:
                                            live_turn.add(chunk)
                                frames.extend(pre)
                                pre.clear()
                            voiced += 1
                            silent = 0
                            # A loud noise, echo or unaddressed conversation is
                            # not a request to stop. Push, stop commands and
                            # accepted speech turns interrupt in their own paths.
                        else:
                            silent += 1
                        if frames or voiced:
                            frames.append(a)
                            if (
                                live_turn
                                and not pushed
                                and not getattr(self.app, "approvals", {})
                            ):
                                live_turn.add(a)
                            elif live_turn:
                                live_turn.push({"type": "input_audio_buffer.clear"})
                                live_turn = None
                        else:
                            if getattr(self.app, "approvals", {}):
                                pre.clear()
                            else:
                                pre.append(a)
                        if frames:
                            self.partial.feed(
                                frames, gen, voiced, silent, level, noise, pushed
                            )
                        if frames and (
                            len(frames) > 600
                            or not self.talk
                            and (pushed or not self.listen or self.partial.ends(silent))
                        ):
                            timing = self.partial.finish()
                            if live_turn:
                                live_turn.push(
                                    {
                                        "type": "input_audio_buffer.commit"
                                        if voiced >= 3
                                        and not pushed
                                        and gen == self.gen
                                        else "input_audio_buffer.clear"
                                    }
                                )
                                live_turn = None
                            if voiced >= 3 and gen == self.gen:
                                if not self.pending.full():
                                    self.pending.put(
                                        (
                                            np.concatenate(frames),
                                            gen,
                                            self.listen and not pushed,
                                            False,
                                            timing,
                                        )
                                    )
                                else:
                                    self.app.emit(
                                        "error", text="识别还没跟上，请等一下。"
                                    )
                            frames = []
                            voiced = silent = 0
                            pushed = False
                        if not self.listen and not self.talk:
                            break
            except Exception as e:
                if gen != self.gen:
                    continue
                self.toggle(False)
                self.app.emit(
                    "error",
                    text=str(e)
                    if isinstance(e, ValueError)
                    else "麦克风不可用，请检查 Windows 麦克风权限及设备。",
                )
            finally:
                self.speaking = False
                self.app.emit("capture", on=False)

    def decode(self):
        while True:
            a, gen, hands, probe, *draft = self.pending.get()
            try:
                if gen != self.gen:
                    continue
                cfg = self.app.store.cfg
                wake = hands and cfg["mode"] == "wake" and time.monotonic() > self.armed
                p = builtin(cfg["language"])
                meta = draft.pop() if draft and isinstance(draft[-1], dict) else {}
                text = meta.get("early") or (
                    self.app.local.recognize(p, normalize(a))
                    if np.max(np.abs(a)) > 0.0004
                    else ""
                )
                if gen != self.gen:
                    continue
                if draft:
                    self.finish_draft(draft[0], text)
                    continue
                if probe:
                    self.app.emit(
                        "probe",
                        active=False,
                        text=text or "未识别到人声，请检查电平、麦克风和系统权限。",
                    )
                    continue
                if not text:
                    if not hands:
                        self.app.emit(
                            "notice",
                            important=True,
                            text="未识别到人声，请检查电平、麦克风和系统权限。",
                        )
                    continue
                player = self.app.player
                if (
                    hands
                    and getattr(player, "echo", None)
                    and player.echo.repeats(text, player.busy)
                ):
                    continue
                if wake:
                    word = simplify(
                        cfg["wake"] or self.app.store.role().get("wake") or "Vesper"
                    )
                    if cfg["language"] == "en":
                        word = {"星期五": "friday", "大肥鱼": "whale"}.get(word, word)
                    if not wake_address(text, word):
                        continue
                    match = re.search(r"\W*".join(map(re.escape, word)), text, re.I)
                    text = (
                        text[match.end() :].lstrip(" ,，。")
                        if match
                        else simplify(text).split(word, 1)[-1]
                    )
                self.armed = time.monotonic() + 25
                if text:
                    if getattr(self.app, "timing", None):
                        self.app.timing.begin(meta.get("_end", 0.0))
                        self.app.timing.note("asrMs")
                    self.app.dispatch(
                        {
                            "op": "ask",
                            "text": text,
                            "origin": "mic" if hands else "push",
                            "generation": gen,
                        }
                    )
                else:
                    self.app.reply("嗯，我在。")
            except Exception as e:
                if gen != self.gen:
                    continue
                self.toggle(False)
                if probe:
                    self.app.emit(
                        "probe", active=False, text="识别失败，请检查语言和模型。"
                    )
                self.app.error(e)
            finally:
                self.pending.task_done()
