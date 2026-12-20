// Synthetic workbench receipts. Run with COVERAGE_SHOTS=1 to refresh the localized README examples.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const origin=process.argv[2],sid="sh_"+"e".repeat(32),capture=process.env.COVERAGE_SHOTS==="1";

async function exercise(browser,zh){
  const t=(en,cn)=>zh?cn:en;
  const title=t("Fix test runner detection","修复测试框架识别");
  const chat={id:sid,title,project:"/demo/tools",policy:"balanced",status:"idle",
    events:[],updated_at:1,memory:[],test_grants:[]};
  const source=(prompt,expected)=>'from runner import detect\nself.assertEqual(detect("'+prompt+'"), "'+expected+'")';
  const makeItem=(id,text,kind,inputs)=>{
    const scenarios=inputs.map(([prompt,expected],i)=>({
      test:"test_"+id.toLowerCase()+(i?"_2":""),kind,scenario:i?"boundary":"normal",
      check_code:source(prompt,expected)
    }));
    return {id,text,kind,scenarios,test:scenarios[0].test,status:"passed",reproduced:kind==="fix",
      evidence:scenarios.flatMap(s=>[-1,0,1].map(attempt=>({test:"IndependentChecks."+s.test,
        attempt,runner:"unittest",independent:true,status:attempt===-1 && kind==="fix"?"failed":"passed"})))};
  };
  const items=[
    makeItem("AC1",t("Infer pytest from node IDs and parametrized names.","通过节点 ID 和带参数的测试名识别 pytest。"),
      "fix",[["test_app.py::test_args","pytest"],["tests/test_file.py::test_path[utf8]","pytest"]]),
    makeItem("AC2",t("Honor an explicit request for unittest.","优先使用用户指定的 unittest。"),
      "regression",[["Use unittest","unittest"],["Use unittest for test_parts[1]","unittest"]])
  ];
  const probe={id:"AC1",behavior:"B2",test:"test_probe1",source:source("Fix test_counts[negative]","pytest"),
    rationale:t("Brackets identify a pytest parameter even without a file path.",
      "即使没有文件路径，方括号也能标明 pytest 参数。"),
    runs:[{attempt:0,status:"failed",detail:"AssertionError: 'unittest' != 'pytest'"},{attempt:1,status:"passed"}]};
  const behavior=(id,behavior,text,targeted=false)=>({id,behavior,text,risk:targeted?"high":"low",targeted,
    examples:targeted?[]:[1,2],tests:targeted?[]:items.find(i=>i.id===id).scenarios.map(s=>s.test),status:"passed"});
  const behaviors=[
    behavior("AC1","B1",t("Detect pytest from a file and node ID","根据文件路径和节点 ID 识别 pytest")),
    behavior("AC1","B2",t("Recognize a parametrized name without a path","识别不带路径的参数化测试名"),true),
    behavior("AC2","B3",t("Keep an explicit unittest selection","保留明确指定的 unittest"))
  ];
  const report={mode:"compare",coverage:"adaptive",phase:"complete",runner:"unittest",suite:"passed",items,
    repairs:1,recovery:[{attempt:1,reason:"assertion",route:"auto",progress:"resolved",edited:true}],
    requirement_coverage:{decision:"challenge",reason:"gap",inputs:{AC1:2,AC2:2},behaviors},
    challenge:{status:"passed",cases:[probe]},delivery:{elapsed_ms:22640,cost_usd:.0126,interventions:9,
      files:["runner.py"],suite_counts:{passed:18,failed:0,skipped:0}}};
  const reuse={...report,repairs:0,recovery:[],items:items.map(item=>({...item,
      evidence:item.evidence.filter(e=>e.attempt!==1)})),
    requirement_coverage:{decision:"reuse",reason:"covered",inputs:{AC1:2,AC2:2},behaviors:[behaviors[0],behaviors[2]]},
    challenge:{status:"skipped",reason:"covered",cases:[]}};
  const page=await browser.newPage({viewport:{width:1280,height:1600},deviceScaleFactor:capture?2:1,
    reducedMotion:"reduce",permissions:["clipboard-read","clipboard-write"]});
  const errors=[],sent=[];
  let next;
  page.on("pageerror",err=>errors.push(err.message));
  page.setDefaultTimeout(6000);
  await page.route("**/*",route=>{
    const req=route.request(),url=new URL(req.url());
    if(url.origin!==origin)return route.abort();
    if(!url.pathname.startsWith("/api/chats"))return route.continue();
    if(url.pathname==="/api/chats")return route.fulfill({json:{chats:[{...chat,events:undefined}]}});
    if(req.method()==="POST"){
      const {recovery_policy}=req.postDataJSON();
      sent.push(recovery_policy);
      chat.events=[{id:1,kind:"user",text:title},{id:2,kind:"acceptance",text:"",acceptance:{...next,recovery_policy}}];
      chat.updated_at++;
    }
    return route.fulfill({json:chat});
  });
  const loc=s=>page.locator(s);
  const policy=loc("#chat-recovery-policy"),expand=loc(".chat-acceptance-option summary");
  const card=loc(".chat-stream .acceptance-card"),coverage=card.locator(".check-coverage");
  async function send(arm,receipt,phase="incomplete"){
    next=receipt;
    await loc("#chat-input").fill(title);
    await loc(".chat-send").click();
    await loc("#chat-input:enabled").waitFor();
    assert.equal(sent.at(-1),arm);
    assert.equal(await card.getAttribute("data-phase"),phase);
    assert.equal(await card.locator(".report-note").count(),Number(phase==="complete"));
  }
  async function fits(...elements){
    await page.evaluate(()=>document.fonts.ready);
    for(const el of elements)assert.ok(await el.evaluate(e=>e.scrollWidth<=e.clientWidth+1),String(el));
  }
  try{
    await page.goto(origin+"/?lang="+t("en","zh-CN")+"#chat/"+sid);
    const decision=card.locator(".check-adaptive");
    const adaptive=(level,reasons,preference="balanced")=>({level,reasons,preference});
    const base={...reuse,items:[reuse.items[0]],challenge:undefined,requirement_coverage:undefined,
      adaptive:adaptive("base",["fix"],"cost")};
    const challenge={...report,items:[report.items[0]],requirement_coverage:undefined,
      adaptive:adaptive("challenge",["fix"])};
    const full={...report,adaptive:adaptive("coverage",["criteria","fix"])};
    assert.match(await expand.innerText(),t(/Adaptive checks/,/按需复验/));
    await expand.click();
    assert.equal(await policy.inputValue(),"adaptive");
    assert.match(await loc("#recovery-help").innerText(),t(/Balanced.*cost.*approval/,/均衡.*费用.*确认/));
    assert.deepEqual(await policy.locator("optgroup option").evaluateAll(options=>options.map(o=>o.value)),
      ["F","G","H","I","J","K","L","M"]);
    await expand.click();
    await send("adaptive",base,"complete");
    assert.match(await decision.innerText(),t(/Economy[\s\S]*suite only/,/成本优先[\s\S]*仅运行/));
    assert.equal(await card.locator(".check-challenge").count(),0);
    await send("adaptive",challenge,"complete");
    assert.match(await decision.innerText(),t(/Additional counterexamples/,/补充独立反例/));
    assert.equal(await card.locator(".check-challenge").count(),1);
    assert.equal(await coverage.count(),0);
    for(const invalid of [
      {...base,adaptive:undefined},{...base,adaptive:adaptive("pending",[])},
      {...base,adaptive:adaptive("base",["fix"])},{...base,adaptive:adaptive("base",["<img src=x>"])},
      {...base,adaptive:adaptive("base",[])},{...base,adaptive:adaptive("base",["simple","fix"])},
      {...base,adaptive:adaptive("base",["simple"],"quality")},
      {...challenge,challenge:undefined},{...full,requirement_coverage:undefined},
      {...full,challenge:undefined},{...full,challenge:{status:"passed",cases:[]}},
      {...reuse,adaptive:adaptive("coverage",["quality"],"quality")}
    ]){
      await send("adaptive",invalid);
      assert.equal(await card.locator("img").count(),0);
    }
    await send("adaptive",{...full,adaptive:adaptive("coverage",["quality","criteria","fix"],"quality")},"complete");
    assert.match(await decision.innerText(),t(/Quality[\s\S]*targeted checks/,/质量优先[\s\S]*定向复验/));
    await send("adaptive",full,"complete");
    assert.match(await coverage.innerText(),/3\/3/);
    const reason=t("There are multiple requirements.","存在多项验收要求。");
    assert.ok((await decision.innerText()).includes(reason));
    await page.setViewportSize({width:320,height:640});
    await fits(card,decision,coverage);
    await loc(".chat-outputs").click();
    await loc("[data-category=acceptance]").click();
    assert.ok((await loc(".output-checks .check-adaptive").innerText()).includes(reason));
    await loc("[data-copy]").click();
    await loc("[data-copy] span").filter({hasText:t("Copied","已复制")}).waitFor();
    assert.ok((await page.evaluate(()=>navigator.clipboard.readText())).includes(reason));
    await page.keyboard.press("Escape");
    await page.setViewportSize({width:1280,height:1600});
    await expand.click();
    await policy.selectOption("L");
    assert.match(await loc("#recovery-help").innerText(),t(/Always/,/始终/));
    await send("L",report,"complete");
    assert.equal(await decision.count(),0);
    await send("L",reuse);
    const question="How should <img src=x> be handled?";
    await send("L",{...report,requirement_coverage:{decision:"clarify",reason:"ambiguous",behaviors:[]},
      challenge:{status:"unverified",reason:"ambiguous",question}});
    assert.ok((await coverage.innerText()).includes(question));
    assert.equal(await coverage.locator("img").count(),0);
    await send("L",{...report,requirement_coverage:{decision:"clarify",reason:"limit",behaviors:[]},
      challenge:{status:"unverified",reason:"ambiguous",question:"未覆盖的行为超过三项，请拆分需求后重新验收。"}});
    assert.match(await coverage.innerText(),t(/Split the request/,/拆分需求/));
    // The explicit independent mode stores the one original method directly on the criterion.
    const first=items[0],original=first.scenarios[0];
    const single={...first,scenarios:undefined,check_code:original.check_code,
      evidence:first.evidence.filter(e=>e.attempt>=0 && e.test.endsWith("."+original.test))};
    const sparse={...report,mode:"independent",coverage:undefined,items:[single],
      requirement_coverage:{decision:"challenge",reason:"sparse",inputs:{AC1:1},behaviors:[
        {...behaviors[0],examples:[1],tests:[original.test],targeted:true}
      ]},challenge:{status:"passed",cases:[{...probe,behavior:"B1"}]}};
    await send("L",sparse,"complete");
    assert.match(await coverage.innerText(),t(/Too few distinct/,/不同输入不足/));
    await coverage.locator("summary").click();
    for(const code of [original.check_code,probe.source])assert.ok((await coverage.innerText()).includes(code));
    await coverage.locator("summary").click();
    await send("L",{...sparse,items:[{...single,evidence:single.evidence.slice(0,1)}]});
    assert.match(await coverage.innerText(),/0\/1/);
    await policy.selectOption("M");
    assert.match(await loc("#recovery-help").innerText(),t(/two distinct inputs/,/两个不同输入/));
    await expand.click();
    await send("M",reuse,"complete");
    assert.match(await coverage.innerText(),t(/Reused original tests/,/复用原有用例/));
    assert.match(await card.innerText(),t(/2 distinct inputs/,/2 个不同输入/));
    await coverage.locator("summary").first().click();
    assert.ok((await coverage.innerText()).includes(items[0].scenarios[1].check_code));
    await coverage.locator("summary").first().click();
    const plan=reuse.requirement_coverage;
    for(const invalid of [
      {...reuse,requirement_coverage:undefined},
      {...reuse,requirement_coverage:{...plan,inputs:{AC1:1,AC2:2}}},
      {...reuse,requirement_coverage:{...plan,behaviors:[{...behaviors[0],risk:"high"},behaviors[2]]}},
      {...reuse,requirement_coverage:{...plan,behaviors:[{...behaviors[0],tests:["test_ac2","test_ac1_2"]},behaviors[2]]}},
      {...reuse,challenge:{status:"skipped",reason:"not_reached"}},
      {...report,integrity:"stale"},
      {...report,challenge:{status:"passed",cases:[{...probe,behavior:"B9"}]}},
      {...report,challenge:{status:"passed",cases:[{...probe,runs:[probe.runs[0]]}]}},
      {...report,requirement_coverage:{...report.requirement_coverage,behaviors:behaviors.slice(0,2)}}
    ])await send("M",invalid);
    await send("M",report,"complete");
    assert.equal(await coverage.locator("details").count(),3);
    assert.match(await coverage.innerText(),/3\/3/);
    assert.match(await coverage.innerText(),t(/High risk/,/高风险/));
    assert.match(await coverage.innerText(),t(/Original gap/,/原有缺口/));
    await coverage.locator("summary").nth(1).click();
    for(const value of [probe.rationale,probe.source,probe.runs[0].detail])assert.ok((await coverage.innerText()).includes(value));
    await fits(card,coverage);
    if(capture){
      await page.mouse.move(0,0);
      await card.evaluate(el=>el.scrollIntoView({block:"center"}));
      await card.screenshot({animations:"disabled",path:"assets/"+(zh?"zh-CN/":"")+"specharness-coverage.png"});
    }
    await page.setViewportSize({width:320,height:640});
    await page.emulateMedia({colorScheme:"dark"});
    await fits(card,coverage,coverage.locator("summary").nth(1));
    await loc(".chat-outputs").click();
    await loc("[data-category=acceptance]").click();
    await fits(loc(".output-checks .check-coverage"));
    await loc("[data-copy]").click();
    await loc("[data-copy] span").filter({hasText:t("Copied","已复制")}).waitFor();
    const copied=(await page.evaluate(()=>navigator.clipboard.readText())).replaceAll("\r\n","\n");
    for(const value of [...behaviors.map(r=>r.text),probe.rationale,probe.source,"test_probe1","test_ac1_2",probe.runs[0].detail]){
      assert.ok(copied.includes(value),value);
    }
    assert.deepEqual(errors,[]);
  }finally{await page.close();}
}
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH || undefined});
  try{for(const zh of [false,true])await exercise(browser,zh);}
  finally{await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
