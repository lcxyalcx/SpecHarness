// Index only the current conversation. A proposed diff and a tool receipt are separate evidence.
(() => {
  "use strict";
  const {t,systemText,recoveryNames,preferences,adaptiveChecks} = window.SpecI18n;
  const categories = {
    all:t("All","全部"),acceptance:t("Checks","验收"),change:t("Changes","变更"),code:t("Code","代码"),
    permission:t("Approvals","授权"),tool:t("Tools","工具"),assistant:t("Replies","回复")
  };
  const firstLine = text => text.split(/\r?\n/,1)[0];
  const duration = ms => ms<1000 ? t(`${ms} ms`,`${ms} 毫秒`) : t(`${(ms/1000).toFixed(1)} s`,`${(ms/1000).toFixed(1)} 秒`);
  const round = turn => t(`Turn ${turn}`,`第 ${turn} 轮`);
  const checksTitle=t("Acceptance checks","自动验收");
  const modes={
    standard:t("Standard checks","标准验收"),
    independent:t("Independent agent","独立验收 Agent"),
    compare:t("Independent agent · Before & after","独立验收 Agent · 前后对照")
  };
  const phases={
    planning:t("Planning checks","拆解验收项"), implementing:t("Implementing","实现中"),
    designing:t("Designing tests","设计独立用例"), baseline:t("Testing before edits","验证初始项目"),
    checking:t("Checking","验证中"),
    repairing:t("Repairing","修复中"), complete:t("Complete","验收完成"),
    incomplete:t("Incomplete","验收未完成"), stopped:t("Stopped","已停止")
  };
  const states={
    pending:t("Pending","待验证"), passed:t("Passed","通过"), failed:t("Failed","失败"),
    unverified:t("Unverified","未验证"), skipped:t("Skipped","已跳过"), error:t("Error","出错")
  };
  const checkReasons={
    not_reproduced:t("The test already passed before edits.","修改前用例已通过。"),
    baseline_error:t("Missing or invalid baseline evidence","修改前缺少有效验证依据"),
    verifier_error:t("Invalid independent test","独立用例无效"),
    test_changed:t("Existing tests changed","已有测试被修改"),
    missing:t("No matching test result","未找到对应测试结果"),
    stale:t("Files changed after testing. Run the tests again.","测试后文件有改动，需重新测试。"),
    declined:t("Action declined","操作未获授权"), skipped:t("Test skipped","测试已跳过"),
    error:t("Verification error","验证出错"), stopped:t("Verification stopped","验证已停止")
  };
  const suites={
    passed:t("Suite passed","全套测试通过"), failed:t("Suite failed","全套测试失败"),
    empty:t("No tests found","未发现测试"), error:t("Suite error","测试出错"),
    declined:t("Suite declined","测试未获授权"),
    unverified:t("Earlier failures still need a passing result","此前失败的用例仍需通过复测")
  };
  const resultState=value=>Object.hasOwn(states,value)?value:"unverified";
  const scenarioNames={
    normal:t("Typical input","常规输入"), boundary:t("Boundary","边界情况"),
    negative:t("Invalid input","异常输入"), preservation:t("Existing behavior","保留行为"),
    counterexample:t("Counterexample","反例")
  };
  const finalChecks=t("Pre-delivery checks","交付前反例复验");
  const finalStages={
    pending:t("Waiting for the original checks","等待原有验收通过"),
    designing:t("Looking for missed cases","寻找遗漏的反例"),
    checking:t("Running counterexamples","运行反例中"),
    declined:t("Not approved","未获授权"),
    skipped:t("Not reached","尚未进入复验")
  };
  const finalReasons={
    design_failed:t("No valid new case was generated. Add a concrete example and try again.",
      "未能生成有效的新反例。请补充具体样例后重试。"),
    ambiguous:t("The expected result is unclear. Specify the input and what should happen.",
      "预期行为不明确。请补充输入和预期结果。"),
    not_reached:t("The original checks must pass before these cases can run.","原有验收全部通过后才能复验反例。"),
    declined:t("Review the test script and approve a new run to verify the result.",
      "请核对测试脚本，重新授权运行后再确认结果。"),
    stopped:checkReasons.stopped, stale:checkReasons.stale,
    invalid_receipt:t("The test results are missing or inconsistent. Run the checks again.",
      "测试回执缺失或不一致。请重新验收。")
  };

  const adaptiveLevels={
    base:t("Independent tests and project suite only","仅运行独立用例和项目测试"),
    challenge:t("Additional counterexamples","补充独立反例"),
    coverage:t("Coverage review and targeted checks","逐项核对需求覆盖并定向复验")
  };
  const adaptiveReasons={
    quality:t("Quality calls for a coverage review on every change.","质量优先要求每次都核对需求覆盖。"),
    scope:t("The change may affect multiple behaviors or compatibility.","变更可能涉及多项行为或兼容性。"),
    sensitive:t("The request mentions a sensitive operation.","需求涉及敏感操作。"),
    files:t("Several source files changed.","修改了多个源文件。"),
    repairs:t("The original checks required repairs.","原有验收曾触发修复。"),
    strengthened:t("Reproducing the bug took extra examples.","复现缺陷时补充过用例。"),
    sparse:t("At least one requirement has fewer than two distinct inputs.","至少一项需求覆盖的不同输入不足两个。"),
    fallback:t("The checklist used local fallback rules.","验收清单由本地备用规则生成。"),
    compound:t("The request includes several conditions.","需求包含多个条件。"),
    criteria:t("There are multiple requirements.","存在多项验收要求。"),
    skipped:t("The project suite skipped tests.","项目测试有跳过项。"),
    fix:t("The original tests reproduced the bug.","原有用例已复现缺陷。"),
    simple:t("The change is localized and has enough examples.","变更范围小，已有用例充足。")
  };
  function adaptiveRecord(data,finished){
    if(data.recovery_policy!=="adaptive")return null;
    const {level,preference,reasons}=data.adaptive || {};
    const known=typeof preference==="string" && Object.hasOwn(preferences,preference);
    const title=[adaptiveChecks,known && preferences[preference]].filter(Boolean).join(" · ");
    const pending=level==="pending" && known && Array.isArray(reasons) && !reasons.length;
    // Check the reported choice against its frozen signals, never against later repair results.
    const signals=new Set(Array.isArray(reasons)?reasons:[]);
    const high=["quality","scope","sensitive","files","repairs","strengthened","sparse","fallback"].some(r=>signals.has(r));
    const medium=["compound","criteria","skipped"].some(r=>signals.has(r));
    const expected=high || (medium && preference!=="cost")?"coverage"
      :medium || (signals.has("fix") && preference==="balanced")?"challenge":"base";
    const valid=known && signals.size>0 && signals.size===reasons.length &&
      reasons.every(r=>typeof r==="string" && Object.hasOwn(adaptiveReasons,r)) &&
      (!signals.has("simple") || signals.size===1) && signals.has("quality")===(preference==="quality") &&
      expected===level && (level==="coverage" || !data.requirement_coverage) && (level!=="base" || !data.challenge);
    const action=valid?adaptiveLevels[level]:pending && !finished?finalStages.pending:
      t("No verified decision","复验决策未确认");
    const why=valid?reasons.map(r=>adaptiveReasons[r]).join(t(" ","")):
      pending && !finished?"":pending && data.phase!=="complete"?finalReasons.not_reached:finalReasons.invalid_receipt;
    return {level,title,action,why,valid,text:[title,action,why].join("\n")};
  }

  // Original requirements and newly discovered cases have separate receipts.
  // Earlier runs remain visible even when a later edit invalidates their verdict.
  function challengeRecord(data,finished,adaptive) {
    const c=data.challenge;
    if(!c && !["J","K","L","M"].includes(data.recovery_policy) &&
      !["challenge","coverage"].includes(adaptive?.level))return null;
    const stale=c?.reason==="stale" || !!data.integrity || data.recovery?.at(-1)?.restore==="restored";
    const cases=(Array.isArray(c?.cases)?c.cases:[]).map(probe=>{
      const runs=(Array.isArray(probe?.runs)?probe.runs:[]).filter(Boolean).map(r=>{
        const status=resultState(r.status);
        const attempt=r.attempt?t(`Repair ${r.attempt}`,`第 ${r.attempt} 轮修复`):t("First edit","首次修改");
        return {index:r.attempt,status,label:attempt+" · "+states[status],detail:r.detail};
      });
      const last=runs.at(-1);
      const current=last?.index===(data.repairs || 0) && !stale && probe.test && probe.source &&
        data.items?.some(item=>item.id===probe.id);
      const status=current?last.status:finished?"unverified":"pending";
      const fixed=status==="passed" && runs.some(r=>r.status==="failed");
      return {id:probe?.id,behavior:probe?.behavior,rationale:probe?.rationale,test:probe?.test,source:probe?.source,runs,status,fixed};
    });
    const passed=cases.filter(p=>p.status==="passed").length;
    const fixed=cases.filter(p=>p.fixed).length;
    let status=c?.status || (finished?"unverified":"pending");
    let reason=stale?"stale":c?.reason;
    if(stale || (status==="passed" && (!passed || passed!==cases.length || reason)) ||
      (finished && (!c || ["pending","designing","checking"].includes(status)))){
      status="unverified";
      reason=reason || "invalid_receipt";
    }
    const tone=["pending","designing","checking"].includes(status)?"pending":resultState(status);
    const count=cases.length?t(`${passed}/${cases.length} passed`,`通过 ${passed}/${cases.length}`):"";
    const label=status==="skipped" && reason==="covered"?states.skipped:
      Object.hasOwn(finalStages,status)?finalStages[status]:states[tone];
    const summary=[finalChecks,status==="passed"?"":label,count].filter(Boolean).join(" · ");
    const change=fixed?t(`${fixed} previously failing ${fixed===1?"case now passes":"cases now pass"}.`,
      `${fixed} 个反例曾经失败，修复后已通过。`):"";
    const message=reason==="ambiguous" && c?.question ? (data.requirement_coverage?.reason==="limit"?systemText(c.question):c.question)
      :Object.hasOwn(finalReasons,reason)?finalReasons[reason]:"";
    const text=[summary,change,message,...cases.flatMap(p=>[
      [p.id,p.behavior,states[p.status]].filter(Boolean).join(" · "),p.rationale,p.test,p.source,...p.runs.flatMap(r=>[r.label,r.detail])
    ])].filter(Boolean).join("\n");
    return {status,tone,label,count,change,message,cases,text};
  }
  const coverageTitle=t("Requirement coverage","需求覆盖");
  const coverageReasons={
    gap:t("The original tests missed part of the request.","原有测试遗漏了部分需求。"),
    high_risk:t("High-risk behavior needs a second check.","高风险行为需要独立复验。"),
    repairs:t("A repair changed the code. Check for regressions.","修复后需要复验，排查回归问题。"),
    sparse:t("Too few distinct examples support the original checks.","原有用例覆盖的不同输入不足。"),
    fixed:t("This strategy always requests a new counterexample.","当前策略要求始终补充独立反例。"),
    covered:t("Low risk, no repairs and at least two distinct inputs per requirement.",
      "所有行为均为低风险，未经历修复，每项需求至少覆盖两个不同输入。"),
    design_failed:t("The agent could not establish a valid coverage plan.","未能生成有效的需求覆盖方案。")
  };
  function originalProof(item,index,test,attempt){
    const scenario=item?.scenarios[index-1];
    const single=item && !item.scenarios.length && index===1;
    const linked=Number.isInteger(index) && !!test && (single?item.method===test:scenario?.test===test);
    if(!linked)return {test,runs:[],valid:false};
    const runs=single?item.evidence.filter(e=>e.independent && e.test?.split(".").at(-1)===test):scenario.runs;
    const source=single?item.check_code:scenario.code;
    const current=runs.at(-1);
    return {test,source,runs,valid:!!source && current?.index===attempt && current.status==="passed"};
  }
  // A model proposes links. Only current host receipts can substantiate them.
  function coverageRecord(data,items,challenge,finished,adaptive){
    if(!["L","M"].includes(data.recovery_policy) && adaptive?.level!=="coverage")return null;
    const {decision,reason,behaviors,inputs}=data.requirement_coverage || {};
    const stale=!!data.integrity || data.recovery?.at(-1)?.restore==="restored" || data.challenge?.reason==="stale" || data.phase==="stopped";
    const rows=(Array.isArray(behaviors)?behaviors:[]).filter(Boolean).map(row=>{
      const {id,behavior,text,risk,targeted}=row;
      const item=items.find(i=>i.id===id);
      const examples=Array.isArray(row.examples)?row.examples:[];
      const names=Array.isArray(row.tests)?row.tests:[];
      const tests=names.map((test,i)=>originalProof(item,examples[i],test,data.repairs || 0));
      const probes=challenge.cases.filter(p=>p.id===id && p.behavior===behavior);
      const valid=item && behavior && text && ["low","high"].includes(risk) &&
        examples.length===tests.length && new Set(names).size===tests.length && tests.every(test=>test.valid) &&
        (tests.length || probes.length) && targeted===!!probes.length && probes.length<=1 && probes.every(p=>p.status==="passed");
      let status=resultState(row.status);
      if((status==="passed" && !valid) || (finished && status==="pending") || stale)status="unverified";
      const fixed=status==="passed" && probes.some(p=>p.fixed);
      const priority=risk==="high"?t("High risk","高风险"):risk==="low"?t("Low risk","低风险"):t("Unknown risk","风险未知");
      const basis=!tests.length?t("Original gap","原有缺口"):t("Original tests","原有用例");
      const extra=targeted?t("Targeted check","定向反例"):"";
      return {id,behavior,text,risk,priority,basis,extra,status,fixed,tests,probes};
    });
    const passed=rows.filter(r=>r.status==="passed").length;
    const mapped=rows.length && new Set(rows.map(r=>r.behavior)).size===rows.length && items.every(item=>{
      const methods=new Set(rows.filter(r=>r.id===item.id).flatMap(r=>r.tests.map(test=>test.test)));
      return methods.size===(item.scenarios.length || 1);
    });
    const linked=challenge.cases.every(p=>rows.some(r=>r.probes.includes(p)));
    const reuse=mapped && passed===rows.length && decision==="reuse" && reason==="covered" && data.recovery_policy==="M" &&
      challenge.status==="skipped" && data.challenge?.reason==="covered" && !challenge.cases.length && !data.repairs &&
      rows.every(r=>r.risk==="low") && items.every(({id,scenarios})=>Number.isInteger(inputs?.[id]) &&
        inputs[id]>=2 && scenarios.length>=2);
    const checked=decision==="challenge" && ["gap","high_risk","repairs","sparse","fixed"].includes(reason) &&
      linked && challenge.status==="passed";
    const complete=reuse || (mapped && passed===rows.length && checked);
    const tone=complete?"passed":rows.some(r=>r.status==="failed")?"failed":finished?"unverified":"pending";
    const count=rows.length?t(`${passed}/${rows.length} ${rows.length===1?"behavior":"behaviors"} verified`,`已验证 ${passed}/${rows.length} 项行为`):states[tone];
    const action=decision==="challenge"?t("Targeted checks","定向复验"):decision==="clarify"?t("Needs clarification","需要澄清")
      :reuse?t("Reused original tests","复用原有用例"):finished?states.unverified
      :challenge.status==="pending"?finalStages.pending:t("Analyzing coverage","分析覆盖情况");
    const why=Object.hasOwn(coverageReasons,reason) && (reason!=="covered" || reuse)?coverageReasons[reason]:"";
    const missing=finished && !complete && ["skipped","passed"].includes(challenge.status);
    const message=challenge.message || (missing?finalReasons.invalid_receipt:"");
    const text=[coverageTitle,count,action,why,!challenge.message && message,...rows.map(r=>
      [r.id,r.behavior,r.text,r.priority,r.basis,r.extra,states[r.status],...r.tests.map(test=>test.test),
        ...r.probes.map(p=>p.test)].filter(Boolean).join(" · "))].filter(Boolean).join("\n");
    return {rows,count,tone,action,why,message,text,complete,linked};
  }
  const causes={
    assertion:t("Assertion failed","断言失败"), regression:t("Regression","出现回归"),
    missing:t("Missing test result","缺少测试结果"), skipped:t("Test skipped","用例被跳过"),
    runtime:t("Execution error","运行出错"), repeated:t("Repeated failure","重复失败")
  };
  const progressLabels={
    unchanged:t("No code change · Tests not rerun","代码未改变 · 未重复测试"),
    stalled:t("No progress","修复停滞"),
    regressed:t("New failures","出现新的失败"),
    improved:t("Fewer failures","失败减少"),
    resolved:t("Checks passed","验收通过")
  };
  const restoreLabels={
    restored:t("Restored the better checkpoint with your approval.","已获单独授权，恢复了较优检查点。"),
    declined:t("Restore not approved.","恢复操作未获授权。"),
    unavailable:t("No suitable checkpoint to restore.","没有可恢复的合适检查点。"),
    changed:t("Files changed. Checkpoint restore blocked.","文件已变更，已阻止恢复。")
  };
  const handoffs={
    stalled:t("The repair stalled. Check the failing examples and send a minimal input with its expected result.",
      "修复没有进展。请核对失败用例，补充能复现问题的最小输入和预期结果。"),
    exhausted:t("Both attempts are complete. Review the remaining failures and the latest diff before continuing.",
      "已用完两轮修复。请先核对剩余失败项和最新代码差异，再继续。"),
    diagnosis_failed:t("The diagnosis was inconclusive. Check the failure evidence and add any missing project context.",
      "独立诊断未得出有效结论。请核对失败依据并补充项目背景。"),
    plan_failed:t("There’s no valid alternative plan yet. Review the failures and specify which behavior must stay intact.",
      "尚未获得有效替代方案。请核对失败用例，说明哪些行为必须保留。"),
    unsafe_restore:t("A safe restore couldn’t be confirmed. Review the current files and rerun the checks before continuing.",
      "无法确认能安全恢复。请先核对当前文件并重新验收，再继续。")
  };
  function recoveryRecord({attempt,reason,route,progress,edited,restore,diagnosis,plan}) {
    const title=t(`Repair ${attempt}`,`第 ${attempt} 轮修复`);
    const cause=Object.hasOwn(causes,reason)?causes[reason]:t("Verification failed","验证失败");
    const model=route==="strong"?t("Escalated to large model","升级至大模型"):t("Automatic routing","自动路由");
    const outcome=Object.hasOwn(progressLabels,progress)?progressLabels[progress]:"";
    const change=typeof edited!=="boolean" || progress==="unchanged"?""
      :edited?t("Code changed","有代码改动"):t("No code change","代码未改变");
    const checkpoint=Object.hasOwn(restoreLabels,restore)?restoreLabels[restore]:"";
    const findings=[
      [t("Possible cause","可能原因"),diagnosis?.cause],
      [t("Evidence","诊断依据"),diagnosis?.evidence],
      [t("Suggestion","修复建议"),diagnosis?.suggestion]
    ].filter(([,v])=>v);
    const approach=plan?.approach;
    const steps=Array.isArray(plan?.steps)?plan.steps:[];
    const detail=findings.length?t("Independent diagnosis","独立诊断"):"";
    const alternative=approach?t("New plan","替代方案"):"";
    const text=[[title,cause,model,outcome,change].filter(Boolean).join(" · "),checkpoint,detail,
      ...findings.map(pair=>pair.join(" · ")),alternative,approach,...steps].filter(Boolean).join("\n");
    return {title,cause,model,escalated:route==="strong",text,outcome,change,checkpoint,
      restored:restore==="restored",resolved:progress==="resolved",detail,findings,alternative,approach,steps};
  }
  function scenarioRecord(s,evidence,data) {
    const name=Object.hasOwn(scenarioNames,s.scenario)?scenarioNames[s.scenario]:t("Test case","测试场景");
    const title=[name,s.kind==="fix"?t("Bug fix","缺陷修复"):t("Regression test","回归测试"),
      s.added?t("Added after first run","补充验证"):""].filter(Boolean).join(" · ");
    const runs=evidence.filter(e=>e.independent && e.test?.split(".").at(-1)===s.test);
    const at=attempt=>runs.filter(e=>e.index===attempt).at(-1)?.status ||
      (["complete","incomplete","stopped"].includes(data.phase)?"unverified":"pending");
    // Keep historical receipts visible, but never treat pre-restore results as current.
    const restored=data.recovery?.at(-1)?.restore==="restored";
    const before=data.mode==="compare"?at(-1):null, after=restored?"unverified":at(data.repairs || 0);
    return {title,before,after,runs,test:s.test,code:s.check_code,kind:s.kind};
  }
  function checkRecord(item,data,mode) {
    const independent=mode==="compare" || mode==="independent";
    const compare=mode==="compare" && item.kind==="fix";
    const results=(item.evidence || []).filter(e=>!e.challenge);
    const evidence=results.map(e=>{
      const attempt=e.attempt===-1?(e.baseline_round?t(`Before edits · Run ${e.baseline_round}`,`修改前 · 第 ${e.baseline_round} 次`):t("Before edits","修改前"))
        :e.attempt?t(`After repair ${e.attempt}`,`第 ${e.attempt} 轮修复后`)
        :mode?t("After initial edits","首次修改后"):t("Initial run","初次运行");
      const origin=independent?(e.independent?t("Independent test","独立用例"):t("Project test","项目测试")):"";
      const status=resultState(e.status);
      return {status,attempt,index:e.attempt,independent:e.independent,label:[attempt,origin,e.runner,states[status]].filter(Boolean).join(" · "),test:e.test,detail:e.detail};
    });
    // Keep older cards in their original order. Delivery reports read from before to after.
    if(!mode)evidence.reverse();
    const scenarios=(item.scenarios || []).map(s=>scenarioRecord(s,evidence,data));
    const linked=new Set(scenarios.flatMap(s=>s.runs));
    const reproduced=compare && item.reproduced===true && (scenarios.length
      ?scenarios.some(s=>s.kind==="fix" && s.before==="failed")
      :results.some(e=>e.independent && e.attempt===-1 && e.status==="failed"));
    const kind=item.kind==="fix"?t("Bug fix","缺陷修复"):item.kind==="regression"?t("Regression test","回归测试"):"";
    const reproduction=!compare?"":reproduced?t("Reproduced","已复现")
      :item.reproduced===false && item.baseline_problem!=="baseline_error" && item.reason!=="baseline_error"
        ?t("Not reproduced","未复现"):t("Reproduction unverified","复现未验证");
    let status=resultState(item.status);
    let reason=Object.hasOwn(checkReasons,item.reason)?checkReasons[item.reason]:"";
    // An intentional handoff ends the repair without running the tests again.
    if(data.handoff && item.reason==="error" && data.recovery?.at(-1)?.progress==="unchanged"){
      reason=t("No file changes to retest","文件无变化，未重新验证");
    }
    if(status==="passed" && independent){
      const passed=results.some(e=>e.independent && e.attempt===(data.repairs || 0) && e.status==="passed");
      const baseline=mode!=="compare" || (compare?reproduced:item.kind==="regression" &&
        results.some(e=>e.independent && e.attempt===-1 && e.status==="passed"));
      const named=!item.project_test || results.some(e=>!e.independent && e.attempt===(data.repairs || 0) && e.status==="passed");
      const verified=scenarios.every(s=>s.after==="passed" && (!s.before || (s.kind==="fix"
        ?["failed","passed"].includes(s.before):s.before==="passed")));
      if(!passed || !baseline || !named || !verified || reason){
        status="unverified";
        if(!reason)reason=!baseline?checkReasons.baseline_error:checkReasons.missing;
      }
    }
    const name=item.target || item.project_test || (!independent && item.test);
    const target=name?t(`Expected test · ${name}`,`预期测试 · ${name}`):"";
    const test=independent && item.test && !scenarios.length?t(`Independent test · ${item.test}`,`独立用例 · ${item.test}`):"";
    const count=scenarios.length?t(`${scenarios.length} ${scenarios.length===1?"scenario":"scenarios"}`,`${scenarios.length} 个场景`):"";
    const inputs=data.requirement_coverage?.inputs?.[item.id];
    const distinct=Number.isInteger(inputs)?t(`${inputs} distinct ${inputs===1?"input":"inputs"}`,`${inputs} 个不同输入`):"";
    return {...item,status,reason,evidence:evidence.filter(e=>!linked.has(e)),scenarios,target,test,method:item.test,
      check_code:scenarios.length?"":item.check_code,description:[kind,reproduction,count,distinct].filter(Boolean).join(" · ")};
  }

  function deliveryRecord(delivery) {
    const {elapsed_ms,cost_usd,interventions,files=[]}=delivery;
    const unknown=t("Unknown","未知");
    const cost=Number.isFinite(cost_usd)?"$"+cost_usd.toFixed(cost_usd>0 && cost_usd<.001?6:4):unknown;
    const metrics=[
      [t("Elapsed","耗时"),Number.isFinite(elapsed_ms)?duration(elapsed_ms):unknown],
      [t("Est. cost","预估费用"),cost],
      [t("Interventions","人工介入"),interventions ?? unknown],
      [t("Files changed","修改文件"),files.length]
    ];
    return {metrics,files,text:[metrics.map(([label,value])=>label+" "+value).join(" · "),...files].join("\n")};
  }

  // A counterexample can trigger a second baseline. Count only the last receipt
  // for each independent test in a run. Keep both receipts in the evidence.
  function verificationSteps(data) {
    const groups=new Map();
    for(const item of data.items || []){
      for(const e of item.evidence || []){
        if(!e.independent || e.challenge || !Number.isInteger(e.attempt))continue;
        if(!groups.has(e.attempt))groups.set(e.attempt,new Map());
        groups.get(e.attempt).set(e.test,resultState(e.status));
      }
    }
    for(const r of data.recovery || []){
      if(r.progress==="unchanged" && !groups.has(r.attempt))groups.set(r.attempt,new Map());
    }
    if(groups.size<2)return [];
    return [...groups.keys()].sort((a,b)=>a-b).map(index=>{
      const outcomes=[...groups.get(index).values()];
      const failed=outcomes.filter(s=>s==="failed").length;
      const title=index<0?t("Before edits","修改前"):index===0?t("First edit","首次修改")
        :t(`Repair ${index}`,`第 ${index} 轮修复`);
      if(!outcomes.length)return {title,state:"unverified",text:t("No rerun","未复跑")};
      if(outcomes.includes("error"))return {title,state:"error",text:states.error};
      if(failed)return {title,state:"failed",text:t(`${failed} failed`,`${failed} 项失败`)};
      if(outcomes.some(s=>s!=="passed"))return {title,state:"unverified",text:states.unverified};
      return {title,state:"passed",text:t(`${outcomes.length} passed`,`${outcomes.length} 项通过`)};
    });
  }

  function acceptanceRecord(data) {
    const mode=Object.hasOwn(modes,data.mode)?data.mode:null;
    const heading=mode?t("Delivery report","交付报告"):checksTitle;
    const items=(data.items || []).map(item=>checkRecord(item,data,mode));
    let phase=Object.hasOwn(phases,data.phase)?data.phase:"incomplete";
    const finished=["complete","incomplete","stopped"].includes(phase);
    const adaptive=adaptiveRecord(data,finished);
    const challenge=challengeRecord(data,finished,adaptive);
    const coverage=coverageRecord(data,items,challenge,finished,adaptive);
    const passed=items.filter(item=>item.status==="passed").length;
    const warnings=[];
    if(data.truncated)warnings.push(t("Only eight checks fit in one turn. Send the remaining requirements separately.","单次最多验收 8 项，请拆分剩余要求。"));
    if(data.integrity==="changed")warnings.push(t("Existing tests changed. Regression results can’t be confirmed.","已有测试文件发生变更，无法确认回归结果。"));
    if(data.integrity==="stale" && data.handoff!=="unsafe_restore")warnings.push(t("Project files changed during verification. Run the checks again.","验证期间项目文件发生变更，请重新验收。"));
    if(mode==="compare" && ["complete","incomplete"].includes(phase) && !items.some(item=>item.kind==="fix")){
      warnings.push(t("A comparison needs a bug to reproduce.","前后对照至少需要一项可复现的缺陷。"));
    }
    // A project-wide failure can coexist with green results for every named requirement.
    if(phase==="complete" && (data.handoff || warnings.length || !items.length || passed!==items.length ||
      (adaptive && (!adaptive.valid || !mode || mode==="standard")) ||
      (coverage?!coverage.complete:challenge && challenge.status!=="passed") || ((mode || data.suite) && data.suite!=="passed")))phase="incomplete";
    const count=!items.length?"":challenge && !coverage?t(`${passed}/${items.length} requirements met`,`验收项 ${passed}/${items.length} 通过`)
      :mode?t(`${passed}/${items.length} checks passed`,`验收项 ${passed}/${items.length} 通过`)
      :t(`${passed}/${items.length} passed`,`通过 ${passed}/${items.length} 项`);
    const delivery=data.delivery && finished?deliveryRecord(data.delivery):null;
    const recovery=(data.recovery || []).map(recoveryRecord);
    const handoff=phase==="incomplete" && Object.hasOwn(handoffs,data.handoff)?handoffs[data.handoff]:"";
    const totals=data.delivery?.suite_counts;
    const suite=[
      data.runner,Object.hasOwn(suites,data.suite)?suites[data.suite]:mode && finished?t("Project suite unverified","项目测试未验证"):"",
      totals?t(`${totals.passed} passed, ${totals.failed} failed, ${totals.skipped} skipped`,`通过 ${totals.passed}，失败 ${totals.failed}，跳过 ${totals.skipped}`):"",
      data.suite==="unverified" ? (data.unverified_tests || []).join(", ") : ""
    ].filter(Boolean).join(" · ");
    const meta=[
      mode?modes[mode]:suite,
      data.strengthened?t("Extra counterexamples","已补充反例"):data.coverage?t("Multiple scenarios","多场景"):"",
      data.source==="local"?t("Local plan","本地方案"):!mode && data.source==="model"?t("Model plan","模型方案"):"",
      mode && mode!=="standard" && Object.hasOwn(recoveryNames,data.recovery_policy)?data.recovery_policy+" · "+recoveryNames[data.recovery_policy]:"",
      t(`Repairs ${data.repairs || 0}/2`,`修复 ${data.repairs || 0}/2 轮`)
    ].filter(Boolean).join(" · ");
    const suiteProblem=data.suite!=="passed" && Object.hasOwn(suites,data.suite)?suites[data.suite]:"";
    const stage=phase==="designing" && data.items?.some(item=>item.evidence?.length)
      ? t("Adding counterexamples","补充反例中"):phases[phase];
    const title=[suiteProblem || stage,count].filter(Boolean).join(" · ");
    const proof=e=>[e.label,e.test,e.detail];
    const text=[heading,title,meta,mode && suite,delivery?.text,...warnings,adaptive?.text,coverage?.text,challenge?.text,...recovery.map(r=>r.text),handoff,...items.flatMap(item=>[
      `${item.id} · ${states[item.status]} · ${item.text}`,item.description,item.reason,item.target,item.test,item.check_code,
      ...item.scenarios.flatMap(s=>[s.title,s.test,s.code,...s.runs.flatMap(proof)]),
      ...item.evidence.flatMap(proof)
    ])].filter(Boolean).join("\n");
    const note=[t("Verified","已验证"),data.runner,...items.filter(i=>i.status==="passed").map(i=>i.text)].filter(Boolean).join(" · ")+
      (recovery.length?"\n"+[t("Repair causes","修复原因"),...new Set(recovery.map(r=>r.cause))].join(" · "):"");
    return {heading,title,phase,stage,count,meta,items,text,warnings,delivery,recovery,handoff,note,adaptive,challenge,coverage,
      suite:mode && suite,steps:verificationSteps(data)};
  }

  function interventions(stats) {
    if (!stats) return t("Older chats have no record of interventions","旧版会话未记录人工介入");
    const {allowed,denied,interrupted,confirmation_ms}=stats;
    const time=confirmation_ms==null ? "" : t(" · Total approval wait "," · 等待确认共 ")+duration(confirmation_ms);
    const count=allowed+denied+interrupted;
    const scope=stats.complete?"":t(" (since update)","（仅升级后）");
    return t(`${count} ${count===1?"intervention":"interventions"}${scope} · Allowed ${allowed} · Denied ${denied} · Stopped ${interrupted}`,
      `人工介入${scope} ${count} 次 · 允许 ${allowed} · 拒绝 ${denied} · 停止 ${interrupted}`)+time;
  }

  function entries(events, nodeCache) {
    const items=[];
    let turn=0, prompt="";
    for (const [index,event] of events.entries()) {
      const {kind, text, decision, permission_id}=event;
      if (kind==="user") {
        ++turn;
        prompt=text.trim().slice(0,100);
        continue;
      }
      const id=String(event.id ?? index);
      const add = (tags,label,title,options={}) => items.push({
        key:id, id, turn, prompt, tags, label, title, text, ...options
      });
      if (kind==="assistant") {
        add(["assistant"],t("Assistant reply","助手回复"),firstLine(text.trim()));
        // Reuse the conversation renderer’s fenced-code boundaries and copy semantics.
        nodeCache.get(id).node.querySelectorAll(".chat-code").forEach((block,i)=>{
          const code=block.querySelector("code").textContent;
          const lang=block.querySelector(".chat-code-head span").textContent;
          const label=block.dataset.incomplete==="true" ? t("Incomplete code block","不完整的代码块") : t("Code in reply","回复中的代码");
          add(["code"],label,lang+" · "+firstLine(code.trim()),{key:id+"."+i,block:i,text:code});
        });
      } else if (kind==="acceptance" && event.acceptance) {
        const record=acceptanceRecord(event.acceptance);
        add(["acceptance"],record.heading,record.title,{text:record.text,acceptance:record});
      } else if (kind==="permission") {
        const change=/^(?:修改 |恢复检查点 |(?:修改|移动|删除)文件(?: · |\n|$))/.test(text);
        const pending=Boolean(permission_id && !decision);
        const state=pending?t("Pending","待确认"):event.scope==="automatic"?t("Automatic rerun","自动复跑")
          :event.scope==="task" && decision==="allowed"?t("Allowed for this task","本轮已授权")
          :decision==="allowed"?t("Allowed","已允许"):event.intervention==="denied"?t("Denied","已拒绝"):t("Not approved","未授权");
        const time=event.confirmation_ms==null?"":" · "+duration(event.confirmation_ms);
        add(change?["permission","change"]:["permission"],state+(change?t(" · Change request"," · 变更请求"):t(" · Approval"," · 授权"))+time,
          systemText(firstLine(text)),{pending,diff:change,view:systemText(text)});
      } else if (kind==="tool") {
        const path=/^已写入 ([^\r\n]+)。$/.exec(text)?.[1];
        const previous=events[index-1];
        const matched=path && previous?.kind==="permission" && previous.decision==="allowed" &&
          firstLine(previous.text)==="修改 "+path;
        const change=path || /^完成 · (?:修改|删除|移动)文件(?: · |$)/.test(text);
        const label=matched?t("Write receipt","写入记录"):change?t("Change record","变更记录"):t("Tool record","工具记录");
        // Never infer a write from permission alone or attach the nearest unrelated diff.
        add(change?["tool","change"]:["tool"],label,path || systemText(firstLine(text)),matched ? {
          text:text+"\n\n"+previous.text, view:systemText(text)+"\n\n"+systemText(previous.text), diff:true, written:path
        } : {view:systemText(text)});
      } else {
        add(["tool"],kind==="error"?t("Error","错误"):t("Status","状态"),systemText(firstLine(text)),{view:systemText(text)});
      }
    }
    return items.reverse();
  }

  window.SpecHarnessOutputs = (root,{icon,esc,locate,nodeCache,saveFeedback}) => {
    function deliveryHTML({metrics,files},open) {
      const cells=metrics.map(([label,value])=>`<span>${label}<strong>${esc(value)}</strong></span>`).join("");
      if(!files.length)return `<div class="delivery-stats">${cells}</div>`;
      return `<details class="delivery-files" data-check="files" ${open.has("files")?"open":""}>
        <summary class="delivery-stats">${cells}${icon("down")}</summary>
        <ul>${files.map(file=>`<li><code>${esc(file)}</code></li>`).join("")}</ul>
      </details>`;
    }
    function historyHTML(evidence) {
      const steps=evidence.filter(e=>e.independent);
      if(steps.length<2)return "";
      return `<ol class="check-history" aria-label="${t("Independent test runs","独立用例运行记录")}">
        ${steps.map(e=>`<li data-result="${e.status}">${esc(e.attempt)}<strong>${states[e.status]}</strong></li>`).join("")}
      </ol>`;
    }
    const evidenceHTML=rows=>rows.map(e=>`<div data-result="${e.status}"><strong>${esc(e.label)}</strong><code>${esc(e.test)}</code>${e.detail?`<p>${esc(e.detail)}</p>`:""}</div>`).join("");
    function scenariosHTML(item,open) {
      if(!item.scenarios.length)return "";
      const result=status=>`<strong data-result="${status}">${states[status]}</strong>`;
      const before=!!item.scenarios[0].before;
      return `<section class="check-scenarios" data-compare="${before}">
        <header><span>${t("Independent tests","独立用例")}</span>${before?`<span>${t("Before","修改前")}</span>`:""}<span>${t("After","修改后")}</span></header>
        ${item.scenarios.map((s,i)=>{
          const key=item.id+"-"+i;
          return `<details data-check="${esc(key)}" data-repaired="${s.before==="failed" && s.after==="passed"}" ${open.has(key)?"open":""}>
            <summary><span>${esc(s.title)}</span>${before?result(s.before):""}${result(s.after)}${icon("down")}</summary>
            <section><code>${esc(s.test)}</code>${s.code?`<code class="check-source">${esc(s.code)}</code>`:""}
              ${evidenceHTML(s.runs) || t("No test results yet.","暂无测试结果。")}</section>
          </details>`;
        }).join("")}
      </section>`;
    }
    function proofHTML({test,source,runs},rationale) {
      return `<div class="check-evidence">
        ${rationale?`<span>${esc(rationale)}</span>`:""}
        <code>${esc(test)}</code>
        ${source?`<code class="check-source">${esc(source)}</code>`:""}
        <section>${runs.map(r=>`<div data-result="${r.status}"><strong>${esc(r.label)}</strong>
          ${r.detail?`<p>${esc(r.detail)}</p>`:""}</div>`).join("") || t("No test results yet.","暂无测试结果。")}</section>
      </div>`;
    }
    function verdictHTML({status,fixed}){
      return `<span class="challenge-verdict">
        ${fixed?`<b data-result="failed">${states.failed}</b>`+icon("arrow"):""}
        <b data-result="${status}">${states[status]}</b>
      </span>`;
    }
    function coverageHTML(coverage,open){
      if(!coverage)return "";
      const {tone,action,why,message,count,rows}=coverage;
      return `<section class="check-challenge check-coverage" data-result="${tone}" aria-label="${coverageTitle}">
        <header><h4>${icon("map")}${coverageTitle}</h4><strong>${count}</strong></header>
        <p><b>${icon("trace")}${action}</b> ${esc(why)}</p>
        ${message?`<p class="coverage-message">${icon("alert")}${esc(message)}</p>`:""}
        ${rows.map((r,i)=>{
          const key="behavior-"+i;
          const meta=[r.id,r.behavior,r.basis,r.extra].filter(Boolean).join(" · ");
          return `<details data-check="${key}" ${open.has(key)?"open":""}>
            <summary>
              <span>${esc(r.text)}<small>${esc(meta)}</small></span>
              <span class="coverage-risk" data-high="${r.risk==="high"}">${r.priority}</span>
              ${verdictHTML(r)}${icon("down")}
            </summary>
            ${[...r.tests,...r.probes].map(p=>proofHTML(p,p.rationale)).join("") ||
              `<div class="check-evidence">${t("No test evidence yet.","暂无对应的测试依据。")}</div>`}
          </details>`;
        }).join("")}
      </section>`;
    }
    function challengeHTML(challenge,open) {
      if(!challenge)return "";
      const {status,tone,label,count,change,message,cases}=challenge;
      return `<section class="check-challenge" data-result="${tone}" aria-label="${finalChecks}">
        <header>
          <h4>${icon("target")}${finalChecks}</h4>
          ${change?`<span>${change}</span>`:""}
          <strong>${[status==="passed"?"":label,count].filter(Boolean).join(" · ")}</strong>
        </header>
        ${message?`<p>${esc(message)}</p>`:""}
        ${cases.map((p,i)=>{
          const key="probe-"+i;
          return `<details data-check="${key}" ${open.has(key)?"open":""}>
            <summary>
              <span><code>${esc(p.id)}</code> ${esc(p.rationale || p.test)}</span>
              ${verdictHTML(p)}${icon("down")}
            </summary>
            ${proofHTML(p)}
          </details>`;
        }).join("")}
      </section>`;
    }
    function recoveryHTML(recovery,open) {
      if(!recovery.length)return "";
      return `<ol class="check-recovery">${recovery.map((r,i)=>{
        const key="repair-"+i;
        return `<li>
          <span>${esc(r.title)}</span>${esc(r.cause)}
          <b data-strong="${r.escalated}">${icon(r.escalated?"arrow":"trace")}${esc(r.model)}</b>
          ${r.detail || r.alternative?`<details data-check="${key}" class="repair-analysis" ${open.has(key)?"open":""}>
            <summary>${icon("search")}${[r.detail,r.alternative].filter(Boolean).join(" · ")}${icon("down")}</summary>
            <div>
              ${r.findings.length?`<dl>${r.findings.map(([label,value])=>`<dt>${label}</dt><dd>${esc(value)}</dd>`).join("")}</dl>`:""}
              ${r.alternative?`<section><h4>${icon("map")}${r.alternative}</h4><p>${esc(r.approach)}</p>
                <ol>${r.steps.map(step=>`<li>${esc(step)}</li>`).join("")}</ol></section>`:""}
            </div>
          </details>`:""}
          ${r.outcome || r.change?`<p class="repair-progress" data-ok="${r.resolved}">${icon(r.resolved?"check":"activity")}
            ${[r.outcome,r.change].filter(Boolean).join(" · ")}</p>`:""}
          ${r.checkpoint?`<p class="repair-restore" data-ok="${r.restored}">${icon("history")}${r.checkpoint}</p>`:""}
        </li>`;
      }).join("")}</ol>`;
    }
    function showChecks(target,record,reset=false) {
      const {heading,phase,count,meta,items,adaptive}=record;
      const open=new Set(reset?[]:[...target.querySelectorAll("details[open]")].map(el=>el.dataset.check));
      const focused=target.contains(document.activeElement) ? document.activeElement.closest("details")?.dataset.check : null;
      const glyph={pending:"history",passed:"check",failed:"close",unverified:"alert",error:"alert",skipped:"history"};
      target.innerHTML=`<section class="acceptance-card" data-phase="${phase}" aria-label="${heading}">
        <div class="acceptance-title" role="status">${icon("flask")}<h3>${heading}</h3><span>${record.stage}</span><strong>${esc(count)}</strong></div>
        <p class="acceptance-meta">${esc(meta)}${record.suite?`<br>${esc(record.suite)}`:""}</p>
        ${record.steps.length?`<section class="check-journey">
          <h4>${record.challenge?t("Original test results","原有用例结果"):t("Independent test results","独立用例结果")}</h4>
          <ol>${record.steps.map(step=>`<li data-result="${step.state}">
            <i>${icon(glyph[step.state])}</i><span>${step.title}</span><strong>${step.text}</strong>
          </li>`).join("")}</ol></section>`
          :`<div class="acceptance-meter" aria-hidden="true">${items.map(item=>`<i data-result="${item.status}"></i>`).join("")}</div>`}
        ${record.warnings.map(warning=>`<p class="acceptance-warning">${icon("alert")}${esc(warning)}</p>`).join("")}
        ${adaptive?`<section class="check-adaptive">
          <h4>${icon("sliders")}${esc(adaptive.title)}</h4>
          <p><strong>${esc(adaptive.action)}</strong> ${esc(adaptive.why)}</p>
        </section>`:""}
        ${coverageHTML(record.coverage,open)}
        ${record.coverage?.linked?"":challengeHTML(record.challenge,open)}
        ${record.delivery?deliveryHTML(record.delivery,open):""}
        ${recoveryHTML(record.recovery,open)}
        ${record.handoff?`<section class="repair-handoff"><h4>${icon("alert")}${t("Your next step","下一步")}</h4>${record.handoff}</section>`:""}
        ${items.map(item=>`<details class="acceptance-item" data-check="${esc(item.id)}" data-result="${item.status}" ${open.has(String(item.id))?"open":""}>
          <summary><span class="check-state">${icon(glyph[item.status])}${states[item.status]}</span>
            <span class="check-text"><b>${esc(item.id)}</b> ${esc(item.text)}
              ${item.description?`<small>${esc(item.description)}</small>`:""}
              ${item.reason?`<small>${esc(item.reason)}</small>`:""}
            </span>${icon("down")}
          </summary>
          <div class="check-evidence">
            ${historyHTML(item.evidence)}
            ${item.target?`<code>${esc(item.target)}</code>`:""}
            ${item.test?`<code>${esc(item.test)}</code>`:""}
            ${item.check_code?`<code class="check-source">${esc(item.check_code)}</code>`:""}
            ${scenariosHTML(item,open)}
            ${evidenceHTML(item.evidence)}
            ${item.evidence.length || item.scenarios.length?"":
              `<span>${t("No test results yet.","暂无测试结果。")}</span>`}
          </div>
        </details>`).join("")}
        ${record.delivery && phase==="complete"?`<button type="button" class="report-note" data-chat-action="draft-note">${icon("pen")}${t("Draft a project note","提炼项目记忆")}</button>`:""}
      </section>`;
      const note=target.querySelector(".report-note");
      if(note)note.dataset.draft=record.note;
      if(focused && !reset)target.querySelector(`[data-check="${CSS.escape(focused)}"] summary`)?.focus({preventScroll:true});
    }
    const dialog=document.createElement("dialog");
    dialog.className="output-dialog";
    dialog.setAttribute("aria-labelledby","output-heading");
    const feedbackLabel=t("Feedback & export","评价与导出");
    dialog.innerHTML=`<header><h2 id="output-heading">${t("Outputs","会话产出")}</h2><span></span>
      <button data-feedback aria-haspopup="dialog">${feedbackLabel}</button>
      <button class="chat-quiet" data-close aria-label="${t("Close outputs","关闭会话产出")}">${icon("close")}</button></header>
      <div class="output-interventions" title="${t("Wait time runs from the approval request to the decision. Stopped or expired requests are excluded.","等待时长从发出授权请求到收到允许或拒绝。停止或过期的请求不计入。")}"></div>
      <div role="group" class="output-tabs" aria-label="${t("Filter outputs by type","按产出内容筛选")}">
        ${Object.entries(categories).map(([key,label])=>`<button data-category="${key}">${label}<small></small></button>`).join("")}
      </div>
      <div class="output-body">
        <div class="output-list" aria-label="${t("Chat records by turn","按轮次排列的会话记录")}"></div>
        <section class="output-detail" aria-label="${t("Record preview","记录预览")}">
          <div class="output-actions"><strong></strong>
            <button data-jump></button>
            <button data-copy aria-label="${t("Copy record","复制记录")}">${icon("copy")}<span role="status">${t("Copy","复制")}</span></button>
          </div>
          <pre tabindex="0"></pre><div class="output-checks" tabindex="0" hidden></div>
        </section>
      </div>
      <footer><span>${t("Check the write receipt to see whether an approved change was written. Tool output may be truncated.","允许修改后，文件不一定已写入。请查看写入记录，工具输出可能有截断。")}</span>
        <button data-summary hidden></button></footer>`;
    root.querySelector(".chat-layout").append(dialog);
    const find=selector=>dialog.querySelector(selector);
    const list=find(".output-list"), pre=find("pre"), checks=find(".output-checks"), copy=find("[data-copy] span");
    let records=[], category="all", selected;
    const summary=find("[data-summary]");
    const outcomes={resolved:t("Resolved","已解决"),partial:t("Partly resolved","部分解决"),unresolved:t("Unresolved","未解决")};
    const reasons={
      inaccurate:t("Inaccurate result","结果不准"),tool_failure:t("Tool failed","工具失败"),slow:t("Too slow","等得太久"),
      manual_check:t("Needed a manual check","需要手动检查"),cost:t("Cost too much","费用过高"),other:t("Other","其他")
    };
    const options=obj=>Object.entries(obj).map(([value,text])=>`<option value="${value}">${text}</option>`).join("");
    const feedback=document.createElement("dialog");
    feedback.className="chat-feedback";
    feedback.setAttribute("aria-labelledby","feedback-title");
    feedback.innerHTML=`<form>
      <div class="chat-dialog-head"><h2 id="feedback-title">${t("Chat feedback","会话评价")}</h2><button type="button" class="chat-quiet" data-cancel aria-label="${t("Close feedback","关闭评价")}">${icon("close")}</button></div>
      <p>${t("Feedback stays on this device and leaves test results unchanged. Sending a new message in this chat clears it.","评价只保存在本机，不会改变测试结果。在这次对话中发送新消息后，评价会清除。")}</p>
      <label>${t("Was the problem solved?","问题解决了吗？")}<select name="outcome" required><option value="">${t("Choose an outcome","选择结果")}</option>${options(outcomes)}</select></label>
      <label>${t("Main reason (optional)","主要原因（可选）")}<select name="reason"><option value="">${t("No reason","不填写")}</option>${options(reasons)}</select></label>
      <div class="feedback-actions"><button type="button" class="btn" data-clear>${t("Clear feedback","清除评价")}</button><button class="btn primary" type="submit">${t("Save feedback","保存评价")}</button></div>
      <p role="status"></p>
      <p data-accounting hidden>${t("Some calls haven’t been counted yet. The summary lists recorded steps and leaves cost blank. Download it again later.","还有调用未计入费用。摘要会列出已记录的步数，暂不显示费用。请稍后重新下载。")}</p>
      <a download="chat-feedback.json">${t("Download chat summary (JSON)","下载会话摘要 · JSON")}</a>
      <p>${t("The summary includes saved feedback, routing preference, manual actions, wait time, steps, and estimated cost. The file downloads to this device without messages, file paths, or chat IDs.","摘要包含已保存的评价、路由偏好、手动操作次数、等待时间、步数和预估费用。文件下载到本机，不含消息内容、文件路径或会话编号。")}</p>
    </form>`;
    dialog.after(feedback);
    const form=feedback.querySelector("form"), fields=form.elements;
    const status=form.querySelector("[role=status]"), trigger=find("[data-feedback]");
    const clear=form.querySelector("[data-clear]"), download=form.querySelector("a");
    const footer=find("footer span"), defaultNote=footer.textContent;
    let current, version;
    function syncFeedback(chat) {
      current=chat;
      form.querySelector("[data-accounting]").hidden=!chat.accounting_pending;
      trigger.disabled=chat.status!=="idle";
      trigger.title=trigger.disabled?t("Available when the chat ends","对话结束后可评价和下载"):feedbackLabel;
      trigger.textContent=chat.feedback ? outcomes[chat.feedback.outcome]+t(" · Export"," · 导出") : feedbackLabel;
      if(feedback.open && chat.updated_at!==version)feedback.close();
    }
    trigger.onclick=()=>{
      version=current.updated_at;
      fields.outcome.value=current.feedback?.outcome || "";
      fields.reason.value=current.feedback?.reason || "";
      clear.hidden=!current.feedback;
      status.textContent="";
      download.href="/api/chats/"+encodeURIComponent(current.id)+"/feedback";
      feedback.showModal();
    };
    form.querySelector("[data-cancel]").onclick=()=>feedback.close();
    async function save(outcome,reason){
      const submit=form.querySelector("[type=submit]");
      if(submit.disabled)return;
      submit.disabled=clear.disabled=true;
      try{
        await saveFeedback(current.id,{updated_at:version,outcome,reason});
        feedback.close();
      }catch(error){status.textContent=systemText(error.message);}
      finally{submit.disabled=clear.disabled=false;}
    }
    form.onsubmit=event=>{
      event.preventDefault();
      save(fields.outcome.value,fields.reason.value || null);
    };
    clear.onclick=()=>save(null,null);
    download.onclick=event=>{
      if(fields.outcome.value!==(current.feedback?.outcome || "") || fields.reason.value!==(current.feedback?.reason || "")){
        event.preventDefault();
        status.textContent=t("Save your changes before downloading the summary.","先保存这次修改，再下载摘要。");
      }
    };

    function select(item) {
      const changed=selected?.key!==item?.key;
      const redraw=changed || selected?.text!==item?.text;
      selected=item;
      find(".output-detail").hidden=!item;
      footer.textContent=item?.acceptance?t("Expand a check to see the matching tests and earlier results. Completion requires the full suite to pass.","展开验收项可查看对应测试和历次结果。验收完成还要求整套测试通过。"):defaultNote;
      if (!item) {pre.replaceChildren();checks.replaceChildren();return;}
      for (const row of list.querySelectorAll("button")) {
        row.setAttribute("aria-pressed",String(row.dataset.entry===item.key));
      }
      find(".output-actions strong").textContent=(item.turn?round(item.turn)+" · ":"")+item.label;
      find("[data-jump]").hidden=!item.id;
      find("[data-jump]").textContent=item.pending?t("Review action","去确认"):t("Show in chat","定位原文");
      find("[data-copy]").disabled=!item.text;
      if (!redraw) return;
      copy.textContent=t("Copy","复制");
      checks.hidden=!item.acceptance;
      pre.hidden=!!item.acceptance;
      if(item.acceptance){
        pre.replaceChildren();
        showChecks(checks,item.acceptance,changed);
        if(changed)checks.scrollTop=0;
        return;
      }
      checks.replaceChildren();
      const top=changed?0:pre.scrollTop;
      const view=item.view ?? item.text;
      if (item.diff) {
        pre.innerHTML=view.split("\n").map(line=>{
          const tone=line.startsWith("@@")?"hunk":line.startsWith("+")?"add":line.startsWith("-")?"remove":"";
          return tone?'<span class="'+tone+'">'+esc(line)+'</span>':esc(line);
        }).join("\n");
      } else pre.textContent=view;
      pre.scrollTop=top;
      if (changed) pre.scrollLeft=0;
    }

    function render() {
      for (const tab of dialog.querySelectorAll("[data-category]")) {
        const key=tab.dataset.category;
        const count=key==="all"?records.length:records.filter(r=>r.tags.includes(key)).length;
        tab.hidden=key==="acceptance" && !count;
        tab.setAttribute("aria-pressed",String(key===category));
        tab.querySelector("small").textContent=count;
      }
      // Include only exact, adjacent receipt pairs. Retain repeated edits in chronological order.
      const writes=records.filter(r=>r.written);
      const paths=new Set(writes.map(r=>r.written));
      summary.hidden=!writes.length || (category!=="change" && category!=="all");
      summary.textContent=t(`Copy write summary · ${paths.size} ${paths.size===1?"file":"files"}`,`复制写入摘要 · ${paths.size} 个文件`);
      const rows=records.filter(r=>category==="all" || r.tags.includes(category));
      const focus=list.contains(document.activeElement)?document.activeElement.dataset.entry:null;
      const html=rows.map((r,i)=>{
        const group=i && rows[i-1].turn===r.turn ? "" :
          `<h3>${round(r.turn)} · ${esc(r.prompt)}</h3>`;
        return group+`<button data-entry="${esc(r.key)}" data-type="${r.tags[0]}"${r.acceptance?` data-phase="${r.acceptance.phase}"`:""}>
          <small>${esc(r.label)}</small><span>${esc(r.title.slice(0,140) || r.label)}</span></button>`;
      }).join("");
      const empty=category==="all"?t("No outputs yet.","这次会话还没有产出。")
        :t(`No ${categories[category].toLowerCase()} yet.`,`这次会话还没有${categories[category]}记录。`);
      list.innerHTML=html || `<p role="status">${empty}</p>`;
      select(rows.find(r=>r.key===selected?.key) || rows[0]);
      if (focus) list.querySelector('[data-entry="'+CSS.escape(focus)+'"]')?.focus({preventScroll:true});
    }
    dialog.addEventListener("click",async event=>{
      const button=event.target.closest("button");
      if (!button) return;
      if (button.hasAttribute("data-close")) dialog.close();
      if (button.dataset.category) {
        category=button.dataset.category;
        selected=null;
        render();
        list.scrollTop=0;
      }
      if (button.dataset.entry) select(records.find(r=>r.key===button.dataset.entry));
      if (button.hasAttribute("data-jump") && selected) {
        const {id,block}=selected;
        dialog.close();
        locate(id,block);
      }
      if (button===summary) {
        const lines=records.filter(r=>r.written).reverse().map(r=>round(r.turn)+" · "+firstLine(r.text));
        const value=t("Chat write receipts (current files not checked)","会话中的写入记录（未核对当前文件）")+"\n"+lines.join("\n");
        try {
          await navigator.clipboard.writeText(value);
          summary.textContent=t("Write summary copied","已复制写入摘要");
        } catch {
          // Keep the generated summary selectable when clipboard permissions are unavailable.
          select({key:"summary",label:t("Write summary","写入摘要"),text:value});
        }
      }
      if (button.hasAttribute("data-copy") && selected) {
        const item=selected;
        try {
          await navigator.clipboard.writeText(item.text);
          if (selected?.key===item.key && selected.text===item.text) copy.textContent=t("Copied","已复制");
        } catch {
          if (selected?.key!==item.key || selected.text!==item.text) return;
          const preview=item.acceptance?checks:pre;
          if(item.acceptance)for(const row of checks.querySelectorAll("details"))row.open=true;
          preview.focus();
          getSelection().selectAllChildren(preview);
          copy.textContent=t("Copy manually","请手动复制");
        }
      }
    });
    dialog.addEventListener("close",()=>{
      records=[];
      selected=null;
      list.replaceChildren();
      pre.replaceChildren();
      checks.replaceChildren();
    });
    return {
      renderAcceptance(target,data){showChecks(target,acceptanceRecord(data));},
      open(chat) {
        syncFeedback(chat);
        find("header span").textContent=chat.title;
        find(".output-interventions").textContent=interventions(chat.interventions);
        category="all";
        records=entries(chat.events,nodeCache);
        render();
        dialog.showModal();
        list.scrollTop=0;
      },
      sync(chat) {
        if (!dialog.open || !chat) return;
        syncFeedback(chat);
        find(".output-interventions").textContent=interventions(chat.interventions);
        records=entries(chat.events,nodeCache);
        render();
      }
    };
  };
})();
