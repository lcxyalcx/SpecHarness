// Run via the isolated Python fixture in test_workbench_ui.py.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");

(async () => {
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH || undefined});
  const page=await browser.newPage({
    viewport:{width:1280,height:800}, permissions:["clipboard-read","clipboard-write"]
  });
  await page.addInitScript(() => localStorage.setItem("specharness.lang","zh-CN"));
  page.setDefaultTimeout(6500);
  const errors=[], origin=process.argv[2];
  page.on("pageerror",e=>errors.push(e.message));
  page.on("request",req=>{
    if (!req.url().startsWith(origin+"/") || req.url().includes("/api/folders")) errors.push(req.url());
  });
  const loc=s=>page.locator(s);
  const click=s=>loc(s).click();
  const text=s=>loc(s).textContent();
  const fits=async selector=>assert.equal(await loc(selector).evaluate(e=>e.scrollWidth<=e.clientWidth+1),true,selector);
  try {
    // A task link may be opened while other project tabs are loading.
    const extras=await Promise.all([browser.newPage(),browser.newPage()]);
    await Promise.all([page,...extras].map(async tab=>{
      tab.on("requestfailed",req=>{
        if(req.url().startsWith(origin+"/static/"))errors.push([req.url(),req.failure()?.errorText]);
      });
      await tab.goto(origin+"/#chat");
      await tab.locator(".chat-history-item").first().waitFor({timeout:6500});
      assert.equal(await tab.evaluate(()=>typeof window.SpecHarnessOutputs),"function");
      assert.equal(await tab.evaluate(()=>typeof window.SpecHarnessTasks),"function");
    }));
    await Promise.all(extras.map(tab=>tab.close()));
    for (const state of ["running","waiting","queued","idle"]) {
      assert.equal(await text('[data-stage-filter="'+state+'"] b'),state==="idle"?"2":"1");
    }
    await click(".chat-background");
    assert.match(await text(".task-load"),/2\/3.*排队中 1/);
    assert.match(await text("[data-task-state=queued]"),/等待同一项目/);
    await click("[data-task-state=queued] [data-stop-task]");
    await loc("[data-task-state=queued]").waitFor({state:"detached"});
    await page.keyboard.press("Escape");
    await click("[data-stage-filter=idle]");
    await click('.chat-history-item:has-text("decline")');
    await click(".chat-outputs");
    await click("[data-category=change]");
    assert.match(await text(".output-actions strong"),/已拒绝/);
    assert.equal(await loc("[data-summary]").isVisible(),false);
    await page.keyboard.press("Escape");
    await click('.chat-history-item:has-text("done")');
    await click(".chat-outputs");
    await click("[data-category=change]");
    assert.equal(await loc(".output-list button").count(),0); // Assistant text alone is no receipt.
    await page.keyboard.press("Escape");
    await page.keyboard.press("Control+k");
    await loc(".chat-filter input").fill("demo");
    await click("[data-stage-filter=waiting]");
    await click(".chat-history-item");
    await loc(".chat-pending").waitFor();
    const demoChat=page.url();
    await click(".chat-pending");
    assert.equal(await loc(".chat-event[data-kind=permission]:focus").count(),1);
    assert.equal(await loc(".chat-filter input").inputValue(),"demo");
    if (process.env.SHOTS) await page.screenshot({path:"outputs/qa/workbench-side.png",animations:"disabled"});
    await click(".chat-outputs");
    await click("[data-category=change]");
    assert.match(await text(".output-detail pre"),/-old\n\+new/);
    assert.match(await text(".output-actions strong"),/待确认/);
    assert.equal(await loc("[data-summary]").isVisible(),false);
    await fits(".output-dialog");
    if (process.env.SHOTS) await page.screenshot({path:"outputs/qa/workbench-desktop.png"});
    await click("[data-jump]");
    assert.equal(await loc(".chat-event[data-kind=permission]:focus").count(),1);
    await click('[data-answer="yes"]');
    await loc('.chat-permission[data-decision="allowed"]').waitFor();
    await loc(".chat-code").waitFor();
    await click(".chat-outputs");
    await click("[data-category=change]");
    assert.equal(await text(".output-actions strong"),"第 1 轮 · 写入记录");
    await click("[data-summary]");
    assert.match(await page.evaluate(()=>navigator.clipboard.readText()),/第 1 轮 · 已写入 sample.txt。/);
    assert.match(await text(".output-detail pre"),/已写入 sample.txt。\n\n修改 sample.txt/);
    await click("[data-category=code]");
    assert.equal(await text(".output-detail pre"),"<img src=x>");
    assert.equal(await loc(".output-detail img").count(),0);
    await click("[data-copy]");
    assert.equal(await page.evaluate(()=>navigator.clipboard.readText()),"<img src=x>");
    for (const [width,height] of [[320,568],[736,360],[360,740]]) {
      await page.setViewportSize({width,height});
      await fits(".output-dialog");
      await fits(".output-actions");
      await fits(".output-tabs");
    }
    if (process.env.SHOTS) await page.screenshot({path:"outputs/qa/workbench-mobile.png"});
    await click("[data-jump]");
    await fits(".chat-room-head");
    assert.equal(await loc(".chat-code:focus").count(),1);
    await click(".open-chat-side");
    await click(".clear-filter");
    await click("[data-stage-filter=running]");
    await click(".chat-history-item");
    await click(".chat-stop");
    await loc(".chat-status-event").waitFor();
    await click(".open-chat-side");
    await click("[data-stage-filter=idle]");
    await loc('[data-state=idle]:has-text("background"):has-text("中断")').waitFor();
    await page.keyboard.press("Escape");
    assert.equal(await loc(".open-chat-side:focus").count(),1);
    assert.deepEqual(errors,[]);
    const english=await browser.newPage({
      viewport:{width:1280,height:800}, permissions:["clipboard-read","clipboard-write"]
    });
    english.setDefaultTimeout(6500);
    english.on("pageerror",error=>errors.push(error.message));
    await english.goto(demoChat);
    await english.getByRole("button",{name:"Outputs",exact:true}).click();
    await english.locator("[data-category=change]").click();
    assert.equal(await english.locator(".output-actions strong").textContent(),"Turn 1 · Write receipt");
    const receipt=english.locator(".output-detail pre");
    assert.match(await receipt.textContent(),/^Wrote sample\.txt\.\n\nEdit sample\.txt/);
    assert.match(await receipt.textContent(),/-old\n\+new/);
    await english.getByRole("button",{name:"Copy record",exact:true}).click();
    assert.match(await english.evaluate(()=>navigator.clipboard.readText()),/^已写入 sample\.txt。\r?\n\r?\n修改 sample\.txt/);
    for(const width of [1280,320]){
      await english.setViewportSize({width,height:760});
      for(const selector of [".output-dialog",".output-actions",".output-tabs"]){
        const fit=await english.locator(selector).evaluate(el=>el.scrollWidth<=el.clientWidth+1);
        assert.ok(fit,selector);
      }
    }
    assert.deepEqual(errors,[]);
  } catch(error) {
    console.error(errors,await page.locator("main").innerText());
    throw error;
  } finally {
    await browser.close();
  }
})();
