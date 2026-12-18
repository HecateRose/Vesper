"""Interpret explicit desktop requests once, before picking a window.

A button label is not a window title. Inputs that may be questions, a quote
or a negation stay in the regular conversation lane.
"""

import re

PREFIX = r"(?:(?:那就|顺便|麻烦你|麻烦|请你|请|替我|帮我|给我|你来|你|請|幫我|再|然后|接着|please\s+|can you\s+|could you\s+)[，, ]*)*"
VERB = r"(?:单击|點擊|点击|点开|点选|点一下|点下|点一[下次]|按一下|按下|點一下|选择|选中|click(?: on)?\s+|tap\s+|select\s+|点(?=[A-Za-z0-9「【“]))"
GUIDE = r"(?:指给我看|指一下|标出|标记|圈出|标注|指出|圈一下|框出|標註|指出來|highlight\s+|show me\s+|point (?:out|to)\s+|where is\s+)"
WINDOW = (
    r"(?:在|切到|切换到|转到|转去|换到|去|在这个|切换至|回到|到|in\s+|switch to\s+)"
)
OTHER = r"(?:双击|右键点击|输入到|在此输入|滚动|下滚|上滚|往[上下](?:滑|滚|翻)|向[上下](?:滑|滚|翻)|翻[上下]页|拖拽|拖动|拖到|切换到|标注屏幕|圈出来|操作窗口|帮我输入|双擊|double[ -]click |scroll |drag |type into |switch to )"
END = " 。.！!，,"
ENGINES = {
    "browser": r"浏览器|瀏覽器|\bbrowser\b",
    "chrome": r"谷歌浏览器|Chrome(?: 浏览器)?",
    "edge": r"Edge(?: 浏览器)?|微软浏览器",
    "firefox": r"Firefox|火狐(?:浏览器)?",
    "explorer": r"资源管理器|文件管理器|檔案總管|file explorer",
    "notepad": r"记事本|記事本|notepad",
}
TITLES = {
    "browser": r"(?:Google Chrome|Chromium|Brave|Edge|Firefox|Opera|Vivaldi|浏览器)(?:\s*[-—|].{1,38})?$",
    "chrome": r"(?:Google Chrome|Chromium)(?:\s*[-—|].{1,38})?$",
    "edge": r"(?:Microsoft Edge|Edge)$",
    "firefox": r"Firefox$",
    "notepad": r"记事本|記事本|Notepad",
    "explorer": r"资源管理器|文件管理器|檔案總管|File Explorer",
}


def stripped(text):
    return re.sub(r"^" + PREFIX, "", text.strip(END), flags=re.I).strip(END)


def window_clause(q):
    line = stripped(q)
    m = re.match(
        r"^"
        + WINDOW
        + r"(.{1,86}?)(?:窗口|程序|应用)?(?:里|中|上|内)?[，,\s]*(?="
        + VERB
        + r"|"
        + GUIDE
        + r"|"
        + OTHER
        + r"|输入|写入|填写|查找|看看|检查|帮我|把|将|按 |按下|打开|用鼠标|进行|type |press )",
        line,
        re.I,
    )
    if m and not (
        line.startswith("在")
        and re.match(r"(?:输入|写入|填写|填入|type )", line[m.end() :])
        and not re.search("窗口|程序|应用|浏览器|记事本", line[: m.end()])
    ):
        if re.fullmatch(
            r"(?:[上下左右](?:面|边|侧|角)?|[左右][上下]角|网页|图表|表格|屏幕|菜单|页面|列表|工具栏|当前页面|当前窗口|当前屏幕)",
            m[1],
        ):
            return "", line
        return m[1].strip(" 「」“”\"'，,"), stripped(line[m.end() :])
    m = re.fullmatch(
        r"(?:切换到|切到|切换至|转到|回到|switch to\s+)(.+?)(?:窗口)?", line, re.I
    )
    if m:
        return m[1].strip(" 「」“”\"'，,"), ""
    return "", line


UNDO = r"撤销(?:刚才|上一步|刚才的操作|上次操作)?|撤回上一步|还原上一步|復原|撤銷|undo(?: that| the last step)?"
REDO = r"重做|重做上一步|redo"


def reversal(text):
    _, line = window_clause(text)
    if re.fullmatch(UNDO, line, re.I):
        return "undo"
    if re.fullmatch(REDO, line, re.I):
        return "redo"
    return ""


def disallowed(text):
    _, line = window_clause(text)
    return bool(
        re.search(
            r"^(?:不要|别|不用|停止|禁止|拒绝|请勿|暂时不要|先不|先别|千万别|不许|别再|如果|假如|假设|要是|我说|我没|你说|有人说|不要再|如何|为什么|怎么|教我|说说|do not|don['’]t|never |what if|how |why )|(?:别|不要|不许|禁止|勿)(?:再|去|帮我|替我)?(?:点|输入|操作|按下|滚动|打开|切换|执行)|(?:会怎样|是什么意思|会怎么样|会发生什么|有必要吗)",
            line,
            re.I,
        )
    )


def direct(text):
    win, line = window_clause(text)
    if re.search(
        r"^(?:先别|不|别|千万别|不要|如果|假如|怎么|应该|要是|我|听说|教我|为什么|假设|请问|不许|do not|don't|how|what)|(?:怎么|如何|会不会|什么|怎么办|会发生|会怎样|会怎么样|是什么意思|是不是|能否|是否|怎么样|[吗嗎呢么？?])",
        line,
        re.I,
    ):
        return ""
    if disallowed(text):
        return ""
    if (
        not win
        and re.search(
            r"唤醒词|喚醒詞|悬浮[球窗条]|浮窗|灵动岛|主动程度|关怀频率|主动频率|人格卡|角色卡|回复长度|长回复|長回覆|朗读范围|朗讀範圍|自动朗读|自動朗讀|朗读语速|麦克风|聆听模式|配色|天蓝色主题|Vesper.{0,5}设置",
            line,
            re.I,
        )
        and not re.match(VERB, line, re.I)
    ):
        return ""
    if win and not line:
        return "drive"
    if reversal(line):
        return "drive"
    if re.match(r"^(?:" + GUIDE + r")", line, re.I):
        return "guide"
    if re.match(
        r"^(?:在.{1,36})?(?:"
        + VERB
        + r"|"
        + OTHER
        + r"|按(?:一下)?(?:回车|空格|撤销|Esc|Enter|Ctrl\+Z)$|(?:在|把|将).{1,72}(?:输入|写入|填入|改成|换成|换为|改为|设置为|放在|放到|移到|移动到|拖到|挪到)|在此粘贴|往下翻|向下翻|输入[「“\"]|更换图例|按键|press\s+)",
        line,
        re.I,
    ):
        return "drive"
    if win and re.match(r"^(?:输入|填入|填写|修改|写入|打开|type |把|将)", line, re.I):
        return "drive"
    if re.match(
        r"^(?:看一下|看下|看看|读一下|分析)[我这个当前的]*(?:屏幕|视窗|窗口|页面|全屏|整个桌面|浏览器|螢幕|視窗)|^look at (?:my |the )?(?:screen|window)",
        line,
        re.I,
    ):
        return "observe"
    return ""


def target_label(q, guide=False):
    _, line = window_clause(q)
    line = re.sub(
        r"^(?:请你|帮我|请|幫我|請)?(?:在)?(?:这个|当前|此)?(?:窗口|屏幕|界面|页面|浏览器)(?:中|上|里|内)[，, ]*",
        "",
        line,
    )
    m = re.fullmatch(r"(?:" + (GUIDE if guide else VERB) + r")\s*(.+)", line, re.I)
    if not m:
        return ""
    label = re.sub(
        r"^(?:一下|这个|那个|这一个|这一项|上面的|右边的|左边的|the\s+)",
        "",
        m[1].strip(),
        flags=re.I,
    )
    if re.search(
        r"再点|并且|然后|接着|再把|并|之后|再输入|再选择|然后按|[，、,。!?！？；;\n]| and | then |不要|别点|不用|先别|取消刚才",
        label,
        re.I,
    ):
        return ""
    label = re.sub(
        r"(?:的?按钮|按鈕|链接|連結|选项|图标|这个|一下|吧|谢谢| button| link)$",
        "",
        label,
        flags=re.I,
    ).strip(" “”“”「」『』\"'【】")
    if (
        not label
        or len(label) > 90
        or label
        in (
            "它",
            "这里",
            "这个",
            "那里",
            "这个窗口",
            "那个",
            "屏幕",
            "当前窗口",
            "它吧",
            "它一下",
            "一下",
            "看看",
        )
        or label.lower() in ("it", "that", "this")
    ):
        return ""
    return label


def write_spec(text):
    _, line = window_clause(text)
    m = re.fullmatch(
        r"(?:在|往|给)(.{1,54}?)(?:输入框|文本框|字段)?(?:中|里|内)?(?:写入|填写|填入|输入)[：: ]*[「“\"](.{1,512})[」”\"]",
        line,
    )
    if not m:
        m = re.fullmatch(
            r"(?:把|将)(.{1,54}?)(?:输入框|文本框|字段)(?:改成|设为|改为)[：: ]*[「“\"](.{1,512})[」”\"]",
            line,
        )
    return (m[1].strip("「」“” "), m[2]) if m else None


def pick_rows(text, rows):
    hint, tail = window_clause(text)
    # A title must be an explicit application reference. A web page named
    # like a link on a different page must not steal an ordinary click.
    if not hint:
        m = re.search(
            r"^(?:打开|看看|看一下|操作|使用)(浏览器|资源管理器|记事本|chrome|edge|firefox)(?:窗口)?",
            stripped(text),
            re.I,
        )
        hint = m[1] if m else ""
    if hint in (
        "当前",
        "这个",
        "此",
        "这里",
        "这里的",
        "当前的",
        "当前浏览器",
        "当前页面",
        "前台",
        "窗口",
        "页面",
        "这个浏览器",
        "当前的窗口",
        "当前应用",
        "我的",
        "我的屏幕",
        "屏幕",
        "此处",
        "这个页面",
        "表格",
        "此页",
        "图上",
        "当前屏幕",
    ):
        hint = ""
    if not hint:
        return "", rows[:1]
    exact = [r for r in rows if r["title"].casefold() == hint.casefold()]
    if exact:
        return hint, exact
    for alias, pat in ENGINES.items():
        if re.fullmatch(pat, hint, re.I):
            return hint, [
                r
                for r in rows
                if re.search(TITLES[alias], r["title"], re.I)
                or alias == "explorer"
                and r.get("className") == "CabinetWClass"
            ]
    return hint, [r for r in rows if hint.casefold() in r["title"].casefold()]


def choose_window(app, text, rows):
    hint, matches = pick_rows(text, rows)
    if len(matches) == 1:
        return matches[0]["id"]
    if not rows:
        raise ValueError("请先打开想让我查看的窗口")
    if app is None:
        raise ValueError("没有唯一匹配的窗口，请指定应用。")
    en = app.store.cfg["language"] == "en"
    candidates = (matches or rows)[:12]
    labels = {
        f"{i + 1} · {row['title']}": row["id"] for i, row in enumerate(candidates)
    }
    response = app.approve(
        "Choose a window" if en else "选择要操作的窗口",
        (
            ("Several windows match " if matches else "No exact match for ")
            + hint
            + ". Pick the intended window."
        )
        if en
        else (
            (f"有多个窗口符合「{hint}」。" if matches else f"没有找到「{hint}」。")
            + "请选择这次要操作的窗口。"
        ),
        True,
        options=list(labels),
    )
    if response not in labels:
        raise ValueError("未选中目标窗口，已停止。")
    return labels[response]


def segments(text):
    """Only explicit, named transitions. Never split typed or quoted text."""
    if "\n" in text:
        return [text]
    # Find transitions only outside quoted material. A typed sentence such
    # as “然后切到浏览器点击保存” is never split into executable actions.
    marker = {"「": "」", "“": "”", '"': '"', "『": "』"}
    masked = []
    close = ""
    for ch in text:
        if close:
            masked.append("_")
            if ch == close:
                close = ""
        elif ch in marker:
            close = marker[ch]
            masked.append("_")
        else:
            masked.append(ch)
    if close:
        return [text]
    visible = "".join(masked)
    # A free-form text entry without quotes owns the remainder of the turn.
    if re.search(r"(?:输入(?!框)|写入|填入|type\s)\s*[：: ]*[^_：:\s]", visible, re.I):
        return [text]
    delimiter = re.compile(
        r"\s*[，,。;；]?\s*(?:然后|再|接着|随后|and then |then )\s*(?=切换到|切到|回到|转去|换到|在.{1,40}(?:窗口|里|中|上)|switch to )",
        re.I,
    )
    parts = []
    start = 0
    for cut in delimiter.finditer(visible):
        parts.append(text[start : cut.start()].strip())
        start = cut.end()
    parts.append(text[start:].strip())
    if (
        len(parts) > 1
        and direct(parts[0]) == "drive"
        and all(window_clause(p)[0] and direct(p) == "drive" for p in parts[1:])
        and parts[0].strip()
    ):
        return parts
    return [text]
