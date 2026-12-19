// Exercise the real workbench using only a synthetic conversation on loopback.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const origin=process.argv[2],sid="sh_"+"d".repeat(32),permission="b".repeat(32);
const capture=process.env.CHALLENGE_SHOTS==="1";

async function exercise(browser,zh){
  const t=(en,cn)=>zh?cn:en;
  const title=t("Fix voucher counts","修复优惠券累计规则");
  const chat={id:sid,title,project:"/demo/rewards",policy:"balanced",status:"idle",
    events:[],updated_at:1,memory:[],test_grants:[]};
  const ac1=t("Award one voucher for every 25 units spent.","每消费满 25 元发放一张优惠券。");
  const ac2=t("Ignore negative order totals.","负数订单金额不发放优惠券。");
  const item=(id,text,kind)=>({
    id,text,kind,test:"test_"+id.toLowerCase(),status:"passed",reproduced:kind==="fix",
    evidence:[-1,0,1].map(attempt=>({test:"test_"+id.toLowerCase(),attempt,runner:"unittest",
      status:attempt===-1 && kind==="fix"?"failed":"passed",independent:true}))
  });
  const items=[item("AC1",ac1,"fix"),item("AC2",ac2,"regression")];
  const cases=[
    {id:"AC1",test:"test_probe1",source:"from rewards import vouchers\nself.assertEqual(vouchers(50), 2)",
      rationale:t("At 50 units, two complete blocks should earn two vouchers.","消费 50 元正好满两档，应发放两张优惠券。"),
      runs:[{attempt:0,status:"failed",detail:"AssertionError: 1 != 2"},{attempt:1,status:"passed",detail:""}]},
    {id:"AC1",test:"test_probe2",source:"from rewards import vouchers\nself.assertEqual(vouchers(49), 1)",
      rationale:t("At 49 units, only the first block counts.","消费 49 元未满第二档，只发放一张优惠券。"),
      runs:[{attempt:0,status:"passed",detail:""},{attempt:1,status:"passed",detail:""}]}
  ];
  // The first failure is also attached to the requirement for repair routing.
  items[0].evidence.push({...cases[0].runs[0],test:cases[0].test,runner:"unittest",independent:true,challenge:true});
  const report={mode:"compare",phase:"complete",recovery_policy:"K",runner:"unittest",suite:"passed",items,
    repairs:1,recovery:[{attempt:1,reason:"assertion",route:"auto",progress:"resolved",edited:true}],
    challenge:{status:"passed",cases},delivery:{elapsed_ms:21840,cost_usd:.0116,interventions:9,
      files:["rewards.py"],suite_counts:{passed:14,failed:0,skipped:0}}};
  let next;
  const sent=[],errors=[];
  const show=acceptance=>chat.events=[{id:1,kind:"user",text:title},{id:2,kind:"acceptance",text:"",acceptance}];
  const page=await browser.newPage({viewport:{width:1280,height:1500},deviceScaleFactor:capture?2:1,
    reducedMotion:"reduce",permissions:["clipboard-read","clipboard-write"]});
  page.on("pageerror",err=>errors.push(err.message));
  page.setDefaultTimeout(5000);
  await page.route("**/*",route=>{
    const req=route.request(),url=new URL(req.url());
    if(url.origin!==origin)return route.abort();
    if(!url.pathname.startsWith("/api/chats"))return route.continue();
    if(url.pathname==="/api/chats")return route.fulfill({json:{chats:[{...chat,events:undefined}]}});
    if(req.method()==="POST"){
      const body=req.postDataJSON();
      if(url.pathname.endsWith("/messages")){
        sent.push(body);
        if(next)show({...report,...next,recovery_policy:body.recovery_policy});
        else{
          chat.status="waiting";
          show({...report,phase:"checking",challenge:{status:"checking",cases:[]}});
          chat.events.push({id:3,kind:"permission",permission_id:permission,scope_offer:"independent",
            text:"在 /demo/rewards 执行项目测试\n运行交付前独立反例。\n\n"+cases[0].source});
        }
      }else if(url.pathname.endsWith("/permissions/"+permission)){
        chat.status="idle";
        assert.deepEqual(body,{allow:true});
        show(report);
      }else throw new Error(url.pathname);
      chat.updated_at++;
    }
    return route.fulfill({json:chat});
  });
  const loc=s=>page.locator(s);
  const policy=loc("#chat-recovery-policy"),expand=loc(".chat-acceptance-option summary");
  const card=loc(".chat-stream .acceptance-card"),probe=card.locator(".check-challenge");
  async function send(receipt){
    next=receipt;
    await loc("#chat-input").fill(title);
    await loc(".chat-send").click();
    await loc(receipt?"#chat-input:enabled":"[data-answer=yes]").waitFor();
    assert.equal(sent.at(-1).recovery_policy,receipt?"J":"K");
  }
  async function fits(element){
    await page.evaluate(()=>document.fonts.ready);
    assert.equal(await element.evaluate(el=>el.scrollWidth<=el.clientWidth+1),true);
  }
  try{
    await page.goto(origin+"/?lang="+t("en","zh-CN")+"#chat/"+sid);
    await expand.click();
    await policy.selectOption("J");
    await loc("#chat-acceptance-mode").selectOption("independent");
    assert.match(await loc("#recovery-help").innerText(),t(/cost/,/费用/));
    await send({phase:"incomplete",challenge:{status:"unverified",reason:"ambiguous",question:"50? <img src=x>"}});
    assert.match(await probe.innerText(),/<img src=x>/);
    assert.equal(await probe.locator("img").count(),0);
    await loc("#chat-acceptance-mode").selectOption("compare");
    for(const challenge of [undefined,{status:"passed",cases:[]},
      {status:"passed",cases:[{...cases[1],runs:cases[1].runs.slice(0,1)}]},
      {status:"failed",cases:[{...cases[1],runs:[{attempt:1,status:"failed"}]}]},
      {status:"declined",reason:"declined"},{status:"skipped",reason:"not_reached"}]){
      await send({challenge});
      assert.equal(await card.getAttribute("data-phase"),"incomplete");
      assert.equal(await card.locator(".report-note").count(),0);
    }
    await policy.selectOption("K");
    assert.match(await loc("#recovery-help").innerText(),t(/approval/,/确认/));
    await expand.click();
    await send();
    assert.match(await probe.innerText(),t(/Running counterexamples/,/运行反例中/));
    const preview=await loc(".chat-permission pre").innerText();
    assert.match(preview,t(/Run independent counterexamples/,/运行交付前独立反例/));
    assert.ok(preview.includes(cases[0].source));
    await loc("[data-answer=yes]").click();
    await probe.locator("summary").first().click();
    assert.equal(await card.getAttribute("data-phase"),"complete");
    assert.match(await card.locator(".check-journey strong").nth(1).innerText(),t(/2 passed/,/2 项通过/));
    assert.match(await probe.innerText(),t(/1 previously failing/,/1 个反例曾经失败/));
    assert.match(await probe.innerText(),/AssertionError: 1 != 2/);
    assert.ok((await probe.innerText()).includes(cases[0].source));
    await fits(card);
    if(capture){
      await page.mouse.move(0,0);
      await card.evaluate(el=>el.scrollIntoView({block:"center"}));
      await card.screenshot({animations:"disabled",
        path:"assets/"+(zh?"zh-CN/":"")+"specharness-challenge.png"});
    }
    await page.setViewportSize({width:320,height:640});
    await fits(card);
    await fits(probe);
    await loc(".chat-outputs").click();
    await loc("[data-category=acceptance]").click();
    await fits(loc(".output-checks .check-challenge"));
    await loc("[data-copy]").click();
    await loc("[data-copy] span").filter({hasText:t("Copied","已复制")}).waitFor();
    const copied=(await page.evaluate(()=>navigator.clipboard.readText())).replaceAll("\r\n","\n");
    for(const value of [...cases.flatMap(c=>[c.source,c.rationale]),"AssertionError: 1 != 2"])assert.ok(copied.includes(value),value);
    assert.deepEqual(errors,[]);
  }finally{await page.close();}
}
(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH || undefined});
  try{for(const zh of [false,true])await exercise(browser,zh);}
  finally{await browser.close();}
})().catch(err=>{console.error(err);process.exitCode=1;});
