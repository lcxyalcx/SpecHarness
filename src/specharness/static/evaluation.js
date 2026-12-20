// A local viewer for study, compare, and lab reports.
(() => {
  "use strict";
  const { t, en } = window.SpecI18n;
  const arms = {
    weak_only:t("Small only", "仅小模型"), adaptive:t("Adaptive", "自适应"),
    strong_only:t("Large only", "仅大模型"), fixed_agent:t("Fixed per subagent", "子 Agent 固定选模")
  };
  const legacyArms = ["weak_only","adaptive","strong_only"];
  const studyArms = ["fixed_agent","adaptive","strong_only","weak_only"];
  const studySchema = "specharness.study-report.v1";
  const adaptiveSuite = "adaptive-v1";
  const verificationArms = new Map([
    ["F",t("F · Standard retries","F · 常规修复")], ["L",t("L · Always check coverage","L · 每次核对需求覆盖")],
    ["adaptive",t("Adaptive checks","按需复验")], ["strong",t("Adaptive checks · Large only","按需复验 · 仅大模型")]
  ]);
  const levels = ["base","challenge","coverage","pending"];
  const recordings = {
    v2: {file:"/static/delegated-study.json", label:t("Six steps", "六步版"), rule:t("Each subagent has six steps to read the files and summarize its findings.", "每次委派最多 6 步，包括查阅文件和总结。")},
    v3: {file:"/static/delegated-study-v3.json", label:t("Extra summary", "允许收尾"), rule:t("Each subagent has six steps to read the files and one extra step to summarize without tools.", "每次委派最多用 6 步查阅文件，还可多用 1 步总结。总结时不能调用工具。")}
  };
  const shortName = key => key === "fixed_agent" ? t("Fixed", "固定选模") : arms[key];
  const categories = new Map([
    ["lookup",t("Lookup", "查找")],["aggregation",t("Aggregation", "汇总")],["policy",t("Rules", "规则")],
    ["state",t("State", "状态")],["dependencies",t("Dependencies", "依赖")],["selection",t("Selection", "选择")]
  ]);
  const fixtures = new Map([
    ["catalog-lookup",t("Product code", "查商品编号")],["inventory-sum",t("Available inventory", "汇总可用库存")],["release-precedence",t("Release batch size", "确定发布批量")],
    ["translation-key",t("Label translation", "查找译文")],["pack-adjustment",t("Orders minus returns", "扣除退货数量")],["window-boundary",t("Shift across time zones", "按时区查值班台")],
    ["event-replay",t("Balance after replay", "按事件顺序算余额")],["toggle-trace",t("Switch states", "记录开关状态")],["build-dependencies",t("Build duration", "估算构建耗时")],
    ["rename-chain",t("Alias chain", "追踪别名")],["stable-rank",t("Ranking tie-breaks", "确定并列名次")],["compatible-pair",t("Best compatible pair", "选出最高分组合")]
  ]);
  const diagnoses = new Map([
    ["passed",t("Passed", "成功")],["missing_trial",t("Missing trial", "缺少评测记录")],["budget_exhausted",t("Budget reached", "达到预算上限")],
    ["route_mismatch",t("Route mismatch", "实际路由与策略不符")],["invalid_reply",t("Invalid response", "回复格式无效")],
    ["answer_mismatch",t("Wrong answer", "答案有误")],["incomplete_evidence",t("Missing evidence", "文件读取记录不全")],
    ["call_limit",t("Call limit reached", "达到调用上限")],["service_failure",t("Model call failed", "模型调用失败")],["turn_error",t("Session error", "会话执行错误")]
  ]);
  const examples = new Map([
    ["read-only",t("Read-only lookup", "只读查询")], ["review-accept",t("Approved as written", "原样通过")], ["argument-repair",t("Argument repair", "参数修复")],
    ["review-handoff",t("Handoff after review", "审核后接手")], ["failure-escalation",t("Escalation after failures", "连续失败升级")]
  ]);
  const routes = new Map([["weak",t("Small", "小模型")], ["review",t("Review", "审核")], ["strong",t("Large", "大模型")], ["auto",t("Auto", "自动")]]);
  const workers = new Map([["parent",t("Parent", "主 Agent")], ["delegate",t("Subagent", "子 Agent")]]);
  const callStatuses = new Map([["ok",t("completed", "完成")], ["invalid",t("invalid", "无效")], ["error",t("failed", "报错")]]);
  // Older compare and study exports include localized, generated issue messages.
  // Translate only the known diagnostics. Preserve custom text and the original download.
  const issues = new Map([
    ["缺少试次记录","Missing trial"],
    ["研究预算中止","Study budget reached"],
    ["记录与组别路由不符","Route mismatch"],
    ["答案与委派证据标记须为布尔值。","Invalid answer or evidence flags."],
    ["试次判定与答案或委派证据标记不一致。","The verdict conflicts with the answer or evidence."],
    ["答案或委派证据声明对应的步骤序号重复或不完整。","Step numbers are missing or duplicated."],
    ["答案或委派证据声明缺少主 Agent 的生成调用收据。","Missing parent model call records."],
    ["委派证据声明缺少同一子 Agent 的完整生成调用收据。","No subagent has a complete set of model call records."],
    ["没有可核验策略的步骤。","No steps to verify this strategy."],
    ["步骤记录格式无效。","Invalid step record."],
    ["清单未填 session。","No session in the manifest."],
    ["找不到 session。","Session not found."]
  ]);
  function issueText(value) {
    if (!en) return value;
    if (issues.has(value)) return issues.get(value);
    const step = /^步骤 (\d+|\?) (.+)。$/.exec(value);
    if (!step) return window.SpecI18n.systemText(value);
    const reason = step[2]
      .replace(/^的调用记录格式无效$/, "has invalid call records")
      .replace(/^缺少完整的路由或调用记录$/, "has incomplete routing or call records")
      .replace(/^的路由或调用包含非 (weak|strong) 模型$/, "used a model outside the $1 baseline")
      .replace(/^记录的请求策略是 (\w+)，本组要求 (\w+)$/, "requested $1 instead of $2")
      .replace(/^缺少可核验的请求策略和路由理由$/, "has no verifiable request or routing reason")
      .replace(/^未记录显式 (weak|strong) 基线$/, "has no explicit $1 baseline")
      .replace(/^显式强制路由，无法作为自适应组$/, "forced a route in an adaptive run");
    return reason === step[2] ? value : `Step ${step[1]} ${reason}.`;
  }
  const finite = Number.isFinite;
  const nonnegative = n => finite(n) && n >= 0;
  const record = v => v !== null && typeof v === "object" && !Array.isArray(v);
  const count = n => Number.isSafeInteger(n) && n >= 0 ? String(n) : "—";
  const percent = n => finite(n) && finite(n * 100) ? (n * 100).toFixed(1) + "%" : "—";
  const money = n => nonnegative(n) ? "$" + (n && n < 1e-5 ? n.toPrecision(3) : n.toFixed(n < .01 ? 6 : 4)) : "—";
  const ms = n => nonnegative(n) ? n < 1000 ? n.toFixed(2) + t(" ms", " 毫秒") : (n / 1000).toFixed(2) + t(" s", " 秒") : "—";

  async function readReport(file) {
    const bytes = new Uint8Array(await file.arrayBuffer());
    // Windows PowerShell 5.1 redirects native command output as UTF-16LE with a BOM.
    const encoding = bytes[0] === 255 && bytes[1] === 254 ? "utf-16le"
      : bytes[0] === 254 && bytes[1] === 255 ? "utf-16be" : "utf-8";
    try {
      return new TextDecoder(encoding,{fatal:true}).decode(bytes);
    } catch {
      throw new Error(t("Save the report as UTF-8 or UTF-16 with a byte order mark, then try again.", "无法读取文件编码。请使用 UTF-8 或带 BOM 的 UTF-16。"));
    }
  }

  // Only display aggregate values for complete, matched sets. A stopped study can
  // have charges and no matches. The file remains an unverified, local import.
  function validAdaptive(data) {
    const {arms,groups,expected,recorded,paired_trials:matched,complete,stop_reason:stop} = data;
    const integer = n => Number.isSafeInteger(n) && n >= 0;
    if (!["scripted","live"].includes(data.source) || !record(groups)
        || !Array.isArray(arms) || arms.length < 2 || arms.length > verificationArms.size
        || new Set(arms).size !== arms.length || !arms.every(key => verificationArms.has(key))
        || ![expected,recorded,matched].every(integer) || !expected || expected % arms.length
        || recorded > expected || matched !== recorded - recorded % arms.length
        || complete !== (recorded === expected)
        || (complete ? stop !== null : data.source !== "live" || typeof stop !== "string" || !/^[a-z_]{1,48}$/.test(stop))
        || ![data.settled_usd,data.unresolved_upper_usd].every(nonnegative)
        || Object.keys(groups).length !== (matched ? arms.length : 0)) return false;
    if (!matched) return true;
    return arms.every(key => {
      const g = groups[key];
      if (!record(g) || g.trials !== matched / arms.length
          || ![g.declared,g.effective_deliveries,g.false_completions,g.calls,g.action_count].every(integer)
          || g.declared > g.trials || g.effective_deliveries + g.false_completions !== g.declared
          || ![g.p95_elapsed_s,g.cost_usd].every(nonnegative)
          || (g.effective_deliveries ? !nonnegative(g.cost_per_effective_delivery_usd)
                                    : g.cost_per_effective_delivery_usd !== null)) return false;
      return !["adaptive","strong"].includes(key) ||
        (record(g.levels) && levels.every(k => integer(g.levels[k]))
          && levels.reduce((n,k) => n + g.levels[k],0) === g.trials
          && integer(g.strong_calls) && g.strong_calls <= g.calls
          && (key !== "strong" || g.strong_calls === g.calls));
    });
  }

  function verificationReport(data) {
    const {arms,groups,recorded,expected,paired_trials:matched} = data;
    const size = en ? `${matched} matched trials · ${recorded} of ${expected} recorded`
      : `已配对 ${matched} 次 · 共记录 ${recorded} / ${expected} 次评测`;
    const heading = `<div class="ev-verification-head"><h3>${t("Adaptive checks","按需复验")}</h3><span>${size}</span></div>`;
    const stopped = data.complete ? "" : `<p class="ev-note ev-gap">${t("Stopped","已中止")} · ${data.stop_reason}</p>`;
    const total = data.complete ? t("All strategies","各组总费用") : t("Total including unmatched trials","含未配对试次的总费用");
    const reserve = data.unresolved_upper_usd ? ` · ${t("Unsettled reserve","未结算预留")} ${money(data.unresolved_upper_usd)}` : "";
    const spend = `<p class="ev-note">${total} ${money(data.settled_usd)}${reserve}</p>`;
    if (!matched) return heading + stopped + spend + `<p>${t("No complete sets to compare.","尚无可比较的完整配对。")}</p>`;
    const ratio = (n,total) => total ? `${count(n)}/${count(total)} <small>${percent(n/total)}</small>` : "—";
    const table = (keys,columns) => `<table class="ev-verification">
      <thead><tr><th scope="col">${t("Strategy","策略")}</th>${columns.map(([title]) => `<th scope="col">${title}</th>`).join("")}</tr></thead>
      <tbody>${keys.map(key => `<tr><th scope="row">${verificationArms.get(key)}</th>${columns.map(([title,value]) =>
        `<td data-label="${title}">${value(groups[key])}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
    const metrics = table(arms,[
      [t("Valid deliveries","有效交付"),g => ratio(g.effective_deliveries,g.trials)],
      [t("False claims","虚假完成"),g => ratio(g.false_completions,g.declared)],
      [t("Total cost","总费用"),g => money(g.cost_usd)],
      [t("Cost per delivery","每次有效交付费用"),g => money(g.cost_per_effective_delivery_usd)],
      [t("P95 time","P95 耗时"),g => ms(g.p95_elapsed_s * 1000)],
      [t("Approvals","确认次数"),g => count(g.action_count)]
    ]);
    const selected = arms.filter(key => key === "adaptive" || key === "strong");
    const depth = selected.length ? `<details class="ev-method"><summary>${t("Verification depth and model calls","验收深度与模型调用")}</summary>${table(selected,[
      [t("Base checks","基础验收"),g => count(g.levels.base)],
      [t("Extra cases","补充反例"),g => count(g.levels.challenge)],
      [t("Coverage review","需求覆盖"),g => count(g.levels.coverage)],
      [t("No decision","尚未决策"),g => count(g.levels.pending)],
      [t("Large model calls","大模型调用占比"),g => ratio(g.strong_calls,g.calls)]
    ])}</details>` : "";
    return heading + stopped + metrics + `<p class="ev-note">${t(
      "Only matched trials count. A declared delivery is valid if it passes every hidden check. Otherwise it counts as a false claim. Costs include failed attempts.",
      "仅比较同题同轮中各组都有结果的试次。有效交付须声明完成并通过全部隐藏测试。虚假完成率以完成声明为分母，费用包含失败试次。"
    )}</p>` + spend + depth;
  }

  function validate(data) {
    const size = data?.case_count;
    const study = data?.schema === studySchema;
    const groupKeys = study ? studyArms : legacyArms;
    const validCount = n => Number.isSafeInteger(n) && n >= 0 && n <= size;
    const validPair = (p, prefix) => record(p) && validCount(p.success_pairs)
      && [p.cost_pairs, p.elapsed_pairs].every(n => validCount(n) && n <= p.success_pairs)
      && [p.arm_success_rate,p[prefix+"_success_rate"]].every(n => n == null || (nonnegative(n) && n <= 1))
      && [p.arm_cost_per_success_usd,p[prefix+"_cost_per_success_usd"],p.arm_mean_elapsed_ms,p[prefix+"_mean_elapsed_ms"]]
        .every(n => n == null || nonnegative(n));
    const ids = new Set();
    if (!Array.isArray(data?.cases) || !size || size !== data.cases.length || !record(data.groups)
        || !["demo","live"].includes(data.scope)
        || !["adaptive","weak_only"].every(key => validPair(data.paired_vs_strong?.[key], "strong"))
        || !groupKeys.every(key => record(data.groups[key]))) return false;
    if (study && (!record(data.study) || !record(data.categories) || !Array.isArray(data.route_breakdown)
        || !["adaptive","strong_only","weak_only"].every(key =>
          validPair(data.paired_vs_fixed?.[key],"baseline"))
        || !validPair(data.paired_vs_strong?.fixed_agent,"strong"))) return false;
    for (const item of data.cases) {
      if (typeof item?.id !== "string" || !item.id.trim() || ids.has(item.id)) return false;
      if (study && (typeof item.category !== "string" || !item.category.trim())) return false;
      for (const key of groupKeys) {
        const entry = item.arms?.[key];
        if (!record(entry)) return false;
        if (study && !diagnoses.has(entry.diagnosis)) return false;
        if (typeof entry.issue === "string" && entry.issue.trim()) continue;
        if (!["open","success","failed"].includes(entry.status)) return false;
      }
      ids.add(item.id);
    }
    return true;
  }

  function create({api, icon, esc}) {
    const dialog = document.createElement("dialog");
    dialog.className = "evaluation";
    dialog.setAttribute("aria-labelledby","ev-title");
    dialog.innerHTML = `
      <header><h2 id="ev-title">${icon("grid")} ${t("Compare strategies", "配对评测")}</h2>
        <button type="button" data-ev="top" hidden>${t("Top ↑", "回到概览 ↑")}</button>
        <div class="ev-toolbar">
          <button type="button" class="btn" data-ev="recorded" autofocus>${icon("clock")} ${t("View study", "查看实测结果")}</button>
          <button type="button" class="btn" data-ev="run">${icon("play")} ${t("Run offline demo", "运行离线评测")}</button>
          <button type="button" class="btn" data-ev="import">${t("Import JSON", "导入 JSON")}</button>
          <button type="button" class="btn" data-ev="export" hidden>${t("Export JSON", "导出 JSON")}</button>
          <input type="file" accept=".json,application/json" hidden aria-label="${t("Choose a report", "选择评测报告")}">
        </div>
        <button type="button" class="icon-btn" data-ev="close" aria-label="${t("Close comparison", "关闭配对评测")}">${icon("x")}</button>
      </header>
      <div class="ev-scroll">
        <div class="ev-context">
        <div class="ev-versions" role="group" aria-label="${t("Version", "实测版本")}" hidden>
          <span>${t("Version", "实测版本")}</span>
          ${Object.entries(recordings).map(([key,value]) =>
            `<button type="button" data-version="${key}" aria-pressed="false">${value.label}</button>`).join("")}
        </div>
        <p class="ev-info" role="status"></p>
        </div>
        <p class="ev-alert" role="alert"></p>
        <section class="ev-report">
          <div class="ev-landing">
            <div><small>${t("Recorded study · Dec 15, 2026 · Read-only tasks", "历史实测 · 2026-12-15 · 只读任务")}</small>
              <h3>${t("Should a subagent switch models between steps?", "子 Agent 用一个模型，还是每步都选一次？")}</h3>
              <p>${t("We tested four strategies with GPT-4.1 mini and GPT-4.1 on the same 12 tasks, twice each. Compare success rates, costs, and times, then inspect individual failures.", "这次实测用 GPT-4.1 mini 和 GPT-4.1 对比了 4 种策略。同一套 12 道题，每组各测 2 轮。你可以比较成功率、费用和耗时，再逐题查看失败原因。")}</p>
            </div>
            <div class="ev-matrix" aria-label="${t("Six read-only task types per strategy", "每种策略对应六类只读任务")}">
              ${studyArms.map(key => `<div class="${key}"><span>${shortName(key)}</span>${"<i></i>".repeat(6)}</div>`).join("")}
              <p>${t("Each row covers lookup, aggregation, rules, state, dependencies, and selection.", "每组都测了查找、汇总、规则、状态、依赖和选择这 6 类任务。")}</p>
            </div>
          </div>
          <p class="ev-note">${t("Try three strategies on five scripted tasks, or import a report on adaptive checks or model routing.", "离线评测用 5 道模拟题演示 3 种路由策略。也可以导入按需复验或模型路由评测报告。")}</p>
        </section>
      </div>
      <div class="ev-foot">${icon("shield")} ${t("No model calls. Imported files stay on this device.", "本页不调用模型。导入的文件只在本机读取。")}</div>`;
    document.body.append(dialog);
    const find = selector => dialog.querySelector(selector);
    const action = key => find('[data-ev="' + key + '"]');
    const input = find("input");
    const versions = find(".ev-versions");
    const versionButtons = [...versions.querySelectorAll("button")];
    const info = find(".ev-info");
    const alert = find(".ev-alert");
    const report = find(".ev-report");
    let data, raw, pending = false, arm = "adaptive", baseline = "strong_only", limit = 20;
    const scroller = find(".ev-scroll");
    const clearFilters = () => ({category:"", diagnosis:"", strategy:"", outcome:""});
    const filters = clearFilters();
    const isStudy = () => data?.schema === studySchema;
    const groupKeys = () => isStudy() ? studyArms : legacyArms;

    function label(id) {
      if (typeof id !== "string") return "—";
      return esc((data.source === "scripted_local_fixtures" && examples.get(id)) || id);
    }

    function metric(title, left, right, difference, pairs, format, success = false) {
      const available = pairs > 0 && nonnegative(left) && nonnegative(right) && finite(difference);
      let change = t("Unavailable", "无法比较");
      if (available && difference === 0) change = t("No change", "持平");
      else if (available) {
        const sign = difference > 0;
        change = success
          ? (sign ? "+" : "−") + (Math.abs(difference) * 100).toFixed(1) + t(" percentage points", " 个百分点")
          : en ? percent(Math.abs(difference)) + (sign ? " lower" : " higher")
          : (sign ? "减少 " : "增加 ") + percent(Math.abs(difference));
      }
      const maximum = success ? 1 : Math.max(left || 0, right || 0);
      const bar = (key,value) => {
        const width = pairs && maximum && nonnegative(value) ? 100 * (value / maximum) : 0;
        const total = success && pairs && finite(value) ? `<small>${Math.round(value * pairs)}/${pairs}</small>` : "";
        return `<div class="ev-bar ${key}"><span>${arms[key]}</span><b>${total}${pairs ? format(value) : "—"}</b>
          <div aria-hidden="true"><i style="width:${width}%"></i></div></div>`;
      };
      const direction = !available || difference === 0 ? "even"
        : difference > 0 ? "better" : "worse";
      const arrow = direction === "even" ? "" : (difference > 0) === success ? "↗" : "↘";
      return `<article data-trend="${direction}"><div class="ev-eyebrow"><h3>${title}</h3>
        <small class="${pairs < data.case_count ? "ev-gap" : ""}">${pairs} / ${data.case_count} ${t("pairs","对")}</small></div>
        <strong><span aria-hidden="true">${arrow}</span>${change}</strong>${bar(arm,left)}${bar(baseline,right)}</article>`;
    }

    function row(item) {
      const cell = key => {
        const entry = item.arms[key];
        const status = entry.diagnosis === "missing_trial" ? t("Missing", "无记录")
          : entry.issue ? t("Excluded", "已排除")
          : entry.status === "success" ? t("Passed", "成功")
          : entry.status === "failed" ? t("Failed", "失败") : t("Open", "未结束");
        const failure = entry.diagnosis === "incomplete_evidence" ? t("Missing evidence", "证据不全")
          : entry.diagnosis === "answer_mismatch" ? t("Wrong answer", "答案有误") : status;
        const failed = !entry.issue && entry.status === "failed";
        const passed = !entry.issue && entry.status === "success";
        return `<span class="${key}" data-result="${failed ? "failed" : passed ? "passed" : "other"}"><i></i>${failure}</span>`;
      };
      const detail = key => {
        const entry = item.arms[key];
        const full = isStudy() ? entry.pricing_complete : entry.priced_steps === entry.steps && entry.steps > 0;
        const steps = data.trajectories?.[item.id]?.[key]?.steps;
        const path = Array.isArray(steps) ? steps.map(s => {
          const route = routes.has(s?.route) ? s.route : "";
          return `<em data-route="${route}">${routes.get(route) || "—"}</em>`;
        }).join(" → ") : "";
        const detail = typeof entry.issue === "string" ? esc(issueText(entry.issue))
          : `${count(entry.steps)} ${t(entry.steps === 1 ? "step" : "steps", "步")} · ${full ? money(entry.known_cost_usd) : t("Cost unavailable", "费用记录不全")} · ${ms(entry.elapsed_ms)}`;
        if (isStudy()) {
          const evidence = entry.diagnosis === "missing_trial" ? "" : ` · ${entry.delegate_evidence
            ? (entry.issue ? t("Evidence marked complete in the report", "报告标为证据齐全") : t("All files read", "读取记录完整")) : t("Missing file reads", "读取记录不全")}`;
          const receipts = Array.isArray(steps) ? steps.map(s => {
            const requested = routes.get(s?.requested_route) || "—";
            const actual = routes.get(s?.route) || "—";
            const path = en ? `${requested} → ${actual}` : `请求${requested} → 实际${actual}`;
            const calls = Array.isArray(s?.calls) ? s.calls.map(c => {
              const role = routes.get(c?.role) || "—";
              const state = callStatuses.get(c?.status) || "—";
              return en && role === actual && s.calls.length === 1 ? state : `${role} ${state}`;
            }).join(t(", ", "、")) : "";
            return `<li>${workers.get(s?.worker) || "—"} · <span title="${t("Requested → Actual","请求 → 实际")}">${path}</span>${calls ? " · " + calls : ""}</li>`;
          }).join("") : "";
          const answer = entry.issue || entry.answer_valid !== true ? "" : entry.exact_answer ? t(" · Correct answer", " · 答案正确") : t(" · Wrong answer", " · 答案有误");
          return `<div class="${key}"><b>${arms[key]}</b><span>${diagnoses.get(entry.diagnosis)}${entry.diagnosis === "incomplete_evidence" ? answer : evidence}</span><span>${detail}</span>
            ${receipts ? '<ul class="ev-receipts">' + receipts + '</ul>' : ""}</div>`;
        }
        return `<div class="${key}"><b>${arms[key]}</b><span>${detail}</span><span>${path}</span></div>`;
      };
      const name = ["delegated-readonly-v2","delegated-readonly-v3"].includes(data.study?.suite) && fixtures.get(item.fixture_id);
      const title = isStudy() ? `<span class="ev-case-title">${name ? `${name} · ${en ? `Round ${count(item.round)}` : `第 ${count(item.round)} 轮`}` : label(item.id)}
        <small>${name ? label(item.id) : esc(item.category)}</small></span>` : label(item.id);
      const order = isStudy() ? [arm,baseline,...groupKeys().filter(k=>k!==arm && k!==baseline)] : groupKeys();
      return `<details><summary><b>${title}</b>${groupKeys().map(cell).join("")}</summary>
        <div class="ev-extra">${order.map(detail).join("")}</div></details>`;
    }

    function outcomeOf(item) {
      const a = item.arms[arm], b = item.arms[baseline];
      if ([a,b].some(entry => entry.issue || entry.status === "open")) return "";
      if (a.status === b.status) return a.status === "success" ? "both" : "neither";
      return a.status === "success" ? "arm" : "baseline";
    }

    function outcomeLabels() {
      const only = key => en ? shortName(key).replace(/ only$/, "") + " wins" : "仅" + shortName(key).replace(/^仅/,"") + "成功";
      return [["arm",only(arm)],["baseline",only(baseline)],["both",t("Both passed", "两组都成功")],["neither",t("Both failed", "两组都失败")]];
    }

    function pairMap(labels) {
      // Each column links to the original row, including rows beyond the first page.
      const pairs = data.cases.map((item,index) => ({item,index,outcome:outcomeOf(item)}))
        .filter(pair => pair.outcome);
      if (!pairs.length || pairs.length > 32) return "";
      const outcomes = new Map(labels);
      const hint = t("Select a pair to inspect both runs", "选择一列，查看两组的执行记录");
      const buttons = pairs.map(({item,index,outcome}, n) => {
        const fixture = ["delegated-readonly-v2","delegated-readonly-v3"].includes(data.study.suite)
          && fixtures.get(item.fixture_id);
        const name = fixture && Number.isSafeInteger(item.round)
          ? fixture + (en ? " · Round " + item.round : " · 第 " + item.round + " 轮") : item.id;
        const caption = name + " · " + outcomes.get(outcome);
        const mark = key => {
          const pass = item.arms[key].status === "success";
          return `<i class="${key}${pass ? "" : " miss"}">${icon(pass ? "check" : "x")}</i>`;
        };
        return `<button data-pair="${index}" tabindex="${n ? -1 : 0}" aria-label="${esc(caption)}" style="--i:${n}">
          <small>${String(n+1).padStart(2,"0")}</small>${mark(arm)}${mark(baseline)}</button>`;
      });
      return `<div class="ev-map">
        <div class="ev-map-key"><span class="${arm}">${shortName(arm)}</span><span class="${baseline}">${shortName(baseline)}</span></div>
        <div class="ev-map-grid" role="group" aria-label="${hint}" style="--cols:${pairs.length}">${buttons.join("")}</div>
      </div>`;
    }

    function comparison(pair) {
      const tally = {arm:0,baseline:0,both:0,neither:0};
      let missing = 0;
      for (const item of data.cases) {
        const outcome = outcomeOf(item);
        if (!outcome) continue;
        tally[outcome]++;
        if (item.arms[arm].diagnosis === "incomplete_evidence") missing++;
      }
      if (!pair.success_pairs || Object.values(tally).reduce((a,b) => a+b) !== pair.success_pairs) return "";
      const label = outcomeLabels();
      const tone = key => key === "arm" ? arm : key === "baseline" ? baseline : key;
      return `<div class="ev-outcomes">
        <div><h3>${t("Paired outcomes", "同题胜负")} <small>${pair.success_pairs} ${t(pair.success_pairs === 1 ? "pair" : "pairs", "对")}</small></h3>
          ${missing ? `<button data-evidence>${en ? `${shortName(arm)} · Missing evidence (${missing})` : `查看${shortName(arm)}组证据不全的 ${missing} 次记录`} ${icon("right")}</button>` : ""}
        </div>
        ${pairMap(label) || `<div class="ev-split" aria-hidden="true">${label.map(([key]) =>
          `<i class="${tone(key)}" style="flex:${tally[key]}"></i>`).join("")}</div>`}
        <div class="ev-choices" role="group" aria-label="${t("Filter by paired outcome", "按同题胜负筛选")}">
          ${label.map(([key,title]) => `<button data-outcome="${key}" aria-pressed="${filters.outcome===key}" class="${tone(key)}" ${tally[key] ? "" : "disabled"}>
            <i></i>${title}<b>${tally[key]}</b>${icon("right")}</button>`).join("")}
        </div>
      </div>`;
    }

    function casesWithFilters() {
      if (!isStudy()) return data.cases;
      const {category, diagnosis, strategy, outcome} = filters;
      const keys = strategy ? [strategy] : groupKeys();
      return data.cases.filter(item => (!category || item.category === category) &&
        (!outcome || (outcome === "paired" ? Boolean(outcomeOf(item)) : outcomeOf(item) === outcome)) &&
        (!diagnosis || keys.some(key => item.arms[key].diagnosis === diagnosis)));
    }

    function options(key, values, placeholder) {
      return `<select data-filter="${key}"><option value="">${placeholder}</option>${values.map(([value, name]) =>
        `<option value="${esc(value)}"${filters[key] === value ? " selected" : ""}>${esc(name)}</option>`).join("")}</select>`;
    }

    function renderBreakdowns() {
      const groups = data.categories;
      const byType = Object.entries(groups).map(([category, group]) => {
        const pair = group?.adaptive_vs_fixed;
        const size = count(group?.case_count);
        return `<tr><th scope="row">${esc(categories.get(category) || category)}${!en && categories.has(category) ? ` <small>${esc(category)}</small>` : ""}</th>
          <td>${percent(pair?.arm_success_rate)} / ${percent(pair?.baseline_success_rate)}</td>
          <td>${count(pair?.success_pairs)} / ${size}</td><td>${count(pair?.cost_pairs)} / ${size}</td>
          <td>${count(pair?.elapsed_pairs)} / ${size}</td></tr>`;
      });
      const byRoute = data.route_breakdown.filter(row => record(row) && studyArms.includes(row.arm))
        .map(row => `<tr><th scope="row">${arms[row.arm]}</th><td>${workers.get(row.worker) || "—"}</td>
          <td>${routes.get(row.requested) || "—"} → ${routes.get(row.route) || "—"}</td><td>${count(row.steps)}</td></tr>`);
      return `<details class="ev-breakdown"><summary>${t("Adaptive vs. fixed by task type", "按任务类型比较自适应和固定选模")}</summary>
        <table><thead><tr><th>${t("Task type", "任务类型")}</th><th>${t("Pass rate (adaptive / fixed)", "成功率（自适应 / 固定选模）")}</th><th>${t("Results", "结果完整")}</th><th>${t("Cost", "费用完整")}</th>
          <th>${t("Time", "耗时完整")}</th></tr></thead><tbody>${byType.join("")}</tbody></table></details>
        <details class="ev-breakdown"><summary>${t("Routing by parent and subagent", "查看主 Agent 和子 Agent 的路由记录")}</summary>
          ${byRoute.length ? `<table><thead><tr><th>${t("Strategy", "策略")}</th><th>${t("Agent", "执行者")}</th><th>${t("Requested → Actual", "请求路由 → 实际路由")}</th>
            <th>${t("Steps", "步数")}</th></tr></thead><tbody>${byRoute.join("")}</tbody></table>` : `<p>${t("No routing data.", "暂无路由记录。")}</p>`}
        </details>`;
    }

    function render() {
      const groups = baseline === "fixed_agent" ? data.paired_vs_fixed : data.paired_vs_strong;
      const other = baseline === "fixed_agent" ? "baseline" : "strong";
      const pair = groups[arm];
      const s = pair.elapsed_sensitivity;
      const both = pair.elapsed_both_success;
      const outcomes = pair.outcome_counts;
      const failedCost = key => pair.cost_pairs ? money(pair.failure_cost?.[key]?.total_usd) : "—";
      const cases = casesWithFilters();
      const expanded = [...report.querySelectorAll(".ev-method,.ev-breakdown")].map(el => el.open);
      const study = isStudy();
      report.innerHTML = `
        <div class="ev-controls">
          <span class="ev-select-label">${t("Strategy", "对照策略")}</span>
          <div role="group" aria-label="${t("Comparison strategy", "对照策略")}">${Object.keys(groups).filter(key => groupKeys().includes(key)).map(key =>
            `<button class="${key}" data-arm="${key}" aria-pressed="${arm === key}">${shortName(key)}</button>`
          ).join("")}</div>${study ? `<label>${t("Baseline", "基线")} <select class="ev-baseline" aria-label="${t("Choose a baseline", "选择对照基线")}">
            ${["fixed_agent","strong_only"].map(key => `<option value="${key}"${baseline === key ? " selected" : ""}>${arms[key]}</option>`).join("")}
          </select></label>` : `<span>${t("vs.", "对比")} <b class="strong_only">${arms.strong_only}</b></span>`}
        </div>
        <div class="ev-plots" aria-live="polite">
          ${metric(t("Success rate", "任务成功率"),pair.arm_success_rate,pair[other+"_success_rate"],pair.success_rate_delta,pair.success_pairs,percent,true)}
          ${metric(t("Cost per success", "每通过一题的费用"),pair.arm_cost_per_success_usd,pair[other+"_cost_per_success_usd"],pair.cost_per_success_reduction_rate,pair.cost_pairs,money)}
          ${metric(t("Average time", "平均耗时"),pair.arm_mean_elapsed_ms,pair[other+"_mean_elapsed_ms"],pair.mean_elapsed_reduction_rate,pair.elapsed_pairs,ms)}
        </div>
        ${study ? comparison(pair) : ""}
        <p class="ev-note">${t("Each pair compares two results for the same task and round. Costs include failed attempts. ", "只比较同一题、同一轮中两组都有结果的记录。失败的尝试也计入费用。")}${study ? t("Estimates use standard rates before cache discounts. The sample is small and repeats the same tasks.", "费用按标准单价估算，未计缓存折扣。题目少且有重复，结果仅供参考。") : t("Cost and time comparisons require complete records for both strategies.", "费用和耗时只比较两组记录都完整的题。")}</p>
        <details class="ev-method"><summary>${t("How to read the results", "如何判定成功、计算费用和比较耗时")}</summary>
          ${study ? `<p>${t(
            "With a fixed model, the parent still routes each step independently. Each subagent uses one model throughout its assignment. A pass requires the exact answer and evidence that a subagent read every required file.",
            "固定选模时，主 Agent 仍可逐步选模型，子 Agent 在一次委派中只用一个模型。答案正确且子 Agent 读完指定文件，才算成功。"
          )}</p>` : ""}
          <p>${en
            ? `Both passed in ${count(outcomes?.both_success)} pairs and both failed in ${count(outcomes?.both_failed)}. ${arms[arm]} won ${count(outcomes?.arm_only_success)} and the baseline won ${count(outcomes?.[other+"_only_success"])}.`
            : `两组都成功 ${count(outcomes?.both_success)} 次，都失败 ${count(outcomes?.both_failed)} 次。${arms[arm]}组单独成功 ${count(outcomes?.arm_only_success)} 次，基线组单独成功 ${count(outcomes?.[other+"_only_success"])} 次。`}</p>
          <p>${t("Cost and time each use pairs with complete data for that metric. A dash means the value is unavailable.", "费用和耗时分别统计，只比较两组都有完整记录的配对。缺失值用「—」表示。")}</p>
          <p>${en
            ? `Cost per success is total cost divided by the number of passes. Failed runs cost ${failedCost("arm")} for ${arms[arm]} and ${failedCost(other)} for ${arms[baseline]}.`
            : `每通过一题的费用按该组总费用除以通过次数计算。其中，${arms[arm]}组失败时共花费 ${failedCost("arm")}，${arms[baseline]}组失败时共花费 ${failedCost(other)}。`}</p>
          <p>${en
            ? `For the ${count(both?.elapsed_pairs)} timed pairs where both passed, the average time reduction vs. baseline was ${percent(both?.mean_elapsed_reduction_rate)}. Negative values mean slower runs.`
            : `只看两组都成功且计时完整的 ${count(both?.elapsed_pairs)} 对，${arms[arm]}组相对基线的平均耗时降幅为 ${percent(both?.mean_elapsed_reduction_rate)}。负值表示更慢。`}</p>
          <p>${!s ? t("At least two timed pairs are needed to check the effect of a slow trial.", "需要至少两对完整的计时记录，才能分析单次耗时对结果的影响。") : en
            ? `Excluding the slowest pair (${label(s.slowest_case_id)}), the average time reduction was ${percent(s.mean_elapsed_reduction_without_slowest_rate)}. Removing one pair at a time gave a range of ${percent(s.leave_one_out_min_reduction_rate)} to ${percent(s.leave_one_out_max_reduction_rate)}.`
            : `去掉最慢的一对「${label(s.slowest_case_id)}」，平均耗时降幅为 ${percent(s.mean_elapsed_reduction_without_slowest_rate)}。轮流去掉一对再算，降幅在 ${percent(s.leave_one_out_min_reduction_rate)} 到 ${percent(s.leave_one_out_max_reduction_rate)} 之间。`}</p>
        </details>
        ${study ? `${renderBreakdowns()}<div class="ev-filters">
          <label>${t("Outcome", "同题胜负")} ${options("outcome",[["paired",t("Matched pairs", "两组都有结果")],...outcomeLabels()],t("All pairs", "全部配对"))}</label>
          <label>${t("Task type", "任务类型")} ${options("category",Object.keys(data.categories).map(key => [key,categories.get(key) || key]),t("All types", "全部类型"))}</label>
          <label>${t("Result", "评测结果")} ${options("diagnosis",[...diagnoses],t("All results", "全部结果"))}</label>
          <label>${t("Strategy", "查看哪组")} ${options("strategy",studyArms.map(key => [key,arms[key]]),t("All strategies", "全部策略"))}</label>
          <p role="status">${en ? `Showing ${cases.length} of ${data.case_count} ${data.case_count === 1 ? "pair" : "pairs"}` : `共 ${data.case_count} 对，符合条件的有 ${cases.length} 对`}</p>
          <button data-reset ${Object.values(filters).some(Boolean) ? "" : "hidden"}>${t("Clear filters", "清除筛选")}</button></div>` : ""}
        <div class="ev-cases${study ? " ev-four" : ""}"><div class="ev-caption"><h3>${t("Task results", "逐题查看")}</h3>${groupKeys().map(k => `<span class="${k}">${shortName(k)}</span>`).join("")}</div>
          ${cases.length ? cases.slice(0,limit).map(row).join("") : `<p class="ev-note">${t("No tasks match these filters.", "没有符合筛选条件的题目。")}</p>`}
        </div>${limit < cases.length ? `<button class="btn ev-more">${t("Show more tasks", "显示更多题目")}</button>` : ""}`;
      report.querySelectorAll(".ev-method,.ev-breakdown").forEach((el,i) => { el.open = Boolean(expanded[i]); });
      const grid = find(".ev-map-grid");
      if (grid) {
        const hint = document.createElement("span");
        hint.className = "ev-pair-hint";
        const preview = button => {
          hint.textContent = (button || grid.querySelector(":focus") || grid).getAttribute("aria-label");
        };
        find(".ev-outcomes h3").after(hint);
        preview();
        grid.onpointerover = e => preview(e.target.closest("button"));
        grid.onpointerleave = () => preview();
        grid.addEventListener("focusin", event => preview(event.target));
        grid.addEventListener("focusout", () => preview(grid));
        grid.onkeydown = event => {
          const buttons = [...grid.children];
          const index = buttons.indexOf(event.target);
          const rowSize = getComputedStyle(grid).gridTemplateColumns.split(" ").length;
          const next = {ArrowLeft:index-1,ArrowRight:index+1,ArrowUp:index-rowSize,
            ArrowDown:index+rowSize,Home:0,End:buttons.length-1}[event.key];
          if (!Number.isInteger(next) || index < 0) return;
          event.preventDefault();
          if (!buttons[next]) return;
          buttons[index].tabIndex = -1;
          buttons[next].tabIndex = 0;
          buttons[next].focus();
        };
      }
    }

    async function load(file, version) {
      if (pending) return;
      const recorded = recordings[version];
      pending = true;
      alert.textContent = "";
      const previous = info.textContent;
      info.textContent = recorded ? t("Loading recorded results…", "正在读取实测结果…") : file ? t("Reading file…", "正在读取本机文件…") : t("Running 15 offline trials…", "正在运行 15 次离线评测…");
      const buttons = [action("recorded"),action("run"),action("import"),action("export"),...versionButtons];
      buttons.forEach(button => button.disabled = true);
      try {
        if (file?.size > 8 * 1024 * 1024) throw new Error(t("Choose a JSON report up to 8 MiB.", "请选择不超过 8 MiB 的 JSON 报告。"));
        const text = file ? await readReport(file) : null;
        const next = recorded ? await api(recorded.file) : file ? JSON.parse(text) : await api("/api/lab/offline",{
          method:"POST",headers:{"Content-Type":"application/json"},body:"{}"
        });
        const verification = file && next?.suite === adaptiveSuite;
        if (!(verification ? validAdaptive(next) : validate(next))) throw new Error(t("Unrecognized report. Choose a JSON report from adaptive checks, delegation, compare, or lab.", "无法识别这份报告。请选择按需复验、委派评测、compare 或 lab 导出的 JSON 报告。"));
        if (recorded && (next.schema !== studySchema || next.scope !== "live" ||
            next.source !== "openai_chat_completions" || next.study.suite !== "delegated-readonly-" + version ||
            next.study.models?.weak !== "gpt-4.1-mini-2025-04-14" || next.study.models?.strong !== "gpt-4.1-2025-04-14")) {
          throw new Error(t("The models or tasks don’t match this study.", "内置报告与历史实测的模型或题库不符。"));
        }
        data = next;
        raw = text ?? JSON.stringify(data,null,2);
        arm = "adaptive";
        baseline = isStudy() ? "fixed_agent" : "strong_only";
        Object.assign(filters,clearFilters());
        limit = 20;
        report.replaceChildren();
        if (verification) report.innerHTML = verificationReport(data);
        else render();
        scroller.scrollTop = 0;
        dialog.dataset.source = recorded ? "recorded" : file ? "import" : "run";
        versions.hidden = !recorded;
        versionButtons.forEach(button => button.setAttribute("aria-pressed",String(button.dataset.version === version)));
        action("export").hidden = false;
        const demo = data.scope === "demo" || ["scripted_local_fixtures","injected_completions"].includes(data.source);
        const origin = file ? t("Imported file (unverified) · ", "本地导入（未核验） · ") + file.name : t("Local run · Offline demo", "本机运行 · 离线脚本");
        if (verification) {
          const source = data.source === "scripted"
            ? t("Offline simulation. Replies, usage, prices and approvals are scripted.", "离线模拟。模型回复、用量、单价和确认操作由脚本模拟。")
            : t("Live results as reported in this file. Cost estimates use token receipts. Timing includes approval waits.", "文件标为真实模型实测。费用按用量回执估算，耗时含等待确认的时间。");
          info.textContent = origin + " · " + source;
          return;
        }
        const size = isStudy()
          ? en
            ? `${count(data.study.fixtures)} ${data.study.fixtures === 1 ? "task" : "tasks"} × ${count(data.study.rounds)} ${data.study.rounds === 1 ? "round" : "rounds"} · ${data.case_count} ${data.case_count === 1 ? "pair" : "pairs"}`
            : `${count(data.study.fixtures)} 道题 × ${count(data.study.rounds)} 轮 · 共 ${data.case_count} 对`
          : `${data.case_count} ${t(data.case_count === 1 ? "task" : "tasks", "题")}`;
        const source = data.source === "openai_chat_completions" ? "OpenAI Chat Completions"
          : typeof data.source === "string" ? data.source : t("Unknown", "未知");
        const total = isStudy() ? `${count(data.study.recorded_trials)} / ${count(data.study.expected_trials)}` : "";
        const coverage = en ? `${total} trials recorded` : `已记录 ${total} 次评测`;
        if (recorded) {
          info.textContent = en
            ? `Recorded study · Dec 15, 2026 · OpenAI GPT-4.1 mini and GPT-4.1 · Read-only tasks ${version}\n${recorded.rule} Both versions allow up to 12 model calls per trial.\n${size} · ${coverage}`
            : `历史实测 · 2026-12-15 · OpenAI GPT-4.1 mini 与 GPT-4.1 · 只读任务 ${version}\n${recorded.rule}两版均规定每次答题最多调用模型 12 次。\n${size} · ${coverage}`;
        } else {
          const note = demo
            ? t("Demo data. Costs are simulated and timing reflects local execution.", "演示数据，费用为模拟值，耗时为本机运行时间。")
            : t("Results come from the file. No models were called.", "结果来自文件，本页未调用模型。");
          info.textContent = [origin, size, note].join(" · ");
          if (isStudy()) {
            info.textContent += ` ${source} · ${data.study.suite || t("Unknown suite", "未知题库")} · ${coverage}${t(".","。")}`;
          }
        }
        if (isStudy() && typeof data.study.stop_reason === "string") {
          const reasons = new Map([
            ["budget_exhausted",t("The study stopped at its budget limit.", "已达到研究预算上限，评测停止。")],
            ["transport_error",t("Couldn’t connect to the model provider (transport_error).", "无法连接模型服务（transport_error）。")],
            ["invalid_receipt",t("The provider returned invalid usage data (invalid_receipt).", "模型服务返回的用量记录无效（invalid_receipt）。")]
          ]);
          info.textContent += " " + (reasons.get(data.study.stop_reason)
            || t("Study stopped (","运行中止，原因 ") + data.study.stop_reason + t(").","。"));
        }
      } catch (err) {
        info.textContent = previous;
        alert.textContent = recorded ? t(`Couldn’t load “${recorded.label}”. Try again later.`, `未能加载「${recorded.label}」实测记录，请稍后重试。`)
          : err instanceof SyntaxError ? t("The file contains invalid JSON.", "JSON 格式有误，请检查文件。")
          : file ? window.SpecI18n.systemText(err.message) : t("Couldn’t run the offline demo. Try again.", err.message);
      } finally {
        pending = false;
        buttons.forEach(button => button.disabled = false);
      }
    }

    action("close").onclick = () => dialog.close();
    scroller.onscroll = () => {action("top").hidden = scroller.scrollTop < 220;};
    action("top").onclick = () => {
      scroller.scrollTop = 0;
      action(dialog.dataset.source || "recorded").focus({preventScroll:true});
    };
    action("recorded").onclick = () => load(null,"v2");
    for (const button of versionButtons) {
      button.onclick = async () => {
        if (button.getAttribute("aria-pressed") === "true") {
          alert.textContent = "";
          return;
        }
        await load(null,button.dataset.version);
        if (dialog.open) button.focus({preventScroll:true});
      };
    }
    action("run").onclick = () => load();
    action("import").onclick = () => input.click();
    input.onchange = () => {
      const file = input.files[0];
      input.value = "";
      if (file) load(file);
    };
    action("export").onclick = () => {
      if (!raw || pending) return;
      const link = document.createElement("a");
      link.href = URL.createObjectURL(new Blob([raw],{type:"application/json"}));
      link.download = "specharness-evaluation.json";
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    };
    report.addEventListener("toggle", event => {
      const item = event.target;
      if (!item.open || !item.matches(".ev-four details") || !matchMedia("(max-width:540px)").matches) return;
      const viewport = scroller.getBoundingClientRect();
      const top = item.getBoundingClientRect().top - viewport.top;
      const offset = find(".ev-caption").offsetHeight + 4;
      if (top > offset + 20 || top < offset) scroller.scrollTop += top - offset;
    },true);
    report.onclick = event => {
      const button = event.target.closest("button");
      if (button?.dataset.arm) {
        arm = button.dataset.arm;
        filters.outcome = "";
        render();
        find('.ev-controls [aria-pressed="true"]').focus({preventScroll:true});
      } else if (button?.hasAttribute("data-pair")) {
        const index = Number(button.dataset.pair);
        Object.assign(filters,clearFilters());
        limit = Math.max(limit,index + 1);
        render();
        const target = report.querySelectorAll(".ev-cases details")[index];
        target.open = true;
        target.querySelector("summary").focus({preventScroll:true});
        target.scrollIntoView({block:"start"});
      } else if (button?.matches("[data-outcome],[data-evidence],[data-reset]")) {
        Object.assign(filters,clearFilters());
        if (button.hasAttribute("data-evidence")) {
          Object.assign(filters,{outcome:"paired",diagnosis:"incomplete_evidence",strategy:arm});
        } else if (button.dataset.outcome) filters.outcome = button.dataset.outcome;
        limit = 20;
        render();
        find("[data-filter=outcome]").focus({preventScroll:true});
        find(".ev-filters").scrollIntoView({block:"start"});
      } else if (button?.classList.contains("ev-more")) {
        const cases = casesWithFilters();
        find(".ev-cases").insertAdjacentHTML("beforeend", cases.slice(limit,limit+20).map(row).join(""));
        limit += 20;
        if (limit >= cases.length) button.remove();
      }
    };
    report.onchange = event => {
      const target = event.target;
      if (target.classList.contains("ev-baseline")) {
        baseline = target.value;
        filters.outcome = "";
        if (arm === baseline) arm = "adaptive";
        render();
        find(".ev-baseline").focus({preventScroll:true});
      } else if (Object.hasOwn(filters,target.dataset.filter)) {
        const key = target.dataset.filter;
        filters[key] = target.value;
        limit = 20;
        render();
        find('[data-filter="'+key+'"]').focus({preventScroll:true});
      }
    };
    return dialog;
  }

  let panel;
  window.SpecEvaluation = Object.freeze({open(helpers) {
    panel ??= create(helpers);
    if (!panel.open) panel.showModal();
  }});
})();
