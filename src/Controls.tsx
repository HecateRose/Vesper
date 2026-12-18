import React, { useState } from "react";
import { ChevronDown, Monitor, RefreshCw } from "lucide-react";
import { tr } from "./i18n";

export function Fold({ title, note, children, initiallyOpen = false }: any) {
  const [open, setOpen] = useState(initiallyOpen);
  return (
    <details
      className="fold"
      open={open}
      onToggle={(e) => setOpen(e.currentTarget.open)}
    >
      <summary>
        {title}
        <small>{note}</small>
        <ChevronDown />
      </summary>
      {children}
    </details>
  );
}
import presets from "../engine/voices.json";
export function VoicePicker({
  value,
  set,
  items,
  load,
  disabled = false,
}: any) {
  const voices = items || presets;
  const [manual, show] = useState(false);
  return (
    <div>
      <div className="voicePreset">
        <select
          disabled={disabled}
          value={value || ""}
          aria-label={tr("选择音色")}
          onChange={(e) => {
            if (e.target.value === "manual") {
              show(true);
              return;
            }
            set(e.target.value);
            show(false);
          }}
        >
          {!Object.hasOwn(voices, value) && (
            <option value={value || ""}>{value || tr("选择音色")}</option>
          )}
          {Object.entries(voices).map(([id, name]) => (
            <option key={id} value={id}>
              {tr(String(name))}
            </option>
          ))}
          <option value="manual">{tr("自定义音色 ID")}</option>
        </select>
        {load && (
          <button onClick={load}>
            <RefreshCw />
            {tr("获取账号音色")}
          </button>
        )}
      </div>
      <details
        className="voiceOverride"
        open={manual}
        onToggle={(e) => show(e.currentTarget.open)}
      >
        <summary>Voice ID · {value || "MiniMax"}</summary>
        <input
          disabled={disabled}
          value={value || ""}
          placeholder="Voice ID"
          onChange={(e) => set(e.target.value)}
        />
      </details>
      {items && !Object.hasOwn(items, value) && (
        <small className="problem">
          {tr("列表中没有当前音色，请选择后试听。")}
        </small>
      )}
    </div>
  );
}
export function Advanced({ p, field, set }: any) {
  return (
    <Fold
      title={tr("高级参数")}
      note={p.kind === "chat" ? "Temperature · Top P · JSON" : "JSON"}
    >
      <div className="grid fields advancedOptions">
        {p.kind === "chat" && (
          <>
            {[
              "temperature",
              "top_p",
              "max_tokens",
              "frequency_penalty",
              "presence_penalty",
            ].map((k) => (
              <label className="field" key={k}>
                <span>{k}</span>
                <input
                  type="number"
                  step="any"
                  value={p[k] ?? ""}
                  placeholder={tr("使用服务商默认值")}
                  onChange={(e) => set(k, e.target.value)}
                />
              </label>
            ))}
            <label className="field">
              <span>{tr("响应方式")}</span>
              <select
                value={String(p.stream !== false)}
                onChange={(e) => set("stream", e.target.value === "true")}
              >
                <option value="true">{tr("流式")}</option>
                <option value="false">{tr("一次返回")}</option>
              </select>
            </label>
          </>
        )}
        {p.kind === "minimax" &&
          field(p, "emotion", tr("情绪"), {
            options: {
              "": tr("自动判断"),
              neutral: tr("自然"),
              happy: tr("开心"),
              sad: tr("悲伤"),
              calm: tr("平静"),
              angry: tr("生气"),
              surprised: tr("惊讶"),
            },
          })}
        {field(p, "timeout", tr("请求超时（秒）"), {
          type: "number",
          placeholder: "55",
        })}
        {field(p, "extra", tr("附加请求参数（JSON 对象）"), {
          type: "area",
          wide: true,
          placeholder:
            p.kind === "chat"
              ? '{ "reasoning_effort": "low" }'
              : '{ "language_boost": "auto" }',
          hint: tr(
            "仅填服务商支持的参数。不要填写密钥。模型和消息由程序管理。",
          ),
        })}
      </div>
    </Fold>
  );
}
export function Share({ watch, run, send, enabled }: any) {
  const [session, setSession] = useState(false);
  return (
    <section className="shareBlock">
      <h3>{tr("主动观察全屏")}</h3>
      <p>
        {tr(
          "定期将所有显示器画面发给对话模型，通知和私人内容也会入镜。按主动程度检查，可能计费。",
        )}
      </p>
      {watch ? (
        <div className="row">
          <span>{watch}</span>
          <button onClick={() => send("watch")}>{tr("停止看屏")}</button>
        </div>
      ) : (
        <div className="row">
          <select
            value={session ? "session" : "30"}
            aria-label={tr("共享时长")}
            onChange={(e) => setSession(e.target.value === "session")}
          >
            <option value="30">{tr("30 分钟")}</option>
            <option value="session">{tr("直到退出")}</option>
          </select>
          <button
            disabled={!enabled}
            onClick={() => run("watch", { window: "all", session })}
          >
            <Monitor />
            {tr("查看全屏授权")}
          </button>
        </div>
      )}
    </section>
  );
}
