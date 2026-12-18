import { phase } from "./Session";
import { Decision } from "./Decision";
import { tr } from "./i18n";
import { useMic } from "./useMic";
import React, { useEffect, useState, useRef } from "react";
import { invoke } from "@tauri-apps/api/core";
import { getCurrentWindow } from "@tauri-apps/api/window";
import {
  MonitorOff,
  ArrowUp,
  ChevronDown,
  Ellipsis,
  GripVertical,
  Mic,
  Square,
  AudioLines,
  X,
  Keyboard,
  ArrowUpRight,
} from "lucide-react";
const native = "__TAURI_INTERNALS__" in window;
type Pair = [number, number];
function readAnchor(island: boolean): Pair | null {
  try {
    const value = JSON.parse(
      localStorage.getItem(island ? "vesper.dock" : "vesper.float") || "null",
    );
    if (
      Array.isArray(value) &&
      value.length == 2 &&
      value.every(Number.isSafeInteger)
    )
      return value as Pair;
  } catch {}
  return null;
}
function usePlacement(
  island: boolean,
  width: number,
  height: number,
  reset: number,
) {
  const current = useRef({ w: 148, h: 40 });
  const drag = useRef<Pair | null>(null);
  const aim = useRef({ width, height, island });
  const anchor = useRef<Pair | null>(readAnchor(island));
  const priorReset = useRef(reset);
  const scheduled = useRef(0);
  const [ready, setReady] = useState(!native);
  const moving = useRef(false);
  const request = useRef(() => {});
  useEffect(() => {
    if (!native) return;
    const w = getCurrentWindow();
    let live = true,
      started = false,
      busy = false,
      again = false,
      last = 0;
    const frame = async (time: number) => {
      scheduled.current = 0;
      if (!live) return;
      if (busy) {
        again = true;
        return;
      }
      busy = true;
      const goal = aim.current,
        model = current.current;
      const dt = Math.min(48, Math.max(4, time - last));
      last = time;
      const u =
        !started || matchMedia("(prefers-reduced-motion: reduce)").matches
          ? 1
          : 1 - Math.exp(-dt / 62);
      model.w += (goal.width - model.w) * u;
      model.h += (goal.height - model.h) * u;
      if (Math.abs(goal.width - model.w) < 0.65) model.w = goal.width;
      if (Math.abs(goal.height - model.h) < 0.65) model.h = goal.height;
      try {
        const next = await invoke<Pair>("layout_bar", {
          width: model.w,
          height: model.h,
          island: goal.island,
          drag: drag.current,
          anchor: anchor.current,
        });
        if (live && goal.island === aim.current.island) {
          if (!started) {
            await invoke("reveal_bar");
            started = true;
            setReady(true);
          }
          anchor.current = next;
          if (
            !drag.current &&
            model.w === goal.width &&
            model.h === goal.height
          )
            localStorage.setItem(
              goal.island ? "vesper.dock" : "vesper.float",
              JSON.stringify(next),
            );
        }
      } catch (err) {
        console.warn("layout", err);
      } finally {
        busy = false;
        if (live && (again || model.w != goal.width || model.h != goal.height))
          request.current();
        again = false;
      }
    };
    request.current = () => {
      if (live && !scheduled.current)
        scheduled.current = requestAnimationFrame(frame);
    };
    void frame(performance.now());
    const onChange = () => request.current();
    const sub = w.onScaleChanged(onChange);
    const move = w.onMoved(() => {
      if (!drag.current && Date.now() - movingSince.current > 500) onChange();
    });
    const timer = setInterval(() => {
      if (!document.hidden && !drag.current) request.current();
    }, 1800);
    return () => {
      live = false;
      clearInterval(timer);
      cancelAnimationFrame(scheduled.current);
      sub.then((f) => f());
      move.then((f) => f());
    };
  }, []);
  const movingSince = useRef(0);
  useEffect(() => {
    anchor.current = readAnchor(island);
    if (reset !== priorReset.current) {
      priorReset.current = reset;
      anchor.current = null;
      localStorage.removeItem(island ? "vesper.dock" : "vesper.float");
    }
    request.current();
  }, [island, reset]);
  useEffect(() => {
    aim.current = { width, height, island };
    movingSince.current = Date.now();
    request.current();
  }, [width, height, island]);
  return {
    ready,
    handlers: {
      onPointerDown: (e: React.PointerEvent<HTMLSpanElement>) => {
        if (e.button !== 0) return;
        moving.current = true;
        e.currentTarget.setPointerCapture(e.pointerId);
        drag.current = [
          e.clientX - window.innerWidth / 2,
          e.clientY - window.innerHeight / 2,
        ];
      },
      onPointerMove: () => {
        if (moving.current) {
          movingSince.current = Date.now();
          request.current();
        }
      },
      onLostPointerCapture: () => {
        moving.current = false;
        drag.current = null;
        movingSince.current = Date.now();
        request.current();
      },
    },
  };
}
export function Float({
  cfg,
  capture,
  voice,
  mic,
  send,
  info,
  reading,
  reply,
  busy,
  tasks,
  alerts,
  due,
  steering,
  mark,
  kind,
  reset,
  watch,
  openHome,
  partial,
  live,
  sharing,
  receipt,
}: any) {
  const micHandlers = useMic(cfg?.mode === "push", mic, send);
  const island = cfg.dock !== "float";
  const request = alerts[0];
  const [foldedId, fold] = useState("");
  const [questionHeight, setQuestionHeight] = useState(144);
  const folded = request && foldedId === request.id;
  const question = !!request && !folded;
  const timerDue = due[0];
  const [hideTimer, hideDue] = useState("");
  const [inspectTimer, inspectDue] = useState("");
  const showReply =
    (cfg.showReply !== false ||
      ["desktop", "progress", "summary"].includes(kind)) &&
    kind !== "reminder";

  const activeTask = tasks.desktop
    ? "desktop"
    : tasks.mcp
      ? "mcp"
      : tasks.codex
        ? "codex"
        : "chat";
  const [draft, setDraft] = useState(""),
    [typing, setTyping] = useState(false),
    [hover, setHover] = useState(false),
    [pin, setPin] = useState(false),
    [dismiss, setDismiss] = useState(false);
  const timerVisible =
    timerDue &&
    !request &&
    hideTimer !== timerDue.id &&
    (!steering || inspectTimer === timerDue.id) &&
    !typing;
  useEffect(() => {
    hideDue("");
    inspectDue("");
  }, [timerDue?.id, timerDue?.due]);
  const ref = useRef<HTMLTextAreaElement>(null);
  const timer = useRef<number>(0);
  useEffect(() => () => clearTimeout(timer.current), []);
  const preview =
    !!partial &&
    !request &&
    !timerVisible &&
    !typing &&
    !dismiss &&
    cfg.showReply !== false;
  const show =
    !preview &&
    (showReply || kind === "source" || (kind === "care" && !cfg.speaking)) &&
    !!reply &&
    ((reading && info === reply) || pin || typing || voice) &&
    !dismiss;
  const hint =
    !preview &&
    reading &&
    !dismiss &&
    !show &&
    info !== reply &&
    info &&
    info !== tr("正在想…");
  const desk = !!steering && (!dismiss || steering.paused || typing);
  const care =
    kind === "care" &&
    !!reply &&
    (reading || voice) &&
    !dismiss &&
    !typing &&
    !desk;
  const stepText = phase(receipt, steering);
  useEffect(() => {
    if (partial && cfg.showReply !== false) setDismiss(false);
  }, [!!partial, cfg.showReply]);
  useEffect(() => {
    if (steering?.paused) setDismiss(false);
  }, [steering?.paused]);
  useEffect(() => {
    if (steering) setDismiss(false);
  }, [!!steering]);
  const expanded =
    question ||
    timerVisible ||
    (!request && (typing || preview || show || !!hint || desk || care));
  const answer = useRef<HTMLButtonElement>(null);
  const [answerHeight, resize] = useState(27);
  React.useLayoutEffect(() => {
    if (!answer.current) return;
    const node = answer.current;
    const measure = () => resize(node.offsetHeight);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(node);
    return () => observer.disconnect();
  }, [!!(preview || show || hint)]);
  const wide =
    expanded || !!request || (capture && !mic) || busy || hover || voice;
  const canHide = hover && !expanded && !request && !voice && !busy;
  const baseWidth = expanded
    ? 460
    : wide
      ? cfg.language === "en"
        ? 256
        : 226
      : island
        ? 148
        : 160;
  const width =
    baseWidth +
    (canHide ? 30 : 0) +
    ((watch || live) && !expanded ? 30 : 0) +
    (mark && !expanded ? 30 : 0) +
    (timerDue && !expanded && !request ? 32 : 0);
  const height = timerVisible
    ? 144
    : question
      ? Math.min(320, 52 + questionHeight)
      : expanded
        ? 48 +
          (preview || show || hint ? answerHeight : 0) +
          (typing ? 38 : 0) +
          (care ? 37 : 0) +
          (desk ? 55 : 0)
        : wide
          ? 48
          : island
            ? 40
            : 42;
  const { ready, handlers } = usePlacement(island, width, height, reset);
  useEffect(() => {
    if (reading) setDismiss(false);
  }, [reading, info, reply]);
  useEffect(() => {
    if (typing && !request && cfg.barEnabled !== false) {
      ref.current?.focus();
      if (native) void getCurrentWindow().setFocus();
    }
  }, [typing, request]);
  const wasVisible = useRef(cfg.barEnabled !== false);
  useEffect(() => {
    if (cfg.barEnabled === false && wasVisible.current) {
      clearTimeout(timer.current);
      setHover(false);
      // New requests fall back through the tray bridge. Move a request
      // already on screen to the main window if the bar is hidden mid-turn.
      if (request || timerVisible) openHome();
    }
    wasVisible.current = cfg.barEnabled !== false;
  }, [cfg.barEnabled, request, timerVisible]);
  function close() {
    if (timerVisible) {
      hideDue(timerDue.id);
      inspectDue("");
    }
    setTyping(false);
    setPin(false);
    setDismiss(true);
    setHover(false);
  }
  function submit() {
    if (!draft.trim()) {
      close();
      return;
    }
    send("ask", { text: draft.trim() });
    setDraft("");
    close();
  }
  const status = timerVisible
    ? tr("时间到了")
    : request
      ? tr(request.input ? "等待你回答" : "需要你确认")
      : voice
        ? tr("正在朗读")
        : busy
          ? tasks.desktop
            ? stepText
            : tasks.mcp
              ? tr("工具执行中")
              : tasks.codex
                ? "Codex"
                : tr("正在处理")
          : capture || mic
            ? tr("正在听")
            : cfg.mode == "push"
              ? tr("按住说话")
              : tr("点击聆听");
  const micLabel =
    cfg.mode === "push"
      ? tr("按住说话")
      : mic
        ? tr("暂停聆听")
        : tr("开始聆听");
  const stop = () => {
    send(voice ? "cut" : "cancel", voice ? {} : { kind: activeTask });
    close();
  };
  return (
    <div
      className={
        "float-root " +
        cfg.theme +
        " " +
        (island ? "island" : "floating") +
        (expanded ? " expanded" : "") +
        (ready ? " ready" : "")
      }
      data-accent={cfg.accent}
      lang={cfg.language}
      onMouseOver={(e) => {
        // Keep the pointer over the mic, grip and stop/home buttons until clicked.
        clearTimeout(timer.current);
        if (
          !hover &&
          (!capture || mic) &&
          (e.target as HTMLElement).closest(".middle")
        ) {
          timer.current = window.setTimeout(() => setHover(true), 200);
        }
      }}
      onMouseLeave={() => {
        clearTimeout(timer.current);
        timer.current = window.setTimeout(() => setHover(false), 230);
      }}
      onContextMenu={(e) => {
        e.preventDefault();
        openHome();
      }}
    >
      <div className="float-head">
        <span
          {...handlers}
          title={island ? tr("拖到另一块屏幕的顶部") : tr("拖动悬浮窗")}
          className="handle"
        >
          <GripVertical />
        </span>
        {timerDue && !request && !timerVisible && (
          <button
            title={tr("我的提醒")}
            onClick={() => {
              hideDue("");
              inspectDue(timerDue.id);
              setTyping(false);
            }}
          >
            {due.length}
          </button>
        )}
        {mark && !request && (
          <button title={tr("清除标注")} onClick={() => send("clear_mark")}>
            <X />
          </button>
        )}
        {live && (
          <button
            className="sharing"
            title={
              live.scope + " → " + live.recipient + " · " + tr("结束实时会话")
            }
            aria-label={tr("结束实时会话")}
            onClick={() => send("realtime")}
          >
            <MonitorOff />
          </button>
        )}
        {watch && (
          <button
            className="sharing"
            title={tr("停止看屏") + " · " + watch}
            aria-label={tr("停止看屏")}
            onClick={() => send("watch")}
          >
            <MonitorOff />
          </button>
        )}
        <button
          type="button"
          aria-label={micLabel}
          title={micLabel}
          className={"voice-trigger " + (capture || mic ? "live" : "")}
          {...micHandlers}
        >
          {capture || mic ? <AudioLines /> : <Mic />}
        </button>
        <button
          className="middle"
          title={
            request ? tr(folded ? "重新展开请求" : "收起请求") : tr("输入文字")
          }
          onClick={() => {
            if (request) {
              fold(folded ? "" : request.id);
              return;
            }
            setTyping(true);
            setDismiss(false);
            ref.current?.focus();
          }}
        >
          <span
            className={
              "mini-wave " + (capture || voice || busy ? "playing" : "")
            }
          >
            {[5, 13, 22, 10, 17, 8, 4].map((n, i) => (
              <i
                key={i}
                style={{ height: n, animationDelay: -0.123 * i + "s" }}
              />
            ))}
          </span>
          {wide && (
            <span className="shortstatus">
              {request || timerVisible
                ? status
                : typing
                  ? tr("文字输入")
                  : show || care
                    ? cfg.roles?.find((r: any) => r.id === cfg.persona)?.name ||
                      "Vesper"
                    : hint && kind === "error"
                      ? tr("处理失败")
                      : hint && kind === "notice"
                        ? tr("有新提醒")
                        : status}
            </span>
          )}
        </button>
        {expanded && (
          <button title={tr("打开主窗口")} onClick={openHome}>
            <ArrowUpRight />
          </button>
        )}
        {!expanded && !request && hover && (
          <button title={tr("键盘输入")} onClick={() => setTyping(true)}>
            <Keyboard />
          </button>
        )}
        {(voice || busy) && !request && (
          <button
            title={voice ? tr("停止朗读") : tr("取消任务")}
            onClick={stop}
          >
            <Square />
          </button>
        )}
        {request ? (
          <button
            title={tr(folded ? "重新展开请求" : "收起请求")}
            onClick={() => fold(folded ? "" : request.id)}
          >
            <ChevronDown
              style={{ transform: folded ? "rotate(180deg)" : "" }}
            />
          </button>
        ) : expanded ? (
          <button title={tr("收起 · 保留草稿")} onClick={close}>
            <ChevronDown />
          </button>
        ) : (
          !(voice || busy) && (
            <button title={tr("打开 Vesper")} onClick={openHome}>
              <Ellipsis />
            </button>
          )
        )}
        {canHide && (
          <button
            type="button"
            title={tr("关闭悬浮窗，可从托盘恢复")}
            aria-label={tr("关闭悬浮窗")}
            onClick={() => send("bar_visibility", { on: false })}
          >
            <X />
          </button>
        )}
      </div>
      {request && (
        <div hidden={!question} className="question-wrap">
          <Decision
            compact
            key={request.id}
            prompt={request}
            count={alerts.length}
            send={send}
            onResize={setQuestionHeight}
          />
        </div>
      )}
      {timerVisible && (
        <div className="timer-card" role="alert">
          <p tabIndex={0}>{timerDue.body}</p>
          <div className="care-actions">
            <button
              onClick={() =>
                send("reminder", { action: "done", id: timerDue.id })
              }
            >
              {tr("完成")}
            </button>
            <button
              onClick={() =>
                send("reminder", { action: "later", id: timerDue.id })
              }
            >
              {tr("十分钟后")}
            </button>
            <button onClick={close}>{tr("收起")}</button>
          </div>
        </div>
      )}
      <div
        className="float-editor"
        hidden={!expanded || !!request || !!timerVisible}
      >
        {desk && (
          <div className="desk-flow" aria-live="polite">
            <div>
              <b>
                {stepText} · {Math.min(6, steering.step || 0)}/6
              </b>
              <span title={steering.goal}>
                {[
                  receipt?.target || steering.goal,
                  sharing?.recipient || steering.title,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
            </div>
            {!steering.external && !typing && (
              <button onClick={() => setTyping(true)}>{tr("改一下")}</button>
            )}
            <button
              onClick={() =>
                send("steer", { action: steering.paused ? "resume" : "pause" })
              }
            >
              {tr(steering.paused ? "继续操作" : "暂停操作")}
            </button>
          </div>
        )}
        {(preview || show || hint) && (
          <button
            ref={answer}
            className="float-answer"
            aria-live="polite"
            title={tr("点击继续输入")}
            onClick={() => {
              setTyping(true);
              setPin(true);
            }}
          >
            {preview ? partial : show ? reply : info}
          </button>
        )}
        {care && (
          <div className="care-actions">
            <button
              onClick={() => {
                setTyping(true);
                setPin(true);
              }}
            >
              {tr("接着聊")}
            </button>
            <button
              onClick={() => {
                if (voice) send("cut");
                send("snooze");
                close();
              }}
            >
              {tr("暂停半小时")}
            </button>
            <button
              onClick={() => {
                send("ask", { text: tr("为什么提这件事") });
                close();
              }}
            >
              {tr("看来源")}
            </button>
            <button onClick={close}>{tr("知道了")}</button>
          </div>
        )}
        {typing && (
          <div className="float-type">
            <textarea
              ref={ref}
              rows={1}
              aria-label={tr("悬浮窗输入")}
              placeholder={tr(steering ? "直接输入修改要求…" : "输入消息…")}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.nativeEvent.isComposing) return;
                if (e.key == "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  submit();
                }
                if (e.key == "Escape") close();
              }}
            />
            <button
              onClick={submit}
              aria-label={draft ? tr("发送") : tr("收起")}
            >
              {draft ? <ArrowUp /> : <X />}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
