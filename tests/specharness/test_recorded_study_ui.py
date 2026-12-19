"""Exercise the packaged historical report against the local workbench, with no provider."""

import os
import subprocess
import threading

import pytest

from specharness.app import Application, Handler, WorkbenchServer

BROWSER = r"""
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const url = process.argv[1], requests = [], errors = [];
const en = process.argv[2] === "default";
let v2, v3Requests = 0;
(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROME_PATH || undefined});
  try {
    const page = await browser.newPage({viewport:{width:1340,height:900}});
    if (!en) await page.addInitScript(() => localStorage.setItem("specharness.lang","zh-CN"));
    page.setDefaultTimeout(5000);
    page.on("pageerror", e => errors.push(e.message));
    await page.route("**/*", route => {
      const req = route.request();
      if (!req.url().startsWith(url + "/") || req.method() !== "GET") {
        errors.push(req.method() + " " + req.url());
        return route.abort();
      }
      if (req.url() === url + "/static/delegated-study.json") requests.push(req.url());
      if (req.url() === url + "/static/delegated-study-v3.json") {
        v3Requests++;
        if (v3Requests === 1) return route.fulfill({status:404,json:{}});
        if (v3Requests === 2) return route.fulfill({json:v2});
      }
      return route.continue();
    });
    const el = s => page.locator(s);
    const click = s => el(s).click();
    const checkEnglish = async () => {
      const copy = await el(".evaluation").evaluate(panel => [
        panel.textContent, ...[...panel.querySelectorAll("[aria-label]")].map(
          e => e.getAttribute("aria-label"))
      ].join(" "));
      assert.doesNotMatch(copy,/\p{Script=Han}/u);
    };
    const fit = async () => {
      if (en) await checkEnglish();
      const blocks = [".ev-scroll",".ev-toolbar",".ev-versions",".ev-controls",
        ".ev-plots",".ev-choices",".ev-map-grid",".ev-filters",".ev-cases"];
      for (const s of blocks) {
        assert(await el(s).evaluate(e=>e.scrollWidth<=e.clientWidth+1), s);
      }
    };
    await page.goto(url + "/#overview");
    await click("[data-action=evaluation]");
    await el(".ev-landing").waitFor();
    if (en) {
      await checkEnglish();
      assert.equal(await el("#ev-title").innerText(),"Compare strategies");
      const toolbar = await el(".ev-toolbar").innerText();
      assert.match(toolbar,/View study.*Run offline demo.*Import JSON/s);
    }
    assert(await el(".ev-versions").isHidden());
    assert.deepEqual(requests, []);
    const original = page.waitForResponse(url + "/static/delegated-study.json");
    await el("[data-ev=recorded]").evaluate(b => {b.click(); b.click();});
    if (en) {
      await el(".ev-info").getByText(/Recorded study.*Dec 15, 2026.*Read-only tasks v2/s).waitFor();
      assert.match(await el(".ev-info").innerText(),/six steps.*summarize.*12 model calls/s);
      assert.match(await el(".ev-versions").innerText(),/Six steps.*Extra summary/s);
      assert.match(await el(".ev-plots").innerText(),/Adaptive.*Fixed per subagent/s);
      assert.match(await el(".ev-plots").innerText(),/Cost per success.*25\.7% higher/s);
      assert.equal(await el("[data-ev=export]").innerText(),"Export JSON");
    } else {
      await el(".ev-info").getByText(/历史实测.*2026-12-15.*只读任务 v2.*最多 6 步/s).waitFor();
      assert.match(await el(".ev-info").innerText(),/包括查阅文件和总结.*最多调用模型 12 次/);
    }
    assert.equal(requests.length,1);
    assert.equal(v3Requests,0);
    assert.equal(await el("[data-version=v2]").getAttribute("aria-pressed"),"true");
    assert.equal(await el(".ev-baseline").inputValue(),"fixed_agent");
    assert.match(await el(".ev-plots").innerText(),/20\/24.*83\.3%/s);
    assert.match(await el(".ev-plots").innerText(),/22\/24.*91\.7%/s);
    assert.deepEqual(await el(".ev-choices b").allTextContents(),["1","3","19","1"]);
    assert.equal(await el("[data-pair]").count(),24);
    assert.equal(await el(".ev-map-grid .adaptive.miss").count(),4);
    assert.equal(await el(".ev-map-grid .fixed_agent.miss").count(),2);
    await fit();
    await click("[data-outcome=baseline]");
    assert.equal(await el(".ev-cases details").count(),3);
    assert.match(await el(".ev-cases").innerText(),/window-boundary-r2/);
    await click("[data-reset]");
    await click(".ev-more");
    assert.equal(await el(".ev-cases details").count(),24);
    await click("[data-ev=top]");
    const pending = page.waitForEvent("download");
    await click("[data-ev=export]");
    const file = await fs.readFile(await (await pending).path());
    v2 = JSON.parse(file);
    assert.equal(v2.study.suite,"delegated-readonly-v2");
    assert.deepEqual(v2,await (await original).json());
    await page.setViewportSize({width:320,height:650});
    await page.emulateMedia({reducedMotion:"reduce"});
    await fit();
    await click("[data-evidence]");
    assert.equal(await el("[data-filter=strategy]").inputValue(),"adaptive");
    assert.equal(await el("[data-filter=diagnosis]").inputValue(),"incomplete_evidence");
    assert.equal(await el(".ev-cases details").count(),3);
    await el(".ev-cases summary").first().click();
    const reason = en ? /Missing evidence/ : /文件读取记录不全/;
    assert.match(await el(".ev-extra").first().innerText(),reason);
    await fit();
    await click("[data-ev=top]");
    await el(".ev-baseline").selectOption("strong_only");
    await click("[data-arm=fixed_agent]");
    if (en) {
      await click(".ev-method summary");
      await el(".ev-breakdown summary").first().click();
      await el(".ev-breakdown summary").last().click();
      assert.match(await el(".ev-method").innerText(),/slowest pair/);
      assert.match(await el(".ev-breakdown table").last().innerText(),/Subagent/);
    }
    await fit();
    assert.equal(v3Requests,0);
    for (const failure of ["404","wrong suite"]) {
      await click("[data-version=v3]");
      await el(".ev-alert").getByText(en ? /load.*Extra summary/ : /未能加载.*允许收尾/).waitFor();
      assert.equal(await el("[data-version=v2]").getAttribute("aria-pressed"),"true",failure);
      assert.equal(await el(".ev-baseline").inputValue(),"strong_only",failure);
      assert.match(await el(".ev-info").innerText(),en ? /Read-only tasks v2/ : /只读任务 v2/);
    }
    await click("[data-version=v3]");
    if (en) {
      await el(".ev-info").getByText(/Read-only tasks v3.*six steps.*one extra step/s).waitFor();
      assert.match(await el(".ev-info").innerText(),/without tools.*12 model calls/);
    } else {
      await el(".ev-info").getByText(/只读任务 v3.*6 步查阅文件.*1 步总结/s).waitFor();
      assert.match(await el(".ev-info").innerText(),/总结时不能调用工具.*最多调用模型 12 次/);
    }
    assert.equal(await el("[data-version=v3]").getAttribute("aria-pressed"),"true");
    assert.equal(await el(".ev-baseline").inputValue(),"fixed_agent");
    assert.equal(await el(".ev-alert").textContent(),"");
    await fit();
    // The last pages remain reachable from the matrix with reduced motion.
    assert.equal(await el(".ev-map-grid").evaluate(grid =>
      grid.getAnimations({subtree:true}).length),0);
    await el("[data-pair]").first().focus();
    await page.keyboard.press("End");
    await page.keyboard.press("ArrowLeft");
    await page.keyboard.press("ArrowLeft");
    assert.equal(await page.evaluate(()=>document.activeElement.dataset.pair),"21");
    assert.match(await el(".ev-pair-hint").innerText(),en ? /Adaptive wins/ : /仅自适应成功/);
    await page.keyboard.press("Enter");
    assert.match(await el(".ev-cases details[open] summary").innerText(),/stable-rank-r2/);
    assert(await el(".ev-cases details[open] summary").evaluate(s=>s===document.activeElement));
    await fit();
    await click("[data-ev=top]");
    await click("[data-version=v2]");
    await el(".ev-info").getByText(en ? /Read-only tasks v2/ : /只读任务 v2/).waitFor();
    assert.equal(v3Requests,3);
    await el(".evaluation input").setInputFiles({
      name:"same.json",mimeType:"application/json",buffer:file
    });
    const imported = en ? /unverified.*delegated-readonly-v2/s : /未核验.*delegated-readonly-v2/s;
    await el(".ev-info").getByText(imported).waitFor();
    assert.doesNotMatch(await el(".ev-info").innerText(),/历史实测|Recorded study/);
    if (en) await checkEnglish();
    assert(await el(".ev-versions").isHidden());
    assert.equal(requests.length,2);
    assert.deepEqual(errors,[]);
  } finally {
    await browser.close();
  }
})().catch(err=>{console.error(err);process.exitCode=1;});
"""


@pytest.mark.skipif(os.environ.get("SPECHARNESS_BROWSER") != "1", reason="requires Playwright")
@pytest.mark.parametrize("language", ["default", "zh-CN"])
def test_recorded_study_browser(tmp_path, monkeypatch, language):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("specharness.app.provider_client", lambda *_: pytest.fail("provider"))
    app = Application(tmp_path)
    with WorkbenchServer(("127.0.0.1", 0), Handler) as http:
        http.app = app
        thread = threading.Thread(target=http.serve_forever, args=(0.02,))
        thread.start()
        try:
            subprocess.run(
                [
                    "node",
                    "-e",
                    BROWSER,
                    f"http://127.0.0.1:{http.server_port}",
                    language,
                ],
                check=True,
                timeout=40,
            )
            assert all(not store.overview()["sessions"] for store in app.stores.values())
        finally:
            http.shutdown()
            thread.join()
            for store in app.stores.values():
                store.close()
