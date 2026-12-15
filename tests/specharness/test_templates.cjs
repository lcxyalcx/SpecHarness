// Run via the isolated fixture in test_templates.py.
const assert = require("node:assert/strict");
const {readFile} = require("node:fs/promises");
const {chromium} = require("playwright");

(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROME_PATH || undefined});
  const context = await browser.newContext({viewport: {width: 1260, height: 800}, acceptDownloads: true});
  const page = await context.newPage();
  page.setDefaultTimeout(5500);
  const [origin, chat] = process.argv.slice(2);
  const forbidden = [];
  page.on("pageerror", error => forbidden.push(error.message));
  page.on("request", req => {
    if ((!req.url().startsWith(origin + "/") && !req.url().startsWith("blob:"))
      || req.method() !== "GET" || req.url().includes("/api/folders")) forbidden.push(req.url());
  });
  const loc = selector => page.locator(selector);
  const action = name => loc(`[data-template-action="${name}"]`);
  const personal = name => loc('[data-template-list="local"]').getByRole("button", {name, exact: true});
  const input = loc("#chat-input");
  const trigger = loc(".chat-templates-trigger");
  const dialog = loc(".chat-template-dialog");
  const selectTitle = loc("#chat-template-title-input");
  const templateBody = loc("#chat-template-body-input");
  const preview = loc(".chat-template-preview pre");
  const picker = loc(".chat-template-dialog input[type=file]");
  const status = loc(".chat-template-status");
  const save = () => dialog.getByRole("button", {name: "保存模板"}).click();
  const matches = async (locator, value) => assert.equal(await locator.textContent(), value);
  const fits = async locator => assert.equal(await locator.evaluate(el => el.scrollWidth <= el.clientWidth + 1), true);
  const hostile = '<img src="/never" onerror="window.templateRan=true">';
  const markdown = "## 待检查\n\n" + hostile + "\n";
  const storage = "specharness.taskTemplates.v1";

  async function checkSettings(english) {
    await page.evaluate(() => window.SpecHarnessSetup.open());
    const settings = loc(".shs-window");
    await settings.locator("#shs-model-form").waitFor();
    await matches(settings.locator("h2"), english ? "Model settings" : "模型配置");
    const tabs = settings.getByRole("tab");
    assert.deepEqual(await tabs.allTextContents(), english
      ? ["Small model", "Large model", "Routing"] : ["小模型", "大模型", "调度策略"]);
    await matches(settings.locator('[data-shs="test-weak"]'), english ? "Test connection" : "测试连接");
    await matches(settings.locator('[type="submit"]'), english ? "Save settings" : "保存配置");
    for (const width of [1260, 320]) {
      await page.setViewportSize({width, height: 740});
      for (const name of ["weak", "strong", "policy"]) {
        await settings.locator(`[data-tab="${name}"]`).click();
        await fits(settings);
        await fits(settings.locator(".shs-scroll"));
        await fits(settings.locator(`[data-panel="${name}"]`));
      }
    }
    await settings.locator(".shs-close").click();
    await page.setViewportSize({width: 1260, height: 800});
  }

  try {
    // A fresh browser should open in English without any preference.
    await page.goto(origin + "/#chat");
    await trigger.waitFor();
    await matches(trigger, "Templates");
    await checkSettings(true);
    await trigger.click();
    await matches(action("insert"), "Insert into draft");
    const builtIns = loc('[data-template-list="built-in"] button');
    assert.deepEqual(await builtIns.allTextContents(), [
      "Explain code", "Diagnose an error", "Review changes", "Plan tests",
    ]);
    for (const button of await builtIns.all()) {
      await button.click();
      assert.doesNotMatch(await preview.innerText(), /\p{Script=Han}/u);
    }
    const [englishFile] = await Promise.all([page.waitForEvent("download"), action("export").click()]);
    assert.equal(englishFile.suggestedFilename(), "spec-template-Plan tests.md");
    assert.equal(await readFile(await englishFile.path(), "utf-8"), await preview.textContent());
    await picker.setInputFiles({name: "bad.md", mimeType: "text/markdown", buffer: Buffer.from([0xff])});
    await status.getByText(/Save it as UTF-8/).waitFor();
    await action("new").click();
    await selectTitle.fill("自定义 — My work");
    await templateBody.fill(markdown);
    await dialog.getByRole("button", {name: "Save template"}).click();
    await matches(preview, markdown);
    await fits(dialog);
    await page.setViewportSize({width: 320, height: 640});
    await fits(dialog);
    await fits(loc(".chat-template-actions:visible"));
    await fits(loc(".chat-compose-bar"));
    await action("insert").click();
    assert.equal(await input.inputValue(), markdown);
    await input.fill("");
    await page.setViewportSize({width: 1260, height: 800});

    // The language switch changes built-ins but leaves personal templates untouched.
    await page.addInitScript(() => localStorage.setItem("specharness.lang", "zh-CN"));
    await page.reload();
    await trigger.waitFor();
    await matches(trigger, "任务模板");
    await checkSettings(false);
    await trigger.click();
    await matches(builtIns.first(), "解释代码");
    await personal("自定义 — My work").click();
    await matches(preview, markdown);
    page.once("dialog", confirmation => confirmation.accept());
    await action("delete").click();
    await action("close").click();
    await input.fill("已有消息\n");
    await trigger.click();
    await loc('[data-template-list="built-in"] button').nth(3).waitFor();
    assert.equal(await action("edit").isVisible(), false);
    await action("new").click();
    await selectTitle.fill("回归检查 " + hostile);
    await templateBody.fill(markdown);
    await save();
    await matches(preview, markdown);
    assert.equal(await dialog.locator("img").count(), 0);
    await action("insert").click();
    await dialog.waitFor({state: "hidden"});
    assert.equal(await input.inputValue(), "已有消息\n\n" + markdown);
    assert.equal(await loc("#chat-input:focus").count(), 1);

    // Chat navigation recreates the composer; it restores the appended draft and mounts one trigger.
    await page.evaluate(id => {location.hash = "#chat/" + id;}, chat);
    await page.waitForURL("**/#chat/" + chat);
    await page.waitForFunction(() => document.querySelector("#chat-name")?.textContent === "新对话"
      && document.querySelector(".chat-bind")?.disabled);
    await page.evaluate(() => {location.hash = "#chat";});
    await page.waitForFunction(() => document.querySelector("#chat-input")?.value.startsWith("已有消息"));
    assert.equal(await trigger.count(), 1);
    assert.equal(await dialog.count(), 1);
    assert.equal(await input.inputValue(), "已有消息\n\n" + markdown);

    await page.reload();
    await input.fill("/templates");
    await input.press("Enter");
    await dialog.waitFor();
    assert.equal(await input.inputValue(), "");
    await personal("回归检查 " + hostile).click();
    await action("edit").click();
    await selectTitle.fill("回归检查");
    await save();
    await matches(preview, markdown);
    const [download] = await Promise.all([page.waitForEvent("download"), action("export").click()]);
    assert.match(download.suggestedFilename(), /\.md$/);
    assert.equal(await readFile(await download.path(), "utf-8"), markdown);

    await picker.setInputFiles({name: "备份.md", mimeType: "text/markdown", buffer: Buffer.from(markdown)});
    await templateBody.waitFor();
    assert.equal(await selectTitle.inputValue(), "备份");
    assert.equal(await templateBody.inputValue(), markdown);
    assert.equal(await personal("备份").count(), 0);
    await save();
    await matches(preview, markdown);
    await picker.setInputFiles({name: "超长.md", mimeType: "text/markdown", buffer: Buffer.from("x".repeat(6001))});
    await status.getByText(/6000 个字符/).waitFor();
    await picker.setInputFiles({name: "损坏.md", mimeType: "text/markdown", buffer: Buffer.from([0xff])});
    await status.getByText(/UTF-8/).waitFor();

    page.once("dialog", confirmation => confirmation.dismiss());
    await action("delete").click();
    assert.equal(await personal("备份").count(), 1);
    page.once("dialog", confirmation => confirmation.accept());
    await action("delete").click();
    assert.equal(await personal("备份").count(), 0);
    await page.keyboard.press("Escape");
    await dialog.waitFor({state: "hidden"});
    assert.equal(await loc("#chat-input:focus").count(), 1);

    await page.setViewportSize({width: 320, height: 640});
    await input.fill("x".repeat(12000));
    await trigger.click();
    await fits(dialog);
    await fits(loc(".chat-compose-bar"));
    await fits(loc(".chat-template-actions:visible"));
    await action("insert").click();
    await status.getByText(/12000 个字符/).waitFor();
    assert.equal((await input.inputValue()).length, 12000);
    await page.keyboard.press("Escape");
    await dialog.waitFor({state: "hidden"});
    assert.equal(await loc(".chat-templates-trigger:focus").count(), 1);
    await input.fill("/tmp/example");
    assert.equal(await dialog.isVisible(), false);

    await trigger.click();
    await personal("回归检查").click();
    await action("edit").click();
    const second = await context.newPage();
    await second.goto(origin + "/#chat");
    await second.evaluate(key => {
      const rows = JSON.parse(localStorage.getItem(key));
      rows[0].title = "另一窗口修改";
      localStorage.setItem(key, JSON.stringify(rows));
    }, storage);
    await second.close();
    await templateBody.fill("本窗口草稿");
    await save();
    await status.getByText(/另一个页面更改/).waitFor();
    assert.equal(await templateBody.inputValue(), "本窗口草稿");
    assert.equal(await page.evaluate(key => JSON.parse(localStorage.getItem(key))[0].title, storage), "另一窗口修改");

    await dialog.getByRole("button", {name: "关闭任务模板"}).click();
    await page.evaluate(key => {localStorage.setItem(key, "{损坏");}, storage);
    await trigger.click();
    await status.getByText(/数据格式异常/).waitFor();
    assert.equal(await loc('[data-template-list="built-in"] button').count(), 4);
    await action("new").click();
    await selectTitle.fill("不能覆盖旧数据");
    await templateBody.fill("正文");
    await save();
    await status.getByText(/数据格式异常/).waitFor();
    assert.equal(await page.evaluate(key => localStorage.getItem(key), storage), "{损坏");
    assert.deepEqual(forbidden, []);
  } finally {
    await browser.close();
  }
})();
