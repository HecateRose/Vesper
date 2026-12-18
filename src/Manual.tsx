import { tr } from "./i18n";
import { VoicePicker } from "./Controls";
import React, { useState } from "react";
import {
  Search,
  ArrowUpRight,
  Plus,
  Minus,
  ArrowRight,
  Check,
} from "lucide-react";
export function Manual({ go }: { go: (n: number) => void }) {
  const topics = [
    [
      tr("第一次使用"),
      0,
      tr(
        "打开首页，点「开始设置」。先选支持看图的对话模型，填写对应平台的 API Key 并验证。再选择朗读声音，想先试试可以直接选 Windows 系统语音，无需另一把密钥。",
      ),
      tr(
        "API Key 是服务商提供的访问密钥。请到对应平台的开发者控制台创建，不要填账号密码。ChatGPT 或 Codex 订阅不等于 API 额度。",
      ),
    ],
    [
      tr("语音怎么开始、暂停和打断？"),
      1,
      tr(
        "默认按住麦克风说话，松手发送。按住说话会中断朗读。顶栏可暂停聆听、停止朗读或取消当前任务。双击 Esc 紧急停止全部操作。",
      ),
      tr(
        "唤醒词和自由交谈在首次启用时需点麦克风。默认重启后恢复，主动暂停后保持关闭。自由交谈会把每段转写发给对话模型，模型可保持安静。唤醒词模式在本机判断唤醒，之后 25 秒内可以继续说。",
      ),
    ],
    [
      tr("悬浮窗有问题等我确认，怎么答？"),
      8,
      tr(
        "遇到授权或提问，悬浮窗会展开。可以点选建议，也可以按住回答。检查草稿，点「回答」才会发出。授权单独选择允许或取消。",
      ),
      tr(
        "收起后点待处理标记可重新展开。提问两分钟未答会取消，关闭悬浮窗时由主窗口接收。关闭普通短答显示仍可处理请求。",
      ),
    ],
    [
      tr("请它提醒我一件事"),
      0,
      tr(
        "说「十分钟后提醒我检查进度」或「明天下午三点提醒我开会」。到点后可选完成或十分钟后，还没到点可在对话页取消。",
      ),
      tr(
        "提醒内容保存在本机。退出后不会响，重开时显示已到期事项。免打扰时只显示卡片。",
      ),
    ],
    [
      tr("先指给我看，再帮我做"),
      5,
      tr(
        "试试「圈出预览按钮」，接着说「帮我点它」。两分半内可接着操作同一窗口，切换桌面、关闭窗口或标题变化后请重新指明。",
      ),
      tr(
        "任务中点「改一下」或说「等一下」「继续」。暂停时可直接输入新要求。清除标注不会撤销已经发生的操作。",
      ),
    ],
    [
      tr("让助手调整自己"),
      8,
      tr(
        "可以说「关掉悬浮窗」「把唤醒词改成小五」「主动关心调成高」。设置回执列出实际变更。说「撤销上次设置」可撤回本次运行中最近一次助手调整。",
      ),
      tr(
        "手动改配置或重启后，旧变更可能无法撤回。密钥、持续看屏、开麦和权限档位仍由你控制。",
      ),
    ],
    [
      tr("如何减少权限弹窗？"),
      8,
      tr(
        "在偏好设置选择访问权限。逐次确认会逐步询问。按任务确认允许同一窗口连续操作，也允许直接调整偏好、发现工具和追加开发指令。",
      ),
      tr(
        "完全访问会直接执行单次看屏、桌面操作、已启用的工具和 Codex 派活。持续共享和外部请求单独授权。无法替代 Windows 或 Codex 自身权限。",
      ),
    ],
    [
      tr("灵动岛和自由悬浮窗"),
      8,
      tr(
        "在偏好设置首行切换「显示悬浮窗」。也可以将鼠标停在声波上，点右侧的 × 关闭。右击托盘图标可恢复。隐藏悬浮窗会保留聆听状态。点声波打字，回车发送，Shift + 回车换行。按 Esc 收起并保留草稿。",
      ),
      tr(
        "在偏好设置切换为自由悬浮，用左侧点阵把它拖到喜欢的位置。灵动岛可拖到其他显示器，始终返回该屏顶部。打开「在输入区显示回复」，短答就会在输入区展开，点回复可以直接接着问。",
      ),
    ],
    [
      tr("为什么有些对话模型被锁住？"),
      2,
      tr(
        "Vesper 需要同一模型处理对话和窗口画面。编辑后点「验证并选用」，只发送随机色块测试图。通过后单独保存并切换该模型，失败时保留原有服务。",
      ),
      tr(
        "换地址、模型或密钥后请重新验证。默认在本机识别语音，普通对话只发送文字。授权看屏或实时会话时会另外说明共享范围。",
      ),
    ],
    [
      tr("MiniMax 没声音怎么办？"),
      2,
      tr(
        "试听只测试当前填写的参数。对话没有声音时，先看首页右上角的「自动朗读回复」。点一下立即切换，语音和文字对话都生效。再到「模型与声音 → 朗读」确认已选方案、密钥和角色专属音色。",
      ),
      tr(
        "「长回复朗读范围」可选完整回复或仅摘要，修改后点「保存更改」。短回复会读完。只想听一条就点它旁边的喇叭，即使已关闭自动朗读也能播放。朗读使用所选服务，云端可能计费。可改用 Windows 系统语音或本地 MeloTTS。",
      ),
    ],
    [
      tr("如何换人格、让她记住偏好？"),
      3,
      tr(
        "人格页可以创建助手或导入角色卡。输入「记住我喜欢简短回复」可以手动保存偏好。角色之间的记忆独立，切换角色后短期上下文会重置。",
      ),
      tr(
        "在记忆页搜索、删除偏好或导出当前记忆。不要让助手记录密码、密钥或其他敏感信息。",
      ),
    ],
    [
      tr("说一句话让它操作"),
      5,
      tr(
        "在浏览器里说「点击 YouTube」，再问「点了吗」。Vesper 先在本机找控件，需要时才请模型看图。同名控件会列在悬浮窗。问进度不会重复点击。",
      ),
      tr(
        "“已发出”表示程序收到了动作请求，“已核实”表示读到了控件状态或新的画面证据。最近 15 分钟的结果可在同一角色、工作区和对话模型中追问。",
      ),
    ],
    [
      tr("跨窗口、改口和接管"),
      5,
      tr(
        "试说「在浏览器里点击帮助，然后切到记事本点击文件」。先完成并核对第一个窗口，再处理第二个。目标不明确会请你选择。前台操作可能切换焦点和移动鼠标。",
      ),
      tr(
        "说「等等，图例改到右边」可以改口。你主动操作键鼠时，助手会在下一步前检查并让出控制。说「继续」会重新观察。「撤销上一步」依赖目标软件支持，已发送的操作未必能撤回。",
      ),
    ],
    [
      tr("什么时候用实时会话？"),
      5,
      tr(
        "日常对话、指引和跨窗口操作都不需要额外配置。要让兼容 OpenAI Realtime 的服务边听边看，先选自由交谈并开麦，在「桌面操作」展开「实时语音与窗口」，填模型名并保存。",
      ),
      tr(
        "选一个可见窗口，确认服务商后才开始发送声音、转写、上下文和变化画面。桌面规划仍用对话模型。点悬浮窗的停止共享图标或关麦会结束会话。网络异常后需手动重开。",
      ),
    ],
    [
      tr("问候为什么提这件事？"),
      4,
      tr(
        "点问候卡的「看来源」，或在 15 分钟内问「为什么提这件事」。可以看到这次提供给助手的资料类别。日期、星期和时间直接读取 Windows。",
      ),
      tr(
        "说「忘记关于蜂蜜的记忆」，选中具体的一条再确认。忘记后清除短期上下文。提醒仍在提醒列表中单独管理。",
      ),
    ],
    [
      tr("如何请助手看窗口？"),
      5,
      tr(
        "打开目标程序，说「看看当前窗口」或「标出保存按钮」。也能在「桌面操作」手动选择应用。指引时不会点击，接着说「帮我点它」可继续操作。",
      ),
      tr(
        "助手只能处理成功捕获的窗口。最小化窗口、管理员程序和部分自绘界面可能不可用。前台和后台操作仍在实验阶段，逐步核对再确认。",
      ),
    ],
    [
      tr("如何连接 Codex？"),
      7,
      tr(
        "先安装并登录 Codex CLI，在 Codex 页选择工作目录并保存。输入「检查这个目录的测试」，也可以说「让 Codex 检查当前工程」。",
      ),
      tr(
        "核对工作区后允许本次任务。再次输入可以追加要求。要暂停朗读可说「不用念了」，终止开发任务用「取消任务」。已完成的修改不会被自动撤销。",
      ),
    ],
    [
      tr("如何连接其他工具？"),
      6,
      tr(
        "MCP 是连接工具的通用协议。没有开发需求可以跳过。连接现有服务时添加程序和参数或 HTTP 地址，启用并保存后点发现工具。",
      ),
      tr(
        "想让其他 Agent 调用 Vesper，复制页面提供的配置到对应客户端。运行期间保持 Vesper 开启。只添加可信来源，核对工具参数后再允许。",
      ),
    ],
    [
      tr("没有窗口、想退出或重置位置"),
      8,
      tr(
        "关闭主窗口会保留托盘图标。单击托盘图标重新打开，右击可以显示或隐藏悬浮窗、停止操作或彻底退出。",
      ),
      tr(
        "如果调整了显示器而找不到悬浮窗，请在偏好设置点「复位位置」。重新安装前先彻底退出。卸载默认保留本地配置与记忆。",
      ),
    ],
    [
      tr("麦克风听不见我"),
      1,
      tr(
        "选择正在使用的麦克风并点「试说 5 秒」。看到电平但没有文字时，请检查语言；完全没有电平时，检查静音、系统权限和输入设备。",
      ),
      tr(
        "试说只在本机识别。测试会停止持续聆听，保存后回到对话页点麦克风重新开始。",
      ),
    ],
    [
      tr("全屏观察与隐私"),
      5,
      tr(
        "到桌面操作页开启全屏观察，选择 30 分钟或直到退出。每次截取所有显示器的可见画面，包括私人消息，请先隐藏敏感内容。",
      ),
      tr(
        "点击悬浮窗红色图标，或说「停止看屏」即可结束。屏幕观察不会自行点击。单次任务也可直接说「看看全屏」。",
      ),
    ],
    [
      tr("换盘与备份"),
      8,
      tr(
        "在数据与权限中选择文件夹，确认后会创建独立子目录。切换盘符前请退出其他实例。",
      ),
      tr(
        "旧位置保留备份。迁移后请保持数据盘连接，勿把设置文件或数据库分享给别人。",
      ),
    ],
    [
      tr("如何让星期五更懂我？"),
      8,
      tr(
        "开启主动陪伴中的角色聊天后，助手会参考最近谈过的事，也可以保持沉默。说「稍后提醒」至少暂停半小时。",
      ),
      tr(
        "试试「把声音调慢一点」「换成冰蓝」「以后请叫我小林」。逐次确认模式会先展示要改的设置。近况会保留七天，可在记忆中删除。",
      ),
    ],
    [
      tr("让助手主动关心我"),
      8,
      tr(
        "在偏好设置开启主动关心，再展开「主动陪伴」，选择频率与免打扰时段。让角色主动聊聊会将近期对话和记忆发给模型，可能计费。关闭它可只用本机提醒。",
      ),
      tr(
        "分享单个应用时，在主动陪伴中选定窗口并确认，30 分钟内只在它位于前台时发送截图。共享全部显示器请到「桌面操作」。点击「停止看屏」随时结束。",
      ),
    ],
    [
      tr("外观与语言"),
      8,
      tr(
        "选择主题、强调色与语言，保存后悬浮窗同步变化，下次启动时同样生效。英文界面使用英文离线识别，简繁中文使用普通话识别。",
      ),
      tr(
        "默认星期五可用「星期五」唤醒，鲸鱼娘用「大肥鱼」。英文分别用 Friday 和 Whale。自定义唤醒词优先。选择与语言相符的朗读音色。",
      ),
    ],
    [
      tr("如何管理重要记忆？"),
      4,
      tr(
        "对话里说「记住」或在记忆页添加偏好。置顶可以提高回忆优先级。不同人格分开保存，项目记录还会按工作目录筛选。",
      ),
      tr(
        "删除后会清除当前短期上下文。关闭自动记忆会暂停检索和自动记录，手动保存的内容仍在本机。",
      ),
    ],
  ] as const;
  const [q, set] = useState(""),
    [item, open] = useState(0);
  return (
    <div className="manual">
      <label className="find">
        <Search />
        <input
          aria-label={tr("搜索手册")}
          placeholder={tr("搜索功能、操作或常见问题")}
          value={q}
          onChange={(e) => set(e.target.value)}
        />
      </label>
      {topics.map(([title, page, a, b], i) => {
        const expand = item === i || !!q.trim();
        if (
          ![title, a, b].join("").toLowerCase().includes(q.trim().toLowerCase())
        )
          return null;
        return (
          <article key={title}>
            <button
              className="topic"
              aria-expanded={expand}
              onClick={() => {
                set("");
                open(expand ? -1 : i);
              }}
            >
              <small>{String(i + 1).padStart(2, "0")}</small>
              {title}
              {expand ? <Minus /> : <Plus />}
            </button>
            {expand && (
              <div className="answer">
                <p>{a}</p>
                <p>{b}</p>
                <button className="link" onClick={() => go(page)}>
                  {tr("前往操作")}
                  <ArrowUpRight />
                </button>
              </div>
            )}
          </article>
        );
      })}
      {!topics.some(([title, , a, b]) =>
        [title, a, b].join("").toLowerCase().includes(q.trim().toLowerCase()),
      ) && <p>{tr("没找到相关内容，试试“语音”“模型”或“窗口”。")}</p>}
    </div>
  );
}
export function Setup({
  cfg,
  send,
  close,
  go,
  problem,
}: {
  cfg: any;
  send: any;
  close: any;
  go: any;
  problem: string;
}) {
  const [step, setStep] = useState(cfg.active.chat ? 1 : 0),
    [choice, setChoice] = useState(cfg.active.chat ? cfg.active.tts : "openai"),
    [key, setKey] = useState(""),
    [speaker, setSpeaker] = useState<string | null>(null),
    [waiting, setWaiting] = useState(false);
  const choices = cfg.providers.filter((p: any) =>
    step ? p.kind === "minimax" || p.kind === "sapi" : p.kind === "chat",
  );
  const p = choices.find((x: any) => x.id === choice) || choices[0];
  const local =
    p &&
    (p.kind === "sapi" ||
      /^http:\/\/(?:127\.0\.0\.1|localhost|\[::1\])(?=[:/]|$)/.test(p.url));
  React.useEffect(() => {
    if (problem) setWaiting(false);
  }, [problem]);
  const latest = React.useRef(0);
  React.useEffect(() => {
    const done = (e: any) => {
      if (e.detail.id !== latest.current) return;
      setWaiting(false);
      setKey("");
      setChoice(cfg.active.tts);
      if (step === 0) setStep(1);
      else close();
    };
    window.addEventListener("guided", done);
    return () => window.removeEventListener("guided", done);
  }, [step]);
  const commit = () => {
    const seq = Date.now();
    latest.current = seq;
    setWaiting(true);
    send("guided", { provider: p.id, key, voice: speaker ?? "", seq });
  };
  return (
    <div className="shade">
      <section
        className="modal guided"
        role="dialog"
        aria-modal="true"
        aria-label={tr("快速设置")}
        onKeyDown={(e) => {
          if (e.key === "Escape" && !waiting) close();
        }}
      >
        <div className="stephead">
          <span>
            {tr("快速设置")}
            {step + 1} / 2
          </span>
          <button onClick={close} disabled={waiting}>
            {tr("稍后再说")}
          </button>
        </div>
        <h2>{step ? tr("选择她的声音") : tr("选择对话模型")}</h2>
        <p>
          {step
            ? tr(
                "使用系统语音可以直接开口。喜欢 MiniMax 的音色，也可以填入自己的密钥。",
              )
            : tr(
                "只需一款能看图的模型。语音识别已经内置，不需要注册额外服务。",
              )}
        </p>
        {p ? (
          <>
            <div className="picks">
              {choices.map((v: any) => (
                <button
                  key={v.id}
                  disabled={waiting}
                  onClick={() => {
                    setChoice(v.id);
                    setKey("");
                    setSpeaker(null);
                  }}
                  className={p.id === v.id ? "active" : ""}
                >
                  <span>
                    {tr(v.name)}
                    <small>
                      {v.kind === "sapi"
                        ? tr("无需密钥")
                        : v.model || tr("未设置模型")}
                    </small>
                  </span>
                  {p.id === v.id && <Check />}
                </button>
              ))}
            </div>
            {!local && (
              <label className="field">
                <span>API Key · {tr(p.name)}</span>
                <input
                  disabled={waiting}
                  type="password"
                  autoComplete="off"
                  placeholder={
                    p.hasKey
                      ? tr("已保存，留空继续使用")
                      : tr("粘贴服务商提供的密钥")
                  }
                  value={key}
                  onChange={(e) => setKey(e.target.value)}
                />
              </label>
            )}
            {p.kind == "minimax" && (
              <VoicePicker
                disabled={waiting}
                value={speaker ?? p.voice}
                set={setSpeaker}
              />
            )}
            <p>
              {step
                ? tr("保存后可以在「模型与声音」试听。")
                : tr("验证只发送一张随机生成的测试图，可能产生少量费用。")}
            </p>
          </>
        ) : (
          <p>{tr("当前没有可选的服务，请点「自定义服务」添加。")}</p>
        )}
        {problem && (
          <p className="problem" role="alert">
            {problem}
          </p>
        )}
        <div className="row">
          {step === 1 && (
            <button
              disabled={waiting}
              onClick={() => {
                setKey("");
                setSpeaker(null);
                setChoice(cfg.active.chat);
                setStep(0);
              }}
            >
              {tr("上一步")}
            </button>
          )}
          <button
            className="link"
            disabled={waiting}
            onClick={() => {
              close();
              go(2);
            }}
          >
            {tr("自定义服务")}
          </button>
          <button
            className="primary"
            disabled={!p || waiting || (!local && !p.hasKey && !key.trim())}
            onClick={commit}
          >
            {waiting ? tr("处理中…") : step ? tr("完成设置") : tr("验证并继续")}
            <ArrowRight />
          </button>
        </div>
      </section>
    </div>
  );
}
