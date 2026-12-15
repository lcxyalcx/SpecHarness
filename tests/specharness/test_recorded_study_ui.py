"""Exercise the packaged historical report against the local workbench, with no provider."""

import os
import subprocess
import threading
from http.server import ThreadingHTTPServer

import pytest

from specharness.app import Application, Handler

BROWSER = r"""
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const url = process.argv[1], requests = [], errors = [];
let v2, v3Requests = 0;
(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROME_PATH || undefined});
  try {
    const page = await browser.newPage({viewport:{width:1340,height:900}});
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
    const fit = async () => {
      for (const s of [".ev-scroll",".ev-plots",".ev-choices",".ev-filters",".ev-cases"]) {
        assert(await el(s).evaluate(e=>e.scrollWidth<=e.clientWidth+1), s);
      }
    };
    await page.goto(url + "/#overview");
    await click("[data-action=evaluation]");
    await el(".ev-landing").waitFor();
    assert(await el(".ev-versions").isHidden());
    assert.deepEqual(requests, []);
    await el("[data-ev=recorded]").evaluate(b => {b.click(); b.click();});
    await el(".ev-info").getByText(/历史实测.*2026-12-15.*最多 6 步/).waitFor();
    assert.equal(requests.length,1);
    assert.equal(v3Requests,0);
    assert.equal(await el("[data-version=v2]").getAttribute("aria-pressed"),"true");
    assert.equal(await el(".ev-baseline").inputValue(),"fixed_agent");
    assert.match(await el(".ev-plots").innerText(),/20\/24.*83\.3%/s);
    assert.match(await el(".ev-plots").innerText(),/22\/24.*91\.7%/s);
    assert.deepEqual(await el(".ev-choices b").allTextContents(),["1","3","19","1"]);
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
    await page.setViewportSize({width:320,height:650});
    await page.emulateMedia({reducedMotion:"reduce"});
    await fit();
    await click("[data-evidence]");
    assert.equal(await el("[data-filter=strategy]").inputValue(),"adaptive");
    assert.equal(await el("[data-filter=diagnosis]").inputValue(),"incomplete_evidence");
    assert.equal(await el(".ev-cases details").count(),3);
    await el(".ev-cases summary").first().click();
    assert.match(await el(".ev-extra").first().innerText(),/委派证据不完整/);
    await fit();
    await click("[data-ev=top]");
    await el(".ev-baseline").selectOption("strong_only");
    await click("[data-arm=fixed_agent]");
    await fit();
    assert.equal(v3Requests,0);
    for (const failure of ["404","wrong suite"]) {
      await click("[data-version=v3]");
      await el(".ev-alert").getByText(/未能加载.*允许收尾/).waitFor();
      assert.equal(await el("[data-version=v2]").getAttribute("aria-pressed"),"true",failure);
      assert.equal(await el(".ev-baseline").inputValue(),"strong_only",failure);
      assert.match(await el(".ev-info").innerText(),/只读任务 v2/);
    }
    await click("[data-version=v3]");
    await el(".ev-info").getByText(/只读任务 v3.*6 步取证.*1 步无工具总结/).waitFor();
    assert.equal(await el("[data-version=v3]").getAttribute("aria-pressed"),"true");
    assert.equal(await el(".ev-baseline").inputValue(),"fixed_agent");
    assert.equal(await el(".ev-alert").textContent(),"");
    await fit();
    await click("[data-version=v2]");
    await el(".ev-info").getByText(/只读任务 v2/).waitFor();
    assert.equal(v3Requests,3);
    await el(".evaluation input").setInputFiles({
      name:"same.json",mimeType:"application/json",buffer:file
    });
    await el(".ev-info").getByText(/未核验.*delegated-readonly-v2/s).waitFor();
    assert.doesNotMatch(await el(".ev-info").innerText(),/历史实测/);
    assert(await el(".ev-versions").isHidden());
    assert.equal(requests.length,2);
    assert.deepEqual(errors,[]);
  } finally {
    await browser.close();
  }
})().catch(err=>{console.error(err);process.exitCode=1;});
"""


@pytest.mark.skipif(os.environ.get("SPECHARNESS_BROWSER") != "1", reason="requires Playwright")
def test_recorded_study_browser(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("specharness.app.provider_client", lambda *_: pytest.fail("provider"))
    app = Application(tmp_path)
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http:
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
