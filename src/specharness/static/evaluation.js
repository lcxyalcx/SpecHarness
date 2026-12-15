// A read-only viewer for compare/lab reports. Importing never posts the file.
(() => {
  "use strict";
  const arms = {weak_only:"仅小模型", adaptive:"自适应", strong_only:"仅大模型"};
  const examples = new Map([
    ["read-only","只读查询"], ["review-accept","原样接受"], ["argument-repair","参数修复"],
    ["review-handoff","审核后接手"], ["failure-escalation","连续失败升级"]
  ]);
  const routes = new Map([["weak","小模型"], ["review","审核"], ["strong","大模型"]]);
  const finite = Number.isFinite;
  const nonnegative = n => finite(n) && n >= 0;
  const record = v => v !== null && typeof v === "object" && !Array.isArray(v);
  const count = n => Number.isSafeInteger(n) && n >= 0 ? String(n) : "—";
  const percent = n => finite(n) && finite(n * 100) ? (n * 100).toFixed(1) + "%" : "—";
  const money = n => nonnegative(n) ? "$" + (n && n < 1e-5 ? n.toPrecision(3) : n.toFixed(n < .01 ? 6 : 4)) : "—";
  const ms = n => nonnegative(n) ? n < 1000 ? n.toFixed(2) + " ms" : (n / 1000).toFixed(2) + " s" : "—";
  const groupKeys = Object.keys(arms);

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
    const validCount = n => Number.isSafeInteger(n) && n >= 0 && n <= size;
    const validPair = p => record(p) && validCount(p.success_pairs)
      && [p.cost_pairs, p.elapsed_pairs].every(n => validCount(n) && n <= p.success_pairs)
      && [p.arm_success_rate,p.strong_success_rate].every(n => n == null || (nonnegative(n) && n <= 1))
      && [p.arm_cost_per_success_usd,p.strong_cost_per_success_usd,p.arm_mean_elapsed_ms,p.strong_mean_elapsed_ms]
        .every(n => n == null || nonnegative(n));
    const ids = new Set();
    if (!Array.isArray(data?.cases) || !size || size !== data.cases.length || !record(data.groups)
        || !["demo","live"].includes(data.scope)
        || !["adaptive","weak_only"].every(key => validPair(data.paired_vs_strong?.[key]))
        || !groupKeys.every(key => record(data.groups[key]))) return false;
    for (const item of data.cases) {
      if (typeof item?.id !== "string" || !item.id.trim() || ids.has(item.id)) return false;
      for (const key of groupKeys) {
        const entry = item.arms?.[key];
        if (!record(entry)) return false;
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
        <button type="button" class="icon-btn" data-ev="close" aria-label="关闭配对评测">${icon("x")}</button>
      </header>
      <div class="ev-scroll">
        <div class="ev-toolbar">
          <button type="button" class="btn primary" data-ev="run" autofocus>${icon("play")} 运行离线评测</button>
          <button type="button" class="btn" data-ev="import">导入 JSON</button>
          <button type="button" class="btn" data-ev="export" hidden>导出 JSON</button>
          <input type="file" accept=".json,application/json" hidden aria-label="选择评测报告">
        </div>
        <p class="ev-info" role="status"></p>
        <p class="ev-alert" role="alert"></p>
        <section class="ev-report">
          <div class="ev-landing">
            <div><h3>同一组题，三种调度策略</h3>
              <p>运行 5 道本地脚本题，观察参数修复、审核接手和失败升级如何影响结果。费用按模拟用量估算。</p>
              <p>也可从本机导入 <code>compare</code> 或 <code>lab</code> 命令生成的 JSON 报告。</p>
            </div>
            <div class="ev-matrix" aria-label="离线评测题目">
              ${groupKeys.map(key => `<div class="${key}"><span>${arms[key]}</span>${"<i></i>".repeat(5)}</div>`).join("")}
            </div>
          </div>
        </section>
      </div>
      <div class="ev-foot">${icon("shield")} 离线运行不调用模型。导入文件仅在此页面解析，刷新后清除。</div>`;
    document.body.append(dialog);
    const find = selector => dialog.querySelector(selector);
    const action = key => find('[data-ev="' + key + '"]');
    const input = find("input");
    const info = find(".ev-info");
    const alert = find(".ev-alert");
    const report = find(".ev-report");
    let data, raw, pending = false, arm = "adaptive", limit = 20;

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
        return `<div class="ev-bar ${key}"><span>${arms[key]}</span><b>${pairs ? format(value) : "—"}</b>
          <div aria-hidden="true"><i style="width:${width}%"></i></div></div>`;
      };
      return `<article><div class="ev-eyebrow"><h3>${title}</h3>
        <small class="${pairs < data.case_count ? "ev-gap" : ""}">${pairs} / ${data.case_count} 对</small></div>
        <strong>${change}</strong>${bar(arm,left)}${bar("strong_only",right)}</article>`;
    }

    function row(item) {
      const cell = key => {
        const entry = item.arms[key];
        const status = entry.issue ? "已排除" : entry.status === "success" ? "成功"
          : entry.status === "failed" ? "失败" : "未结项";
        return `<span class="${key}"><i></i>${status}</span>`;
      };
      const detail = key => {
        const entry = item.arms[key];
        const full = entry.priced_steps === entry.steps && entry.steps > 0;
        const steps = data.trajectories?.[item.id]?.[key]?.steps;
        const path = Array.isArray(steps) ? steps.map(s => routes.get(s?.route) || "—").join(" → ") : "";
        const detail = typeof entry.issue === "string" ? esc(entry.issue)
          : `${count(entry.steps)} 步 · ${full ? money(entry.known_cost_usd) : "缺少完整计价"} · ${ms(entry.elapsed_ms)}`;
        return `<div class="${key}"><b>${arms[key]}</b><span>${detail}</span><span>${path}</span></div>`;
      };
      return `<details><summary><b>${label(item.id)}</b>${groupKeys.map(cell).join("")}</summary>
        <div class="ev-extra">${groupKeys.map(detail).join("")}</div></details>`;
    }

    function render() {
      const pair = data.paired_vs_strong[arm];
      const s = pair.elapsed_sensitivity;
      const both = pair.elapsed_both_success;
      const outcomes = pair.outcome_counts;
      report.innerHTML = `
        <div class="ev-controls">
          <div role="group" aria-label="对照策略">${["adaptive","weak_only"].map(key =>
            `<button class="${key}" data-arm="${key}" aria-pressed="${arm === key}">${arms[key]}</button>`
          ).join("")}</div><span>对比 <b class="strong_only">仅大模型</b></span>
        </div>
        <div class="ev-plots">
          ${metric("任务成功率",pair.arm_success_rate,pair.strong_success_rate,pair.success_rate_delta,pair.success_pairs,percent,true)}
          ${metric("每成功一题费用",pair.arm_cost_per_success_usd,pair.strong_cost_per_success_usd,pair.cost_per_success_reduction_rate,pair.cost_pairs,money)}
          ${metric("平均耗时",pair.arm_mean_elapsed_ms,pair.strong_mean_elapsed_ms,pair.mean_elapsed_reduction_rate,pair.elapsed_pairs,ms)}
        </div>
        <p class="ev-note">覆盖率按总题数计算。成功率只计双方已结项的题，费用和耗时还需双方记录完整。每成功一题费用含失败开销。缺失值显示为 —。</p>
        <details class="ev-method"><summary>结果差异、失败费用与耗时敏感性</summary>
          <p>均成功 ${count(outcomes?.both_success)} 题，均失败 ${count(outcomes?.both_failed)} 题。仅${arms[arm].replace("仅","")}成功 ${count(outcomes?.arm_only_success)} 题，仅大模型成功 ${count(outcomes?.strong_only_success)} 题。</p>
          <p>完整计价题中，${arms[arm]}失败开销 ${pair.cost_pairs ? money(pair.failure_cost?.arm?.total_usd) : "—"}，仅大模型失败开销 ${pair.cost_pairs ? money(pair.failure_cost?.strong?.total_usd) : "—"}。</p>
          <p>双方均成功且计时完整的 ${count(both?.elapsed_pairs)} 对题中，平均耗时降幅为 ${percent(both?.mean_elapsed_reduction_rate)}。</p>
          <p>${s ? `去掉最慢的「${label(s.slowest_case_id)}」后，平均耗时降幅为 ${percent(s.mean_elapsed_reduction_without_slowest_rate)}。每次去掉任一题，降幅范围为 ${percent(s.leave_one_out_min_reduction_rate)} 至 ${percent(s.leave_one_out_max_reduction_rate)}。负值表示耗时增加。`
            : "耗时敏感性数据缺失，或有效计时少于两对。"}</p>
        </details>
        <div class="ev-cases"><div class="ev-caption"><h3>逐题查看</h3>${groupKeys.map(k => `<span>${arms[k]}</span>`).join("")}</div>
          ${data.cases.slice(0,limit).map(row).join("")}
        </div>${limit < data.case_count ? '<button class="btn ev-more">显示更多题目</button>' : ""}`;
    }

    async function load(file) {
      if (pending) return;
      pending = true;
      alert.textContent = "";
      const previous = info.textContent;
      info.textContent = file ? "正在本机读取…" : "正在运行 15 个离线试次…";
      const buttons = [action("run"),action("import"),action("export")];
      buttons.forEach(button => button.disabled = true);
      try {
        if (file?.size > 8 * 1024 * 1024) throw new Error("请选择不超过 8 MiB 的 JSON 报告。");
        const text = file ? await readReport(file) : null;
        const next = file ? JSON.parse(text) : await api("/api/lab/offline",{
          method:"POST",headers:{"Content-Type":"application/json"},body:"{}"
        });
        if (!validate(next)) throw new Error("无法识别配对报告。请选择 compare 或 lab 的 JSON 输出。");
        data = next;
        raw = text ?? JSON.stringify(data,null,2);
        arm = "adaptive";
        limit = 20;
        render();
        action("export").hidden = false;
        const demo = data.scope === "demo" || ["scripted_local_fixtures","injected_completions"].includes(data.source);
        const origin = file ? "本地导入（未核验） · " + file.name : "本机运行";
        info.textContent = origin + " · " + data.case_count + " 题 · " +
          (demo ? "演示数据，模拟费用及本机耗时仅供参考。" : "结果来自文件，未在此页面运行模型。");
      } catch (err) {
        info.textContent = previous;
        alert.textContent = err instanceof SyntaxError ? "JSON 格式有误，请检查文件。" : err.message;
      } finally {
        pending = false;
        buttons.forEach(button => button.disabled = false);
      }
    }

    action("close").onclick = () => dialog.close();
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
    report.onclick = event => {
      const button = event.target.closest("button");
      if (button?.dataset.arm) {
        arm = button.dataset.arm;
        const method = find(".ev-method").open;
        render();
        find(".ev-method").open = method;
        find('[aria-pressed="true"]').focus({preventScroll:true});
      } else if (button?.classList.contains("ev-more")) {
        find(".ev-cases").insertAdjacentHTML("beforeend", data.cases.slice(limit,limit+20).map(row).join(""));
        limit += 20;
        if (limit >= data.case_count) button.remove();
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
