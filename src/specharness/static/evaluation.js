// A local viewer for study, compare, and lab reports.
(() => {
  "use strict";
  const arms = {weak_only:"仅小模型", adaptive:"自适应", strong_only:"仅大模型", fixed_agent:"子 Agent 固定选模"};
  const legacyArms = ["weak_only","adaptive","strong_only"];
  const studyArms = ["fixed_agent","adaptive","strong_only","weak_only"];
  const studySchema = "specharness.study-report.v1";
  const recordings = {
    v2: {file:"/static/delegated-study.json", label:"六步版", rule:"每次委派最多 6 步，含总结"},
    v3: {file:"/static/delegated-study-v3.json", label:"允许收尾", rule:"每次委派最多 6 步取证，另可用 1 步无工具总结"}
  };
  const shortName = key => key === "fixed_agent" ? "固定选模" : arms[key];
  const categories = new Map([
    ["lookup","查找"],["aggregation","汇总"],["policy","规则"],
    ["state","状态"],["dependencies","依赖"],["selection","选择"]
  ]);
  const fixtures = new Map([
    ["catalog-lookup","商品编号"],["inventory-sum","可用库存"],["release-precedence","发布规则"],
    ["translation-key","翻译键值"],["pack-adjustment","包装与退货"],["window-boundary","时区边界"],
    ["event-replay","事件回放"],["toggle-trace","开关状态"],["build-dependencies","构建依赖"],
    ["rename-chain","别名追踪"],["stable-rank","并列排序"],["compatible-pair","组合选择"]
  ]);
  const diagnoses = new Map([
    ["passed","成功"],["missing_trial","缺少试次记录"],["budget_exhausted","研究预算中止"],
    ["route_mismatch","记录与组别路由不符"],["invalid_reply","回复格式无效"],
    ["answer_mismatch","答案不匹配"],["incomplete_evidence","委派证据不完整"],
    ["call_limit","单试次调用耗尽"],["service_failure","模型服务调用报错"],["turn_error","会话执行错误"]
  ]);
  const examples = new Map([
    ["read-only","只读查询"], ["review-accept","原样接受"], ["argument-repair","参数修复"],
    ["review-handoff","审核后接手"], ["failure-escalation","连续失败升级"]
  ]);
  const routes = new Map([["weak","小模型"], ["review","审核"], ["strong","大模型"], ["auto","自动"]]);
  const workers = new Map([["parent","主代理"], ["delegate","子代理"]]);
  const callStatuses = new Map([["ok","完成"], ["invalid","无效"], ["error","报错"]]);
  const finite = Number.isFinite;
  const nonnegative = n => finite(n) && n >= 0;
  const record = v => v !== null && typeof v === "object" && !Array.isArray(v);
  const count = n => Number.isSafeInteger(n) && n >= 0 ? String(n) : "—";
  const percent = n => finite(n) && finite(n * 100) ? (n * 100).toFixed(1) + "%" : "—";
  const money = n => nonnegative(n) ? "$" + (n && n < 1e-5 ? n.toPrecision(3) : n.toFixed(n < .01 ? 6 : 4)) : "—";
  const ms = n => nonnegative(n) ? n < 1000 ? n.toFixed(2) + " ms" : (n / 1000).toFixed(2) + " s" : "—";

  async function readReport(file) {
    const bytes = new Uint8Array(await file.arrayBuffer());
    // Windows PowerShell 5.1 redirects native command output as UTF-16LE with a BOM.
    const encoding = bytes[0] === 255 && bytes[1] === 254 ? "utf-16le"
      : bytes[0] === 254 && bytes[1] === 255 ? "utf-16be" : "utf-8";
    try {
      return new TextDecoder(encoding,{fatal:true}).decode(bytes);
    } catch {
      throw new Error("无法读取文件编码。请使用 UTF-8 或带 BOM 的 UTF-16。");
    }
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
      <header><h2 id="ev-title">${icon("grid")} 配对评测</h2>
        <button type="button" data-ev="top" hidden>回到概览 ↑</button>
        <button type="button" class="icon-btn" data-ev="close" aria-label="关闭配对评测">${icon("x")}</button>
      </header>
      <div class="ev-scroll">
        <div class="ev-toolbar">
          <button type="button" class="btn primary" data-ev="recorded" autofocus>${icon("clock")} 查看实测结果</button>
          <button type="button" class="btn" data-ev="run">${icon("play")} 运行离线评测</button>
          <button type="button" class="btn" data-ev="import">导入 JSON</button>
          <button type="button" class="btn" data-ev="export" hidden>导出 JSON</button>
          <input type="file" accept=".json,application/json" hidden aria-label="选择评测报告">
        </div>
        <div class="ev-versions" role="group" aria-label="实测版本" hidden>
          <span>实测版本</span>
          ${Object.entries(recordings).map(([key,value]) =>
            `<button type="button" data-version="${key}" aria-pressed="false">${value.label}</button>`).join("")}
        </div>
        <p class="ev-info" role="status"></p>
        <p class="ev-alert" role="alert"></p>
        <section class="ev-report">
          <div class="ev-landing">
            <div><small>历史实测 · 2026-12-15 · 子代理最多 6 步</small>
              <h3>同一批只读任务，逐步路由和固定选模表现如何？</h3>
              <p>用 GPT-4.1 mini 和 GPT-4.1 跑了 12 道题，每题重复 2 轮。查看 4 种策略的成功率、费用和耗时，逐题核对失败原因。</p>
            </div>
            <div class="ev-matrix" aria-label="每种策略对应六类只读任务">
              ${studyArms.map(key => `<div class="${key}"><span>${shortName(key)}</span>${"<i></i>".repeat(6)}</div>`).join("")}
              <p>每组覆盖查找、汇总、规则、状态、依赖与选择</p>
            </div>
          </div>
          <p class="ev-note">离线评测会在本机运行 5 道脚本题，演示三种路由策略的行为。也可导入自己的配对报告。</p>
        </section>
      </div>
      <div class="ev-foot">${icon("shield")} 查看实测和运行离线评测均不调用模型。导入文件仅在本页解析。</div>`;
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
      let change = "无法比较";
      if (available && difference === 0) change = "持平";
      else if (available) {
        const sign = difference > 0;
        change = success
          ? (sign ? "+" : "−") + (Math.abs(difference) * 100).toFixed(1) + " 个百分点"
          : (sign ? "减少 " : "增加 ") + percent(Math.abs(difference));
      }
      const maximum = success ? 1 : Math.max(left || 0, right || 0);
      const bar = (key,value) => {
        const width = pairs && maximum && nonnegative(value) ? 100 * (value / maximum) : 0;
        const total = success && pairs && finite(value) ? `<small>${Math.round(value * pairs)}/${pairs}</small>` : "";
        return `<div class="ev-bar ${key}"><span>${arms[key]}</span><b>${total}${pairs ? format(value) : "—"}</b>
          <div aria-hidden="true"><i style="width:${width}%"></i></div></div>`;
      };
      return `<article><div class="ev-eyebrow"><h3>${title}</h3>
        <small class="${pairs < data.case_count ? "ev-gap" : ""}">${pairs} / ${data.case_count} 对</small></div>
        <strong>${change}</strong>${bar(arm,left)}${bar(baseline,right)}</article>`;
    }

    function row(item) {
      const cell = key => {
        const entry = item.arms[key];
        const status = entry.diagnosis === "missing_trial" ? "缺记录" : entry.issue ? "已排除" : entry.status === "success" ? "成功"
          : entry.status === "failed" ? "失败" : "未结项";
        const failure = entry.diagnosis === "incomplete_evidence" ? "证据不全"
          : entry.diagnosis === "answer_mismatch" ? "答案有误" : status;
        return `<span class="${key}" data-result="${status}"><i></i>${failure}</span>`;
      };
      const detail = key => {
        const entry = item.arms[key];
        const full = isStudy() ? entry.pricing_complete : entry.priced_steps === entry.steps && entry.steps > 0;
        const steps = data.trajectories?.[item.id]?.[key]?.steps;
        const path = Array.isArray(steps) ? steps.map(s => routes.get(s?.route) || "—").join(" → ") : "";
        const detail = typeof entry.issue === "string" ? esc(entry.issue)
          : `${count(entry.steps)} 步 · ${full ? money(entry.known_cost_usd) : "缺少完整计价"} · ${ms(entry.elapsed_ms)}`;
        if (isStudy()) {
          const evidence = entry.diagnosis === "missing_trial" ? "" : ` · ${entry.delegate_evidence
            ? (entry.issue ? "记录声称委派证据齐全" : "委派证据齐全") : "缺少完整委派证据"}`;
          const receipts = Array.isArray(steps) ? steps.map(s => {
            const calls = Array.isArray(s?.calls) ? s.calls.map(c =>
              `${routes.get(c?.role) || "—"} ${callStatuses.get(c?.status) || "—"}`).join("、") : "";
            return `<li>${workers.get(s?.worker) || "—"} · 请求${routes.get(s?.requested_route) || "—"} → 实际${routes.get(s?.route) || "—"}${calls ? " · " + calls : ""}</li>`;
          }).join("") : "";
          const answer = entry.issue || entry.answer_valid !== true ? "" : entry.exact_answer ? " · 答案正确" : " · 答案不匹配";
          return `<div class="${key}"><b>${arms[key]}</b><span>${diagnoses.get(entry.diagnosis)}${entry.diagnosis === "incomplete_evidence" ? answer : evidence}</span><span>${detail}</span>
            ${receipts ? '<ul class="ev-receipts">' + receipts + '</ul>' : ""}</div>`;
        }
        return `<div class="${key}"><b>${arms[key]}</b><span>${detail}</span><span>${path}</span></div>`;
      };
      const name = ["delegated-readonly-v2","delegated-readonly-v3"].includes(data.study?.suite) && fixtures.get(item.fixture_id);
      const title = isStudy() ? `<span class="ev-case-title">${name ? `${name} · 第 ${count(item.round)} 轮` : label(item.id)}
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
      const only = key => "仅" + shortName(key).replace(/^仅/,"") + "成功";
      return [["arm",only(arm)],["baseline",only(baseline)],["both","双方均成功"],["neither","双方均失败"]];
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
        <div><h3>同题胜负 <small>${pair.success_pairs} 对</small></h3>
          ${missing ? `<button data-evidence>${shortName(arm)}委派证据不全 · 查看 ${missing} 次 ${icon("right")}</button>` : ""}
        </div>
        <div class="ev-split" aria-hidden="true">${label.map(([key]) =>
          `<i class="${tone(key)}" style="flex:${tally[key]}"></i>`).join("")}</div>
        <div class="ev-choices" role="group" aria-label="按同题胜负筛选">
          ${label.map(([key,title]) => `<button data-outcome="${key}" class="${tone(key)}" ${tally[key] ? "" : "disabled"}>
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
        return `<tr><th scope="row">${esc(categories.get(category) || category)}${categories.has(category) ? ` <small>${esc(category)}</small>` : ""}</th>
          <td>${percent(pair?.arm_success_rate)} / ${percent(pair?.baseline_success_rate)}</td>
          <td>${count(pair?.success_pairs)} / ${size}</td><td>${count(pair?.cost_pairs)} / ${size}</td>
          <td>${count(pair?.elapsed_pairs)} / ${size}</td></tr>`;
      });
      const byRoute = data.route_breakdown.filter(row => record(row) && studyArms.includes(row.arm))
        .map(row => `<tr><th scope="row">${arms[row.arm]}</th><td>${workers.get(row.worker) || "—"}</td>
          <td>${routes.get(row.requested) || "—"} → ${routes.get(row.route) || "—"}</td><td>${count(row.steps)}</td></tr>`);
      return `<details class="ev-breakdown"><summary>按任务类型查看自适应与固定选模的结果</summary>
        <table><thead><tr><th>类型</th><th>成功率（自适应 / 固定选模）</th><th>结果配对</th><th>计价配对</th>
          <th>计时配对</th></tr></thead><tbody>${byType.join("")}</tbody></table></details>
        <details class="ev-breakdown"><summary>按执行者查看请求与实际路由</summary>
          ${byRoute.length ? `<table><thead><tr><th>策略</th><th>执行者</th><th>请求 → 实际</th>
            <th>步骤</th></tr></thead><tbody>${byRoute.join("")}</tbody></table>` : '<p>没有可用步骤。</p>'}
        </details>`;
    }

    function render() {
      const groups = baseline === "fixed_agent" ? data.paired_vs_fixed : data.paired_vs_strong;
      const other = baseline === "fixed_agent" ? "baseline" : "strong";
      const pair = groups[arm];
      const s = pair.elapsed_sensitivity;
      const both = pair.elapsed_both_success;
      const outcomes = pair.outcome_counts;
      const cases = casesWithFilters();
      const expanded = [...report.querySelectorAll(".ev-method,.ev-breakdown")].map(el => el.open);
      const study = isStudy();
      report.innerHTML = `
        <div class="ev-controls">
          <div role="group" aria-label="对照策略">${Object.keys(groups).filter(key => groupKeys().includes(key)).map(key =>
            `<button class="${key}" data-arm="${key}" aria-pressed="${arm === key}">${shortName(key)}</button>`
          ).join("")}</div>${study ? `<label>基线 <select class="ev-baseline" aria-label="选择对照基线">
            ${["fixed_agent","strong_only"].map(key => `<option value="${key}"${baseline === key ? " selected" : ""}>${arms[key]}</option>`).join("")}
          </select></label>` : '<span>对比 <b class="strong_only">仅大模型</b></span>'}
        </div>
        <div class="ev-plots">
          ${metric("任务成功率",pair.arm_success_rate,pair[other+"_success_rate"],pair.success_rate_delta,pair.success_pairs,percent,true)}
          ${metric("每成功一题费用",pair.arm_cost_per_success_usd,pair[other+"_cost_per_success_usd"],pair.cost_per_success_reduction_rate,pair.cost_pairs,money)}
          ${metric("平均耗时",pair.arm_mean_elapsed_ms,pair[other+"_mean_elapsed_ms"],pair.mean_elapsed_reduction_rate,pair.elapsed_pairs,ms)}
        </div>
        ${study ? comparison(pair) : ""}
        <p class="ev-note">成功率只计双方已结项的配对。每成功一题费用含失败开销。${study ? "费用按标准单价估算，未计缓存折扣。小样本和重复轮次仅供诊断。" : "费用和耗时需双方记录完整。缺失值显示为 —。"}</p>
        <details class="ev-method"><summary>结果差异、失败费用与耗时敏感性</summary>
          ${study ? '<p>固定选模组的主代理仍逐步路由，子代理在一次委派内始终使用同一个模型。成功要求答案正确且子代理提供完整的文件读取证据。费用和耗时分别要求双方记录完整，缺失值显示为 —。</p>' : ""}
          <p>均成功 ${count(outcomes?.both_success)} 题，均失败 ${count(outcomes?.both_failed)} 题。仅${arms[arm].replace("仅","")}成功 ${count(outcomes?.arm_only_success)} 题，只有基线成功 ${count(outcomes?.[other+"_only_success"])} 题。</p>
          <p>完整计价题中，${arms[arm]}失败开销 ${pair.cost_pairs ? money(pair.failure_cost?.arm?.total_usd) : "—"}，${arms[baseline]}失败开销 ${pair.cost_pairs ? money(pair.failure_cost?.[other]?.total_usd) : "—"}。</p>
          <p>双方均成功且计时完整的 ${count(both?.elapsed_pairs)} 对题中，平均耗时降幅为 ${percent(both?.mean_elapsed_reduction_rate)}。</p>
          <p>${s ? `去掉最慢的「${label(s.slowest_case_id)}」后，平均耗时降幅为 ${percent(s.mean_elapsed_reduction_without_slowest_rate)}。每次去掉任一题，降幅范围为 ${percent(s.leave_one_out_min_reduction_rate)} 至 ${percent(s.leave_one_out_max_reduction_rate)}。负值表示耗时增加。`
            : "耗时敏感性数据缺失，或有效计时少于两对。"}</p>
        </details>
        ${study ? `${renderBreakdowns()}<div class="ev-filters">
          <label>同题胜负 ${options("outcome",[["paired","已结项配对"],...outcomeLabels()],"全部配对")}</label>
          <label>任务类型 ${options("category",Object.keys(data.categories).map(key => [key,categories.get(key) || key]),"全部类型")}</label>
          <label>诊断 ${options("diagnosis",[...diagnoses],"全部结果")}</label>
          <label>诊断策略 ${options("strategy",studyArms.map(key => [key,arms[key]]),"全部策略")}</label>
          <p role="status">显示 ${cases.length} / ${data.case_count} 个配对试次</p>
          <button data-reset ${Object.values(filters).some(Boolean) ? "" : "hidden"}>清除筛选</button></div>` : ""}
        <div class="ev-cases${study ? " ev-four" : ""}"><div class="ev-caption"><h3>逐题查看</h3>${groupKeys().map(k => `<span class="${k}">${shortName(k)}</span>`).join("")}</div>
          ${cases.length ? cases.slice(0,limit).map(row).join("") : '<p class="ev-note">没有符合筛选条件的题目。</p>'}
        </div>${limit < cases.length ? '<button class="btn ev-more">显示更多题目</button>' : ""}`;
      report.querySelectorAll(".ev-method,.ev-breakdown").forEach((el,i) => { el.open = Boolean(expanded[i]); });
    }

    async function load(file, version) {
      if (pending) return;
      const recorded = recordings[version];
      pending = true;
      alert.textContent = "";
      const previous = info.textContent;
      info.textContent = recorded ? "正在读取历史实测记录…" : file ? "正在本机读取…" : "正在运行 15 个离线试次…";
      const buttons = [action("recorded"),action("run"),action("import"),action("export"),...versionButtons];
      buttons.forEach(button => button.disabled = true);
      try {
        if (file?.size > 8 * 1024 * 1024) throw new Error("请选择不超过 8 MiB 的 JSON 报告。");
        const text = file ? await readReport(file) : null;
        const next = recorded ? await api(recorded.file) : file ? JSON.parse(text) : await api("/api/lab/offline",{
          method:"POST",headers:{"Content-Type":"application/json"},body:"{}"
        });
        if (!validate(next)) throw new Error("无法识别配对报告。请选择委派研究、compare 或 lab 的 JSON 输出。");
        if (recorded && (next.schema !== studySchema || next.scope !== "live" ||
            next.source !== "openai_chat_completions" || next.study.suite !== "delegated-readonly-" + version ||
            next.study.models?.weak !== "gpt-4.1-mini-2025-04-14" || next.study.models?.strong !== "gpt-4.1-2025-04-14")) {
          throw new Error("内置报告与历史实测的模型或题库不符。");
        }
        data = next;
        raw = text ?? JSON.stringify(data,null,2);
        arm = "adaptive";
        baseline = isStudy() ? "fixed_agent" : "strong_only";
        Object.assign(filters,clearFilters());
        limit = 20;
        report.replaceChildren();
        render();
        scroller.scrollTop = 0;
        dialog.dataset.source = recorded ? "recorded" : file ? "import" : "run";
        versions.hidden = !recorded;
        versionButtons.forEach(button => button.setAttribute("aria-pressed",String(button.dataset.version === version)));
        action("export").hidden = false;
        const demo = data.scope === "demo" || ["scripted_local_fixtures","injected_completions"].includes(data.source);
        const origin = file ? "本地导入（未核验） · " + file.name : "本机运行 · 离线脚本";
        const size = isStudy()
          ? `${count(data.study.fixtures)} 道题 × ${count(data.study.rounds)} 轮 · ${data.case_count} 个配对试次`
          : `${data.case_count} 题`;
        const source = data.source === "openai_chat_completions" ? "OpenAI Chat Completions"
          : typeof data.source === "string" ? data.source : "未知";
        info.textContent = recorded
          ? `历史实测 · 2026-12-15 · OpenAI GPT-4.1 mini 与 GPT-4.1 · 只读任务 ${version} · ${recorded.rule} · 两版每试次均最多调用 12 次。\n${size} · 收录 ${count(data.study.recorded_trials)} / ${count(data.study.expected_trials)} 个试次`
          : origin + " · " + size + " · " +
          (demo ? "演示数据，模拟费用及本机耗时仅供参考。" : "结果来自文件，未在此页面运行模型。") +
          (isStudy() ? ` 数据源 ${source} · ${data.study.suite || "未知题库"} ·
            收录 ${count(data.study.recorded_trials)} / ${count(data.study.expected_trials)} 个试次。` : "");
        if (isStudy() && typeof data.study.stop_reason === "string") {
          const reasons = new Map([
            ["budget_exhausted","运行达到研究预算上限。"],
            ["transport_error","模型服务连接失败（transport_error）。"],
            ["invalid_receipt","模型服务返回的收据不可用（invalid_receipt）。"]
          ]);
          info.textContent += " " + (reasons.get(data.study.stop_reason)
            || "运行中止，原因 " + data.study.stop_reason + "。");
        }
      } catch (err) {
        info.textContent = previous;
        alert.textContent = recorded ? `未能加载「${recorded.label}」实测记录，请稍后重试。`
          : err instanceof SyntaxError ? "JSON 格式有误，请检查文件。" : err.message;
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
