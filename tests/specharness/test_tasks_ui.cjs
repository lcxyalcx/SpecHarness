// Real workbench, scripted conversation and project notes. No local project or provider.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const origin=process.argv[2], sid="sh_"+"a".repeat(32), project="/demo/csv-reader";
const permission="b".repeat(32);
const task="sh_"+"c".repeat(32);
const check=(test,scenario,kind,source,before,added=false)=>({
  test,scenario,kind,check_code:"from reader import parse\n"+source,before,after:"passed",added
});
function criterion(id,text,scenarios){
  const evidence=[];
  for(const attempt of [-1,-1,0,1,2]){
    const round=attempt===-1?(evidence.length?2:1):null;
    for(const s of scenarios){
      if(round===1 && s.added)continue;
      const status=round?s.before:s.added && attempt<2?"failed":"passed";
      evidence.push({test:"test_specharness_delivery.IndependentChecks."+s.test,
        runner:"unittest",attempt,independent:true,scenario:s.scenario,added:s.added,
        baseline_round:round,status,detail:status==="failed"?"AssertionError: ['a', 'c'] != ['a', '', 'c']":""});
    }
  }
  return {id,text,kind:scenarios[0].kind,status:"passed",reason:null,scenarios,evidence,
    test:scenarios[0].test,check_code:scenarios[0].check_code,reproduced:id==="AC1"?true:null};
}
async function exercise(browser,zh){
  const t=(en,cn)=>zh?cn:en;
  const lang=t("en","zh-CN"),title=t("Fix CSV parsing","修复 CSV 解析");
  const report={
    mode:"compare",coverage:"adaptive",strengthened:true,phase:"complete",runner:"pytest",suite:"passed",
    repairs:2,recovery:[{attempt:1,reason:"assertion",route:"auto"},{attempt:2,reason:"repeated",route:"strong"}],
    delivery:{elapsed_ms:24308,cost_usd:.0073,interventions:6,files:["src/reader.py"],
      suite_counts:{passed:18,failed:0,skipped:0}},
    items:[
      criterion("AC1",t("Keep empty CSV fields.","保留 CSV 空字段。"),[
        check("test_ac1","normal","fix",'self.assertEqual(parse("a,b"), ["a", "b"])',"passed"),
        check("test_ac1_2","boundary","fix",'self.assertEqual(parse("a,"), ["a", ""])',"passed"),
        check("test_ac1_3","counterexample","fix",'self.assertEqual(parse("a,,c"), ["a", "", "c"])',"failed",true)
      ]),
      criterion("AC2",t("Keep commas inside quotes.","保留引号内的逗号。"),[
        check("test_ac2","preservation","regression",'self.assertEqual(parse(\'"a,b"\'), ["a,b"])',"passed")
      ])
    ]
  };
  const requestText="在 "+project+" 执行项目测试\n修改后运行独立验收用例。\n"+
    ".venv/bin/python /tmp/check/run_tests.py unittest discover -s /tmp/check -p test_specharness_delivery.py\n\n"+
    'import unittest\nfrom reader import parse\n\nclass IndependentChecks(unittest.TestCase):\n'+
    '    def test_ac1_3(self):\n        self.assertEqual(parse("a,,c"), ["a", "", "c"])';
  const memory=[{id:"fixture",text:t("Keep CSV fixtures in tests/data/ and save them as UTF-8.",
    "CSV 样本保存在 tests/data/，统一使用 UTF-8 编码。")}];
  const chat={id:sid,project,title,policy:"balanced",status:"idle",updated_at:1,memory,test_grants:[],
    interventions:{allowed:6,denied:0,interrupted:0,confirmation_ms:8200,complete:true},
    events:[{id:1,kind:"user",text:title},{id:2,kind:"acceptance",text:"",acceptance:report},
      {id:3,kind:"tool",text:"未复现缺陷，独立验收 Agent 正在补充反例。"},
      {id:4,kind:"permission",text:requestText,decision:"allowed",scope:"task"},
      {id:5,kind:"permission",text:requestText,decision:"allowed",scope:"automatic"}]};
  const summaries=[
    {id:task,status:"queued",queue_reason:"capacity",queue_position:1,title:t("Add date filters","新增日期筛选"),project:"/demo/search"},
    ...["invoice","export","reader"].map((name,i)=>({id:"sh_"+String(i).repeat(32),project:"/demo/"+name,
      title:t(["Round invoice totals","Check JSON exports","Parse quoted CSV rows"][i],["调整发票舍入规则","验证 JSON 导出","解析带引号的 CSV 行"][i]),
      status:i===1?"waiting":"running"}))
  ];
  const capture=process.env.README_SHOTS==="1";
  const calls=[],errors=[],page=await browser.newPage({viewport:{width:1280,height:864},reducedMotion:"reduce",
    deviceScaleFactor:capture?2:1,
    permissions:["clipboard-write","clipboard-read"]});
  page.on("pageerror",e=>errors.push(e.message));
  page.setDefaultTimeout(5000);
  const previews=[],saved=[{id:"z",text:"Run pytest."},{id:"a",text:"Keep <img> literal."}];
  let delayed;
  await page.route("**/*",route=>{
    const req=route.request(),url=new URL(req.url());
    if(url.origin!==origin)return route.abort();
    if(url.pathname==="/api/project-notes"){
      assert.equal(req.method(),"POST");
      const path=req.postDataJSON().project;
      previews.push(path);
      if(path==="/demo/old"){delayed=route;return;}
      if(path==="/demo/unavailable")return route.fulfill({status:404,json:{}});
      return route.fulfill({json:{project:path===project?"/resolved/csv-reader":path,memory:path===project?saved:[]}});
    }
    if(!url.pathname.startsWith("/api/chats"))return route.continue();
    const reply=json=>route.fulfill({json});
    if(req.method()==="GET"){
      if(url.pathname==="/api/chats")return reply({chats:summaries});
      if(url.pathname.endsWith(task))return reply({...chat,...summaries[0],events:[{id:1,kind:"user",text:summaries[0].title}]});
      return reply(chat);
    }
    const payload=req.postDataJSON(),path=url.pathname;
    calls.push({path,payload});
    if(path==="/api/chats"){
      chat.project=payload.project;
      chat.memory=saved;
      chat.events=[];
    }else if(path.endsWith("/memory")){
      if(payload.text)chat.memory.push({id:"n"+chat.updated_at,text:payload.text,created_at:"2026-01-01"});
      else chat.memory=chat.memory.filter(n=>n.id!==payload.remove);
    }else if(path.endsWith("/messages")){
      chat.status="waiting";
      chat.events=[{id:7,kind:"user",text:payload.text},{id:8,kind:"permission",text:requestText,
        permission_id:permission,scope_offer:"independent"}];
    }else if(path.endsWith("/permissions/"+permission)){
      chat.events[1]={id:8,kind:"permission",text:requestText,decision:"allowed",scope:payload.scope};
      chat.test_grants=payload.scope?["independent","suite"]:[];
      chat.status=payload.scope?"running":"idle";
    }else if(path.endsWith("/revoke")){
      chat.status="idle";
      chat.test_grants=[];
      chat.events.push({id:9,kind:"status",text:"已撤销本轮测试授权。"});
    }else throw new Error(path);
    ++chat.updated_at;
    return reply(chat);
  });
  const loc=s=>page.locator(s),click=s=>loc(s).click(),text=s=>loc(s).innerText();
  const wait=async()=>page.evaluate(async()=>{
    await document.fonts.ready;
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
    await Promise.allSettled(document.getAnimations().filter(a=>a instanceof CSSTransition).map(a=>a.finished));
  });
  async function shot(name,selector){
    if(!capture && !process.env.SHOTS)return;
    const previous=page.viewportSize();
    await page.setViewportSize({width:1280,height:1780});
    await page.mouse.move(0,0);
    const target=loc(selector);
    await wait();
    await target.evaluate(el=>el.scrollIntoView({block:"center"}));
    await wait();
    const clip=await target.boundingBox(),pad=12;
    assert.ok(await target.evaluate(el=>{
      const {x,width,top,bottom}=el.getBoundingClientRect();
      return [top+2,bottom-2].every(y=>el.contains(document.elementFromPoint(x+width/2,y)));
    }),name+" should fit without clipping");
    const path=capture?"assets/"+(zh?"zh-CN/":"")+"specharness-"+name+".png":
      "outputs/acceptance-qa/"+name+"-"+lang+".png";
    await page.screenshot({path,animations:"disabled",clip:{x:clip.x-pad,y:clip.y-pad,
      width:clip.width+pad*2,height:clip.height+pad*2}});
    await page.setViewportSize(previous);
    await wait();
  }
  const fits=async (...selectors)=>{
    await wait();
    for(const selector of selectors){
      const widths=await loc(selector).evaluate(el=>[el.scrollWidth,el.clientWidth]);
      assert.ok(widths[0]<=widths[1]+1,selector+" "+widths);
    }
  };
  try{
    await page.goto(origin+"/?lang="+lang+"#chat/"+sid);
    await loc(".report-note").waitFor();
    assert.match(await text(".check-recovery"),t(/Repeated failure.*Escalated/s,/重复失败.*升级至大模型/s));
    assert.match(await text('[data-event="5"]'),t(/Automatic rerun/,/自动复跑/));
    await click('[data-event="5"] summary');
    assert.match(await text('[data-event="5"] pre'),/self.assertEqual/);
    await click('[data-event="5"] summary');
    await click(".chat-background");
    assert.match(await text(".task-load"),/3/);
    assert.match(await text("[data-task-state=queued]"),t(/free slot/,/空闲执行/));
    await shot("background",".task-queue");
    await page.keyboard.press("Escape");
    const inline=".chat-stream .acceptance-card";
    assert.equal(await text(inline+" .acceptance-title strong"),t("2/2 checks passed","验收项 2/2 通过"));
    assert.deepEqual(await loc(inline+" .check-journey strong").allTextContents(),
      zh?["1 项失败","1 项失败","1 项失败","4 项通过"]:["1 failed","1 failed","1 failed","4 passed"]);
    await click(inline+" [data-check=AC1] > summary");
    await shot("scenarios",inline);
    await click(inline+" [data-check=AC1-2] summary");
    await shot("acceptance",inline);
    await click(".chat-outputs");
    await click("[data-category=acceptance]");
    const ac=".output-checks [data-check=AC1]";
    await click(ac+" > summary");
    assert.equal(await loc(ac+" .check-scenarios details").count(),3);
    assert.match(await text(ac),t(/Counterexample.*Added after first run/,/反例.*补充验证/));
    await click(ac+" [data-check=AC1-2] summary");
    assert.match(await text(ac),t(/Before edits · Run 2/,/修改前 · 第 2 次/));
    assert.match(await text(ac),/AssertionError/);
    await click("[data-copy]");
    const copied=(await page.evaluate(()=>navigator.clipboard.readText())).replace(/\r\n/g,"\n");
    assert.ok(copied.includes(report.items[0].scenarios[2].check_code));
    assert.match(copied,t(/Escalated to large model/,/升级至大模型/));
    await page.setViewportSize({width:320,height:690});
    await fits(".output-dialog",".output-checks",ac,ac+" .check-scenarios");
    await click(".output-checks .report-note");
    const draft=await loc("#note-draft").inputValue();
    assert.ok(draft.includes(report.items[0].text));
    assert.doesNotMatch(draft,/AssertionError|self.assertEqual|from reader/);
    assert.equal(calls.length,0);
    await click(".notes-use input");
    await shot("notes",".project-notes");
    await loc("#note-draft").fill(draft+" <img src=x>");
    await click(".project-notes [type=submit]");
    await loc(".notes-list [data-remove]").nth(1).waitFor();
    assert.equal(await loc(".notes-list img").count(),0);
    assert.equal(await loc(".notes-use input").isChecked(),false);
    await fits(".project-notes",".notes-actions");
    await click(".notes-use input");
    await click("[data-done]");
    await page.keyboard.press("Escape");
    await fits(".chat-compose-bar",".chat-room-head");
    await loc("#chat-input").fill(title);
    await click(".chat-send");
    await loc("[data-answer=task]").waitFor();
    assert.equal(calls.at(-1).payload.use_memory,true);
    assert.deepEqual(calls.at(-1).payload.memory_ids,chat.memory.map(n=>n.id));
    assert.match(await text(".chat-scope"),t(/same independent test script.*code may change/,/同一独立测试脚本.*代码可能不同/));
    await fits(".chat-permission",".chat-approval");
    await shot("approval",".chat-permission");
    await click("[data-answer=task]");
    await loc(".chat-grants").waitFor();
    assert.deepEqual(calls.at(-1).payload,{allow:true,scope:"task"});
    await fits(".chat-grants");
    await click("[data-chat-action=revoke]");
    await loc(".chat-grants").waitFor({state:"hidden"});
    assert.match(await text(".chat-status-event"),t(/revoked/,/撤销/));
    await click(".chat-notes");
    assert.equal(await loc(".notes-use input").isChecked(),false);
    await click("[data-done]");
    await loc("#chat-input").fill("Second");
    await click(".chat-send");
    await loc("[data-answer=yes]").waitFor();
    assert.equal(Object.hasOwn(calls.at(-1).payload,"use_memory"),false);
    assert.equal(Object.hasOwn(calls.at(-1).payload,"memory_ids"),false);
    await click("[data-answer=yes]");
    await loc(".chat-permission-result").waitFor();
    assert.deepEqual(calls.at(-1).payload,{allow:true});
    await click(".chat-notes");
    for(const index of [1,0]){
      const remove=loc(".notes-list [data-remove]").nth(index);
      await remove.click();
      await remove.click();
      await remove.waitFor({state:"detached"});
    }
    assert.equal(chat.memory.length,0);
    await click("[data-done]");
    await click(".open-chat-side");
    await click(".chat-background");
    await fits(".task-queue",".task-list",".chat-stages");
    await click("[data-task-state=queued] a");
    await loc(".chat-stop").waitFor();
    assert.match(await text(".chat-progress"),t(/Waiting for a free slot/,/等待空闲执行/));
    assert.ok(await loc(".chat-send").isHidden());
    await fits(".chat-progress",".chat-compose-bar");
    // A conflicting aggregate cannot overwrite a failed or missing scenario.
    const failure=report.items[0].evidence.find(e=>e.added && e.attempt===2);
    failure.status="failed";
    chat.events=[{id:1,kind:"user",text:title},{id:2,kind:"acceptance",text:"",acceptance:report}];
    await page.goto(origin+"/?lang="+lang+"#chat/"+sid);
    await loc('.acceptance-card[data-phase="incomplete"]').waitFor();
    assert.equal(await loc(".report-note").count(),0);
    await page.goto(origin+"/?lang="+lang+"#chat");
    const bind=async path=>{
      await click(".chat-bind");
      await loc("#chat-project-path").fill(path);
      await click(".chat-bind-form [type=submit]");
    };
    await bind(project);
    assert.deepEqual(previews,[]);
    await click(".chat-preview-notes");
    await loc(".notes-use input:enabled").waitFor();
    assert.equal(await text(".notes-project"),"/resolved/csv-reader");
    assert.equal(await loc(".notes-list [data-remove],.notes-list img").count(),0);
    assert.ok(await loc("#note-draft").isHidden());
    await click(".notes-use input");
    await click("[data-done]");
    await bind("/demo/old");
    assert.equal(await loc(".chat-preview-notes").getAttribute("data-enabled"),"false");
    const sent=page.waitForRequest("**/api/project-notes");
    await click(".chat-preview-notes");
    await sent;
    await click("[data-done]");
    await bind("/demo/empty");
    await click(".chat-preview-notes");
    await loc(".notes-list p").waitFor();
    await delayed.fulfill({json:{project:"/demo/old",memory:saved}});
    assert.ok(await loc(".notes-use input").isDisabled());
    assert.equal(await text(".notes-project"),"/demo/empty");
    await click("[data-done]");
    await bind("/demo/unavailable");
    await click(".chat-preview-notes");
    await loc(".project-notes [role=status]").filter({hasText:t("Couldn’t load","无法加载")}).waitFor();
    await click("[data-done]");
    await bind(project);
    await click(".chat-preview-notes");
    await loc(".notes-use input:enabled").waitFor();
    assert.equal(await loc(".notes-use input").isChecked(),false);
    await click(".notes-use input");
    await click("[data-done]");
    await fits(".chat-compose-wrap",".chat-acceptance-option");
    await loc("#chat-input").fill("First");
    await click(".chat-send");
    await loc("[data-answer=task]").waitFor();
    assert.equal(calls.at(-1).payload.use_memory,true);
    assert.deepEqual(calls.at(-1).payload.memory_ids,["z","a"]);
    assert.deepEqual(errors,[]);
  }finally{await page.close();}
}
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH || undefined});
  try{for(const zh of [false,true])await exercise(browser,zh);}
  finally{await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
