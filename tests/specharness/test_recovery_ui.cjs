// Run against the workbench with simulated receipts. Never read a developer's project.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const origin=process.argv[2],sid="sh_"+"a".repeat(32),permission="c".repeat(32);
const capture=process.env.RECOVERY_SHOTS==="1";

async function exercise(browser,zh){
  const t=(en,cn)=>zh?cn:en;
  const title=t("Fix CSV parsing","修复 CSV 解析");
  const chat={id:sid,title,project:"/demo/orders",policy:"balanced",status:"idle",
    events:[],updated_at:1,memory:[],test_grants:[]};
  const makeCheck=(id,text,kind,states)=>({
    id,text,kind,test:"test_"+id,status:states.at(-1),reproduced:kind==="fix",
    evidence:states.map((status,i)=>({test:"test_"+id,attempt:i-1,status,independent:true,runner:"unittest"}))
  });
  const items=[
    makeCheck("AC1",t("Keep empty fields between commas.","保留相邻逗号之间的空字段。"),"fix",
      ["failed","failed","failed","passed"]),
    makeCheck("AC2",t("Keep quoted commas inside a single field.","带引号的逗号应保留在同一字段内。"),"regression",
      ["passed","passed","failed","passed"])
  ];
  const diagnosis={
    cause:t("The row filter discards empty cells. Splitting on commas also breaks quoted fields.",
      "行过滤器丢弃了空字段。按逗号切分还会拆开带引号的字段。"),
    evidence:t("The first repair still fails AC1 and now fails AC2 on quoted input.",
      "首轮修复后 AC1 仍失败，带引号的输入也未能通过 AC2。"),
    suggestion:t("Preserve the parser’s output before converting cell types.",
      "在转换字段类型前，先保留解析器输出的所有字段。")
  };
  const plan={approach:t("Keep the CSV parser and change only row cleanup.","保留 CSV 解析器，只调整行清洗逻辑。"),steps:[
    t("Remove the empty-cell filter in reader.py.","移除 reader.py 中过滤空字段的条件。"),
    t("Check both empty and quoted fields in the same row.","同时验证一行内的空字段与带引号字段。")
  ]};
  const first={attempt:1,reason:"assertion",route:"auto",progress:"regressed",edited:true};
  const second={attempt:2,reason:"repeated",route:"strong",progress:"resolved",edited:true,diagnosis,plan};
  const report={mode:"compare",phase:"complete",recovery_policy:"I",runner:"pytest",suite:"passed",items,
    repairs:2,recovery:[{...first,restore:"restored"},second],
    delivery:{elapsed_ms:28220,cost_usd:.0143,interventions:6,files:["reader.py"],
      suite_counts:{passed:18,failed:0,skipped:0}}};
  const show=acceptance=>chat.events=[{id:1,kind:"user",text:title},{id:2,kind:"acceptance",text:"",acceptance}];
  const page=await browser.newPage({viewport:{width:1280,height:1420},deviceScaleFactor:capture?2:1,
    reducedMotion:"reduce",permissions:["clipboard-read","clipboard-write"]});
  const sent=[],decisions=[],errors=[];
  page.on("pageerror",err=>errors.push(err.message));
  page.setDefaultTimeout(5000);
  await page.route("**/*",route=>{
    const req=route.request(),url=new URL(req.url());
    if(url.origin!==origin)return route.abort();
    if(!url.pathname.startsWith("/api/chats"))return route.continue();
    if(url.pathname==="/api/chats")return route.fulfill({json:{chats:[{...chat,events:undefined}]}});
    if(req.method()==="POST"){
      const payload=req.postDataJSON();
      if(url.pathname.endsWith("/permissions/"+permission)){
        decisions.push(payload);
        chat.status="idle";
        show(report);
      }else if(url.pathname.endsWith("/messages")){
        sent.push(payload);
        if(payload.recovery_policy==="I"){
          chat.status="waiting";
          chat.events=[{id:1,kind:"user",text:title},{id:2,kind:"permission",permission_id:permission,
            text:"恢复检查点 reader.py\n--- reader.py\n+++ reader.py\n@@\n-return line.split(',')\n+return read(line)"}];
        }else if(payload.recovery_policy==="G"){
          show({...report,recovery_policy:"G",phase:"incomplete",suite:null,handoff:"stalled",repairs:1,
            items:[{...makeCheck("AC1",items[0].text,"fix",["failed","failed"]),status:"unverified",reason:"error"}],
            recovery:[{...first,progress:"unchanged",edited:false}]});
        }else if(payload.recovery_policy==="H"){
          show({...report,recovery_policy:"H",phase:"incomplete",handoff:"exhausted",items:[],
            recovery:[first,{...second,progress:"stalled",plan:null,diagnosis:{...diagnosis,evidence:"<img src=x>"}}]});
        }else chat.events=[{id:1,kind:"user",text:title}];
      }else throw new Error(url.pathname);
      chat.updated_at++;
    }
    return route.fulfill({json:chat});
  });
  const loc=s=>page.locator(s),click=s=>loc(s).click();
  const card=".chat-stream .acceptance-card",policy="#chat-recovery-policy",mode="#chat-acceptance-mode";
  const expand=".chat-acceptance-option summary";
  const fits=async(...selectors)=>{
    await page.evaluate(()=>document.fonts.ready);
    for(const s of selectors)assert.ok(await loc(s).evaluate(e=>e.scrollWidth<=e.clientWidth+1),s);
  };
  async function submit(recovery){
    await loc("#chat-input").fill(title);
    await click(".chat-send");
    await loc("#chat-input:enabled").waitFor();
    assert.equal(sent.at(-1).recovery_policy,recovery);
  }
  try{
    await page.goto(origin+"/?lang="+t("en","zh-CN")+"#chat/"+sid);
    await click(expand);
    assert.equal(await loc(policy).inputValue(),"adaptive");
    await loc(policy).selectOption("F");
    await submit("F");
    // A previous independent run keeps its strategy on reload, even after a standard turn.
    chat.events.push({id:2,kind:"acceptance",text:"",acceptance:{...report,recovery_policy:"F"}},
      {id:3,kind:"acceptance",text:"",acceptance:{mode:"standard",phase:"stopped",items:[]}});
    await page.reload();
    await click(expand);
    assert.equal(await loc(policy).inputValue(),"F");
    await loc(mode).selectOption("standard");
    assert.ok(await loc(policy).isHidden());
    await submit(undefined);
    await loc(mode).selectOption("independent");
    await loc(policy).selectOption("G");
    await click(".chat-acceptance-toggle");
    assert.ok(await loc(policy).isHidden());
    await submit(undefined);
    await click(".chat-acceptance-toggle");
    await submit("G");
    assert.match(await loc(".repair-handoff").innerText(),t(/minimal input/,/最小输入/));
    assert.match(await loc(".repair-progress").innerText(),t(/No code change/,/代码未改变/));
    assert.match(await loc(".check-text").innerText(),t(/No file changes to retest/,/未重新验证/));
    assert.equal(await loc(".check-journey strong").last().innerText(),t("No rerun","未复跑"));
    await loc(mode).selectOption("compare");
    await loc(policy).selectOption("H");
    await submit("H");
    await click(".repair-analysis summary");
    assert.match(await loc(".repair-analysis").innerText(),/<img src=x>/);
    assert.equal(await loc(".repair-analysis img,.repair-analysis section").count(),0);
    assert.equal(await loc(".report-note").count(),0);
    await page.setViewportSize({width:320,height:640});
    await loc(policy).selectOption("I");
    assert.match(await loc("#recovery-help").innerText(),t(/cost.*approval/,/费用.*确认/));
    await fits(".chat-acceptance-option",".chat-recovery-option",policy,card,".repair-analysis");
    await click(expand);
    await submit("I");
    assert.ok(await loc(policy).isDisabled());
    assert.match(await loc(".chat-permission pre").innerText(),t(/Restore checkpoint for reader.py/,/恢复检查点 reader.py/));
    assert.equal(await loc("[data-answer=task]").count(),0);
    await click("[data-answer=yes]");
    await loc(".repair-restore").waitFor();
    assert.deepEqual(decisions,[{allow:true}]);
    assert.match(await loc(".repair-restore").innerText(),t(/Restored.*approval/,/单独授权.*恢复/));
    await click(".repair-analysis summary");
    assert.ok((await loc(".repair-analysis").innerText()).includes(plan.approach));
    await fits(card,".repair-analysis",".repair-analysis section",".repair-restore");
    if(capture){
      await page.setViewportSize({width:1280,height:1600});
      await page.mouse.move(0,0);
      await loc(card).evaluate(el=>el.scrollIntoView({block:"center"}));
      await loc(card).screenshot({animations:"disabled",
        path:"assets/"+(zh?"zh-CN/":"")+"specharness-recovery.png"});
    }
    await click(".chat-outputs");
    await click("[data-category=acceptance]");
    await click(".output-checks .repair-analysis summary");
    await click("[data-copy]");
    const copied=await page.evaluate(()=>navigator.clipboard.readText());
    for(const value of [...Object.values(diagnosis),plan.approach,...plan.steps])assert.ok(copied.includes(value),value);
    await fits(".output-checks",".output-checks .repair-analysis");
    assert.deepEqual(errors,[]);
  }finally{await page.close();}
}
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH || undefined});
  try{for(const zh of [false,true])await exercise(browser,zh);}
  finally{await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
