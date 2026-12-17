(() => {
  "use strict";
  const { t } = window.SpecI18n;

  const actions = new Map([
    ["read_file", "Read file 读取文件"], ["glob", "Find files 查找文件"], ["grep", "Search files 搜索文件"],
    ["edit", "Edit file 编辑文件 修改代码"], ["run_tests", "Run tests 运行测试"],
    ["delegate_readonly", "Read-only investigation 委派 只读调查"], ["answer", "Reply 回答 回复"]
  ]);
  const normalize = text => text.normalize("NFKC").toLowerCase().replaceAll("\\", "/");

  function indexStep(step, node) {
    const calls = step.calls || [], segments = step.segments || [];
    const delegate = step.worker === "delegate";
    const outcomes = new Set(segments.map(part => part.status));
    if (step.status === "failed") outcomes.add("failed");
    if (step.accepted_segments > 0) outcomes.add("accepted");
    if (step.repaired_segments > 0) outcomes.add("repaired");
    if (calls.some(c => c.phase === "postcheck_repair")) outcomes.add("postcheck");
    if (calls.some(c => c.status === "invalid" || c.status === "error")) outcomes.add("error");

    // Index the same localized labels users see, including inside collapsed steps.
    const fields = [step.route, step.reason, step.status, step.action, step.path,
      delegate ? "子Agent 子任务 子代理 delegate subagent" : "主Agent 父Agent 主任务 父任务 main parent",
      ...Array.from(node.querySelectorAll("summary,.step-context,.task-assessment,.call-table tbody,.segment-list"),
        el => el.textContent)
    ];
    for (const c of calls) {
      fields.push(c.role, c.model, c.phase, c.status, c.route_reason, c.invalid_reason, c.handoff_reason);
    }
    for (const p of segments) {
      fields.push(p.id, p.kind, p.label, p.status, p.reason, p.path, actions.get(p.label));
    }
    return {
      node, index: step.index, route: step.route || "unknown", worker: delegate ? "delegate" : "main",
      outcomes, text: normalize(fields.join(" "))
    };
  }

  // The dashboard replaces the panel on each refresh. Carry over only its controls,
  // never the step data or DOM, and only for the same task and scope.
  let previous = null;
  class TraceFilter extends HTMLElement {
    constructor() {
      super();
      const root = this.attachShadow({mode:"open"});
      root.innerHTML = `
        <style>
          :host { display:block; container-type:inline-size; margin:0 0 14px; color:var(--muted); font-size:13px }
          :host([hidden]) { display:none }
          * { box-sizing:border-box }
          .bar,.filters,label { display:flex; align-items:center; gap:8px; min-width:0 }
          .search { flex:1; padding:0 11px; border:1px solid var(--rule); border-radius:7px; background:var(--panel) }
          svg { flex:none; width:16px; height:16px; stroke:currentColor; stroke-width:1.7; fill:none; stroke-linecap:round }
          input,select,button { color:var(--text); font:inherit; border:0; background:transparent; min-width:0; height:36px }
          input { width:100%; padding:0; outline:none }
          input::placeholder { color:var(--dim) }
          .search:focus-within { border-color:var(--accent); box-shadow:0 0 0 1px var(--accent) }
          select,button { cursor:pointer; touch-action:manipulation }
          select { width:100%; height:38px; appearance:none; border:1px solid var(--rule); border-radius:7px; padding:0 28px 0 10px }
          .filters label { position:relative }
          .filters label::after { content:""; position:absolute; right:12px; top:42%; width:5px; height:5px;
            border:solid currentColor; border-width:0 1.5px 1.5px 0; transform:rotate(45deg); pointer-events:none }
          select:hover { background:var(--paper) }
          select[data-active] { border-color:var(--accent); color:var(--accent) }
          option { color:var(--text); background:var(--panel) }
          output { margin-inline:6px 2px; font-variant-numeric:tabular-nums; font-size:12px; white-space:nowrap }
          button { color:var(--accent); padding:0 5px; white-space:nowrap }
          button:disabled { color:var(--dim); cursor:default }
          button:hover:enabled { text-decoration:underline; text-underline-offset:3px }
          select:focus-visible,button:focus-visible { outline:2px solid var(--accent); outline-offset:2px }
          p { margin:12px 0 0; padding:24px 12px; text-align:center; background:var(--panel); border:1px dashed var(--edge); border-radius:8px }
          @container (max-width:700px) {
            .bar { flex-wrap:wrap }
            .search { flex-basis:100% }
            .filters { flex:1 }
            .filters label { flex:1 }
          }
          @container (max-width:450px) {
            .filters { flex-basis:100%; gap:6px }
            select { padding:0 18px 0 6px; font-size:12px }
            .filters label::after { right:8px }
            output { margin-right:auto }
          }
        </style>
        <div class="bar" role="search" aria-label="${t("Filter steps", "筛选步骤")}">
          <label class="search">
            <svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="10.5" cy="10.5" r="7"/><path d="m16 16 5 5"/></svg>
            <input id="query" type="search" autocomplete="off" spellcheck="false" maxlength="256"
              aria-label="${t("Search steps", "搜索步骤")}" placeholder="${t("Search steps, tools, models or reasons", "搜索步骤编号、工具、模型或原因")}">
          </label>
          <div class="filters">
            <label><select id="route" aria-label="${t("Route", "调度路径")}">
              <option value="">${t("All routes", "全部路径")}</option><option value="weak">${t("Small model", "小模型直出")}</option>
              <option value="review">${t("Review", "大模型审核")}</option><option value="strong">${t("Takeover", "大模型接手")}</option>
              <option value="unknown">${t("Unknown route", "路径未知")}</option>
            </select></label>
            <label><select id="worker" aria-label="${t("Agent", "执行角色")}">
              <option value="">${t("All agents", "全部角色")}</option><option value="main">${t("Parent agent", "主 Agent")}</option>
              <option value="delegate">${t("Subagent", "子 Agent")}</option>
            </select></label>
            <label><select id="outcome" aria-label="${t("Step or review outcome", "步骤与审核结果")}">
              <option value="">${t("All outcomes", "全部结果")}</option><option value="accepted">${t("Accepted", "原样通过")}</option>
              <option value="repaired">${t("Revised in review", "审核时修复")}</option><option value="postcheck">${t("Follow-up fix", "验证后修复")}</option>
              <option value="unchecked">${t("Not reviewed", "未送审")}</option><option value="error">${t("Call error", "调用异常")}</option>
              <option value="failed">${t("Failed step", "步骤失败")}</option>
            </select></label>
          </div>
          <output aria-live="polite" aria-atomic="true"></output>
          <button id="clear" type="button" aria-label="${t("Clear filters", "清除筛选")}">${t("Clear", "清除")}</button>
        </div>
        <p hidden>${t("No steps match. Try a different search or clear the filters.", "没找到符合条件的步骤。试试其他关键词，或清除筛选。")}</p>`;
      this.query = root.getElementById("query");
      this.controls = [...root.querySelectorAll("input,select")];
      this.clear = root.getElementById("clear");
      this.query.addEventListener("input", () => this.apply());
      root.querySelector(".filters").addEventListener("change", () => this.apply());
      this.clear.addEventListener("click", () => {
        this.reset();
        this.query.focus({preventScroll:true});
      });
      root.addEventListener("focusin", e => { this.focused = e.target.id; });
      root.addEventListener("focusout", () => {
        if (this.isConnected) this.focused = null;
      });
    }

    disconnectedCallback() {
      previous = this.task === location.hash ? {
        task:this.task, values:this.controls.map(el => el.value), focused:this.focused,
        start:this.query.selectionStart, end:this.query.selectionEnd
      } : null;
    }

    set steps(steps) {
      const saved = previous?.task === location.hash ? previous : null;
      previous = null;
      if (this.task !== location.hash) {
        this.controls.forEach((el,i) => { el.value = saved?.values[i] || ""; });
      }
      this.task = location.hash;
      const nodes = new Map(Array.from(this.parentElement.querySelectorAll("details.trace-step"),
        el => [el.dataset.step, el]));
      this.rows = steps.flatMap(step => {
        const node = nodes.get(String(step.index));
        return node ? [indexStep(step, node)] : [];
      });
      this.hidden = !this.rows.length;
      this.apply();
      if (!this.hidden && saved?.focused) {
        this.shadowRoot.getElementById(saved.focused)?.focus({preventScroll:true});
        if (saved.focused === "query") this.query.setSelectionRange(saved.start, saved.end);
      }
    }

    reset() {
      this.controls.forEach(el => { el.value = ""; });
      this.apply();
    }

    apply() {
      if (!this.rows) return;
      const [query, route, worker, outcome] = this.controls.map(el => el.value);
      const terms = normalize(query).replace(/第\s*(\d+)\s*步/g, "#$1").match(/\S+/g) || [];
      let count = 0;
      for (const row of this.rows) {
        const match = (!route || row.route === route) && (!worker || row.worker === worker)
          && (!outcome || row.outcomes.has(outcome)) && terms.every(term =>
            /^#?\d+$/.test(term) ? Number(term.replace("#","")) === row.index : row.text.includes(term));
        row.node.hidden = !match;
        if (match) count++;
      }
      for (const el of this.controls) el.toggleAttribute("data-active", !!el.value);
      this.clear.disabled = !(query || route || worker || outcome);
      this.shadowRoot.querySelector("output").textContent = t(`${count} of ${this.rows.length} steps`,`${count} / ${this.rows.length} 步`);
      this.shadowRoot.querySelector("p").hidden = count > 0;
    }
  }
  customElements.define("trace-filter", TraceFilter);
})();
