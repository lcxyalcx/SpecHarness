// Runs against the temporary, scripted provider in test_chat_policy.py.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const {readFile}=require("node:fs/promises");

(async () => {
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH || undefined});
  const page=await browser.newPage();
  await page.addInitScript(() => localStorage.setItem("specharness.lang","zh-CN"));
  const [origin,project]=process.argv.slice(2), errors=[];
  page.setDefaultTimeout(6500);
  page.on("pageerror",error=>errors.push(error.message));
  const loc=selector=>page.locator(selector);
  const fits=async selector=>assert.ok(await loc(selector).evaluate(el=>el.scrollWidth<=el.clientWidth+1),selector);
  try {
    await page.goto(origin+"/#chat");
    const policy=loc(".chat-policy");
    assert.equal(await policy.textContent(),"均衡");
    assert.ok(await loc(".policy-checks").first().isHidden());
    assert.equal(await page.evaluate(()=>window.SpecI18n.systemText("已停止回复。")),"已停止回复。");
    await loc(".chat-bind").click();
    await loc("#chat-project-path").fill(project);
    await loc(".chat-bind-form [type=submit]").click();
    await policy.click();
    assert.equal(await loc("#policy-title").textContent(),"路由与验收");
    assert.match(await loc(".chat-policy-scope").innerText(),/费用.*单独确认/);
    assert.match(await loc("[data-policy=cost] .policy-checks").innerText(),/高风险变更/);
    assert.match(await loc("[data-policy=quality] .policy-checks").innerText(),/每次/);
    await loc("[data-policy=cost]").click();
    assert.equal(await policy.textContent(),"成本优先");
    await loc(".chat-acceptance-option summary").click();
    assert.match(await loc("#recovery-help").innerText(),/成本优先.*省去复验/);
    await loc("#chat-recovery-policy").selectOption("F");
    await policy.click();
    assert.equal(await loc("#policy-title").textContent(),"路由偏好");
    assert.ok(await loc(".policy-checks").first().isHidden());
    await page.keyboard.press("Escape");
    await loc("#chat-recovery-policy").selectOption("adaptive");
    await loc(".chat-acceptance-option summary").click();
    for (const width of [320,390,768,1280]) {
      await page.setViewportSize({width,height:740});
      await fits(".chat-compose-bar");
      await policy.click();
      await fits(".chat-policy-dialog");
      await page.keyboard.press("Escape");
    }
    await policy.click();
    await loc("[data-policy=quality]").click();
    assert.match(await loc("#recovery-help").textContent(),/质量优先.*每次/);
    await loc("#chat-input").fill("edit");
    await loc(".chat-send").click();
    await loc('[data-answer=no]').click();
    await loc(".chat-reply").waitFor();
    const editedChat=page.url();
    await page.reload();
    await loc(".chat-reply").waitFor();
    assert.equal(await policy.textContent(),"质量优先");
    await policy.click();
    assert.equal(await loc("[data-policy]:disabled").count(),3);
    await page.keyboard.press("Escape");
    await loc(".chat-outputs").click();
    assert.match(await loc(".output-interventions").textContent(),/人工介入 1 次 · 允许 0 · 拒绝 1 · 停止 0 · 等待确认共/);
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
    const english=await browser.newPage({viewport:{width:1280,height:800}});
    english.setDefaultTimeout(6500);
    english.on("pageerror",error=>errors.push(error.message));
    const en=selector=>english.locator(selector);
    const fitsEnglish=async selector=>assert.ok(await en(selector).evaluate(el=>el.scrollWidth<=el.clientWidth+1),selector);
    await english.goto(origin+"/#chat");
    assert.equal(await en("html").getAttribute("lang"),"en");
    assert.equal(await english.evaluate(()=>window.SpecI18n.systemText(
      "测试退出码 0\n通过 1 个测试用例。 跳过 2 个用例。\n修改 output-is-verbatim"
    )),"Test exit code 0\n1 test passed. 2 tests skipped.\n修改 output-is-verbatim");
    assert.equal(await en(".chat-policy").textContent(),"Balanced");
    await english.getByRole("button",{name:"Explain code",exact:true}).click();
    assert.match(await en("#chat-input").inputValue(),/^Explain how the code below runs/);
    await english.getByRole("button",{name:"Attach project",exact:true}).click();
    assert.equal(await en(".chat-project-dialog h2").textContent(),"Attach project");
    await english.keyboard.press("Escape");
    await english.goto(editedChat);
    await en(".chat-reply").waitFor();
    assert.equal(await en(".chat-policy").textContent(),"Quality");
    assert.equal(await en(".chat-permission-result").textContent(),"Denied");
    await english.getByRole("button",{name:"Outputs",exact:true}).click();
    assert.match(await en(".output-interventions").textContent(),/1 intervention · Allowed 0 · Denied 1 · Stopped 0 · Total approval wait/);
    await english.getByRole("button",{name:"Feedback & export",exact:true}).click();
    assert.equal(await en("#feedback-title").textContent(),"Chat feedback");
    for(const width of [1280,320]){
      await english.setViewportSize({width,height:760});
      for(const selector of [".chat-feedback",".output-interventions",".output-dialog",".chat-room-head",".chat-compose-bar"]){
        await fitsEnglish(selector);
      }
    }
    assert.deepEqual(errors,[]);
  } finally {
    await browser.close();
  }
})();
