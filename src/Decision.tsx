import React, { useEffect, useState, useRef } from "react";
import { MessageCircleQuestion, ShieldCheck } from "lucide-react";
import { useMic } from "./useMic";
import { tr } from "./i18n";

export interface Question {
  id: string;
  title: string;
  text: string;
  input?: boolean;
  options?: { label: string; description?: string }[];
  permanent?: boolean;
  expires?: number;
  confirmText?: string;
}
export function Decision({
  prompt,
  count,
  send,
  compact = false,
  onResize,
}: {
  prompt: Question;
  count: number;
  send: (event: string, data: any) => void;
  compact?: boolean;
  onResize?: (height: number) => void;
}) {
  const [answer, setAnswer] = useState("");
  const [voiceState, setVoiceState] = useState("");
  const mic = useMic(true, false, (_op, values) =>
    send("dictate", { id: prompt.id, ...values }),
  );
  useEffect(() => {
    function take(e: Event) {
      const d = (e as CustomEvent).detail;
      if (d.id !== prompt.id || !prompt.input) return;
      setVoiceState(d.status === "done" ? (d.text ? "" : "empty") : d.status);
      if (d.status === "done" && d.text)
        setAnswer((v) => (v ? v + " " + d.text : d.text).slice(0, 1800));
    }
    window.addEventListener("dictation", take);
    return () => window.removeEventListener("dictation", take);
  }, [prompt.id, prompt.input]);
  const [waiting, setWaiting] = useState(false);
  const [left, setLeft] = useState(120);
  const root = useRef<HTMLElement>(null);
  React.useLayoutEffect(() => {
    const node = root.current;
    if (!node || !onResize) return;
    const measure = () => onResize(node.offsetHeight);
    const observer = new ResizeObserver(measure);
    observer.observe(node);
    measure();
    return () => observer.disconnect();
  }, [onResize]);
  useEffect(() => {
    const expiry = prompt.expires || Date.now() + 120000;
    const tick = () =>
      setLeft(Math.max(0, Math.ceil((expiry - Date.now()) / 1000)));
    tick();
    const timer = window.setInterval(tick, 500);
    return () => clearInterval(timer);
  }, [prompt.expires]);
  const blocked = waiting || !left;
  const missing =
    prompt.input &&
    (!answer.trim() ||
      voiceState === "recording" ||
      voiceState === "processing");
  function decide(yes: boolean) {
    if (blocked || (yes && missing)) return;
    setWaiting(true);
    send("decision", {
      id: prompt.id,
      yes,
      ...(yes && prompt.input ? { answer: answer.trim() } : {}),
    });
  }
  return (
    <section
      ref={root}
      className={compact ? "decision compact-decision" : "modal decision"}
      role="alertdialog"
      aria-label={tr(prompt.title)}
      aria-describedby={"question-" + prompt.id}
    >
      <div className="decision-label">
        {prompt.input ? <MessageCircleQuestion /> : <ShieldCheck />}
        <h2>{tr(prompt.title)}</h2>
        {count > 1 && (
          <span className="decision-count">
            {count} {tr("项待处理")}
          </span>
        )}
        <time className={left < 16 ? "urgent" : ""} title={tr("到时自动取消")}>
          {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}
        </time>
      </div>
      <div className="question-content" tabIndex={0}>
        <pre id={"question-" + prompt.id}>{prompt.text}</pre>
        {prompt.input && !!prompt.options?.length && (
          <div className="suggestions">
            {prompt.options.map(({ label, description }, index) => (
              <button
                key={index}
                type="button"
                disabled={blocked}
                aria-label={label}
                aria-pressed={label === answer}
                onClick={() => setAnswer(label)}
              >
                <span>{label}</span>
                {description && <small>{description}</small>}
              </button>
            ))}
          </div>
        )}
      </div>
      {prompt.input && (
        <textarea
          aria-label={tr("输入你的回答")}
          maxLength={1800}
          rows={2}
          placeholder={tr("输入你的回答")}
          value={answer}
          disabled={blocked}
          onChange={(e) => setAnswer(e.target.value)}
          onKeyDown={(e) => {
            if (
              e.key === "Enter" &&
              !e.shiftKey &&
              !e.nativeEvent.isComposing
            ) {
              e.preventDefault();
              decide(true);
            }
          }}
        />
      )}
      <div className="decision-actions">
        {prompt.input && (
          <button
            {...mic}
            className={"dictate " + voiceState}
            type="button"
            disabled={blocked || voiceState === "processing"}
            title={tr("本地转写，确认后才提交")}
          >
            {tr(
              voiceState === "recording"
                ? "松手转文字"
                : voiceState === "processing"
                  ? "转写中…"
                  : voiceState === "empty"
                    ? "没听清，按住重试"
                    : "按住回答",
            )}
          </button>
        )}
        <button disabled={blocked} onClick={() => decide(false)}>
          {tr("取消")}
        </button>
        <button
          className="primary"
          disabled={blocked || missing}
          onClick={() => decide(true)}
        >
          {tr(
            prompt.input
              ? "回答"
              : prompt.permanent
                ? "确认并保存完全访问"
                : prompt.confirmText || "仅本次允许",
          )}
        </button>
      </div>
    </section>
  );
}
