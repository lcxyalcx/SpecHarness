// Runs against the temporary, scripted provider in test_chat_policy.py.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const {readFile}=require("node:fs/promises");

(async () => {
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH || undefined});
  const page=await browser.newPage();
  const [origin,project]=process.argv.slice(2), errors=[];
  page.setDefaultTimeout(6500);
  page.on("pageerror",error=>errors.push(error.message));
  const loc=selector=>page.locator(selector);
  const fits=async selector=>assert.ok(await loc(selector).evaluate(el=>el.scrollWidth<=el.clientWidth+1),selector);
  try {
    await page.goto(origin+"/#chat");
    const policy=loc(".chat-policy");
    assert.equal(await policy.textContent(),"均衡");
    await loc(".chat-bind").click();
    await loc("#chat-project-path").fill(project);
    await loc(".chat-bind-form [type=submit]").click();
    await policy.click();
    await loc("[data-policy=cost]").click();
    assert.equal(await policy.textContent(),"成本优先");
    for (const width of [320,390,768,1280]) {
      await page.setViewportSize({width,height:740});
      await fits(".chat-compose-bar");
      await policy.click();
      await fits(".chat-policy-dialog");
      await page.keyboard.press("Escape");
    }
    await policy.click();
    await loc("[data-policy=quality]").click();
    await loc("#chat-input").fill("edit");
    await loc(".chat-send").click();
    await loc('[data-answer=no]').click();
    await loc(".chat-reply").waitFor();
    await page.reload();
    await loc(".chat-reply").waitFor();
    assert.equal(await policy.textContent(),"质量优先");
    await policy.click();
    assert.equal(await loc("[data-policy]:disabled").count(),3);
    await page.keyboard.press("Escape");
    await loc(".chat-outputs").click();
    assert.match(await loc(".output-interventions").textContent(),/人工介入 1 次 · 允许 0 · 拒绝 1 · 停止 0 · 确认共等待/);
    await loc("[data-feedback]").click();
    await loc(".chat-feedback [name=outcome]").selectOption("partial");
    await loc(".chat-feedback [name=reason]").selectOption("tool_failure");
    await loc(".chat-feedback [type=submit]").click();
    await loc("[data-feedback]:has-text('部分解决')").waitFor();
    await loc("[data-feedback]").click();
    const downloaded=page.waitForEvent("download");
    await loc(".chat-feedback a").click();
    const file=await downloaded;
    assert.equal(file.suggestedFilename(),"chat-feedback.json");
    const report=JSON.parse(await readFile(await file.path(),"utf8"));
    assert.equal(report.user_outcome,"partial");
    assert.equal(report.user_reason,"tool_failure");
    assert.equal(report.interventions.denied,1);
    assert.ok(!JSON.stringify(report).includes("a.txt"));
    for (const [width,height] of [[320,568],[390,740],[736,360],[1280,800]]) {
      await page.setViewportSize({width,height});
      for (const selector of [".chat-feedback",".output-interventions",".output-dialog",".chat-room-head",".chat-compose-bar"]) {
        await fits(selector);
      }
    }
    await loc(".chat-feedback [data-clear]").click();
    await loc("[data-feedback]:has-text('评价与导出')").waitFor();
    await page.keyboard.press("Escape");
    await loc(".chat-new").click();
    await loc(".chat-bind:enabled").waitFor();
    assert.equal(await policy.textContent(),"均衡");
    assert.deepEqual(errors,[]);
  } finally {
    await browser.close();
  }
})();
