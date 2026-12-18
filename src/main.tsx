import { VoicePicker, Advanced, Fold, Share } from "./Controls";
import { tr, setLanguage } from "./i18n";
import { useMic } from "./useMic";
import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { getCurrentWindow } from "@tauri-apps/api/window";
import { Decision } from "./Decision";
import { Float } from "./Float";
import { SessionLine, LiveControls, Timing } from "./Session";
import { Signal } from "./Signal";
import { Manual, Setup } from "./Manual";
import {
  Bell,
  BookOpen,
  Minus,
  Maximize2,
  PanelTop,
  ArrowUpRight,
  Command,
  Headphones,
  CheckCircle2,
} from "lucide-react";
import {
  LockKeyhole,
  AudioLines,
  Mic,
  MicOff,
  SlidersHorizontal,
  Layers3,
  Volume2,
  VolumeX,
  Orbit,
  Brain,
  Monitor,
  Blocks,
  Code2,
  Settings,
  Plus,
  Check,
  ChevronRight,
  Play,
  FolderOpen,
  Square,
  Ellipsis,
  Keyboard,
  ArrowUp,
  Trash2,
  Copy,
  ChevronDown,
  Upload,
  Download,
  RotateCcw,
  Search,
  X,
  ShieldCheck,
  GripVertical,
  Radio,
  MessageCircle,
  ArrowRight,
  Activity,
} from "lucide-react";
import "./style.css";
const native = "__TAURI_INTERNALS__" in window,
  bar = location.search.includes("bar");
// The native shell exposes only the three saved presentation settings,
// before React's first frame and before the local voice engine is ready.
const startup = (
  window as Window & {
    __VESPER_APPEARANCE__?: {
      theme: string;
      accent: string;
      language: string;
    };
  }
).__VESPER_APPEARANCE__ ?? {
  theme: "light",
  accent: "blue",
  language: "zh-CN",
};
setLanguage(startup.language);
const id = () => crypto.randomUUID();
function send(op: string, d: any = {}) {
  const msg = { op, ...d };
  if (native)
    return invoke("send", { msg }).catch((e) =>
      window.dispatchEvent(
        new CustomEvent("local", {
          detail: { event: "error", text: String(e) },
        }),
      ),
    );
  window.dispatchEvent(new CustomEvent("preview", { detail: msg }));
  return Promise.resolve();
}
function Wordmark() {
  return (
    <div className="wordmark">
      <svg viewBox="0 0 36 31" aria-hidden="true">
        <path fill="currentColor" d="M0 2H10L18 18L26 2H36L21.8 29H14.2Z" />
        <path fill="var(--panel)" opacity=".23" d="M18 18L26 2H36L21.8 29Z" />
      </svg>
      Vesper
    </div>
  );
}
function Wave({ active = false, large = false }) {
  return (
    <div
      className={"wave " + (active ? "pulse " : "") + (large ? "large" : "")}
    >
      {Array.from({ length: large ? 86 : 7 }, (_, i) => {
        const f = i / 86,
          h = large
            ? Math.abs(Math.sin(i * 0.49) * Math.cos(i * 0.175)) *
                Math.sin(f * 3.14) *
                75 +
              4
            : [10, 16, 24, 12, 20, 13, 8][i];
        return (
          <i key={i} style={{ height: h, animationDelay: -i * 0.117 + "s" }} />
        );
      })}
    </div>
  );
}
function Field({
  label,
  value,
  set,
  options,
  type = "text",
  hint = "",
  placeholder = "",
  wide = false,
  children,
}: any) {
  return (
    <label className={"field " + (wide ? "wide" : "")}>
      <span>{label}</span>
      {children ||
        (options ? (
          <select value={value ?? ""} onChange={(e) => set(e.target.value)}>
            {Object.entries(options).map(([k, v]) => (
              <option key={k} value={k}>
                {String(v)}
              </option>
            ))}
          </select>
        ) : type == "area" ? (
          <textarea
            placeholder={placeholder}
            value={value ?? ""}
            onChange={(e) => set(e.target.value)}
          />
        ) : (
          <input
            placeholder={placeholder}
            type={type}
            step={type == "number" ? "any" : undefined}
            value={value ?? ""}
            onChange={(e) =>
              set(type == "number" ? Number(e.target.value) : e.target.value)
            }
          />
        ))}
      {hint && <small>{hint}</small>}
    </label>
  );
}
function Toggle({ label, value, set, hint }: any) {
  return (
    <div className="line">
      <div>
        {label}
        <small>{hint}</small>
      </div>
      <button
        role="switch"
        aria-label={label}
        aria-checked={!!value}
        onClick={() => set(!value)}
        className={"switch " + (value ? "on" : "")}
      >
        <i />
      </button>
    </div>
  );
}
function App() {
  const [cfg, setCfg] = useState<any>(),
    [page, setPage] = useState(0),
    [dirty, setDirty] = useState(false),
    [savedLevel, setSavedLevel] = useState("ask"),
    [text, setText] = useState(""),
    [info, setInfo] = useState(tr("正在连接本地服务…")),
    [root, setRoot] = useState(""),
    [voice, setVoice] = useState(false),
    [mic, setMic] = useState(false),
    [capture, setCapture] = useState(false),
    [notice, setNotice] = useState(""),
    [alert, setAlert] = useState<any[]>([]),
    [kind, setKind] = useState(""),
    [reminders, setReminders] = useState<any[]>([]),
    [steering, setSteering] = useState<any>(null),
    [mark, setMark] = useState(false),
    [partial, setPartial] = useState(""),
    [receipt, setReceipt] = useState<any>(null),
    [live, setLive] = useState<any>(null),
    [sharing, setSharing] = useState<any>(null),
    [metrics, setMetrics] = useState<any>(null),
    [carePause, setCarePause] = useState(0),
    [messages, setMessages] = useState<any[]>([]),
    [facts, setFacts] = useState<any[]>([]),
    [tab, setTab] = useState("chat"),
    [edit, setEdit] = useState(""),
    [wins, setWins] = useState<any[]>([]),
    [watch, setWatch] = useState(""),
    [target, setTarget] = useState(""),
    [devices, setDevices] = useState<any[]>([]),
    [probe, setProbe] = useState({ active: false, text: "" }),
    [voices, setVoices] = useState<any>({}),
    [deviceName, setDeviceName] = useState(""),
    [win, setWin] = useState("auto"),
    [mode, setMode] = useState("auto"),
    [extra, setExtra] = useState(""),
    [tools, setTools] = useState<any>({}),
    [sel, setSel] = useState(""),
    [args, setArgs] = useState("{}"),
    [models, setModels] = useState<any>({}),
    [guided, startGuide] = useState(false),
    [problem, setProblem] = useState(""),
    [level, setLevel] = useState(0),
    [reply, setReply] = useState(""),
    [pending, setPending] = useState(false),
    [tasks, setTasks] = useState<Record<string, boolean>>({}),
    [reset, setReset] = useState(0),
    [advanced, setAdvanced] = useState(
      localStorage.getItem("advanced") == "yes",
    ),
    [reading, setReading] = useState(false),
    [engine, setEngine] = useState(""),
    [latency, setLatency] = useState(0);
  setLanguage(cfg?.language ?? startup.language);
  const kinds: any = {
    chat: tr("对话模型"),
    minimax: "MiniMax",
    tts: tr("语音合成"),
    customTTS: tr("自定义 TTS"),
    localTTS: tr("本地朗读"),
    sapi: tr("系统语音"),
  };
  const slots: any = { chat: tr("对话"), tts: tr("朗读") };
  const slot = (p: any) =>
    ["minimax", "sapi", "customTTS", "localTTS"].includes(p.kind)
      ? "tts"
      : p.kind;
  const pages = [
    [tr("对话"), AudioLines],
    [tr("语音与唤醒"), Mic],
    [tr("模型与声音"), Layers3],
    [tr("人格"), MessageCircle],
    [tr("记忆"), Brain],
    [tr("桌面操作"), Monitor],
    [tr("MCP 工具"), Blocks],
    ["Codex", Code2],
    [tr("偏好设置"), Settings],
    [tr("使用手册"), BookOpen],
  ] as const;
  const help = [
    tr("用声音发起对话、查看屏幕或协调开发任务。"),
    tr("选择你希望 Vesper 如何倾听和回应。"),
    tr("对话模型同时负责理解画面，朗读服务决定声音。"),
    tr("角色决定说话方式，操作权限始终由你控制。"),
    tr("查看这位助手记住的内容，以及它们来自哪里。"),
    tr("说出任务，自动选择窗口。右侧可调整访问权限。"),
    tr("连接外部工具，或向其他客户端提供 Vesper 的能力。"),
    tr("在指定工作区委派开发任务。可随时追加要求或取消。"),
    tr("管理悬浮窗、访问权限与应用外观。"),
    tr("搜索操作步骤或直接跳转到对应功能。"),
  ];
  const priorPersona = useRef("");
  const savedConfig = useRef<any>(null);
  const submitting = useRef<any>(null);
  const [verifying, setVerifying] = useState("");
  const startAfterSave = useRef<{ mode: string; device: string } | null>(null);
  const dirtyRef = useRef(false);
  dirtyRef.current = dirty;
  const cRef = useRef<any>(null),
    notTimer = useRef<any>(null),
    barTimer = useRef<any>(null),
    formRef = useRef<HTMLInputElement>(null);
  const update = (fn: (c: any) => void) => {
    const copy = structuredClone(cRef.current);
    fn(copy);
    setCfg(copy);
    cRef.current = copy;
    setDirty(true);
  };
  const change = (key: string, v: any) => update((c) => (c[key] = v));
  function toast(s: string) {
    setNotice(s);
    clearTimeout(notTimer.current);
    notTimer.current = setTimeout(() => setNotice(""), 4900);
  }
  function bubble(s: string) {
    setInfo(s);
    setReading(!!s);
    clearTimeout(barTimer.current);
    barTimer.current = setTimeout(
      () => setReading(false),
      Math.max(5000, Math.min(18000, s.length * 185)),
    );
  }
  function event(d: any) {
    switch (d.event) {
      case "inputs":
        setDevices(d.items);
        break;
      case "probe":
        setProbe(d);
        break;
      case "voices":
        setVoices((v) => ({ ...v, [d.id]: d.items }));
        toast(tr("已更新音色列表"));
        break;
      case "relocated":
        toast(tr("数据已迁移，正在重新加载"));
        break;
      case "watch":
        setWatch(d.title);
        break;
      case "guided":
        setNotice("");
        setProblem("");
        window.dispatchEvent(new CustomEvent("guided", { detail: d }));
        break;
      case "level":
        if (!bar) setLevel(d.value);
        break;
      case "annotation":
        setMark(d.active);
        break;
      case "partial":
        setPartial(d.text || "");
        break;
      case "timing":
        setMetrics({
          asrMs: d.asrMs,
          decisionMs: d.decisionMs,
          actionMs: d.actionMs,
          audioMs: d.audioMs,
        });
        break;
      case "sharing":
        setSharing(d.active ? d : null);
        break;
      case "realtime":
        setLive(d.active ? d : null);
        break;
      case "receipt":
        setReceipt(d);
        break;
      case "desktop_state":
        setSteering(d);
        break;
      case "task":
        if (d.kind === "desktop" && !d.active) setSteering(null);
        if (d.kind === "chat" && !d.active) setPending(false);
        setTasks((t) => ({ ...t, [d.kind]: d.active }));
        break;
      case "access_unchanged":
        startAfterSave.current = null;
        if (cRef.current) {
          cRef.current = { ...cRef.current, accessLevel: d.level };
          setCfg(cRef.current);
        }
        break;
      case "auto_read":
        if (savedConfig.current)
          savedConfig.current = { ...savedConfig.current, speaking: d.on };
        if (cRef.current) {
          cRef.current = { ...cRef.current, speaking: d.on };
          setCfg(cRef.current);
        }
        break;
      case "bar_visibility":
        if (savedConfig.current)
          savedConfig.current = { ...savedConfig.current, barEnabled: d.on };
        if (cRef.current) {
          cRef.current = { ...cRef.current, barEnabled: d.on };
          setCfg(cRef.current);
        }
        break;
      case "reset_bar":
        setReset((v) => v + 1);
        if (bar && native) void invoke("reveal_bar");
        break;
      case "companion_pause":
        setCarePause(d.until || 0);
        break;
      case "verified_end":
        submitting.current = null;
        setVerifying("");
        break;
      case "config":
        if (d.realtime !== undefined) setLive(d.realtime);
        if (
          savedConfig.current &&
          (savedConfig.current.persona !== d.cfg.persona ||
            savedConfig.current.workspace !== d.cfg.workspace)
        ) {
          setMessages([]);
          setReply("");
          setReceipt(null);
          setMetrics(null);
        }
        savedConfig.current = d.cfg;
        if (d.reminders) setReminders(d.reminders);
        if (d.carePausedUntil !== undefined) setCarePause(d.carePausedUntil);
        if (d.verifiedId && dirtyRef.current && cRef.current) {
          const next = structuredClone(cRef.current);
          const ix = next.providers.findIndex(
            (p: any) => p.id === d.verifiedId,
          );
          if (
            ix >= 0 &&
            JSON.stringify(submitting.current) ===
              JSON.stringify(next.providers[ix])
          ) {
            next.providers[ix] = d.cfg.providers.find(
              (p: any) => p.id === d.verifiedId,
            );
          }
          next.active.chat = d.cfg.active.chat;
          cRef.current = next;
          setCfg(next);
          setDirty(JSON.stringify(next) !== JSON.stringify(d.cfg));
          setWatch(d.watch || "");
          break;
        }
        if (d.changed?.length && dirtyRef.current && cRef.current) {
          const next = structuredClone(cRef.current);
          for (const key of d.changed) {
            if (["voice", "speed", "volume", "pitch"].includes(key)) {
              const find = (p: any) => p.id === d.cfg.active.tts;
              const provider = next.providers.find(find);
              if (provider) provider[key] = d.cfg.providers.find(find)?.[key];
            } else next[key] = d.cfg[key];
          }
          cRef.current = next;
          setCfg(next);
          setMic(d.listening);
          setFacts(d.facts);
          setWatch(d.watch || "");
          if (d.changed.includes("persona")) {
            priorPersona.current = d.cfg.persona;
            setMessages([]);
            setReply("");
          }
          toast(tr("已同步助手调整，其他草稿保留。"));
          break;
        }
        if (startAfterSave.current) {
          const wanted = startAfterSave.current;
          startAfterSave.current = null;
          if (
            d.cfg.mode === wanted.mode &&
            d.cfg.inputDevice === wanted.device &&
            !d.listening
          ) {
            send("listen", { on: true });
          }
        }
        setSavedLevel(d.cfg.accessLevel || "ask");
        setWatch(d.watch || "");
        if (typeof d.listening === "boolean") setMic(d.listening);
        if (typeof d.codexRunning === "boolean")
          setTasks((t) =>
            d.codexRunning || t.codex !== undefined
              ? { ...t, codex: d.codexRunning }
              : t,
          );
        if (d.storageNotice) toast(d.storageNotice);
        if (priorPersona.current !== d.cfg.persona) {
          setTasks((t) =>
            Object.fromEntries(Object.entries(t).filter(([, on]) => on)),
          );
          setMessages([]);
          setReply("");
        }
        priorPersona.current = d.cfg.persona;
        cRef.current = d.cfg;
        setCfg(d.cfg);
        setDirty(false);
        setFacts(d.facts);
        setRoot(d.root);
        setEngine(d.engine);
        setInfo("");
        break;
      case "error":
        setKind("error");
        startAfterSave.current = null;
        setReply("");
        setProblem(tr(d.text));
        setPending(false);
        toast(tr(d.text));
        bubble(tr(d.text));
        break;
      case "user":
        setMessages((m) => [...m.slice(-24), [tr("你"), d.text]]);
        break;
      case "progress":
        setKind("progress");
        setReply("");
        setPending(d.text === "正在想…");
        bubble(tr(d.text));
        break;
      case "latency":
        setLatency(d.ms);
        break;
      case "reply":
        setKind(d.kind || "chat");
        setReply(d.spoken_text);
        setPending(false);
        bubble(d.spoken_text);
        setMessages((m) => [...m.slice(-24), ["Vesper", d.display_text]]);
        break;
      case "mic":
        if (!d.on) setPartial("");
        setMic(d.on);
        break;
      case "capture":
        setCapture(d.on);
        if (d.on) setDeviceName(d.device || "");
        if (!d.on) setLevel(0);
        break;
      case "voice":
        setVoice(d.playing);
        break;
      case "notice":
        toast(tr(d.text));
        if (d.text.startsWith("外部"))
          setMessages((m) => [
            ...m.slice(-24),
            [tr("外部通知"), d.text.replace(/^外部通知 · /, "")],
          ]);
        if (
          d.important ||
          d.text.startsWith("外部") ||
          d.text.includes("密钥") ||
          d.text.includes("密鑰") ||
          d.text.startsWith("Enter a MiniMax")
        ) {
          setKind("notice");
          setReply("");
          bubble(tr(d.text));
        }
        break;
      case "facts":
        setFacts(d.facts);
        break;
      case "approval":
        setAlert((a) => (a.some((x) => x.id === d.id) ? a : [...a, d]));
        break;
      case "reminders":
        setReminders(d.items || []);
        break;
      case "dictation":
        window.dispatchEvent(new CustomEvent("dictation", { detail: d }));
        break;
      case "dismiss":
        setAlert((a) => a.filter((x) => x.id != d.id));
        break;
      case "windows":
        setWins(d.windows);
        break;
      case "chooseWindow":
        setAdvanced(true);
        setPage(5);
        setText(d.text);
        setWins(d.windows);
        if (bar) send("show");
        break;
      case "tools":
        setTools((t) => ({ ...t, [d.id]: d.tools }));
        break;
      case "models":
        setModels((t) => ({ ...t, [d.id]: d.models }));
        break;
      case "folder":
        update((c) => {
          if (d.id == "workspace") c.workspace = d.path;
          else c.providers.find((p: any) => p.id == d.id).url = d.path;
        });
        break;
      case "roles":
        update((c) => {
          c.roles = d.roles;
          c.persona = c.roles[0].id;
        });
        break;
      case "import":
        update((c) => {
          c.roles.push(d.role);
          c.persona = d.role.id;
        });
        break;
    }
  }
  useEffect(() => {
    document.body.className = bar ? "compact" : "";
    if (native && !bar) void send("main_ready");
    const fn = (e: any) => event(e.detail);
    window.addEventListener("local", fn);
    const sub = native ? listen("engine", (e) => event(e.payload)) : null;
    Promise.resolve(sub).then(() => send("config"));
    const poll = setInterval(() => {
      if (!cRef.current) send("config");
    }, 1600);
    return () => {
      clearInterval(poll);
      sub?.then((fn) => fn());
      window.removeEventListener("local", fn);
    };
  }, []);
  useEffect(() => {
    if (page === 1) send("inputs");
    if (!bar && page !== 1 && probe.active) send("probe", { on: false });
    if (page == 5) send("windows");
    setEdit("");
    setExtra("");
    document.querySelector("main")?.scrollTo(0, 0);
  }, [page]);
  useEffect(() => {
    if (page >= 6 && page <= 7) setAdvanced(true);
  }, [page]);
  useEffect(() => {
    if (native && cfg)
      getCurrentWindow()
        .setTheme(cfg.theme === "system" ? null : cfg.theme)
        .catch(() => {});
  }, [cfg?.theme]);
  useEffect(() => {
    if (!carePause) return;
    const timer = window.setTimeout(
      () => setCarePause(0),
      Math.max(1, carePause - Date.now()),
    );
    return () => clearTimeout(timer);
  }, [carePause]);
  useEffect(() => {
    if (!mark) return;
    const timer = window.setTimeout(() => setMark(false), 24800);
    return () => clearTimeout(timer);
  }, [mark]);
  const enter = (op = "ask", opts = {}) => {
    if (text.trim()) {
      send(steering && op === "desktop" ? "ask" : op, {
        text: text.trim(),
        ...opts,
      });
      setText("");
    }
  };
  const micHandlers = useMic(cfg?.mode === "push", mic, send);
  const micButton = (
    <button
      type="button"
      disabled={!cfg}
      aria-label={
        cfg?.mode === "push" ? tr("按住说话") : tr("开启或关闭持续聆听")
      }
      title={cfg?.mode == "push" ? tr("按住说话") : tr("开启或关闭持续聆听")}
      className={capture || mic ? "recording" : ""}
      {...micHandlers}
    >
      {capture || mic ? <AudioLines /> : <Mic />}
    </button>
  );
  const ringing = reminders.filter((r) => r.ringing);
  if (bar)
    return cfg ? (
      <Float
        {...{ cfg, capture, voice, mic, send, info, reading, reply, reset }}
        watch={watch}
        {...{ live, sharing, partial, receipt }}
        busy={pending || tasks.desktop || tasks.codex || tasks.mcp}
        tasks={tasks}
        kind={kind}
        alerts={alert}
        steering={steering}
        mark={mark}
        due={ringing}
        openHome={() => send("show")}
      />
    ) : null;
  if (!cfg)
    return (
      <div
        className={"loading " + startup.theme}
        data-accent={startup.accent}
        lang={startup.language}
        role="status"
      >
        <Wordmark />
        <Wave active />
        <span>{info}</span>
      </div>
    );
  const role = cfg.roles.find((r: any) => r.id == cfg.persona),
    providers = cfg.providers as any[],
    selected = (s: string) => providers.find((p) => p.id == cfg.active[s]),
    current = alert[0];
  const taskKey = (
    { 5: "desktop", 6: "mcp", 7: "codex" } as Record<number, string>
  )[page];
  const levelName = (
    { ask: tr("逐次确认"), task: tr("按任务确认"), full: tr("完全访问") } as any
  )[cfg.accessLevel || "ask"];
  const save = () => send("save", { cfg });
  const revertForm = () => {
    if (!savedConfig.current || verifying) return;
    cRef.current = savedConfig.current;
    setCfg(savedConfig.current);
    setEdit("");
    setProblem("");
    setDirty(false);
    toast(tr("已恢复上次保存的设置"));
  };
  const testProvider = (p: any) => {
    if (p.kind !== "chat") {
      if (!cfg.speaking)
        toast(tr("本次仅试听。需要自动播放回复，请开启「自动朗读回复」。"));
      return send("test", { id: p.id, draft: p });
    }
    if (submitting.current) return;
    submitting.current = p;
    setVerifying(p.id);
    toast(tr("正在验证图片理解能力…"));
    return send("verify_draft", { id: p.id, draft: p });
  };
  const run = (op: string, d: any) =>
    dirty ? toast(tr("请先保存更改，再测试或执行。")) : send(op, d);
  const route = (s: string) => {
    setPage(2);
    setTab(s);
  };
  const autoRead = (on: boolean) => send("auto_read", { on });
  const readingSettings = (
    <section className="reading-options">
      <Toggle
        label={tr("自动朗读回复")}
        hint={tr(
          "语音和文字对话都生效。关闭后只显示文字，仍可试听或手动朗读。",
        )}
        value={cfg.speaking}
        set={autoRead}
      />
      <div className="grid reading-choice">
        <Field
          label={tr("长回复朗读范围")}
          value={cfg.readMode || "summary"}
          options={{ summary: tr("仅摘要"), full: tr("完整回复") }}
          set={(v: string) => change("readMode", v)}
        />
        {cfg.readMode !== "full" && (
          <Field
            label={tr("摘要长度")}
            value={cfg.limit || 45}
            options={{
              22: tr("极简 · 约 22 字"),
              45: tr("自然 · 约 45 字"),
              70: tr("稍详细 · 约 70 字"),
            }}
            set={(v: string) => change("limit", Number(v))}
          />
        )}
      </div>
      <small>
        {cfg.readMode === "full"
          ? tr("读完普通对话的正文。操作回执仍然简短，云端朗读可能增加用量。")
          : tr(
              "字数以内的回复会读完。更长的回复只读摘要，点消息旁的喇叭可听全文。",
            )}
      </small>
    </section>
  );
  const choose = (s: string, p: any) => update((c) => (c.active[s] = p.id));
  const field = (
    p: any,
    k: string,
    label: string,
    o: any = {},
    list = "providers",
  ) => (
    <Field
      label={label}
      value={
        list === "roles" && ["friday", "whale"].includes(p.id) && k !== "voice"
          ? tr(p[k])
          : p[k]
      }
      set={(v: any) =>
        update((c) => {
          const item = c[list].find((a: any) => a.id == p.id);
          item[k] = v;
          if (k === "key" && v) delete item.clearKey;
          if (item.kind == "chat" && ["url", "model", "key"].includes(k))
            item.verified = false;
        })
      }
      {...o}
    />
  );
  const folder = (k: string, path: string) => (
    <div className="row">
      <input
        value={path}
        placeholder={tr("请选择本地目录")}
        onChange={(e) =>
          k == "workspace"
            ? change(k, e.target.value)
            : update(
                (c) =>
                  (c.providers.find((p: any) => p.id == k).url =
                    e.target.value),
              )
        }
      />
      <button onClick={() => send("folder", { id: k })}>
        <FolderOpen />
        {tr("选择")}
      </button>
    </div>
  );
  const compose = (op: string, ph: string, opts = {}) => (
    <form
      className="compose"
      onSubmit={(e) => {
        e.preventDefault();
        if (dirty && op != "ask") toast(tr("请先保存更改"));
        else enter(op, opts);
      }}
    >
      <input
        ref={formRef}
        placeholder={ph}
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      {op == "ask" && <Keyboard className="kbd" />}
      <button
        aria-label={tr("发送")}
        className="primary"
        type="submit"
        disabled={!text.trim()}
      >
        <ArrowUp />
      </button>
    </form>
  );
  const add = (service = false) => {
    const key = id();
    update((c) => {
      if (service)
        c.services.push({
          id: key,
          name: tr("新服务"),
          transport: "stdio",
          url: "",
          args: "[]",
          enabled: false,
        });
      else
        c.providers.push({
          id: key,
          name: tr("新供应商"),
          kind: tab == "tts" ? "tts" : tab,
          url: "https://",
          model: "",
          voice: "",
          speed: 1,
          volume: 1,
          pitch: 0,
        });
    });
    setEdit(key);
  };
  return (
    <div
      className={"shell " + cfg.theme}
      data-accent={cfg.accent}
      lang={cfg.language}
    >
      <div
        className="titlebar"
        onPointerDown={(e) => {
          if (
            native &&
            e.button === 0 &&
            !(e.target as HTMLElement).closest("button")
          )
            getCurrentWindow().startDragging();
        }}
        onDoubleClick={(e) => {
          if (native && !(e.target as HTMLElement).closest("button"))
            getCurrentWindow().toggleMaximize();
        }}
      >
        <Wordmark />
        {live && (
          <button
            className="watch realtime-badge"
            title={
              live.scope + " → " + live.recipient + " · " + tr("结束实时会话")
            }
            onClick={() => send("realtime")}
          >
            <Radio />
            {tr("结束实时会话")} · {live.recipient}
          </button>
        )}
        {watch && (
          <button className="watch" title={watch} onClick={() => send("watch")}>
            {tr("停止看屏")}
          </button>
        )}
        <div className="caption">
          {ringing.length > 0 && (
            <button
              className="activityAction accessBadge"
              title={tr("我的提醒")}
              aria-label={tr("我的提醒")}
              onClick={() => {
                setPage(0);
                requestAnimationFrame(() => {
                  document.querySelector("main")?.scrollTo(0, 0);
                  document.querySelector(".due-rows")?.scrollTo(0, 0);
                  document
                    .querySelector<HTMLElement>(".is-due button")
                    ?.focus({ preventScroll: true });
                });
              }}
            >
              <Bell />
              {tr("时间到了")} · {ringing.length}
            </button>
          )}
          {savedLevel === "full" && (
            <button
              className="activityAction accessBadge"
              title={tr("访问权限")}
              onClick={() => setPage(8)}
            >
              <ShieldCheck />
              {tr("完全访问")}
            </button>
          )}
          {tasks.mcp && (
            <button
              className="activityAction"
              onClick={() => send("cancel", { kind: "mcp" })}
            >
              <Square />
              {tr("取消工具调用")}
            </button>
          )}
          {tasks.codex && (
            <button
              className="activityAction"
              onClick={() => send("cancel", { kind: "codex" })}
            >
              <Square />
              {tr("取消 Codex 任务")}
            </button>
          )}
          {mark && (
            <button
              className="activityAction"
              onClick={() => send("clear_mark")}
            >
              {tr("清除标注")}
            </button>
          )}
          {steering && (
            <button
              className="activityAction"
              onClick={() =>
                send("steer", { action: steering.paused ? "resume" : "pause" })
              }
            >
              {tr(steering.paused ? "继续操作" : "暂停操作")}
            </button>
          )}
          {(tasks.desktop || (pending && !tasks.mcp)) && (
            <button className="activityAction" onClick={() => send("cancel")}>
              <Square />
              {tasks.desktop ? tr("取消桌面操作") : tr("取消回答")}
            </button>
          )}
          {voice && (
            <button className="activityAction" onClick={() => send("cut")}>
              <VolumeX />
              {tr("停止朗读")}
            </button>
          )}
          {mic ? (
            <button
              className="activityAction liveAction"
              onClick={() => send("listen", { on: false })}
            >
              <span className="led live" />
              {tr("暂停聆听")}
            </button>
          ) : (
            <>
              <span className={capture ? "led live" : "led"} />
              {capture ? tr("麦克风开启") : tr("麦克风关闭")}
            </>
          )}
        </div>
        <button
          title={tr("最小化")}
          onClick={() => native && getCurrentWindow().minimize()}
        >
          <Minus />
        </button>
        <button
          title={tr("最大化或还原")}
          onClick={() => native && getCurrentWindow().toggleMaximize()}
        >
          <Maximize2 />
        </button>
        <button
          title={tr("隐藏到托盘")}
          onClick={() => native && getCurrentWindow().hide()}
        >
          <X />
        </button>
      </div>
      <aside>
        {pages.map(([name, Icon], i) => (
          <React.Fragment key={name}>
            {i === 0 && <div className="groupLabel">{tr("助手")}</div>}
            {i === 2 && <div className="groupLabel">{tr("个性化")}</div>}
            {i === 5 && <div className="groupLabel">{tr("自动化")}</div>}
            {i === 6 && (
              <button
                className="adv"
                aria-expanded={advanced}
                onClick={() => {
                  setAdvanced(!advanced);
                  localStorage.setItem("advanced", !advanced ? "yes" : "no");
                }}
              >
                <Blocks />
                {tr("工具与开发")}
                <ChevronDown />
              </button>
            )}
            {i === 8 && <div className="navspace" />}
            {(i < 6 || i > 7 || advanced) && (
              <button
                className={
                  (page === i ? "selected " : "") +
                  (i >= 6 && i <= 7 ? "subnav" : "")
                }
                onClick={() => setPage(i)}
                aria-current={page === i ? "page" : undefined}
              >
                <Icon />
                {name}
              </button>
            )}
          </React.Fragment>
        ))}
        <footer>
          <span title={tr("双击 Esc 可紧急停止")}>Esc × 2</span>{" "}
          <small>v0.8.1</small>
        </footer>
      </aside>
      <main>
        <div className="content" key={page}>
          <header>
            <div>
              <h1>{page === 0 ? tr("语音助手") : pages[page][0]}</h1>
              {page !== 0 && <p>{help[page]}</p>}
            </div>
            <div className="row">
              {page === 0 && !dirty && (
                <button
                  className={
                    "read-state " +
                    (cfg.speaking ? "reading-on" : "reading-off")
                  }
                  aria-label={tr("自动朗读回复")}
                  aria-pressed={!!cfg.speaking}
                  title={tr(
                    cfg.speaking ? "点击关闭自动朗读" : "点击开启自动朗读",
                  )}
                  onClick={() => autoRead(!cfg.speaking)}
                >
                  {cfg.speaking ? <Volume2 /> : <VolumeX />}
                  {tr(cfg.speaking ? "自动朗读已开启" : "自动朗读已关闭")}
                </button>
              )}
              {!dirty && page === 5 && (
                <button className="link" onClick={() => setPage(8)}>
                  <ShieldCheck />
                  {levelName}
                </button>
              )}
              {dirty && (
                <>
                  <button
                    className="link"
                    disabled={!!verifying}
                    onClick={revertForm}
                  >
                    {tr("放弃更改")}
                  </button>
                  <button
                    className="primary"
                    disabled={!!verifying}
                    onClick={save}
                  >
                    <Check />
                    {tr("保存更改")}
                  </button>
                </>
              )}
            </div>
          </header>
          {page == 0 && (
            <>
              {reminders.length > 0 && (
                <section className="due-rows" aria-label={tr("我的提醒")}>
                  {[...ringing, ...reminders.filter((r) => !r.ringing)].map(
                    (r) => (
                      <div
                        key={r.id}
                        className={r.ringing ? "due-row is-due" : "due-row"}
                      >
                        <b>
                          {r.ringing
                            ? tr("时间到了")
                            : new Date(r.due).toLocaleString([], {
                                month: "numeric",
                                day: "numeric",
                                hour: "2-digit",
                                minute: "2-digit",
                                second: "2-digit",
                              })}
                        </b>
                        <span>{r.body}</span>
                        {r.ringing && (
                          <button
                            onClick={() =>
                              send("reminder", { action: "later", id: r.id })
                            }
                          >
                            {tr("十分钟后")}
                          </button>
                        )}
                        <button
                          onClick={() =>
                            send("reminder", { action: "done", id: r.id })
                          }
                        >
                          {tr(r.ringing ? "完成" : "取消提醒")}
                        </button>
                      </div>
                    ),
                  )}
                </section>
              )}
              <section className="hero">
                <div className="hero-state">
                  <span className={capture || mic ? "led live" : "led"} />
                  {voice
                    ? tr("正在朗读")
                    : pending || tasks.desktop || tasks.mcp
                      ? tr("正在处理")
                      : capture || mic
                        ? tr("正在听")
                        : tr("待命")}
                  <span className="mode-name">
                    {cfg.mode === "push"
                      ? tr("按住说话")
                      : cfg.mode === "wake"
                        ? tr("唤醒词")
                        : tr("自由交谈")}
                  </span>
                </div>
                <Signal
                  active={capture || mic || voice || pending}
                  level={level}
                />
                <div className="hero-call">
                  {micButton}
                  <p>
                    {capture || mic
                      ? cfg.mode === "push"
                        ? tr("松开发送")
                        : tr("再次点击结束聆听")
                      : voice
                        ? tr("按住麦克风，随时打断")
                        : cfg.mode === "push"
                          ? tr("按住麦克风说话")
                          : tr("点击麦克风开始")}
                  </p>
                </div>
                {compose(
                  "ask",
                  tr(steering ? "直接输入修改要求…" : "输入消息，回车发送"),
                )}
              </section>
              <SessionLine
                {...{ steering, send, sharing, partial }}
                receipt={steering || kind === "desktop" ? receipt : null}
              />
              {selected("chat") && !messages.length && !steering && (
                <div className="try-now">
                  <button onClick={() => setText(tr("十分钟后提醒我检查进度"))}>
                    {tr("设置提醒")}
                  </button>
                  <button
                    onClick={() => setText(tr("帮我指出当前窗口的搜索框"))}
                  >
                    {tr("指给我看")}
                  </button>
                  <button
                    onClick={() => setText(tr("把语速调慢一点，回答再短些"))}
                  >
                    {tr("调整助手")}
                  </button>
                  <button
                    onClick={() => setText(tr("我有件事想说，先别急着给建议"))}
                  >
                    {tr("陪我聊聊")}
                  </button>
                </div>
              )}
              {(capture || mic) && (
                <button className="link" onClick={() => setPage(1)}>
                  <Mic />
                  {deviceName || tr("麦克风")} · {tr("检查收音")}
                </button>
              )}
              <div className="sectionTitle">
                <h3>
                  {selected("chat")
                    ? tr("当前方案")
                    : tr("首次使用 · 两步完成设置")}
                </h3>
                <button
                  className={selected("chat") ? "link" : "primary"}
                  onClick={() => {
                    if (dirty) return toast(tr("请先保存更改"));
                    setProblem("");
                    startGuide(true);
                  }}
                >
                  {!selected("chat") ? tr("开始设置") : tr("快速设置")}
                  <ArrowUpRight />
                </button>
              </div>
              <div className="grid route">
                {Object.keys(slots).map((k, i) => {
                  const p = selected(k),
                    Icon = [MessageCircle, Volume2][i];
                  return (
                    <button key={k} onClick={() => route(k)}>
                      <div className="tile">
                        <Icon />
                      </div>
                      <div>
                        {slots[k]}
                        <b>{tr(p?.name) || tr("选择对话模型")}</b>
                      </div>
                      <small>
                        {k == "chat"
                          ? p?.verified
                            ? tr("已验证")
                            : tr("待配置")
                          : !cfg.speaking
                            ? tr("自动朗读已关闭")
                            : p?.hasKey ||
                                p?.kind == "sapi" ||
                                p?.url.startsWith("http://127.")
                              ? tr("已配置")
                              : p?.kind?.startsWith("local")
                                ? p.url
                                  ? tr("本地")
                                  : tr("选择模型")
                                : tr("配置")}
                      </small>
                      <ChevronRight />
                    </button>
                  );
                })}
              </div>
              <div className="sectionTitle">
                <h3>{tr("本次对话")}</h3>
                {mic && cfg.mode === "free" && (
                  <small>{tr("只显示已回应的对话")}</small>
                )}
              </div>
              <section>
                {!messages.length ? (
                  <p>
                    {info ||
                      tr(
                        "可以先试着说「你好」，或输入「记住我喜欢简短回答」。",
                      )}
                  </p>
                ) : (
                  messages
                    .slice()
                    .reverse()
                    .map(([who, t], i) => (
                      <div
                        className="message"
                        key={messages.length - i + ":" + t.slice(0, 16)}
                      >
                        <strong>{who}</strong>
                        <div>
                          {t.length > 170 ? (
                            <>
                              <span>{t.slice(0, 150)}…</span>
                              <details>
                                <summary>{tr("查看完整内容")}</summary>
                                {t}
                              </details>
                            </>
                          ) : (
                            t
                          )}
                        </div>
                        {who === "Vesper" && (
                          <button
                            className="read-once"
                            title={tr("朗读这条回复的正文")}
                            aria-label={tr("朗读这条回复的正文")}
                            onClick={() => send("read_reply", { text: t })}
                          >
                            <Volume2 />
                          </button>
                        )}
                      </div>
                    ))
                )}
              </section>
            </>
          )}
          {page == 1 && (
            <>
              <section>
                <h3>{tr("交谈方式")}</h3>
                <div className="modes">
                  {[
                    ["push", tr("按住说话"), tr("按键期间收音")],
                    ["wake", tr("唤醒词"), tr("本地判断后唤醒")],
                    ["free", tr("自由交谈"), tr("由模型判断是否回应")],
                  ].map(([k, n, h]) => (
                    <button
                      key={k}
                      onClick={() => change("mode", k)}
                      className={cfg.mode == k ? "active" : ""}
                    >
                      {n}
                      <small>{h}</small>
                    </button>
                  ))}
                </div>
                {cfg.mode == "wake" && (
                  <Field
                    label={tr("唤醒词")}
                    value={cfg.wake}
                    placeholder={
                      cfg.language === "en"
                        ? ({ 星期五: "Friday", 大肥鱼: "Whale" } as any)[
                            role.wake
                          ] || role.wake
                        : role.wake
                    }
                    set={(v: string) => change("wake", v)}
                    hint={tr("唤醒词在本机识别，唤醒后 25 秒内可连续对话。")}
                  />
                )}
                {cfg.mode !== "push" && (
                  <>
                    {cfg.mode === "free" && (
                      <p className="listenPrivacy">
                        {tr(
                          "每段人声会在本机转成文字并发送给对话模型，可能计费。闲聊和自言自语时，助手可以保持安静。",
                        )}
                      </p>
                    )}
                    <div className="listenRow">
                      <button
                        className={mic ? "" : "primary"}
                        onClick={() => {
                          if (mic) return send("listen", { on: false });
                          if (!dirty) return send("listen", { on: true });
                          startAfterSave.current = {
                            mode: cfg.mode,
                            device: cfg.inputDevice,
                          };
                          save();
                        }}
                        disabled={probe.active}
                      >
                        {mic ? <MicOff /> : <Mic />}
                        {mic
                          ? tr("停止聆听")
                          : dirty
                            ? tr("保存并开始聆听")
                            : tr("开始聆听")}
                      </button>
                      <Toggle
                        label={tr("下次启动恢复聆听")}
                        hint={tr("只恢复上次开启的模式。手动暂停后保持关闭。")}
                        value={cfg.resumeListening !== false}
                        set={(v: boolean) => change("resumeListening", v)}
                      />
                    </div>
                  </>
                )}
              </section>
              <section>
                <div className="sectionTitle micTitle">
                  <h3>{tr("麦克风")}</h3>
                  <button className="link" onClick={() => send("inputs")}>
                    <RotateCcw />
                    {tr("刷新")}
                  </button>
                </div>
                <div className="micPanel">
                  <select
                    aria-label={tr("麦克风")}
                    value={cfg.inputDevice || ""}
                    onChange={(e) => {
                      if (probe.active) send("probe", { on: false });
                      change("inputDevice", e.target.value);
                    }}
                  >
                    <option value="">
                      {tr("跟随系统")} ·{" "}
                      {devices.find((x) => x.default)?.name || "Windows"}
                    </option>
                    {devices.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name} · {d.rate / 1000} kHz · {d.host}
                      </option>
                    ))}
                    {cfg.inputDevice &&
                      !devices.some((x) => x.id === cfg.inputDevice) && (
                        <option value={cfg.inputDevice}>
                          {tr("设备未连接")}
                        </option>
                      )}
                  </select>
                  <button
                    className="primary"
                    onClick={() =>
                      send("probe", {
                        on: !probe.active,
                        device: cfg.inputDevice,
                      })
                    }
                  >
                    <Mic />
                    {probe.active ? tr("取消试说") : tr("试说 5 秒")}
                  </button>
                </div>
                <div className="meter">
                  <i style={{ width: Math.min(100, level * 100) + "%" }} />
                </div>
                <p aria-live="polite">
                  {probe.text
                    ? tr(probe.text)
                    : tr(
                        "仅在本机测试，不发给模型。试说后保存更改，再开始对话。",
                      )}
                </p>
                {capture && <small>{deviceName}</small>}
              </section>
              {readingSettings}
              <Fold
                title={tr("快捷键和声音")}
                note={
                  (cfg.hotkey === "F8" ? "F8 · " : "") +
                  tr(selected("tts")?.name || "朗读")
                }
              >
                <section>
                  <Toggle
                    label={tr("启用 F8 按住说话")}
                    value={cfg.hotkey == "F8"}
                    set={(v: boolean) => change("hotkey", v ? "F8" : "")}
                  />
                  <h3>{tr("声音")}</h3>
                  {["tts"].map((k) => (
                    <div className="line" key={k}>
                      {slots[k]} · {tr(selected(k)?.name)}
                      <button onClick={() => route(k)}>
                        {tr("配置")}
                        <ChevronRight />
                      </button>
                    </div>
                  ))}
                  <div className="row">
                    <button onClick={() => testProvider(selected("tts"))}>
                      <Play />
                      {tr("试听")}
                    </button>
                    {latency > 0 && (
                      <small>
                        {tr("首包")}
                        {latency} ms
                      </small>
                    )}
                  </div>
                </section>
              </Fold>
            </>
          )}
          {page == 2 && (
            <>
              <div className="sectionTitle">
                <div className="tabs">
                  {Object.keys(slots).map((k) => (
                    <button
                      key={k}
                      onClick={() => {
                        setTab(k);
                        setEdit("");
                      }}
                      className={tab == k ? "active" : ""}
                    >
                      {slots[k]}
                    </button>
                  ))}
                </div>
                <button onClick={() => add()}>
                  <Plus />
                  {tr("添加")}
                </button>
              </div>
              {tab == "tts" && readingSettings}
              {tab == "chat" && (
                <p>
                  {tr(
                    "只允许支持图片的对话模型。验证会发送一张随机色块图，不读取屏幕，可能产生少量费用。",
                  )}
                </p>
              )}
              {providers
                .filter((p) => slot(p) == tab)
                .map((p) => {
                  const active = p.id == cfg.active[tab],
                    local = p.kind == "localTTS",
                    sapi = p.kind == "sapi",
                    tts = tab == "tts";
                  return (
                    <section
                      key={p.id}
                      className={active ? "provider chosen" : "provider"}
                    >
                      <div className="row">
                        <div className="tile">
                          {p.name.slice(0, 1).toUpperCase()}
                        </div>
                        <div className="grow">
                          <b>{tr(p.name)}</b>
                          <small>
                            {p.model || kinds[p.kind]}{" "}
                            {p.clearKey
                              ? tr(" · 待清除")
                              : p.hasKey
                                ? tr(" · 已存密钥")
                                : ""}
                          </small>
                        </div>
                        {active && (tts || p.verified) ? (
                          <span className="pill">
                            <Check />
                            {tr("已选")}
                          </span>
                        ) : (
                          <button
                            disabled={!tts && !p.verified}
                            title={
                              !tts && !p.verified
                                ? tr("需要先通过图片验证")
                                : tr("选择本方案")
                            }
                            onClick={() => choose(tab, p)}
                          >
                            {!tts && !p.verified ? (
                              <>
                                <LockKeyhole />
                                {tr("未验证")}
                              </>
                            ) : (
                              tr("选用")
                            )}
                          </button>
                        )}
                        <button
                          disabled={!tts && !!verifying}
                          onClick={() => testProvider(p)}
                          title={
                            tts
                              ? tr("试听当前填写的参数，不会保存。")
                              : tr("验证成功后只保存并选用这一项。")
                          }
                        >
                          {tts
                            ? tr("试听")
                            : verifying === p.id
                              ? tr("验证中…")
                              : dirty && edit === p.id
                                ? tr("验证并选用")
                                : p.verified && active
                                  ? tr("重新验证")
                                  : tr("验证并选用")}
                        </button>
                        <button
                          onClick={() => setEdit(edit == p.id ? "" : p.id)}
                        >
                          <SlidersHorizontal />
                          {tr("配置")}
                        </button>
                      </div>
                      {edit == p.id && (
                        <>
                          {local && (
                            <p>
                              {tts
                                ? tr(
                                    "选择含 model.onnx、tokens.txt、lexicon.txt 的 MeloTTS 目录。",
                                  )
                                : tr(
                                    "选择含 model.int8.onnx、tokens.txt 的 Paraformer 目录。",
                                  )}
                            </p>
                          )}
                          <p className="provider-trial">
                            {tr(
                              tts
                                ? "试听当前填写的参数，不会保存。"
                                : "验证成功后只保存并选用这一项。",
                            )}
                          </p>
                          <div className="grid fields">
                            {p.kind === "minimax" && (
                              <div className="wide">
                                <VoicePicker
                                  value={p.voice}
                                  items={voices[p.id]}
                                  set={(v) =>
                                    update(
                                      (c) =>
                                        (c.providers.find(
                                          (x: any) => x.id === p.id,
                                        ).voice = v),
                                    )
                                  }
                                  load={() =>
                                    send("voices", { id: p.id, draft: p })
                                  }
                                />
                                {role.voice && (
                                  <small>
                                    {tr("角色专属音色优先")} · {role.voice}
                                  </small>
                                )}
                              </div>
                            )}
                            {!sapi &&
                              (local ? (
                                <Field label={tr("模型目录")} wide>
                                  {folder(p.id, p.url)}
                                </Field>
                              ) : (
                                <>
                                  {field(p, "key", "API Key", {
                                    type: "password",
                                    placeholder: p.clearKey
                                      ? tr("保存后清除原密钥")
                                      : p.hasKey
                                        ? tr("已加密保存，留空不变")
                                        : tr("输入服务密钥"),
                                  })}
                                  {field(p, "model", tr("模型 ID"), {
                                    placeholder: tr("输入模型名称"),
                                  })}
                                  {p.kind == "minimax" && (
                                    <div className="row wide">
                                      {[
                                        "speech-2.8-turbo",
                                        "speech-2.8-hd",
                                      ].map((n) => (
                                        <button
                                          key={n}
                                          onClick={() =>
                                            update(
                                              (c) =>
                                                (c.providers.find(
                                                  (x: any) => x.id == p.id,
                                                ).model = n),
                                            )
                                          }
                                        >
                                          {n}
                                        </button>
                                      ))}
                                    </div>
                                  )}
                                  {p.kind == "chat" && (
                                    <div className="wide row">
                                      <button
                                        onClick={() =>
                                          send("models", { id: p.id, draft: p })
                                        }
                                      >
                                        {tr("获取模型")}
                                      </button>
                                      {models[p.id] &&
                                        field(p, "model", tr("可用模型"), {
                                          options: Object.fromEntries(
                                            models[p.id].map((s: string) => [
                                              s,
                                              s,
                                            ]),
                                          ),
                                        })}
                                    </div>
                                  )}
                                  {tts &&
                                    p.kind !== "minimax" &&
                                    field(p, "voice", "Voice ID")}
                                  {p.kind == "customTTS" && (
                                    <>
                                      {field(
                                        p,
                                        "template",
                                        tr("JSON 请求模板"),
                                        {
                                          type: "area",
                                          placeholder:
                                            '{"text":"{text}", "voice":"{voice}"}',
                                        },
                                      )}
                                      {field(
                                        p,
                                        "field",
                                        tr("Base64 字段路径（留空接收音频）"),
                                      )}
                                    </>
                                  )}
                                </>
                              ))}
                            {tts &&
                              !sapi &&
                              field(p, "speed", tr("语速"), { type: "number" })}
                            {p.kind == "minimax" && (
                              <>
                                {field(p, "volume", tr("音量"), {
                                  type: "number",
                                })}
                                {field(p, "pitch", tr("音调"), {
                                  type: "number",
                                })}
                              </>
                            )}
                          </div>
                          <Fold
                            title={tr("连接设置")}
                            note={p.kind + " · " + tr("接口类型")}
                          >
                            <div className="grid fields">
                              {field(p, "name", tr("名称"))}
                              {field(p, "kind", tr("接口类型"), {
                                options: Object.fromEntries(
                                  Object.entries(kinds).filter(
                                    ([kind]) => slot({ kind }) == tab,
                                  ),
                                ),
                              })}
                              {!local && !sapi && (
                                <>
                                  {" "}
                                  {field(
                                    p,
                                    "url",
                                    p.kind == "customTTS"
                                      ? tr("完整 API 地址")
                                      : tr("服务根地址"),
                                    {
                                      wide: true,
                                      hint: tr(
                                        "更换地址将清除原密钥。凭据使用 Windows DPAPI 加密。",
                                      ),
                                    },
                                  )}
                                </>
                              )}
                            </div>
                          </Fold>
                          {["chat", "minimax", "tts"].includes(p.kind) && (
                            <Advanced
                              p={p}
                              field={field}
                              set={(k, v) =>
                                update(
                                  (c) =>
                                    (c.providers.find(
                                      (x: any) => x.id === p.id,
                                    )[k] = v),
                                )
                              }
                            />
                          )}
                          <div className="row actions">
                            <button
                              onClick={() =>
                                update((c) =>
                                  c.providers.push({
                                    ...p,
                                    id: id(),
                                    name: p.name + tr(" 副本"),
                                    hasKey: false,
                                    verified: false,
                                    key: "",
                                  }),
                                )
                              }
                            >
                              <Copy />
                              {tr("复制")}
                            </button>
                            {p.hasKey && (
                              <button
                                onClick={() =>
                                  update((c) => {
                                    const item = c.providers.find(
                                      (x: any) => x.id == p.id,
                                    );
                                    item.clearKey = !p.clearKey;
                                    if (item.clearKey) item.key = "";
                                    if (item.kind === "chat")
                                      item.verified = false;
                                  })
                                }
                              >
                                {tr(p.clearKey ? "撤销清除" : "清除密钥")}
                              </button>
                            )}
                            <button
                              disabled={active}
                              onClick={() =>
                                update(
                                  (c) =>
                                    (c.providers = c.providers.filter(
                                      (x: any) => x.id != p.id,
                                    )),
                                )
                              }
                            >
                              <Trash2 />
                              {tr("移除")}
                            </button>
                          </div>
                        </>
                      )}
                    </section>
                  );
                })}
              {!edit && (
                <p>
                  {tr(
                    tab === "chat"
                      ? "验证成功后只保存并选用这一项。"
                      : "试听当前填写的参数，不会保存。",
                  )}
                </p>
              )}
            </>
          )}
          {page == 3 && (
            <>
              <section>
                <div className="row">
                  <div className="grow">
                    <Field
                      label={tr("当前人格")}
                      value={cfg.persona}
                      options={Object.fromEntries(
                        cfg.roles.map((r: any) => [r.id, tr(r.name)]),
                      )}
                      set={(v: string) => change("persona", v)}
                    />
                  </div>
                  <button
                    onClick={() => {
                      const key = id();
                      update((c) => {
                        c.roles.push({
                          id: key,
                          name: tr("新助手"),
                          description: tr("简洁、温和、可靠。"),
                          wake: "Vesper",
                          voice: "",
                        });
                        c.persona = key;
                      });
                    }}
                  >
                    <Plus />
                    {tr("新建")}
                  </button>
                  <button onClick={() => send("import")}>
                    <Upload />
                    {tr("导入")}
                  </button>
                </div>
                <div className="grid fields">
                  {field(role, "name", tr("名称"), {}, "roles")}
                  {field(
                    role,
                    "voice",
                    tr("专属音色 ID"),
                    { placeholder: tr("默认跟随当前朗读服务") },
                    "roles",
                  )}
                  {field(
                    role,
                    "description",
                    tr("角色设定"),
                    { wide: true, type: "area" },
                    "roles",
                  )}
                  {field(role, "wake", tr("专属唤醒词"), {}, "roles")}
                  <Field
                    label={tr("说话习惯")}
                    value={tr(cfg.style)}
                    set={(v: string) => change("style", v)}
                  />
                </div>
                <Fold title={tr("备份与恢复")} note="JSON · PNG">
                  <div className="row actions">
                    <button onClick={() => run("export", { ext: "json" })}>
                      <Download />
                      JSON
                    </button>
                    <button onClick={() => run("export", { ext: "png" })}>
                      PNG
                    </button>
                    <button onClick={() => send("restore")}>
                      <RotateCcw />
                      {tr("恢复上一版")}
                    </button>
                  </div>
                </Fold>
              </section>
              <p>
                {tr(
                  "支持 Character Card V2 的常用字段。导入的设定只影响表达，不能获得额外权限。",
                )}
              </p>
            </>
          )}
          {page == 4 && (
            <>
              <section>
                <Toggle
                  label={tr("自动记住偏好")}
                  hint={tr(
                    "将明确表达的习惯和偏好保存在本机。回复时可能使用相关记忆。",
                  )}
                  value={cfg.memory}
                  set={(v: boolean) => change("memory", v)}
                />
                {cfg.memory && (
                  <Toggle
                    label={tr("记住最近的心情和重要时刻")}
                    hint={tr(
                      "只记录你主动提及的近况，按角色和工作区隔离，保留七天。",
                    )}
                    value={cfg.emotionalMemory}
                    set={(v: boolean) => change("emotionalMemory", v)}
                  />
                )}
                <div className="row">
                  <input
                    placeholder={tr("输入想让助手记住的事实…")}
                    value={extra}
                    onChange={(e) => setExtra(e.target.value)}
                  />
                  <button
                    onClick={() => {
                      run("memory", { note: extra });
                      setExtra("");
                    }}
                  >
                    <Plus />
                    {tr("记住")}
                  </button>
                </div>
              </section>
              <div className="sectionTitle">
                <h3>
                  {tr(role.name)} {tr("· 当前记忆")}
                </h3>
                <button onClick={() => run("backup", {})}>
                  <Download />
                  {tr("导出")}
                </button>
              </div>
              <section>
                <input
                  placeholder={tr("搜索记忆")}
                  onChange={(e) => send("memory", { query: e.target.value })}
                />
                {!facts.length && <p>{tr("暂时没有匹配的记忆。")}</p>}
                {facts.map((f: any) => (
                  <div className="line" key={f.id}>
                    <div className="grow">
                      {f.note}
                      <small>
                        {tr(f.source)} · {f.stamp} {f.scope}
                      </small>
                    </div>
                    {typeof f.pinned === "boolean" && (
                      <button
                        aria-pressed={f.pinned}
                        onClick={() =>
                          run("memory", { pin: f.id, on: !f.pinned })
                        }
                      >
                        {f.pinned ? tr("取消置顶") : tr("置顶")}
                      </button>
                    )}
                    <button onClick={() => setExtra(f.note)}>
                      {tr("复制")}
                    </button>
                    <button
                      title={tr("遗忘")}
                      onClick={() => run("memory", { remove: f.id })}
                    >
                      <Trash2 />
                    </button>
                  </div>
                ))}
              </section>
            </>
          )}
          {page == 5 && (
            <>
              <section>
                <h3>{tr("告诉我你想做什么")}</h3>
                <p>
                  {tr(
                    "例如「看看屏幕上的报错」或「帮我圈出导出按钮」。助手会自动选择窗口和操作方式。",
                  )}
                </p>
                <SessionLine
                  {...{ steering, receipt, send, sharing, partial }}
                />
                {compose(
                  "desktop",
                  tr(steering ? "直接输入修改要求…" : "描述你想完成的事…"),
                  {
                    window: win,
                    mode,
                  },
                )}
                <Fold
                  title={tr("手动指定窗口和操作方式")}
                  note={
                    win === "auto" && mode === "auto"
                      ? tr("自动判断")
                      : tr("已手动指定")
                  }
                >
                  <div className="row">
                    <div className="grow">
                      <Field
                        label={tr("选择窗口")}
                        value={win}
                        set={setWin}
                        options={Object.fromEntries([
                          ...wins.map((w) => [w.id, w.title]),
                          ["auto", tr("自动判断")],
                          ["all", tr("全部显示器")],
                        ])}
                      />
                    </div>
                    <button onClick={() => send("windows")}>
                      <RotateCcw />
                      {tr("刷新")}
                    </button>
                  </div>
                  <Field
                    label={tr("操作模式")}
                    value={mode}
                    set={setMode}
                    options={{
                      auto: tr("自动判断"),
                      observe: tr("观察 · 解释界面"),
                      guide: tr("指导 · 在屏幕上标注"),
                      background: tr("后台 · UI Automation（实验）"),
                      drive: tr("前台 · 鼠标和输入（实验）"),
                    }}
                  />
                  <p>
                    {selected("chat")
                      ? tr("本次窗口图像将共享给 ") +
                        selected("chat")?.url +
                        "。"
                      : tr(
                          "请先在「模型与声音 → 对话」验证并选用支持图片的模型。",
                        )}
                    {tr(
                      "请先隐藏窗口中的敏感信息。双击 Esc 停止，管理员窗口可能无法接收急停。",
                    )}
                  </p>
                </Fold>
              </section>
              <Fold
                title={tr("我的操作习惯")}
                note={tr(
                  cfg.actionSpeed === "fast"
                    ? "快速"
                    : cfg.actionSpeed === "slow"
                      ? "从容"
                      : "均衡",
                )}
              >
                <section>
                  <Field
                    label={tr("桌面动作速度")}
                    value={cfg.actionSpeed || "balanced"}
                    set={(v: string) => change("actionSpeed", v)}
                    options={{
                      slow: tr("从容"),
                      balanced: tr("均衡"),
                      fast: tr("快速"),
                    }}
                  />
                  <Field
                    label={tr("自定义指令")}
                    value={cfg.instructions || ""}
                    type="area"
                    set={(v: string) =>
                      change("instructions", v.slice(0, 1200))
                    }
                    placeholder={tr("例如，做表格先保留原来的列顺序。")}
                    hint={tr("会随对话与桌面任务发给模型，请勿填写密钥。")}
                  />
                </section>
              </Fold>
              <Share {...{ watch, run, send }} enabled={!!selected("chat")} />
              <Fold
                title={tr("实时语音与窗口")}
                note={
                  live ? live.recipient : cfg.liveModel || tr("可选 · 高级")
                }
              >
                <LiveControls
                  {...{
                    cfg,
                    live,
                    wins,
                    win,
                    setWin,
                    run,
                    send,
                    change,
                    mic,
                    dirty,
                  }}
                  go={setPage}
                  enabled={!!selected("chat")}
                />
              </Fold>
              {metrics && (
                <Fold title={tr("本轮响应时间")} note={tr("仅本机记录")}>
                  <Timing metrics={metrics} />
                </Fold>
              )}
            </>
          )}
          {page == 6 && (
            <>
              <section>
                <Toggle
                  label={tr("允许对话选择已发现的工具")}
                  hint={tr(
                    "将启用工具的参数结构发送给对话模型。是否确认取决于访问权限。",
                  )}
                  value={cfg.autoTools}
                  set={(v: boolean) => change("autoTools", v)}
                />
              </section>
              <section>
                <Fold title={tr("将 Vesper 接入其他应用")} note="MCP · stdio">
                  <p>
                    {tr(
                      "在 MCP 客户端中添加以下 stdio 配置。需要保持 Vesper 运行。",
                    )}
                  </p>
                  <pre>
                    {JSON.stringify(
                      {
                        mcpServers: {
                          vesper: { command: engine, args: ["--mcp"] },
                        },
                      },
                      null,
                      2,
                    )}
                  </pre>
                </Fold>
              </section>
              <div className="sectionTitle">
                <h3>{tr("我的服务")}</h3>
                <button onClick={() => add(true)}>
                  <Plus />
                  {tr("添加服务")}
                </button>
              </div>
              {cfg.services.map((s: any) => (
                <section key={s.id}>
                  <Toggle
                    label={s.name}
                    value={s.enabled}
                    set={(v: boolean) =>
                      update(
                        (c) =>
                          (c.services.find((x: any) => x.id == s.id).enabled =
                            v),
                      )
                    }
                  />
                  <Fold
                    title={tr("连接设置")}
                    note={s.transport === "stdio" ? "Stdio" : "Streamable HTTP"}
                    initiallyOpen={!s.url}
                  >
                    <div className="grid fields">
                      {field(s, "name", tr("名称"), {}, "services")}
                      {field(
                        s,
                        "transport",
                        tr("类型"),
                        {
                          options: { stdio: "Stdio", http: "Streamable HTTP" },
                        },
                        "services",
                      )}
                      {field(
                        s,
                        "url",
                        s.transport == "stdio"
                          ? tr("启动程序")
                          : tr("服务地址"),
                        { wide: true },
                        "services",
                      )}
                      {s.transport == "stdio" && (
                        <>
                          {field(
                            s,
                            "args",
                            tr("参数（JSON 数组）"),
                            {},
                            "services",
                          )}
                          {field(s, "cwd", tr("工作目录"), {}, "services")}
                        </>
                      )}
                      {field(
                        s,
                        "key",
                        s.transport == "http"
                          ? tr("Bearer 密钥")
                          : tr("环境变量 VESPER_SERVICE_KEY"),
                        {
                          type: "password",
                          placeholder: s.hasKey ? tr("已保存") : tr("可选"),
                        },
                        "services",
                      )}
                    </div>
                  </Fold>
                  <div className="row actions">
                    <button
                      disabled={!s.enabled}
                      onClick={() => run("mcp", { id: s.id })}
                    >
                      {tr("发现工具")}
                    </button>
                    <button
                      onClick={() =>
                        update(
                          (c) =>
                            (c.services = c.services.filter(
                              (x: any) => x.id != s.id,
                            )),
                        )
                      }
                    >
                      <Trash2 />
                      {tr("删除")}
                    </button>
                  </div>
                  {tools[s.id]?.map((t: any) => (
                    <div key={t.name}>
                      <Toggle
                        label={t.name}
                        value={!s.disabled?.includes(t.name)}
                        set={(v: boolean) =>
                          update((c) => {
                            const a = c.services.find((x: any) => x.id == s.id);
                            a.disabled = v
                              ? (a.disabled || []).filter(
                                  (x: string) => x !== t.name,
                                )
                              : [...(a.disabled || []), t.name];
                          })
                        }
                      />
                      <button
                        className="link"
                        onClick={() => {
                          setSel(sel === s.id + t.name ? "" : s.id + t.name);
                          setArgs("{}");
                        }}
                      >
                        {t.name}
                        <ChevronDown />
                      </button>
                      {sel == s.id + t.name && (
                        <>
                          <p>{t.description}</p>
                          <pre>{JSON.stringify(t.schema, null, 2)}</pre>
                          <Field
                            label={tr("参数")}
                            type="area"
                            set={setArgs}
                            value={args}
                          />
                          <button
                            onClick={() =>
                              run("mcp", { id: s.id, name: t.name, args })
                            }
                          >
                            {tr("调用")}
                          </button>
                        </>
                      )}
                    </div>
                  ))}
                </section>
              ))}
            </>
          )}
          {page == 7 && (
            <>
              <section>
                <h3>Codex App Server</h3>
                <Field label={tr("工作目录")}>
                  {folder("workspace", cfg.workspace)}
                </Field>
                <p>
                  {tr(
                    "需要本机已登录的 Codex CLI。任务在独立会话运行，支持追加指令、审批、恢复和取消。也可以说“让 Codex 检查当前工程”。",
                  )}
                </p>
                {compose("codex", tr("描述开发任务，或追加修改要求…"))}
                <div className="row actions">
                  <button onClick={() => send("reset")}>
                    {tr("断开并新建会话")}
                  </button>
                </div>
              </section>
            </>
          )}
          {page == 8 && (
            <>
              <section className="barVisibility">
                <button
                  type="button"
                  role="switch"
                  aria-label={tr("显示悬浮窗")}
                  aria-checked={cfg.barEnabled !== false}
                  onClick={() =>
                    send("bar_visibility", { on: cfg.barEnabled === false })
                  }
                >
                  <PanelTop />
                  <span>
                    {tr("显示悬浮窗")}
                    <small>
                      {cfg.barEnabled === false
                        ? tr("已关闭。可在这里或右击托盘图标重新开启。")
                        : tr("立即生效。关闭后仍可使用语音和托盘菜单。")}
                    </small>
                  </span>
                  <span
                    className={
                      "switch " + (cfg.barEnabled !== false ? "on" : "")
                    }
                    aria-hidden="true"
                  >
                    <i />
                  </span>
                </button>
              </section>
              <Fold
                title={tr("悬浮窗样式与位置")}
                note={cfg.dock === "float" ? tr("自由悬浮") : tr("灵动岛")}
              >
                <section className="dockSettings">
                  <div className="dockChoices">
                    {[
                      ["island", tr("灵动岛"), tr("屏幕顶部居中，按状态展开")],
                      ["float", tr("自由悬浮"), tr("拖到屏幕内的任意位置")],
                    ].map(([v, t, desc]) => (
                      <button
                        className={(cfg.dock || "island") === v ? "active" : ""}
                        key={v}
                        onClick={() => change("dock", v)}
                      >
                        <div className={"dockSample " + v}>
                          <i />
                        </div>
                        <b>{t}</b>
                        <small>{desc}</small>
                      </button>
                    ))}
                  </div>
                  <Toggle
                    label={tr("在输入区显示回复")}
                    hint={tr(
                      "短答在原位展开，可以直接追问，不覆盖正在输入的文字。",
                    )}
                    value={cfg.showReply !== false}
                    set={(v: boolean) => change("showReply", v)}
                  />
                  <button onClick={() => send("reset_bar")}>
                    <RotateCcw />
                    {tr("复位位置")}
                  </button>
                </section>
              </Fold>
              <section className="accessSettings">
                <h3>{tr("访问权限")}</h3>
                <div className="modes" role="group" aria-label={tr("访问权限")}>
                  {[
                    ["ask", tr("逐次确认"), tr("操作前逐步核对")],
                    ["task", tr("按任务确认"), tr("一个窗口任务只问一次")],
                    ["full", tr("完全访问"), tr("自动执行已开放的操作")],
                  ].map(([key, title, desc]) => (
                    <button
                      key={key}
                      aria-pressed={(cfg.accessLevel || "ask") === key}
                      className={
                        (cfg.accessLevel || "ask") === key ? "active" : ""
                      }
                      onClick={() => change("accessLevel", key)}
                    >
                      {title}
                      <small>{desc}</small>
                    </button>
                  ))}
                </div>
                <p className={cfg.accessLevel === "full" ? "risk" : ""}>
                  {cfg.accessLevel === "full"
                    ? tr(
                        "单次看屏、点击输入、偏好、已启用的 MCP 工具和派发 Codex 任务将直接执行。可能误操作或泄露隐私。持续共享与外部请求仍需确认。",
                      )
                    : cfg.accessLevel === "task"
                      ? tr(
                          "偏好、发现工具和追加 Codex 指令可直接执行。桌面任务首次确认后，在同一窗口内最多执行六步。",
                        )
                      : tr(
                          "每次看屏、操作桌面、调用工具和修改偏好前询问。双击 Esc 可紧急停止。",
                        )}
                </p>
              </section>
              <section className="quickPrefs">
                <Toggle
                  label={tr("登录 Windows 时启动")}
                  hint={tr("在后台启动，沿用悬浮窗和聆听设置。")}
                  value={cfg.startup}
                  set={(on: boolean) => run("startup", { on })}
                />
                <Toggle
                  label={tr("主动关心")}
                  hint={tr("空闲时主动聊聊或提醒。默认不看屏。")}
                  value={cfg.proactive}
                  set={(v: boolean) => {
                    change("proactive", v);
                    if (!v && watch) send("watch");
                  }}
                />
              </section>
              <section className="appearance">
                <Field
                  label="语言 / Language"
                  value={cfg.language}
                  options={{
                    "zh-CN": "简体中文",
                    "zh-TW": "繁體中文",
                    en: "English",
                  }}
                  set={(v: string) => change("language", v)}
                />
                <Field
                  label={tr("界面主题")}
                  value={cfg.theme}
                  options={{
                    system: tr("跟随系统"),
                    light: tr("浅色"),
                    dark: tr("深色"),
                  }}
                  set={(v: string) => change("theme", v)}
                />
                <div className="swatches">
                  {[
                    ["mint", tr("薄荷")],
                    ["blue", tr("冰蓝")],
                    ["lilac", tr("紫藤")],
                    ["amber", tr("琥珀")],
                    ["rose", tr("玫瑰")],
                    ["mono", tr("石墨")],
                  ].map(([key, label]) => (
                    <button
                      key={key}
                      data-accent={key}
                      aria-pressed={cfg.accent === key}
                      onClick={() => change("accent", key)}
                    >
                      <i />
                      {label}
                    </button>
                  ))}
                </div>
              </section>
              {carePause > 0 && (
                <div className="row">
                  <span className="grow">
                    {tr("陪伴暂停至")}{" "}
                    {new Date(carePause).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </span>
                  <button onClick={() => send("resume_care")}>
                    {tr("恢复陪伴")}
                  </button>
                </div>
              )}
              <Fold
                title={tr("主动陪伴")}
                note={cfg.proactive ? tr("已开启") : tr("未开启")}
              >
                <section>
                  {!cfg.proactive && (
                    <p>
                      {tr(
                        "上方开启主动关心后，可调整频率、免打扰时段与角色聊天。",
                      )}
                    </p>
                  )}
                  {cfg.proactive && (
                    <>
                      <Toggle
                        label={tr("让角色主动聊聊")}
                        hint={tr(
                          "使用最近的对话和可用记忆生成问候，可能计费。关闭后仅用本机提醒。",
                        )}
                        value={cfg.companionAI}
                        set={(v: boolean) => change("companionAI", v)}
                      />
                      <h3>{tr("主动程度")}</h3>
                      <p>
                        {cfg.companionAI && selected("chat")
                          ? tr(
                              "有话题再开口，没接话就放慢。下方为最短发言间隔，模型可更频繁地判断，无每日上限。",
                            )
                          : tr("当前使用本机提醒。")}
                      </p>
                      <div className="modes">
                        {[
                          [
                            "low",
                            tr("低"),
                            cfg.companionAI && selected("chat")
                              ? tr("重要时刻 · 15 分钟")
                              : tr("90 分钟 · 每天最多 3 次"),
                          ],
                          [
                            "medium",
                            tr("中"),
                            cfg.companionAI && selected("chat")
                              ? tr("自然接话 · 4 分钟")
                              : tr("30 分钟 · 每天最多 6 次"),
                          ],
                          [
                            "high",
                            tr("高"),
                            cfg.companionAI && selected("chat")
                              ? tr("常在身边 · 75 秒")
                              : tr("10 分钟 · 每天最多 12 次"),
                          ],
                        ].map(([key, title, desc]) => (
                          <button
                            key={key}
                            className={cfg.careLevel === key ? "active" : ""}
                            onClick={() => change("careLevel", key)}
                          >
                            {title}
                            <small>{desc}</small>
                          </button>
                        ))}
                      </div>
                      <div className="grid">
                        {["quietStart", "quietEnd"].map((k, i) => (
                          <Field
                            key={k}
                            label={
                              i
                                ? tr("免打扰结束（小时）")
                                : tr("免打扰开始（小时）")
                            }
                            type="number"
                            value={cfg[k]}
                            set={(v: number) => change(k, v)}
                          />
                        ))}
                      </div>
                      <h3>{tr("根据窗口内容主动建议")}</h3>
                      <p>
                        {tr(
                          "只看选定的前台窗口，授权 30 分钟。按主动程度将变化画面发给对话模型，可能计费。不会自动操作或将画面写入记忆。",
                        )}
                      </p>
                      {watch ? (
                        <div className="row">
                          <span className="grow">{watch}</span>
                          <button onClick={() => send("watch")}>
                            {tr("停止看屏")}
                          </button>
                        </div>
                      ) : (
                        <div className="row">
                          <button onClick={() => send("windows")}>
                            {tr("刷新窗口")}
                          </button>
                          <select
                            className="grow"
                            aria-label={tr("共享窗口")}
                            value={target}
                            onChange={(e) => setTarget(e.target.value)}
                          >
                            <option value="">{tr("请选择目标应用")}</option>
                            {wins.map((w) => (
                              <option key={w.id} value={w.id}>
                                {w.title}
                              </option>
                            ))}
                          </select>
                          <button
                            disabled={!target || !selected("chat")}
                            onClick={() => run("watch", { window: target })}
                          >
                            {tr("查看授权")}
                          </button>
                        </div>
                      )}
                      {!selected("chat") && (
                        <p>{tr("请先验证并选用对话模型。")}</p>
                      )}
                    </>
                  )}
                </section>
              </Fold>
              <Fold title={tr("数据与权限")} note={tr("更改存储位置")}>
                <section>
                  <p>
                    {tr(
                      "录音在本机识别。对话模型会收到文字和已授权的截图，朗读服务会收到短答。本机不保存录音和截图。",
                    )}
                  </p>
                  <pre>{root}</pre>
                  <button onClick={() => run("storage", {})}>
                    <FolderOpen />
                    {tr("选择文件夹并迁移")}
                  </button>
                  <small>
                    {tr(
                      "将配置和记忆复制到新位置，校验成功后自动切换。旧目录作为备份保留。",
                    )}
                  </small>
                </section>
              </Fold>
              <section>
                <p>{tr("关闭主窗口后仍在托盘运行。")}</p>
                <button onClick={() => send("quit")}>
                  {tr("退出 Vesper")}
                </button>
              </section>
            </>
          )}
          {page === 9 && <Manual go={setPage} />}
          {taskKey && tasks[taskKey] !== undefined && (
            <section className="taskStatus" aria-live="polite">
              {tasks[taskKey] && (
                <span>
                  <Activity />
                  {tr("正在处理")} · {pages[page][0]}
                </span>
              )}
              <button className="link" onClick={() => setPage(0)}>
                <MessageCircle />
                {tr("查看对话记录")}
                <ArrowUpRight />
              </button>
            </section>
          )}
        </div>
      </main>
      {guided && (
        <Setup
          cfg={cfg}
          go={setPage}
          send={(op: string, d: any) => {
            setProblem("");
            send(op, d);
          }}
          problem={problem}
          close={() => startGuide(false)}
        />
      )}
      {notice && !guided && (
        <div className="toast" onClick={() => setNotice("")}>
          {notice}
        </div>
      )}
      {current && (
        <div className="shade">
          <Decision
            key={current.id}
            prompt={current}
            count={alert.length}
            send={send}
          />
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
