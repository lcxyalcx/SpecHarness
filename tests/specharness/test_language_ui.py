"""Check language selection and the scripted demo without contacting a model."""

import os
import subprocess
import threading

import pytest

from specharness.app import Application, Handler, WorkbenchServer

BROWSER = r"""
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const url = process.argv[1], blocked = process.argv[2] === "blocked";
const errors = [];
(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROME_PATH || undefined});
  try {
    const page = await browser.newPage({locale:"zh-CN"});
    page.setDefaultTimeout(5000);
    page.on("pageerror", e => errors.push(e.message));
    await page.route("**/*", route => {
      const req = route.request();
      if (req.url().startsWith(url + "/") && (req.method() === "GET" ||
          (req.method() === "POST" && req.url() === url + "/api/demo"))) {
        return route.continue();
      }
      errors.push(req.method() + " " + req.url());
      return route.abort();
    });
    if (blocked) await page.addInitScript(() => {
      Object.defineProperty(window, "localStorage", {
        get() { throw new DOMException("Storage disabled", "SecurityError"); }
      });
    });

    const byName = (role, name) => page.getByRole(role, {name,exact:true});
    const checkLanguage = async en => {
      const nav = byName("navigation", en ? "Main navigation" : "主导航");
      await nav.waitFor();
      assert.equal(await page.locator("html").getAttribute("lang"), en ? "en" : "zh-CN");
      const toggle = byName("button", en ? "Switch to Simplified Chinese" : "切换到英文");
      assert.equal(await toggle.innerText(), en ? "中文" : "English");
      assert.equal(await toggle.getAttribute("lang"), en ? "zh-CN" : "en");
      const help = byName("button", en ? "Help" : "使用说明");
      assert.equal(await help.getAttribute("title"), en ? "Help" : "使用说明");
    };
    await page.goto(url + "/#sessions?scope=demo");
    assert.equal(await page.evaluate(() => navigator.language), "zh-CN");
    await checkLanguage(true);
    await byName("heading","Run history").waitFor();
    // A successful font request alone cannot tell us which face drew the heading.
    const session = await page.context().newCDPSession(page);
    await session.send("DOM.enable");
    await session.send("CSS.enable");
    const checkHeadingFont = async en => {
      await page.evaluate(() => document.fonts.ready);
      const {root} = await session.send("DOM.getDocument");
      const {nodeId} = await session.send("DOM.querySelector", {
        nodeId:root.nodeId, selector:"main h1"
      });
      const {fonts} = await session.send("CSS.getPlatformFontsForNode", {nodeId});
      const expected = en ? "Literata" : "Noto Serif SC";
      assert.ok(fonts.some(font => font.isCustomFont && font.glyphCount > 0 &&
        font.familyName.startsWith(expected)), JSON.stringify(fonts));
    };
    await checkHeadingFont(true);
    await byName("searchbox","Search by run ID").waitFor();
    await byName("button","Run offline demo").click();
    await byName("heading","Run details").waitFor();
    const hash = new URL(page.url()).hash;
    assert.match(hash, /^#sessions\/[^?]+\?scope=demo$/);

    const checkDemo = async en => {
      await checkLanguage(en);
      await byName("heading", en ? "Run details" : "运行详情").waitFor();
      await checkHeadingFont(en);
      assert.equal(new URL(page.url()).hash, hash);
      assert.equal(await page.title(), (en ? "Run details" : "运行详情") + " · SpecHarness");
      await byName("region", en ? "Run metrics" : "运行统计").waitFor();
      await byName("heading", en ? "Routing timeline" : "模型切换记录").waitFor();
      const review = en ? "Step 2, Review, open details" : "第 2 步，大模型审核，打开详情";
      await byName("button", review).click();
      const repair = page.locator("#trace-step-2 .segment-list p");
      await repair.waitFor();
      const reason = en ? "triple should multiply by 3." : "triple 应乘以 3。";
      assert.equal(await repair.innerText(), reason);
      if (en) {
        const copy = await page.locator("main").evaluate(main => [
          main.textContent, ...[...main.querySelectorAll("[aria-label]")].map(
            el => el.getAttribute("aria-label"))
        ].join(" "));
        assert.doesNotMatch(copy, /\p{Script=Han}/u);
      }
    };
    await checkDemo(true);
    for (const next of ["zh-CN", "en-US"]) {
      await page.locator("#language-switch").click();
      await checkDemo(next === "en-US");
      const params = new URL(page.url()).searchParams;
      assert.equal(params.get("lang"), blocked ? next : null);
      if (!blocked) {
        assert.equal(await page.evaluate(() => localStorage.getItem("specharness.lang")), next);
      }
      await page.reload();
      await checkDemo(next === "en-US");
    }
    if (!blocked) {
      const loc = selector => page.locator(selector);
      await page.emulateMedia({reducedMotion:"reduce"});
      await page.goto(url + "/#chat");
      await loc(".chat-preview").click();
      await loc(".demo-inspect").waitFor();
      assert.equal(await loc(".demo-chapters button").count(),7);
      assert.equal(await loc(".demo-chapters [aria-current]").innerText(),"1");
      assert.equal(await loc("chat-route-instrument").getAttribute("data-moving"),null);
      await loc(".demo-outline button").nth(1).click();
      assert.match(await loc(".demo-minus").innerText(),/return n \* 2/);
      assert.match(await loc(".demo-plus").innerText(),/return n \* 3/);
      assert.equal(await loc("chat-route-instrument").getAttribute("data-selected"),"review");
      const panels=[".chat-room","route-replay",".demo-inspect",".demo-code",".demo-chapters"];
      for (const width of [1440,1024,768,655,540,390,320]) {
        await page.setViewportSize({width,height:800});
        for (const selector of panels) {
          const fits=await loc(selector).evaluate(e=>e.scrollWidth<=e.clientWidth+1);
          assert.ok(fits,selector+" at "+width);
        }
      }
      await loc("[data-chapter='4']").click();
      assert.equal(await loc("chat-route-instrument").getAttribute("data-selected"),"strong");
      assert.equal(await loc(".demo-plus").innerText(),"Tests passed");
      await page.keyboard.press("End");
      assert.equal(await loc(".demo-chapters [aria-current]").innerText(),"7");
      await page.keyboard.press("Escape");
      assert.equal(await loc(".demo-outline").count(),0);
      assert.equal(await loc(".chat-preview").getAttribute("aria-expanded"),"false");
      await page.goto(url + "/#overview?scope=demo");
      const filter=loc("[data-route-filter=review]");
      await filter.click();
      assert.equal(await loc("#fabric-count b").textContent(),"4");
      assert.equal(await loc("[data-lane=review]").getAttribute("aria-pressed"),"true");
      await loc("[data-lane=review]").click();
      assert.equal(await loc("#fabric-count b").textContent(),"14");
      assert.equal(await filter.getAttribute("aria-pressed"),"false");
      await page.emulateMedia({reducedMotion:"no-preference"});
      await loc("chat-route-instrument[data-moving]").waitFor();
    }
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
})().catch(err => { console.error(err); process.exitCode=1; });
"""


@pytest.mark.skipif(os.environ.get("SPECHARNESS_BROWSER") != "1", reason="requires Playwright")
@pytest.mark.parametrize("storage", ["available", "blocked"])
def test_language_switch_in_demo(tmp_path, monkeypatch, storage):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr("specharness.app.provider_client", lambda *_: pytest.fail("provider"))
    app = Application(tmp_path)
    with WorkbenchServer(("127.0.0.1", 0), Handler) as http:
        http.app = app
        thread = threading.Thread(target=http.serve_forever, args=(0.02,))
        thread.start()
        try:
            subprocess.run(
                ["node", "-e", BROWSER, f"http://127.0.0.1:{http.server_port}", storage],
                check=True,
                timeout=40,
            )
            assert not app.stores["live"].overview()["sessions"]
            assert len(app.stores["demo"].overview()["sessions"]) == (
                1 if storage == "blocked" else 2
            )
        finally:
            http.shutdown()
            thread.join()
            for store in app.stores.values():
                store.close()
