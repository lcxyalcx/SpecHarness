const {chromium} = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");

(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROME_PATH || undefined});
  const page = await browser.newPage({viewport:{width:1340,height:930}});
  await page.addInitScript(() => localStorage.setItem("specharness.lang","zh-CN"));
  const origin = process.argv[2], errors = [], writes = [];
  page.setDefaultTimeout(5500);
  const loc = s => page.locator(s);
  const click = s => loc(s).click();
  const fits = async s => assert(await loc(s).evaluate(el=>el.scrollWidth<=el.clientWidth+1),s);
  const upload = text => loc(".evaluation input").setInputFiles({
    name:"report.json",mimeType:"application/json",buffer:Buffer.from(text)
  });
  function observe(target) {
    target.on("pageerror",err => errors.push(err.message));
    target.on("request",req => {
      if (!req.url().startsWith(origin+"/")) errors.push(req.url());
      if (req.method() !== "GET") writes.push(req.url());
    });
  }
  observe(page);
  try {
    await page.goto(origin+"/#overview");
    await click("[data-action=evaluation]");
    await loc(".ev-landing").waitFor();
    assert.deepEqual(writes,[]);
    await loc("[data-ev=run]").evaluate(el=>{el.click();el.click();});
    await loc(".ev-plots").waitFor();
    assert.equal(await loc(".ev-cases details").count(),5);
    assert.match(await loc(".ev-info").innerText(),/演示数据/);
    if (process.env.EVAL_SHOT) await page.screenshot({path:process.env.EVAL_SHOT});
    await click("[data-arm=weak_only]");
    assert.match(await loc(".ev-plots").innerText(),/60.0 个百分点/);
    await click(".ev-method summary");
    assert.match(await loc(".ev-method").innerText(),/最慢/);
    await loc(".ev-cases summary").first().click();
    await loc(".ev-extra").first().waitFor();
    const download = page.waitForEvent("download");
    await click("[data-ev=export]");
    const data = JSON.parse(fs.readFileSync(await (await download).path(),"utf8"));
    assert.equal(data.case_count,5);
    await upload("{");
    await loc(".ev-alert").getByText(/JSON 格式/).waitFor();
    await upload("{}");
    await loc(".ev-alert").getByText(/无法识别/).waitFor();
    await upload(Buffer.from("\uFEFF" + JSON.stringify(data),"utf16le"));
    await loc(".ev-info").getByText(/未核验/).waitFor();
    assert.match(await loc(".ev-info").innerText(),/演示数据/);
    await upload(JSON.stringify({...data,case_count:0,cases:[]}));
    await loc(".ev-alert").getByText(/无法识别/).waitFor();
    assert.equal(await loc(".ev-cases details").count(),5);
    delete data.trajectories;
    delete data.source;
    data.scope = "live";
    data.cases[0].id = '<img src="x" onerror="alert(1)">' + "A".repeat(180);
    data.cases[0].arms.adaptive.issue = "<svg onload=alert()>";
    data.paired_vs_strong.adaptive.cost_pairs = 0;
    data.paired_vs_strong.adaptive.elapsed_sensitivity = null;
    await upload(JSON.stringify(data));
    await loc(".ev-info").getByText(/来自文件/).waitFor();
    assert.match(await loc(".ev-plots").innerText(),/无法比较/);
    assert.equal(await loc(".ev-cases img,.ev-cases svg").count(),0);
    for (const width of [390,320]) {
      await page.setViewportSize({width,height:800});
      await fits(".ev-scroll");
      await fits(".ev-cases");
    }
    await upload(fs.readFileSync(process.argv[3],"utf8"));
    await loc(".ev-info").getByText(/达到研究预算上限/).waitFor();
    const originText = await loc(".ev-info").innerText();
    assert.match(originText,/已记录\s+2 \/ 96 次评测/);
    assert.match(originText,/12 道题 × 2 轮 · 共 24 对/);
    assert.match(originText,/OpenAI Chat Completions/);
    assert.equal(await loc(".ev-baseline").inputValue(),"fixed_agent");
    assert.match(await loc(".ev-plots").innerText(),/子 Agent 固定选模/);
    assert.match(await loc(".ev-report").innerText(),/未计缓存折扣/);
    assert.equal(await loc(".ev-cases summary").first().locator("span").count(),5);
    await loc(".ev-cases summary").first().click();
    assert.match(await loc(".ev-extra").first().innerText(),/回复格式无效|会话执行错误/);
    assert.match(await loc(".ev-receipts").first().innerText(),/主 Agent.*请求自动.*实际/);
    await loc("[data-filter=diagnosis]").selectOption("invalid_reply");
    assert.equal(await loc(".ev-cases details").count(),1);
    await loc("[data-filter=strategy]").selectOption("weak_only");
    assert.equal(await loc(".ev-cases details").count(),0);
    await loc("[data-filter=diagnosis]").selectOption("");
    await loc(".ev-baseline").selectOption("strong_only");
    await click("[data-arm=fixed_agent]");
    assert.match(await loc(".ev-plots").innerText(),/无法比较/);
    await loc(".ev-breakdown summary").first().click();
    assert.match(await loc(".ev-breakdown table").first().innerText(),/lookup/);
    await fits(".ev-scroll");
    await fits(".ev-cases");
    await page.keyboard.press("Escape");
    await fits(".page-actions");
    assert.deepEqual(errors,[]);
    assert.deepEqual(writes,[origin+"/api/lab/offline"]);

    // A fresh browser context has no saved preference and starts in English.
    const english = await browser.newPage({viewport:{width:320,height:760}});
    observe(english);
    english.setDefaultTimeout(5500);
    await english.goto(origin+"/#overview");
    await english.locator("[data-action=evaluation]").click();
    await english.getByRole("button",{name:"Run offline demo",exact:true}).click();
    const panel = english.locator(".evaluation");
    await panel.locator(".ev-plots").waitFor();
    assert.match(await panel.locator(".ev-info").innerText(),/Offline demo.*Demo data/s);
    assert.equal(await panel.locator(".ev-cases details").count(),5);
    await panel.locator("[data-arm=weak_only]").click();
    assert.match(await panel.locator(".ev-plots").innerText(),/60\.0 percentage points/);
    assert.doesNotMatch(await panel.textContent(),/\p{Script=Han}/u);
    await panel.locator("input").setInputFiles({
      name:"bad.json",mimeType:"application/json",buffer:Buffer.from("{")
    });
    await panel.locator(".ev-alert").getByText(/invalid JSON/).waitFor();
    await panel.locator("input").setInputFiles(process.argv[3]);
    await panel.locator(".ev-info").getByText(/unverified.*budget limit/s).waitFor();
    assert.match(await panel.locator(".ev-info").innerText(),/2 \/ 96 trials recorded/);
    assert.doesNotMatch(await panel.textContent(),/\p{Script=Han}/u);
    assert(await panel.locator(".ev-scroll").evaluate(e=>e.scrollWidth<=e.clientWidth+1));
    assert.deepEqual(errors,[]);
    assert.deepEqual(writes,[origin+"/api/lab/offline",origin+"/api/lab/offline"]);
  } finally {
    await browser.close();
  }
})().catch(err=>{console.error(err);process.exitCode=1;});
