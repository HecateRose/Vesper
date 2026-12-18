import {
  CheckCircle2,
  MousePointer2,
  CirclePause,
  Radio,
  Mic,
  MonitorOff,
  X,
  ChevronRight,
  Eye,
  CircleAlert,
} from "lucide-react";
import { tr } from "./i18n";

export function phase(d: any, steering?: any) {
  if (steering?.paused) return tr("已暂停，等你继续");
  if (steering?.note === "listen") return tr("听你说完再操作");
  if (d?.state === "checking")
    return tr(d.verb === "click" ? "已点击，正在核对" : "正在核对结果");
  if (steering?.note === "locate") return tr("正在找控件");
  if (steering?.note === "act") return tr("准备操作");
  if (steering?.note === "verify") return tr("核对结果");
  return tr(
    (
      {
        locating: "正在找目标",
        sending: "正在执行",
        verified: "已核实",
        sent: "已操作，结果待确认",
        uncertain: "未收到可靠回执",
        failed: "未完成",
        observed: d?.mode === "guide" ? "已标出" : "已查看",
        skipped: "未执行操作",
        cancelled: "已取消",
      } as any
    )[d?.state] || "查看画面",
  );
}

export function SessionLine({
  steering,
  receipt,
  send,
  sharing,
  partial,
}: any) {
  if (!steering && !receipt && !sharing && !partial) return null;
  const waiting = steering?.paused;
  const kind = partial ? tr("听到") : phase(receipt, steering);
  const Icon = partial
    ? Mic
    : waiting
      ? CirclePause
      : receipt?.state === "verified"
        ? CheckCircle2
        : ["failed", "uncertain", "sent", "skipped"].includes(receipt?.state)
          ? CircleAlert
          : ["guide", "observe"].includes(receipt?.mode)
            ? Eye
            : MousePointer2;
  const target =
    partial ||
    [receipt?.target, steering?.title || steering?.goal]
      .filter(Boolean)
      .join(" · ") ||
    sharing?.scope ||
    "";
  const reason = sharing?.recipient;
  return (
    <div className="session-line" aria-live="polite">
      <Icon />
      <div className="session-text">
        <b>{kind}</b>
        <span title={target}>{target}</span>
        {reason && (
          <small title={reason}>
            {tr("画面发给")} {reason}
          </small>
        )}
      </div>
      {steering && (
        <>
          <button
            onClick={() =>
              send("steer", { action: waiting ? "resume" : "pause" })
            }
          >
            {tr(waiting ? "继续操作" : "暂停操作")}
          </button>
          <button
            className="session-stop"
            title={tr("取消操作")}
            aria-label={tr("取消操作")}
            onClick={() => send("cancel", { kind: "desktop" })}
          >
            <X />
          </button>
        </>
      )}
    </div>
  );
}

export function LiveControls({
  cfg,
  live,
  wins,
  win,
  setWin,
  run,
  send,
  change,
  mic,
  go,
  enabled,
  dirty,
}: any) {
  const options = cfg.providers.filter((p: any) => p.kind === "chat");
  return (
    <section className="live-form">
      <p>
        {tr(
          "默认使用本机识别。可选的实时会话会向所选服务发送麦克风语音、转写和指定窗口的变化画面。仅适用于兼容 OpenAI Realtime 的 WebSocket 服务。",
        )}
      </p>
      {live ? (
        <div className="line">
          <span>
            {live.recipient} · {live.scope}
          </span>
          <button onClick={() => send("realtime")}>
            <MonitorOff />
            {tr("结束实时会话")}
          </button>
        </div>
      ) : (
        <>
          <div className="live-fields">
            <label>
              {tr("实时服务商")}
              <select
                value={cfg.liveProvider || ""}
                onChange={(e) => change("liveProvider", e.target.value)}
              >
                <option value="">{tr("当前对话供应商")}</option>
                {options.map((p: any) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              {tr("实时模型名称")}
              <input
                value={cfg.liveModel || ""}
                placeholder="gpt-realtime"
                spellCheck={false}
                maxLength={126}
                onChange={(e) => change("liveModel", e.target.value)}
              />
            </label>
          </div>
          <div className="row">
            <select
              aria-label={tr("实时共享窗口")}
              value={win === "all" ? "" : win}
              onChange={(e) => setWin(e.target.value)}
            >
              <option value="auto">{tr("刚才使用的窗口")}</option>
              {win === "all" && (
                <option value="">{tr("请选择一个窗口")}</option>
              )}
              {wins.map((w: any) => (
                <option key={w.id} value={w.id}>
                  {w.title}
                </option>
              ))}
            </select>
            <button onClick={() => send("windows")}>{tr("刷新")}</button>
          </div>
          <div className="row">
            {!enabled ? (
              <button onClick={() => go(2)}>
                {tr("配置对话模型")}
                <ChevronRight />
              </button>
            ) : cfg.mode !== "free" || !mic ? (
              <button onClick={() => go(1)}>
                {tr("先开启自由交谈和麦克风")}
                <ChevronRight />
              </button>
            ) : (
              <button
                className="primary"
                disabled={
                  !cfg.liveModel?.trim() || !win || win === "all" || dirty
                }
                onClick={() => run("realtime", { window: win })}
              >
                <Radio />
                {tr("开始实时会话")}
              </button>
            )}
            {dirty && <small>{tr("请先保存更改，再测试或执行。")}</small>}
          </div>
        </>
      )}
    </section>
  );
}

export function Timing({ metrics }: any) {
  if (!metrics || !Object.keys(metrics).length) return null;
  return (
    <div className="timing-rows">
      <p>{tr("从说完或提交文字开始计时，只显示本次实际经过的环节。")}</p>
      {Object.entries({
        asrMs: "识别完成",
        decisionMs: "确定意图",
        actionMs: "首次动作",
        audioMs: "开始播报",
      })
        .filter(([key]) => metrics[key] != null)
        .map(([key, name]) => (
          <div key={key}>
            <span>{tr(name)}</span>
            <b>{metrics[key]} ms</b>
          </div>
        ))}
    </div>
  );
}
