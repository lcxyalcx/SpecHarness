// Local JSON imports only. By default also exercise the archived engineering report.
const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const origin=process.argv[2];
const archive=process.argv[3] || path.join(__dirname,"../../benchmarks/specharness_live/recorded/adaptive-v1/report.json");
const group={trials:3,declared:2,effective_deliveries:1,false_completions:1,
  cost_usd:0.157,cost_per_effective_delivery_usd:0.157,p95_elapsed_s:8.6,action_count:15,calls:25};
const adaptive={...group,levels:{base:0,challenge:1,coverage:1,pending:1},strong_calls:10};
const report={suite:"adaptive-v1",source:"scripted",complete:true,stop_reason:null,
  arms:["F","L","adaptive","strong"],expected:12,recorded:12,paired_trials:12,settled_usd:0.628,
  unresolved_upper_usd:0,groups:{F:{...group,declared:0,effective_deliveries:0,false_completions:0,
    cost_per_effective_delivery_usd:null},L:group,adaptive,strong:{...adaptive,strong_calls:25}}};

async function exercise(browser,zh){
  const page=await browser.newPage({viewport:{width:1260,height:920}});
  const errors=[], loc=s=>page.locator(s);
  page.on("pageerror",e=>errors.push(e.message));
  await page.route("**/*",route=>{
    const req=route.request();
    if(req.url().startsWith(origin+"/") && req.method()==="GET") return route.continue();
    errors.push(req.url());
    return route.abort();
  });
  await page.addInitScript(lang=>localStorage.setItem("specharness.lang",lang),zh?"zh-CN":"en");
  page.setDefaultTimeout(6000);
  await page.goto(origin+"/#overview");
  await loc("[data-action=evaluation]").click();
  const upload=(data,name="report.json")=>loc(".evaluation input").setInputFiles({
    name,mimeType:"application/json",buffer:Buffer.from(JSON.stringify(data))
  });
  const fit=async width=>{
    await page.setViewportSize({width,height:840});
    for(const s of [".ev-scroll",".ev-report",".ev-verification"]){
      assert(await loc(s).evaluateAll(nodes=>nodes.every(n=>n.scrollWidth<=n.clientWidth+1)),s+" @"+width);
    }
  };
  await upload(report);
  await loc(".ev-info").getByText(zh?/未核验.*离线模拟/s:/unverified.*Offline simulation/s).waitFor();
  const body=loc(".ev-report > .ev-verification tbody");
  assert.equal(await body.locator("tr").count(),4);
  assert.match(await body.locator("tr").first().innerText(),/—/);
  assert.match(await body.innerText(),/1\/3\s+33\.3%[\s\S]*1\/2\s+50\.0%[\s\S]*\$0\.1570[\s\S]*8\.60/);
  await loc(".ev-method summary").click();
  assert.match(await loc(".ev-method").innerText(),/10\/25\s+40\.0%[\s\S]*25\/25\s+100\.0%/);
  if(!zh) assert.doesNotMatch(await loc(".evaluation").textContent(),/\p{Script=Han}/u);
  for(const width of [1200,780,390,320]) await fit(width);
  for(const broken of [
    {paired_trials:10},{arms:["F","L","adaptive","<img src=x>"]},{source:"unknown"},
    {groups:{...report.groups,adaptive:{...adaptive,false_completions:3}}},
    {groups:{...report.groups,strong:{...adaptive,p95_elapsed_s:"<img src=x>"}}}
  ]){
    await upload({...report,...broken});
    await loc(".ev-alert").getByText(zh?/无法识别/:/Unrecognized/).waitFor();
    assert.equal(await body.locator("tr").count(),4);
  }
  const download=page.waitForEvent("download");
  await loc("[data-ev=export]").click();
  assert.deepEqual(JSON.parse(fs.readFileSync(await (await download).path(),"utf8")),report);
  const partial={...report,source:"live",complete:false,stop_reason:"budget",expected:8,
    recorded:7,paired_trials:6,arms:["strong","adaptive"],groups:{strong:report.groups.strong,adaptive}};
  await upload(partial,"partial.json");
  await loc(".ev-info").getByText(zh?/未核验.*真实模型/s:/unverified.*Live results/s).waitFor();
  assert.equal(await body.locator("tr").count(),2);
  assert.match(await loc(".ev-report").innerText(),/6.*7.*8[\s\S]*budget/);
  await upload({...partial,recorded:1,paired_trials:0,groups:{},unresolved_upper_usd:0.028},"zero.json");
  await loc(".ev-report").getByText(zh?/尚无可比较/:/No complete sets/).waitFor();
  assert.match(await loc(".ev-report").innerText(),/\$0\.0280/);
  assert.equal(await loc(".ev-verification,.ev-report img").count(),0);
  await loc(".evaluation input").setInputFiles(archive);
  await body.waitFor();
  assert.equal(await body.locator("tr").count(),JSON.parse(fs.readFileSync(archive,"utf8")).arms.length);
  await fit(320);
  await loc("[data-ev=recorded]").click();
  await loc(".ev-plots").waitFor();
  assert.equal(await loc(".ev-verification-head").count(),0);
  assert.deepEqual(errors,[]);
  await page.close();
}

(async()=>{
  const browser=await chromium.launch({executablePath:process.env.CHROME_PATH || undefined});
  try{
    for(const zh of [false,true]) await exercise(browser,zh);
  }finally{
    await browser.close();
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
