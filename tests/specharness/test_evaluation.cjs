const {chromium} = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");

(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROME_PATH || undefined});
  const page = await browser.newPage({viewport:{width:1340,height:930}});
  const origin = process.argv[2], errors = [], writes = [];
  page.setDefaultTimeout(5500);
  const loc = s => page.locator(s);
  const click = s => loc(s).click();
  const fits = async s => assert(await loc(s).evaluate(el=>el.scrollWidth<=el.clientWidth+1),s);
  const upload = text => loc(".evaluation input").setInputFiles({
    name:"report.json",mimeType:"application/json",buffer:Buffer.from(text)
  });
  page.on("pageerror",err => errors.push(err.message));
  page.on("request",req => {
    if (!req.url().startsWith(origin+"/")) errors.push(req.url());
    if (req.method() !== "GET") writes.push(req.url());
  });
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
    await page.keyboard.press("Escape");
    await fits(".page-actions");
    assert.deepEqual(errors,[]);
    assert.deepEqual(writes,[origin+"/api/lab/offline"]);
  } finally {
    await browser.close();
  }
})().catch(err=>{console.error(err);process.exitCode=1;});
