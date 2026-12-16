// Run with the isolated settings store in test_task_routing_ui.py.
const {chromium} = require("playwright");
const assert = require("node:assert/strict");

const first = {
  index:1, worker:"parent", route:"strong", reason:"complex task at turn start",
  task_assessment:{source:"llm", kind:"refactor", complexity:"high", estimated_steps:"6+",
    signals:["broad_scope","compatibility"], initial_route:"strong"},
  calls:[{phase:"classify",role:"weak",status:"ok"},{phase:"direct",role:"strong",status:"ok"}]
};
const steps = [
  first,
  {index:2, route:"weak", reason:"no review signal"}, // Old trace without an assessment.
  {index:3, route:"review", reason:"quality preference",
    calls:[{phase:"classify",role:"weak",status:"invalid",invalid_reason:"invalid task classification"},
      {phase:"draft",role:"weak",status:"ok"},{phase:"review",role:"strong",status:"ok"}],
    task_assessment:{source:"fallback",kind:"lookup",complexity:"low",estimated_steps:"1-2",
      signals:[], initial_route:"weak"}},
  {index:4, route:"weak", reason:"no review signal",
    task_assessment:{...first.task_assessment,source:"local",kind:"change",complexity:"medium",
      estimated_steps:"3-5",signals:["verification"],initial_route:"weak"}}
];

(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROME_PATH || undefined});
  try {
    const page = await browser.newPage({reducedMotion:"reduce"});
    page.setDefaultTimeout(5000);
    const errors = [], loc = selector => page.locator(selector);
    page.on("pageerror", e => errors.push(e.message));
    await page.route("**/api/sessions/trial?*", route => route.fulfill({json:{id:"trial",status:"open",steps}}));
    // Simulate a settings response from a version predating task routing.
    await page.route("**/api/setup", async route => {
      const response = await route.fetch();
      const json = await response.json();
      delete json.config.task_routing;
      await route.fulfill({response,json});
    }, {times:1});
    await page.goto(process.argv[2]+"/#sessions/trial");
    const field = loc('[name="task_routing"]');
    for (const en of [true,false]) {
      await loc('.nav-item[data-setup="models"]').click();
      await loc('[data-tab="policy"]').click();
      assert.equal(await field.inputValue(),en ? "local" : "llm");
      assert.match(await loc("#shs-task-hint").innerText(),en ? /may cost extra/ : /额外费用/);
      const value = en ? "llm" : "off";
      await field.selectOption(value);
      await loc('[form="shs-model-form"]').click();
      await loc('.shs-status[data-state="success"]:visible').waitFor();
      assert.equal(await field.inputValue(),value);
      await page.keyboard.press("Escape");

      const block = loc("#trace-step-1 .task-assessment");
      assert.match(await block.innerText(), en ? /Refactor · High complexity · Est. 6\+ steps/ : /重构 · 高复杂度 · 预计 6\+ 步/);
      assert.match(await block.innerText(), en ? /Compatibility/ : /兼容性要求/);
      assert.match(await loc("#trace-step-1 .call-table").innerText(),en ? /Task classification/ : /任务分类/);
      assert.match(await loc("#trace-step-1 .step-context").innerText(),en ? /2 model calls/ : /2 次模型调用/);
      assert.equal(await loc(".detail-metrics .metric-value").nth(1).textContent(),en ? "1review" : "1次审核");
      assert.equal(await loc("#trace-step-2 .task-assessment").count(),0);
      const fallback = await loc("#trace-step-3 .task-assessment").textContent();
      assert.match(fallback,en ? /LLM unavailable/ : /已改用本地规则/);
      assert.match(fallback,en ? /Suggested start · Small model/ : /建议首步 · 小模型/);
      assert.match(fallback,en ? /Actual route · Review/ : /实际路由 · 大模型审核/);
      assert.match(await loc("#trace-step-3 .call-table").textContent(),en ? /Invalid classification/ : /分类结果无效/);
      assert.doesNotMatch(await loc("#trace-step-3 .step-context").textContent(),/invalid review|审核结果无效/);
      assert.match(await loc("#trace-step-4 .task-assessment").textContent(),en ? /Local rules/ : /本地规则/);

      await loc('[data-action="replay"]').click();
      const playback = loc(".replay-summary");
      assert.match(await playback.innerText(),en ? /Takeover/ : /大模型接手/);
      assert.match(await playback.innerText(),/LLM.*6\+/);
      await loc("[data-move=next]").click();
      assert.equal(await playback.locator(".task-assessment").count(),0);
      await loc("[data-move=next]").click();
      assert.match(await playback.innerText(),en ? /LLM unavailable/ : /已改用本地规则/);
      await page.setViewportSize({width:320,height:720});
      for (const item of [playback,block]) assert.ok(await item.evaluate(el => el.scrollWidth <= el.clientWidth + 1));
      await page.setViewportSize({width:1280,height:800});
      if (en) {
        await loc("#language-switch").click();
        await loc('html[lang="zh-CN"]').waitFor();
      }
    }
    assert.deepEqual(errors,[]);
  } finally {
    await browser.close();
  }
})().catch(err => { console.error(err); process.exitCode=1; });
