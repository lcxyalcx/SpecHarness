// Serve the real app but intercept all chat requests. No project or provider is needed.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const origin=process.argv[2];
const project="/local/csv-reader";
const demo="sh_"+"a".repeat(32), general="sh_"+"b".repeat(32);
const code="Fix the CSV reader. Keep empty fields, quoted commas and trailing delimiters.";
const test="tests/test_csv.py::test_empty_fields";
const result=(attempt,status,detail="")=>({runner:"pytest",test,status,attempt,detail});
const first=result(0,"failed","AssertionError: ['a', 'c'] != ['a', '', 'c']");
const item={id:"AC1",text:"Keep empty fields between delimiters.",test:"test_empty_fields",target:test};
const current={
  phase:"checking",source:"model",runner:"pytest",repairs:1,
  items:[
    {...item,status:"failed",evidence:[first]},
    {id:"AC2",text:"Preserve commas inside quoted fields.",status:"passed",evidence:[
      {...result(0,"passed"),test:"tests/test_csv.py::test_quoted_commas"}
    ]},
    {id:"AC3",text:"Return an empty field for a trailing delimiter.",status:"pending",
      test:"test_trailing_delimiter",evidence:[]}
  ]
};
const prior={phase:"complete",source:"local",runner:"unittest",repairs:2,suite:"failed",
  items:[{...item,text:"Treat <img src=x> as text.",status:"passed",evidence:[
    {attempt:2,status:"passed",test:"ParserTests.test_"+"html".repeat(70),runner:"unittest",detail:"<script>alert(1)</script>"}
  ]}]};
const checks=(id,acceptance)=>({id,kind:"acceptance",acceptance,text:""});
const independent=(id,attempt,status,detail="")=>({
  runner:"unittest",independent:true,test:"test_specharness_delivery.IndependentChecks.test_ac"+id,
  status,attempt,detail
});
const fix={
  ...item,kind:"fix",status:"passed",reproduced:true,project_test:item.test,test:"test_ac1",
  check_code:'from reader import parse\nself.assertEqual(parse("a,,c"), ["a", "", "c"])',
  evidence:[
    independent(1,-1,"failed",first.detail),independent(1,0,"failed",first.detail),
    first,independent(1,1,"passed"),result(1,"passed")
  ]
};
const regression={
  ...current.items[1],kind:"regression",test:"test_ac2",reproduced:null,
  evidence:[independent(2,-1,"passed"),independent(2,0,"passed"),independent(2,1,"passed")]
};
const report={
  ...current,mode:"compare",phase:"complete",suite:"passed",items:[fix,regression],
  delivery:{elapsed_ms:15404,cost_usd:.006425,interventions:7,files:["src/reader.py","tests/test_csv.py"],
    suite_counts:{passed:12,failed:0,skipped:1}}
};
let chat, sent=[], approvals=[], nextReport;
async function serve(route) {
  const req=route.request(), path=new URL(req.url()).pathname;
  const reply=json=>route.fulfill({json});
  if(!req.url().startsWith(origin+"/"))return route.abort();
  if(!path.startsWith("/api/chats"))return route.continue();
  if(req.method()==="GET")return reply(path==="/api/chats"?{chats:[]}:chat);
  const data=req.postDataJSON();
  if(path==="/api/chats"){
    chat={id:data.project?demo:general,project:data.project,status:"idle",events:[],
      interventions:{allowed:0,denied:0,interrupted:0,confirmation_ms:0,complete:true},
      policy:data.policy,title:"CSV reader",updated_at:1};
  }else if(path.endsWith("/messages")){
    sent.push(data);
    if(nextReport){
      chat.events=[{id:3,kind:"user",text:data.text},checks(4,nextReport)];
      chat.interventions.allowed=nextReport.delivery.interventions;
      chat.interventions.confirmation_ms=4350;
      nextReport=null;
    }else if(chat.project && data.acceptance){
      chat.events=[
        {id:1,kind:"user",text:"Keep markup in CSV fields."},checks(2,prior),
        {id:3,kind:"user",text:data.text},checks(4,current),
        {id:5,kind:"permission",permission_id:"run",text:"在 /local/csv-reader 执行项目测试\n运行全部测试并记录每个用例的结果，用于逐项验收。\npython -m pytest -q"}
      ];
      chat.status="waiting";
    }else{
      chat.events.push({id:9,kind:"user",text:data.text},{id:10,kind:"assistant",text:"OK"});
    }
  }else if(path.endsWith("/permissions/run")){
    approvals.push(data);
    chat.interventions.allowed=1;
    chat.interventions.confirmation_ms=1500;
    chat.events[4].decision=data.allow?"allowed":"denied";
    chat.status="idle";
    chat.events[3]=checks(4,{...current,phase:"complete",suite:"passed",items:[
      {...item,status:"passed",evidence:[first,result(1,"passed")]},
      {...current.items[1],evidence:[{...result(1,"passed"),test:"tests/test_csv.py::test_quoted_commas"}]},
      {...current.items[2],status:"passed",evidence:[{...result(1,"passed"),test:"tests/test_csv.py::test_trailing_delimiter"}]}
    ]});
  }else throw new Error(path);
  chat.updated_at++;
  return reply(chat);
}

(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH || undefined});
  const page=await browser.newPage({viewport:{width:1260,height:880},reducedMotion:"reduce",
    permissions:["clipboard-write","clipboard-read"]});
  const errors=[];
  page.on("pageerror",error=>errors.push(error.message));
  page.setDefaultTimeout(5500);
  await page.route("**/*",serve);
  const loc=s=>page.locator(s), click=s=>loc(s).click(), text=s=>loc(s).innerText();
  const settle=()=>page.evaluate(async()=>{
    await document.fonts.ready;
    // Reduced motion shortens transitions without removing them. Wait for the new viewport.
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    await Promise.allSettled(document.getAnimations().filter(a=>a instanceof CSSTransition).map(a=>a.finished));
  });
  const fits=async (...selectors)=>{
    for(const s of selectors){
      const dims=await loc(s).evaluate(el=>[el.scrollWidth,el.clientWidth,innerWidth]);
      assert.ok(dims[0]<=dims[1]+1,s+" "+dims);
    }
  };
  const toggle=".chat-acceptance-toggle", card='[data-event="4"] .acceptance-card';
  const mode="#chat-acceptance-mode";
  const submit=async value=>{
    await loc("#chat-input").fill(value);
    await click(".chat-send");
  };
  const showReport=async (selection,state,message=code)=>{
    nextReport=state;
    await loc(mode+":enabled").selectOption(selection);
    await submit(message);
    await loc(mode+":enabled").waitFor();
    assert.equal(sent.at(-1).acceptance_mode,selection);
  };
  const preview=async lang=>{
    if(!process.env.SHOTS)return;
    await page.emulateMedia({colorScheme:"light"});
    await page.setViewportSize({width:1260,height:880});
    await settle();
    await loc(".output-checks").evaluate(el=>el.scrollTop=0);
    await page.screenshot({path:"outputs/acceptance-qa/delivery-"+lang+".png",animations:"disabled"});
  };
  try{
    await page.goto(origin+"/#chat");
    await loc(".chat-bind").waitFor();
    assert.ok(await loc(toggle).isHidden());
    await click(".chat-bind");
    await loc("#chat-project-path").fill(project);
    await click(".chat-bind-form [type=submit]");
    assert.equal(await loc(toggle).getAttribute("aria-checked"),"true");
    await click(".chat-acceptance-option summary");
    assert.match(await text("#acceptance-help"),/small-model call.*approve.*two rounds/);
    await click(".chat-acceptance-option summary");
    await submit(code);
    await loc(".chat-pending").waitFor();
    assert.equal(sent[0].acceptance,true);
    assert.equal(sent[0].acceptance_mode,"auto");
    assert.equal(sent[0].recovery_policy,"adaptive");
    assert.ok(await loc(mode).isDisabled());
    assert.ok(await loc(toggle).isDisabled());
    assert.match(await text(".chat-permission pre"),/Run the full suite/);
    assert.match(await text('[data-event="2"]'),/Incomplete[\s\S]*Suite failed/);
    assert.equal(await loc('[data-event="2"] .acceptance-card').getAttribute("data-phase"),"incomplete");
    await click(card+" [data-check=AC3] summary");
    assert.match(await text(card),/Expected test · test_trailing_delimiter/);
    await click(card+" [data-check=AC3] summary");
    await click(card+" [data-check=AC1] summary");
    assert.match(await text(card),/Initial run.*Failed/);
    assert.equal(await text(card+" [data-check=AC1] .check-evidence > code"),"Expected test · "+test);
    await click(".chat-pending");
    await click("[data-answer=yes]");
    await loc(card+'[data-phase="complete"]').waitFor();
    assert.deepEqual(approvals,[{allow:true}]);
    assert.equal(await loc(".chat-stream .acceptance-card").count(),2);
    assert.equal(await loc(card+" details[open]").count(),1);
    assert.match(await text(card),/3\/3 passed[\s\S]*After repair 1[\s\S]*Initial run/);
    if(process.env.SHOTS){
      await loc(card).evaluate(el=>el.scrollIntoView({block:"center"}));
      await page.screenshot({path:"outputs/acceptance-qa/inline.png"});
    }
    await click(".chat-outputs");
    await click("[data-category=acceptance]");
    assert.equal(await loc(".output-list button").count(),2);
    assert.match(await text(".output-actions strong"),/Turn 2/);
    await click(".output-checks [data-check=AC1] summary");
    if(process.env.SHOTS)await page.screenshot({path:"outputs/acceptance-qa/demo.png"});
    await click("[data-copy]");
    assert.match(await page.evaluate(()=>navigator.clipboard.readText()),/After repair 1[\s\S]*AssertionError/);
    await click('[data-entry="2"]');
    await click(".output-checks summary");
    assert.equal(await loc(".acceptance-card img,.acceptance-card script").count(),0);
    assert.match(await text(".output-checks"),/<script>alert\(1\)<\/script>/);
    for(const [width,height] of [[320,568],[395,754],[736,360],[1280,800]]){
      await page.setViewportSize({width,height});
      await settle();
      await fits(".output-dialog",".output-tabs",".output-actions",".output-checks",
        ".output-checks .acceptance-card",".chat-acceptance-option",".chat-compose-bar",card);
    }
    await click("[data-jump]");
    assert.equal(await loc('[data-event="2"]:focus').count(),1);
    await click(toggle);
    await submit("Only explain this.");
    await loc(".chat-reply").waitFor();
    assert.equal(sent[1].acceptance,false);
    assert.equal(Object.hasOwn(sent[1],"acceptance_mode"),false);
    assert.equal(Object.hasOwn(sent[1],"recovery_policy"),false);
    await click(".chat-new");
    await loc(".chat-bind:enabled").waitFor();
    assert.ok(await loc(toggle).isHidden());
    await submit("Hello");
    await loc(".chat-reply").waitFor();
    assert.equal(Object.hasOwn(sent[2],"acceptance"),false);
    assert.equal(Object.hasOwn(sent[2],"acceptance_mode"),false);
    assert.equal(Object.hasOwn(sent[2],"recovery_policy"),false);
    await click(".chat-outputs");
    assert.ok(await loc("[data-category=acceptance]").isHidden());
    await page.keyboard.press("Escape");
    chat.events=[{kind:"user",text:"修复解析器",id:3},checks(4,{...current,phase:"incomplete",
      suite:"unverified",unverified_tests:["tests/test_csv.py::test_regression[<img>]"],truncated:true,items:[
      {...item,text:"保留两个分隔符之间的空字段。",status:"unverified",reason:"stale",evidence:[first]}
    ]})];
    chat.project=project;
    chat.id=demo;
    await page.emulateMedia({colorScheme:"dark"});
    await page.setViewportSize({width:320,height:660});
    await page.goto(origin+"/?lang=zh-CN#chat/"+demo);
    await loc(card).waitFor();
    assert.match(await text(card),/验收未完成[\s\S]*需重新测试/);
    assert.match(await text(card),/此前失败的用例仍需通过复测.*test_regression\[<img>\]/);
    assert.equal(await loc(card+" img").count(),0);
    assert.match(await text(card+" .acceptance-warning"),/最多验收 8 项/);
    assert.equal(await text(toggle),"自动验收");
    await click(".chat-acceptance-option summary");
    assert.match(await text("#acceptance-help"),/额外调用一次小模型.*两轮修复/);
    await page.evaluate(()=>document.fonts.ready);
    assert.ok(await loc(".chat-acceptance-option summary").evaluate(el=>el.clientHeight<40));
    assert.equal(await loc(".chat-compose-bar").evaluate(el=>el.getBoundingClientRect().top>=document.querySelector("#acceptance-help").getBoundingClientRect().bottom),true);
    if(process.env.SHOTS)await page.screenshot({path:"outputs/acceptance-qa/phone.png"});
    await fits(".chat-acceptance-option",".chat-compose-wrap",card);
    await click(".chat-outputs");
    await click("[data-category=acceptance]");
    assert.match(await text(".output-actions strong"),/第 1 轮 · 自动验收/);
    await fits(".output-tabs",".output-checks");
    await page.keyboard.press("Escape");
    await click(".chat-acceptance-option summary");
    const zh={...report,items:[{...fix,text:"保留相邻分隔符之间的空字段。"},
      {...regression,text:"保留引号内的逗号。"}]};
    await showReport("compare",zh,"修复 CSV 解析器，保留空字段和引号内的逗号。");
    assert.match(await text(card),/交付报告[\s\S]*独立验收 Agent · 前后对照[\s\S]*通过 12，失败 0，跳过 1/);
    assert.match(await text(card),/缺陷修复 · 已复现[\s\S]*回归测试/);
    await click(card+" [data-check=AC1] summary");
    assert.match(await text(card),/修改前 · 独立用例 · unittest · 失败[\s\S]*首次修改后[\s\S]*第 1 轮修复后/);
    await fits(".chat-acceptance-option",card,card+" .check-source",card+" .delivery-stats");
    await click(".chat-outputs");
    await click("[data-category=acceptance]");
    await click(".output-checks [data-check=AC1] summary");
    assert.equal(await loc(".output-checks .check-history strong").first().innerText(),"失败");
    await preview("zh");
    await click("[data-copy]");
    assert.match(await page.evaluate(()=>navigator.clipboard.readText()),/交付报告[\s\S]*人工介入 7[\s\S]*src\/reader.py[\s\S]*修改前/);
    await fits(".output-actions",".output-checks",".output-checks .acceptance-card");
    await page.keyboard.press("Escape");
    await showReport("standard",{...report,mode:"standard",items:[{...item,status:"passed",evidence:[result(1,"passed")]}]});
    assert.match(await text(card),/标准验收/);
    assert.doesNotMatch(await text(card),/独立验收 Agent|复现/);
    await showReport("independent",{...report,mode:"independent",
      items:[{...fix,evidence:fix.evidence.slice(1)}],delivery:{...report.delivery,cost_usd:null}});
    assert.match(await text(card),/独立验收 Agent[\s\S]*未知/);
    assert.doesNotMatch(await text(card),/复现|前后对照/);

    const source='print("<img src=x>")\n# 修改前运行独立验收用例。';
    chat.events=[{id:3,kind:"user",text:code},checks(4,{...report,phase:"baseline",suite:null,items:[]}),
      ...["前","后"].map((stage,i)=>({id:5+i,kind:"permission",decision:"allowed",
        text:"在 "+project+" 执行项目测试\n修改"+stage+"运行独立验收用例。\npython /tmp/run_tests.py unittest\n\n"+source}))];
    await page.emulateMedia({colorScheme:"light"});
    await page.setViewportSize({width:360,height:735});
    await page.goto(origin+"/?lang=en#chat/"+demo);
    await loc(card).waitFor();
    assert.match(await text(card),/Testing before edits/);
    assert.match(await text('[data-event="5"] pre'),/Run independent tests before edits/);
    assert.match(await text('[data-event="6"] pre'),/Run independent tests after edits/);
    assert.ok((await text('[data-event="6"] pre')).endsWith(source));
    assert.equal(await loc(".chat-permission img").count(),0);
    await showReport("auto",report);
    assert.match(await text(card),/Delivery report[\s\S]*Independent agent · Before & after[\s\S]*Reproduced/);
    await click(card+" .delivery-files summary");
    await click(card+" [data-check=AC1] summary");
    assert.match(await text(card),/15.4 s[\s\S]*\$0.0064[\s\S]*src\/reader.py/);
    assert.equal(await text(card+" .check-source"),fix.check_code);
    await fits(".chat-acceptance-option",card,card+" .delivery-files",card+" [data-check=AC1] .check-evidence");
    await click(".chat-outputs");
    await click("[data-category=acceptance]");
    assert.match(await text(".output-actions strong"),/Delivery report/);
    await click(".output-checks [data-check=AC1] summary");
    assert.deepEqual(await loc(".output-checks [data-check=AC1] .check-history strong").allTextContents(),["Failed","Failed","Passed"]);
    await preview("en");
    await click("[data-copy]");
    const copy=await page.evaluate(()=>navigator.clipboard.readText());
    assert.match(copy,/Delivery report[\s\S]*Interventions 7[\s\S]*Bug fix · Reproduced[\s\S]*self.assertEqual/);
    assert.match(copy,/Before edits · Independent test · unittest · Failed[\s\S]*After initial edits[\s\S]*After repair 1 · Project test · pytest · Passed/);
    await fits(".output-tabs",".output-actions",".output-checks .acceptance-card");
    await page.keyboard.press("Escape");
    // Even a conflicting success flag cannot turn missing evidence into a verified fix.
    for(const [changes,why] of [
      [{items:[{...fix,reproduced:false,reason:"not_reproduced",evidence:[independent(1,-1,"passed"),independent(1,1,"passed")]}]},/Not reproduced/],
      [{items:[{...fix,evidence:[]}]},/invalid baseline/],
      [{items:[fix,{...regression,evidence:regression.evidence.slice(1)}]},/invalid baseline/],
      [{items:[{...fix,evidence:fix.evidence.filter(e=>e.independent)}]},/No matching test/],
      [{items:[regression]},/needs a bug/],
      [{suite:null},/Project suite unverified/],
      [{integrity:"changed"},/Existing tests changed/],
      [{integrity:"stale"},/Project files changed/]
    ]){
      await showReport("compare",{...report,...changes});
      assert.equal(await loc(card).getAttribute("data-phase"),"incomplete");
      assert.match(await text(card),why);
    }
    await showReport("compare",{...report,items:[{...fix,check_code:'self.assertEqual("<img>", "<img>")'}],
      delivery:{...report.delivery,files:["<img src=x>.py"]}});
    assert.equal(await loc(card+" img").count(),0);
    assert.match(await loc(card+" .check-source").textContent(),/<img>/);
    assert.equal(await loc(card+" .delivery-files code").textContent(),"<img src=x>.py");
    assert.deepEqual(errors,[]);
  }finally{
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
