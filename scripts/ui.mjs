import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
const cfg = JSON.parse(
  execFileSync(
    ".venv/Scripts/python.exe",
    [
      "-c",
      'import sys,json;sys.path.insert(0,"engine");from core import defaults;print(json.dumps(defaults()))',
    ],
    { encoding: "utf8" },
  ),
);
const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  const errors = [],
    page = await browser.newPage({ viewport: { width: 1020, height: 702 } });
  page.on("pageerror", (e) => errors.push(String(e)));
  await page.route("**/*", (route) => {
    const p = new URL(route.request().url()).pathname.slice(1);
    const f = path.join("dist", p || "index.html");
    return fs.existsSync(f) ? route.fulfill({ path: f }) : route.abort();
  });
  await page.addInitScript((cfg) => {
    const q = new URLSearchParams(location.search);
    if (q.has("boot") && q.has("theme")) {
      window.__VESPER_APPEARANCE__ = {
        theme: q.get("theme"),
        accent: q.get("accent"),
        language: q.get("language"),
      };
    }
    const event = (d) =>
      window.dispatchEvent(new CustomEvent("local", { detail: d }));
    window.addEventListener("preview", ({ detail: d }) => {
      if (q.has("boot") && d.op === "config") return;
      if (d.op === "save") event({ event: "mic", on: false });
      if (d.op == "config" || d.op == "save")
        event({
          event: "config",
          cfg: d.cfg || cfg,
          facts: [],
          root: "Vesper",
          engine: "VesperEngine.exe",
        });
      if (d.op == "guided") {
        if (d.key === "reject")
          setTimeout(() => event({ event: "error", text: "验证未通过" }), 45);
        else event({ event: "guided", id: d.seq });
      }
      (window.actions ??= []).push(d);
      if (d.op === "verify_draft") {
        const updated = {
          ...cfg,
          active: { ...cfg.active, chat: d.id },
          providers: cfg.providers.map((p) =>
            p.id === d.id ? { ...d.draft, verified: true, hasKey: true } : p,
          ),
        };
        for (const p of updated.providers) delete p.key;
        event({ event: "config", cfg: updated, facts: [], verifiedId: d.id });
        event({ event: "verified_end", id: d.id });
      }
      if (d.op === "auto_read") event({ event: "auto_read", on: d.on });
      if (d.op === "bar_visibility")
        event({ event: "bar_visibility", on: d.on });
      if (d.op === "listen") event({ event: "mic", on: d.on });
      if (d.op === "push") (window.pushEvents ??= []).push(d.on);
      if (d.op == "ask")
        event({
          event: "reply",
          spoken_text: "嗯，我在。",
          display_text: "嗯，我在。",
        });
    });
  }, cfg);
  // Stall the engine to compare the first frame with the fully loaded window.
  for (const [theme, accent, language, colorScheme] of [
    ["light", "blue", "zh-CN", "dark"],
    ["dark", "lilac", "en", "light"],
    ["system", "amber", "zh-TW", "dark"],
    ["system", "mint", "en", "light"],
    ["light", "mono", "en", "light"],
    ["dark", "rose", "zh-CN", "light"],
  ]) {
    await page.emulateMedia({ colorScheme });
    await page.goto(
      "http://localhost/?boot&" +
        new URLSearchParams({ theme, accent, language }),
    );
    const loading = page.locator(".loading");
    await loading.waitFor();
    assert.equal(await loading.getAttribute("lang"), language);
    assert.equal(await loading.getAttribute("data-accent"), accent);
    if (language === "en")
      assert.match(await loading.innerText(), /Connecting to local service/);
    const sample = (el) => [
      getComputedStyle(el).backgroundColor,
      getComputedStyle(el.querySelector(".wordmark svg")).color,
    ];
    const before = await loading.evaluate(sample);
    assert.equal(
      before[0],
      (theme === "system" ? colorScheme : theme) === "dark"
        ? "rgb(17, 19, 21)"
        : "rgb(250, 251, 250)",
    );
    assert.equal(
      await page
        .locator(".loading .wave i")
        .first()
        .evaluate((el) => getComputedStyle(el).backgroundColor),
      before[1],
    );
    await page.screenshot({ path: ".tools/boot-" + accent + ".png" });
    await page.evaluate(
      (cfg) =>
        window.dispatchEvent(
          new CustomEvent("local", {
            detail: { event: "config", cfg, facts: [] },
          }),
        ),
      { ...cfg, theme, accent, language },
    );
    assert.deepEqual(await page.locator(".shell").evaluate(sample), before);
  }
  await page.goto("http://localhost/?boot");
  await page.locator(".loading.light[data-accent=blue]").waitFor();
  await page.emulateMedia({ colorScheme: "light" });
  console.log(
    "Initial theme, saved accent, system styles and languages passed",
  );
  await page.goto("http://localhost/");
  await page.waitForSelector(".hero");
  await page.waitForTimeout(420);
  await page.screenshot({ path: ".tools/first.png" });
  const autoRead = page.getByRole("button", {
    name: "自动朗读回复",
    exact: true,
  });
  await autoRead.click();
  assert.equal(await autoRead.getAttribute("aria-pressed"), "false");
  await page.locator(".compose input").first().fill("你好");
  await page.locator(".compose button").first().click();
  await page
    .getByRole("button", { name: "朗读这条回复的正文" })
    .first()
    .click();
  assert.equal(
    await page.evaluate(
      () => window.actions.findLast((d) => d.op === "read_reply").text,
    ),
    "嗯，我在。",
  );
  await autoRead.click();
  assert.equal(await autoRead.getAttribute("aria-pressed"), "true");
  await page.reload();
  await page.waitForSelector(".hero");
  page.setDefaultTimeout(3500);
  const button = (name, root = page) =>
    root.getByRole("button", { name, exact: true });
  const nav = (name) => button(name, page.locator("aside")).click();
  const emit = (event, payload) =>
    page.evaluate(
      (detail) => window.dispatchEvent(new CustomEvent("local", { detail })),
      { event, ...payload },
    );
  await button("开始设置").click();
  await page.locator(".guided").waitFor();
  await page.waitForTimeout(400);
  await page.screenshot({ animations: "disabled", path: ".tools/start.png" });
  await page.locator(".guided input").first().fill("reject");
  for (let i = 0; i < 2; i++) {
    await button("验证并继续").click();
    await page.getByRole("alert").waitFor();
    await button("验证并继续").waitFor();
  }
  await page.locator(".guided input").first().fill("test");
  await button("验证并继续").click();
  await page
    .locator(".guided .picks button")
    .filter({ hasText: "Windows" })
    .click();
  await button("完成设置").click();
  await page.locator(".guided").waitFor({ state: "detached" });
  await nav("工具与开发");
  for (const theme of ["light", "dark"]) {
    await emit("config", { cfg: { ...cfg, theme }, facts: [] });
    await page.locator(".shell." + theme).waitFor();
    for (const width of [1060, 790]) {
      await page.setViewportSize({ width, height: width === 790 ? 570 : 760 });
      for (let i = 0; i < 10; i++) {
        await page
          .locator("aside button:not(.adv)")
          .nth(i)
          .click({ timeout: 2500 });
        if (i === 0) {
          assert.equal(await page.locator(".grid.route button").count(), 2);
          assert.deepEqual(
            await page
              .locator(".grid.route button")
              .allTextContents()
              .then((a) => a.map((s) => s.slice(0, 2))),
            ["对话", "朗读"],
          );
        }
        if (i === 2) {
          assert.equal(await page.locator(".tabs button").count(), 2);
          await button("对话", page.locator(".tabs")).click();
          assert.ok(
            await page
              .getByRole("button", { name: "未验证", exact: true })
              .first()
              .isDisabled(),
          );
          await page.screenshot({
            animations: "disabled",
            path: ".tools/chat" + width + ".png",
          });
          await button("朗读", page.locator(".tabs")).click();
          await page
            .getByRole("button", { name: "配置", exact: true })
            .first()
            .click();
        }
        const w = await page.evaluate(() => [
          document.querySelector("main").scrollWidth,
          document.querySelector("main").clientWidth,
        ]);
        if (w[0] > w[1]) errors.push("overflow " + width + " page " + i);
        await page.screenshot({
          animations: "disabled",
          path:
            ".tools/" +
            (theme === "dark" ? "ui" : "light") +
            width +
            "-" +
            i +
            ".png",
        });
      }
    }
  }
  await page.locator("aside button:not(.adv)").first().click();
  await page.locator(".compose input").fill("你好");
  await page.locator(".compose input").press("Enter");
  assert.match(await page.locator(".message").innerText(), /嗯，我在/);
  await nav("使用手册");
  await page.locator("main input").fill("灵动岛");
  await button("前往操作").first().click();
  assert.equal(await page.locator("h1").innerText(), "偏好设置");
  await page.locator("summary").filter({ hasText: "悬浮窗" }).click();
  await page.locator(".dockChoices button").last().click();
  await page.getByRole("switch", { name: "在输入区显示回复" }).click();
  await button("保存更改").click();
  await button("保存更改").waitFor({ state: "detached" });
  assert.equal(
    await page
      .getByRole("switch", { name: "在输入区显示回复" })
      .getAttribute("aria-checked"),
    "false",
  );
  for (const language of ["en", "zh-TW"]) {
    await emit("config", {
      cfg: {
        ...cfg,
        language,
        active: { ...cfg.active, chat: "openai" },
        accent: "lilac",
        proactive: true,
      },
      facts: [],
    });
    await page.locator('.shell[lang="' + language + '"]').waitFor();
    for (const width of [1060, 790]) {
      await page.setViewportSize({ width, height: width === 1060 ? 760 : 570 });
      for (let i = 0; i < 10; i++) {
        await page.locator("aside button:not(.adv)").nth(i).click();
        await page.waitForTimeout(65);
        const result = await page.evaluate(() => {
          const main = document.querySelector("main");
          return [
            main.scrollWidth - main.clientWidth,
            main.innerText.match(/[一-鿿]{2,}/g),
          ];
        });
        if (result[0] > 1) errors.push([language, width, i, result]);
        if (language === "en" && width === 790 && result[1])
          console.log(i, result[1]);
        if ([0, 1, 2, 3, 8, 9].includes(i)) {
          await page.waitForTimeout(300);
          await page.screenshot({
            path: ".tools/" + language + width + "-" + i + ".png",
          });
        }
        if (i === 8 && language === "en") {
          await page
            .locator("summary")
            .filter({ hasText: "Companionship" })
            .click();
          await button("Refresh list").click();
          await emit("windows", { windows: [{ id: "42", title: "Sample" }] });
          await page
            .locator('select[aria-label="Shared window"]')
            .selectOption("42");
          await button("Review access").click();
          await emit("watch", { title: "Sample", until: Date.now() + 90000 });
          await page.locator(".titlebar .watch").waitFor();
          await page.screenshot({ path: ".tools/care" + width + ".png" });
          await emit("watch", { title: "", until: 0 });
        }
      }
    }
  }
  // Enter a new conversation. The example chips are deliberately hidden after a reply.
  await page.reload();
  await page.waitForSelector(".hero");
  await emit("config", {
    cfg: {
      ...cfg,
      theme: "dark",
      mode: "free",
      active: { chat: "openai", tts: "mini" },
    },
    facts: [],
  });
  await page.setViewportSize({ width: 1060, height: 760 });
  await emit("config", {
    cfg: { ...cfg, mode: "free", active: { chat: "openai", tts: "mini" } },
    listening: true,
    facts: [],
  });
  await nav("对话");
  await page.locator(".hero-state").filter({ hasText: "正在听" }).waitFor();
  await page.locator(".hero-call .recording").waitFor();
  await button("指给我看").click();
  assert.match(
    await page.locator(".hero .compose input").inputValue(),
    /搜索框/,
  );
  await page.locator(".hero .compose input").fill("");
  await page.screenshot({ animations: "disabled", path: ".tools/home07.png" });
  await button("暂停聆听").click();
  await nav("语音与唤醒");
  await emit("reminders", {
    items: [
      { id: "scheduled", due: Date.now() + 10000, body: "还没到期" },
      { id: "now", due: Date.now(), ringing: true, body: "检查进度" },
    ],
  });
  await button("我的提醒").click();
  await page
    .locator(".due-row")
    .first()
    .filter({ hasText: "检查进度" })
    .waitFor();
  await button("完成").click();
  await emit("reminders", { items: [] });
  await nav("语音与唤醒");
  await emit("inputs", {
    items: [
      { id: "usb", name: "USB 麦克风", rate: 48000, host: "Windows WASAPI" },
    ],
  });
  const latest = async (op) =>
    page.evaluate((op) => window.actions.filter((x) => x.op === op).at(-1), op);
  await page.locator(".micPanel select").selectOption("usb");
  await button("试说 5 秒").click();
  assert.equal((await latest("probe")).device, "usb");
  await emit("probe", {
    active: true,
    text: "请说一句话，5 秒后在这里显示识别结果。",
  });
  await emit("level", { value: 0.72 });
  await button("取消试说").waitFor();
  assert.ok(await button("保存并开始聆听").isDisabled());
  await button("取消试说").click();
  assert.equal((await latest("probe")).on, false);
  await emit("probe", { active: false, text: "你好今天的测试已经完成" });
  await page.getByText("你好今天的测试已经完成").waitFor();
  await button("保存并开始聆听").click();
  await button("暂停聆听").waitFor();
  assert.equal((await latest("listen")).on, true);
  await button("暂停聆听").waitFor();
  await page.screenshot({ animations: "disabled", path: ".tools/listen6.png" });
  await button("暂停聆听").click();
  assert.equal((await latest("listen")).on, false);
  await button("开始聆听").waitFor();
  await nav("偏好设置");
  const barSwitch = page.getByRole("switch", { name: "显示悬浮窗" });
  assert.ok(
    await barSwitch.evaluate(
      (el) =>
        el.closest("main").scrollTop === 0 &&
        el.closest("section") === document.querySelector("main section") &&
        el.getBoundingClientRect().bottom <= window.innerHeight,
    ),
  );
  await page.getByRole("button", { name: /按任务确认/ }).click();
  await barSwitch.click();
  assert.equal((await latest("bar_visibility")).on, false);
  assert.equal(await barSwitch.getAttribute("aria-checked"), "false");
  await page.getByText("已关闭。可在这里或右击托盘图标重新开启。").waitFor();
  await page.screenshot({ animations: "disabled", path: ".tools/bar-off.png" });
  await emit("bar_visibility", { on: true });
  assert.equal(await barSwitch.getAttribute("aria-checked"), "true");
  await barSwitch.click();
  assert.equal((await latest("bar_visibility")).on, false);
  await emit("task", { kind: "desktop", active: true });
  await button("取消桌面操作").click();
  assert.equal((await latest("cancel")).op, "cancel");
  await emit("task", { kind: "desktop", active: false });
  await button("保存更改").click();
  assert.equal((await latest("save")).cfg.accessLevel, "task");
  assert.equal((await latest("save")).cfg.barEnabled, false);
  await page.getByRole("button", { name: /完全访问/ }).click();
  await button("保存更改").click();
  await emit("approval", {
    id: "full",
    title: "启用完全访问？",
    permanent: true,
    text: "测试提示",
  });
  await button("确认并保存完全访问").click();
  assert.equal((await latest("decision")).yes, true);
  await emit("dismiss", { id: "full" });
  await page.screenshot({ animations: "disabled", path: ".tools/full6.png" });
  await emit("config", {
    cfg: {
      ...cfg,
      mode: "free",
      active: { chat: "openai", tts: "mini" },
      accessLevel: "task",
    },
    facts: [],
  });
  await nav("桌面操作");
  assert.equal(
    await page
      .locator("section > .fold")
      .first()
      .evaluate((e) => getComputedStyle(e).borderBottomWidth),
    "0px",
  );
  assert.equal(await page.locator("main").getByText("嗯，我在。").count(), 0);
  await emit("task", { kind: "desktop", active: true });
  await page.locator(".taskStatus span").waitFor();
  await emit("task", { kind: "desktop", active: false });
  await page.locator(".taskStatus span").waitFor({ state: "detached" });
  await page.screenshot({
    animations: "disabled",
    path: ".tools/desktop08.png",
  });
  assert.equal(await button("停止").count(), 0);
  console.log(
    "Levels, visibility, contextual stop, task status and nested fold passed",
  );
  await page
    .locator(".fold")
    .filter({ hasText: "实时语音与窗口" })
    .locator("summary")
    .first()
    .click();
  await page.locator(".live-fields").waitFor();
  await page.locator(".live-form").scrollIntoViewIfNeeded();
  await page.screenshot({ animations: "disabled", path: ".tools/live08.png" });
  await emit("realtime", {
    active: true,
    recipient: "Lab · test",
    scope: "星图工作表",
  });
  await page.locator(".realtime-badge").waitFor();
  await page.locator(".realtime-badge").click();
  assert.equal((await latest("realtime")).window, undefined);
  await emit("realtime", { active: false });
  await nav("模型与声音");
  await button("朗读", page.locator(".tabs")).click();
  await button("配置").first().click();
  await button("获取账号音色").click();
  assert.equal((await latest("voices")).id, "mini");
  await emit("voices", { id: "mini", items: { v1: "示例音色" } });
  await page.locator(".voicePreset select").selectOption("v1");
  await button("试听").first().click();
  assert.equal((await latest("test")).draft.voice, "v1");
  const switchRead = page.getByRole("switch", { name: "自动朗读回复" });
  await switchRead.click();
  assert.equal((await latest("auto_read")).on, false);
  assert.equal(await page.locator(".voicePreset select").inputValue(), "v1");
  await page.getByLabel("长回复朗读范围").selectOption("full");
  assert.equal(await page.getByLabel("摘要长度").count(), 0);
  await page.locator("main").evaluate((el) => (el.scrollTop = 0));
  await page.screenshot({
    animations: "disabled",
    path: ".tools/voice-switch81.png",
  });
  await switchRead.click();
  assert.equal((await latest("auto_read")).on, true);
  await button("获取账号音色").click();
  assert.equal((await latest("voices")).draft.voice, "v1");
  await page.locator("summary").filter({ hasText: "高级参数" }).click();
  await page
    .locator(".advancedOptions textarea")
    .fill('{"language_boost":"auto"}');
  await button("保存更改").click();
  const mini = (await latest("save")).cfg.providers.find(
    (p) => p.id === "mini",
  );
  assert.equal(mini.voice, "v1");
  assert.equal((await latest("save")).cfg.readMode, "full");
  assert.equal(JSON.parse(mini.extra).language_boost, "auto");
  await page.locator(".voicePreset select").selectOption({ index: 0 });
  await button("对话", page.locator(".tabs")).click();
  await button("配置").first().click();
  const provider = page.locator(".provider").first();
  await provider.locator('input[type="password"]').fill("fixture");
  await provider.getByLabel("模型 ID").fill("trial-chat");
  await button("获取模型").click();
  assert.equal((await latest("models")).draft.model, "trial-chat");
  await button("验证并选用", provider).click();
  assert.equal((await latest("verify_draft")).draft.model, "trial-chat");
  await provider.locator(".pill").waitFor();
  await provider.getByLabel("模型 ID").fill("not-saved");
  await button("放弃更改").click();
  await button("放弃更改").waitFor({ state: "detached" });
  assert.match(await provider.innerText(), /trial-chat/);
  await nav("桌面操作");
  await page.locator(".shareBlock select").selectOption("session");
  await button("查看全屏授权").click();
  assert.equal((await latest("watch")).session, true);
  assert.equal((await latest("watch")).window, "all");
  await emit("watch", { title: "全部显示器", until: 0 });
  await button("停止看屏", page.locator(".shareBlock")).click();
  assert.equal((await latest("watch")).window, undefined);
  await emit("watch", { title: "", until: 0 });
  await nav("偏好设置");
  await page.locator("summary").filter({ hasText: "数据与权限" }).click();
  await button("选择文件夹并迁移").click();
  assert.equal((await latest("storage")).op, "storage");
  console.log("Microphone, provider, full screen, storage actions passed");
  await page.goto("http://localhost/?bar");
  const snap = async (name, width, height) => {
    await page.setViewportSize({ width, height });
    await page.screenshot({
      animations: "disabled",
      omitBackground: true,
      path: ".tools/" + name + ".png",
    });
  };
  await page.locator(".ready").waitFor();
  await snap("pill", 148, 40);
  await page.locator(".voice-trigger").hover();
  await page.waitForTimeout(280);
  assert.equal(await page.locator('[title="键盘输入"]').count(), 0);
  const mic = page.locator(".voice-trigger");
  await mic.focus();
  await page.keyboard.down("Space");
  await page.locator(".middle").focus();
  await page.keyboard.up("Space");
  await mic.hover();
  await page.mouse.down();
  await page.mouse.move(5, 5);
  await page.mouse.up();
  assert.deepEqual(await page.evaluate(() => window.pushEvents), [
    true,
    false,
    true,
    false,
  ]);
  await page.locator(".middle").hover();
  await page.locator('[title="键盘输入"]').waitFor();
  await snap("hover", 256, 48);
  await button("关闭悬浮窗").click();
  assert.equal((await latest("bar_visibility")).on, false);
  await emit("bar_visibility", { on: true });
  await emit("approval", {
    id: "fallback",
    title: "继续吗",
    text: "主窗口接管",
  });
  await page.locator(".compact-decision").waitFor();
  await emit("bar_visibility", { on: false });
  await page.waitForFunction(() => window.actions.some((d) => d.op === "show"));
  await emit("dismiss", { id: "fallback" });
  await emit("bar_visibility", { on: true });
  await emit("reply", {
    spoken_text: "主人，已完成。两项检查都通过了。",
    display_text: "完成",
  });
  await snap("answer", 460, 75);
  await page.locator(".float-answer").click();
  const input = page.locator("textarea");
  await input.fill("保留草稿");
  await emit("reply", {
    spoken_text: "本鱼在听。",
    display_text: "本鱼在听。",
  });
  await snap("draft", 460, 113);
  assert.equal(await input.inputValue(), "保留草稿");
  await input.press("Escape");
  await page.locator(".middle").click();
  assert.equal(await input.inputValue(), "保留草稿");
  await emit("config", {
    cfg: { ...cfg, showReply: false, dock: "float" },
    facts: [],
  });
  await emit("reply", { spoken_text: "隐藏", display_text: "隐藏" });
  await page.locator(".floating.ready").waitFor();
  await page.locator(".float-answer").waitFor({ state: "detached" });
  await snap("typing", 460, 86);
  await input.press("Enter");
  await input.waitFor({ state: "detached" });
  for (const theme of ["light", "dark"]) {
    for (const accent of ["blue", "mint", "rose", "amber", "mono", "lilac"]) {
      await emit("config", {
        cfg: { ...cfg, theme, accent, language: "en" },
        facts: [],
      });
      await page
        .locator(".float-root." + theme + '[data-accent="' + accent + '"]')
        .waitFor();
      await emit("reply", {
        spoken_text: "Done. Two checks passed.",
        display_text: "Done.",
      });
      await page.waitForTimeout(260);
      await snap(theme + "-" + accent, 460, 75);
    }
  }
  await emit("config", {
    cfg: { ...cfg, showReply: false, dock: "island" },
    facts: [],
  });
  await emit("reply", {
    spoken_text: "普通消息",
    display_text: "普通消息",
    kind: "chat",
  });
  await page.locator(".float-answer").waitFor({ state: "detached" });
  await emit("notice", {
    text: "麦克风几乎没有声音，请检查静音或在语音页切换设备。",
    important: true,
  });
  await page
    .locator(".float-answer")
    .filter({ hasText: "麦克风几乎没有声音" })
    .waitFor();
  await emit("reminders", {
    items: [{ id: "t", ringing: true, body: "该检查进度了", due: Date.now() }],
  });
  await page.locator(".timer-card").waitFor();
  await emit("approval", {
    id: "review",
    title: "外部 Agent 提问",
    text: "先处理哪个？",
    input: true,
  });
  await emit("approval", {
    id: "apply",
    title: "确认窗口动作",
    text: "Preview · 仅点击一次",
  });
  await page.setViewportSize({ width: 460, height: 212 });
  await button("按住回答").waitFor();
  assert.ok(await button("回答").isDisabled());
  await emit("dictation", { id: "review", status: "done", text: "先修正表格" });
  await page.locator(".decision textarea").fill("先核对表格");
  await button("回答").click();
  assert.equal((await latest("decision")).answer, "先核对表格");
  await emit("dismiss", { id: "review" });
  await button("仅本次允许").click();
  assert.equal((await latest("decision")).id, "apply");
  await emit("dismiss", { id: "apply" });
  await emit("approval", {
    id: "multiple",
    input: true,
    title: "Codex 提问",
    text: "你想先确认哪一项？",
    options: [
      { label: "语音交互", description: "检查聆听和改口" },
      { label: "安装升级", description: "检查旧数据迁移" },
    ],
  });
  await page.setViewportSize({ width: 460, height: 268 });
  await button("语音交互").click();
  assert.equal(
    await page.locator(".decision textarea").inputValue(),
    "语音交互",
  );
  assert.equal((await latest("decision")).id, "apply");
  const h = await page
    .locator(".decision")
    .evaluate((el) => Math.ceil(el.getBoundingClientRect().height + 52));
  assert.ok(h <= 320);
  await snap("choices07", 460, h);
  await page.locator(".decision textarea").fill("语音交互，先试改口");
  await button("回答").click();
  assert.equal((await latest("decision")).answer, "语音交互，先试改口");
  await emit("dismiss", { id: "multiple" });
  await emit("approval", {
    id: "long",
    input: true,
    title: "外部 Agent 提问",
    text: "需要处理哪个问题？".repeat(120),
    options: [{ label: "查看详情".repeat(80), description: "还有一行说明" }],
  });
  await page.setViewportSize({ width: 460, height: 320 });
  await page.locator("#question-long").waitFor();
  await snap("long07", 460, 320);
  const scrollable = await page
    .locator(".question-content")
    .evaluate((el) => el.scrollHeight > el.clientHeight);
  assert.ok(
    scrollable,
    JSON.stringify(
      await page
        .locator(".question-content")
        .evaluate((el) => [
          el.clientHeight,
          el.scrollHeight,
          el.scrollWidth,
          el.innerText.length,
          getComputedStyle(el).maxHeight,
        ]),
    ),
  );
  assert.equal(
    await page
      .locator(".question-content")
      .evaluate((el) => el.scrollWidth <= el.clientWidth + 1),
    true,
  );
  assert.equal(
    await page
      .locator(".compact-decision")
      .evaluate((el) => getComputedStyle(el).borderBottomWidth),
    "0px",
  );
  const bottom = await button("回答").evaluate(
    (el) => el.getBoundingClientRect().bottom,
  );
  assert.ok(bottom < 320);
  await button("取消").click();
  await emit("dismiss", { id: "long" });
  await button("十分钟后").click();
  assert.equal((await latest("reminder")).action, "later");
  await emit("reminders", { items: [] });
  await emit("progress", { text: "正在想…" });
  await emit("task", { kind: "desktop", active: true });
  await emit("desktop_state", {
    goal: "把图例放到图表右侧",
    paused: false,
    step: 1,
    note: "verify",
  });
  await button("暂停操作").waitFor();
  await snap("steer07", 460, 103);
  await emit("desktop_state", {
    goal: "把图例放到图表右侧",
    paused: false,
    step: 1,
    note: "listen",
  });
  await page
    .locator(".desk-flow b")
    .filter({ hasText: "听你说完再操作" })
    .waitFor();
  await button("暂停操作").click();
  assert.equal((await latest("steer")).action, "pause");
  await emit("desktop_state", {
    goal: "把图例放到图表右侧",
    paused: true,
    step: 1,
  });
  await button("继续操作").waitFor();
  await button("改一下").click();
  await page.setViewportSize({ width: 460, height: 141 });
  await page.locator(".float-type textarea").fill("等一下，放到底部。");
  await snap("revise07", 460, 141);
  await emit("reminders", {
    items: [{ id: "during", due: Date.now(), ringing: true, body: "检查进度" }],
  });
  await page.locator('[title="我的提醒"]').click();
  await button("完成").click();
  assert.equal((await latest("reminder")).id, "during");
  await emit("reminders", { items: [] });
  await button("改一下").click();
  assert.match(await page.locator(".float-type textarea").inputValue(), /底部/);
  await page.locator(".float-type textarea").press("Enter");
  assert.match((await latest("ask")).text, /底部/);
  await emit("task", { kind: "desktop", active: false });
  await emit("config", {
    cfg: { ...cfg, showReply: true, dock: "float" },
    facts: [],
  });
  await emit("reply", {
    kind: "care",
    spoken_text: "刚才你说推翻了草稿，有没有哪一笔其实挺舍不得的？",
    display_text: "草稿",
  });
  await button("接着聊").waitFor();
  await snap("care08", 460, 114);
  await button("看来源").click();
  assert.equal((await latest("ask")).text, "为什么提这件事");
  await emit("reply", {
    kind: "care",
    spoken_text: "刚才那一笔还留着吗？",
    display_text: "草稿",
  });
  await button("暂停半小时").waitFor();
  await button("暂停半小时").click();
  assert.equal((await latest("snooze")).op, "snooze");
  await emit("config", {
    cfg: { ...cfg, showReply: false, speaking: true },
    facts: [],
  });
  await emit("reply", {
    kind: "care",
    spoken_text: "这段只朗读",
    display_text: "这段只朗读",
  });
  await emit("voice", { playing: true });
  await button("暂停半小时").waitFor();
  assert.equal(await page.locator(".float-answer").count(), 0);
  await snap("voicecare07", 460, 85);
  await button("暂停半小时").click();
  assert.equal((await latest("cut")).op, "cut");
  await emit("realtime", {
    active: true,
    recipient: "Lab · test",
    scope: "星图工作表",
  });
  await button("结束实时会话").waitFor();
  await button("结束实时会话").click();
  assert.equal((await latest("realtime")).window, undefined);
  await emit("realtime", { active: false });
  await emit("partial", { text: "不应出现" });
  await page.waitForTimeout(110);
  assert.equal(
    await page.locator(".float-answer").filter({ hasText: "不应出现" }).count(),
    0,
  );
  await emit("partial", { text: "" });
  await emit("voice", { playing: false });
  await emit("config", {
    cfg: { ...cfg, dock: "float", showReply: true },
    facts: [],
  });
  await emit("partial", { text: "改成蓝色" });
  await page.locator(".float-answer").filter({ hasText: "改成蓝色" }).waitFor();
  await emit("partial", { text: "" });
  console.log(
    "Questions, dictation, reminder queue, steering, care sources, real-time indicators and preview passed",
  );
  console.log("80 pages, setup, manual, text and dock", errors);
  assert.equal(errors.length, 0);
} finally {
  await browser.close();
}
