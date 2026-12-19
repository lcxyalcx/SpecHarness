(() => {
  "use strict";
  const { t, en, locale, systemText } = window.SpecI18n;
  const glyphs = {
    chat:'<path d="M21 11.6a8.6 8.6 0 0 1-9 8.6 10 10 0 0 1-4.1-.9L3 21l1.6-4.7A8.3 8.3 0 0 1 3 11.6a9 8.6 0 0 1 18 0Z"/><path d="M8 10h8m-8 4h5"/>',
    plus:'<path d="M12 5v14M5 12h14"/>',
    grid:'<rect x="3" y="3" width="7" height="7" rx="1.3"/><rect x="14" y="3" width="7" height="7" rx="1.3"/><rect x="3" y="14" width="7" height="7" rx="1.3"/><rect x="14" y="14" width="7" height="7" rx="1.3"/>',
    list:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 8h2m3 0h5M7 12h2m3 0h5M7 16h2m3 0h5"/>',
    route:'<circle cx="5" cy="12" r="2"/><circle cx="19" cy="5" r="2"/><circle cx="19" cy="19" r="2"/><path d="M7 12h2c4 0 3-7 7-7h1M9 12c4 0 3 7 7 7h1"/>',
    chip:'<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 3v3m6-3v3M9 18v3m6-3v3M3 9h3m-3 6h3m12-6h3m-3 6h3"/><rect x="10" y="10" width="4" height="4" rx=".6"/>',
    box:'<path d="m12 3 9 5v8l-9 5-9-5V8zM3 8l9 5 9-5m-9 5v8M7 5.8l10 5.4"/>',
    menu:'<path d="M3 6h18M3 12h18M3 18h18"/>', sidebar:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/>',
    help:'<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 0 1 5 .4c0 2-2.5 2.4-2.5 4M12 16.5v.1"/>',
    search:'<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4.5 4.5"/>',
    calendar:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18"/>',
    down:'<path d="m6 9 6 6 6-6"/>',right:'<path d="m9 6 6 6-6 6"/>',left:'<path d="m15 6-6 6 6 6"/>',
    play:'<path d="m7 4 13 8-13 8z" fill="currentColor" stroke="none"/>',pause:'<path d="M8 5v14m8-14v14" stroke-width="3"/>',
    shield:'<path d="m12 3 8 3v5c0 5-3.5 8-8 10-4.5-2-8-5-8-10V6z"/><path d="m8.5 11.5 2.3 2.3 4.7-4.8"/>',
    coin:'<ellipse cx="12" cy="7" rx="8" ry="3.5"/><path d="M4 7v5c0 4.6 16 4.6 16 0V7M4 12v5c0 4.6 16 4.6 16 0v-5"/>',
    checkCircle:'<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',check:'<path d="m5 12 4 4L19 6"/>',x:'<path d="m6 6 12 12M18 6 6 18"/>',
    bolt:'<path d="m14 2-10 12h7l-1 8 10-13h-7z"/>',layers:'<path d="m12 3 9 5-9 5-9-5zM3 12l9 5 9-5M3 16l9 5 9-5"/>',
    code:'<path d="m8 7-5 5 5 5m8-10 5 5-5 5M14 4l-4 16"/>',terminal:'<rect x="2.5" y="4" width="19" height="16" rx="2"/><path d="m6 8 4 4-4 4m7-1h4"/>',
    refresh:'<path d="M4 11a8 8 0 0 1 13-6l3 3m0-5v5h-5M20 13a8 8 0 0 1-13 6l-3-3m0 5v-5h5"/>',
    git:'<circle cx="6" cy="6" r="2"/><circle cx="6" cy="18" r="2"/><circle cx="18" cy="7" r="2"/><path d="M6 8v8m0-1c0-5 12-2 12-6"/>',
    clock:'<circle cx="12" cy="12" r="9"/><path d="M12 6v6l4 2"/>',activity:'<path d="M2 12h5l3-8 4 16 3-8h5"/>',
    slides:'<path d="M4 7h16M4 12h16M4 17h16"/><path d="M8 5v4m8 1v4m-5 1v4" stroke-width="3"/>'
  };
  const icon = name => `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${glyphs[name] || glyphs.activity}</svg>`;
  const esc = value => String(value ?? "").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[ch]);

  const main = document.getElementById("main");
  const guide = document.getElementById("guide");
  const routeInfo = {
    weak: {title:t("Small model", "小模型直出"), css:"direct", icon:"bolt"},
    review: {title:t("Review", "大模型审核"), css:"review", icon:"layers"},
    strong: {title:t("Takeover", "大模型接手"), css:"strong", icon:"chip"}
  };
  const scopeNames = {live:t("Live runs", "实际任务"), demo:t("Offline demo", "离线演示")};
  const statusNames = {open:t("Unrated", "未标记"), success:t("Passed", "成功"), failed:t("Failed", "失败"), completed:t("Completed", "已完成"), ok:t("Done", "完成"), invalid:t("Invalid review", "审核结果无效"), error:t("Call failed", "调用失败"), accepted:t("Accepted", "原样通过"), repaired:t("Revised", "已修复"), unchecked:t("Not reviewed", "未送审"), strong:t("Large model", "大模型执行")};
  const phases = {classify:t("Task classification", "任务分类"), draft:t("Draft", "生成草稿"), review:t("Review", "审核草稿"), direct:t("Direct", "直接执行"), fallback:t("Takeover", "大模型接手"), postcheck_repair:t("Follow-up fix", "验证后修复")};
  const taskKinds = {
    general:t("General task","一般任务"), lookup:t("Lookup","信息查找"), diagnosis:t("Diagnosis","问题诊断"),
    change:t("Code change","代码修改"), refactor:t("Refactor","重构"), migration:t("Migration","迁移"), design:t("Design","方案设计")
  };
  const taskLevels = {low:t("Low complexity","低复杂度"), medium:t("Medium complexity","中等复杂度"), high:t("High complexity","高复杂度")};
  const taskSources = {
    local:t("Local rules","本地规则"), llm:t("Small model (LLM)","小模型分类（LLM）"),
    fallback:t("LLM unavailable, used local rules","LLM 分类不可用，已改用本地规则")
  };
  const taskSignals = {
    broad_scope:t("Broad scope","涉及范围广"), architecture:t("Architecture","架构设计"), multi_stage:t("Multiple stages","多个阶段"),
    compatibility:t("Compatibility","兼容性要求"), verification:t("Verification","需要验证")
  };
  const reasons = {
    "complex task at turn start":t("The large model started this turn because the task looked complex.", "本轮任务复杂度较高，首步由大模型处理"),
    "explicit strong route":t("Large model requested", "已指定大模型"), "explicit weak route":t("Small model requested", "已指定小模型"), "explicit review route":t("Review requested", "已指定大模型审核"),
    "no review signal":t("No review needed", "这一步无需审核"), "review boundary":t("This step requires review", "按规则交给大模型审核"), "deterministic sample":t("Selected for a spot check", "这一步被选中抽查"),
    "review rejected; strong fallback":t("Review failed. The large model took over.", "审核未通过，改由大模型完成"), "invalid draft; strong fallback":t("Invalid draft. The large model took over.", "草稿不符合要求，改由大模型完成"),
    "verifier requested strong takeover":t("The reviewer requested a takeover.", "审核后改由大模型完成"), "delegation required":t("The large model plans the subtask.", "由大模型安排子任务"),
    "delegation plan needs verification":t("Check the subtask goal and success criteria", "核对子任务的目标和验收要求"), "delegated result needs verification":t("Check the findings against the evidence", "核对子任务的结论和依据"),
    "delegated task needs recovery":t("The subagent did not return enough evidence.", "子任务依据不足，由大模型接手"), "host requested deliverable verification":t("The client requested a review of this result.", "客户端要求审核这一步的结果"),
    "read-only step":t("Read-only step", "这一步只读，不做修改"), "host marked step high risk":t("The client flagged this step as high risk.", "客户端将这一步标为高风险"), "high-risk tool required":t("This step needs a high-risk tool.", "这一步需要调用高风险工具"),
    "consecutive tool failures":t("Repeated tool failures", "连续几次调用工具都失败了"), "consecutive empty searches":t("Repeated searches found no matches", "多次搜索都没找到结果"), "contract violation":t("The response did not match the required format.", "输出格式不符合约定"),
    "first edit targets a forwarding method":t("The draft targeted a wrapper. The large model looked for the implementation.", "首次修改只涉及转发方法，由大模型重新定位实现"),
    "preserve recursive serializer formatting":t("Pass the missing recursive argument without changing the format", "保留原有格式，只补传递归调用的参数"),
    "operation needs review":t("This action needs review.", "这项操作需要审核"), "patch change":t("The draft includes a patch.", "草稿包含代码补丁"), "unsupported test claim":t("The test claim has no matching run record.", "找不到支持测试结论的运行记录"),
    "completion without successful action":t("No action succeeded before the final reply.", "准备结束任务，但还没有操作成功"), "long final answer":t("Long final answer", "最终回复较长，需要审核"),
    "quality preference":t("Quality mode reviews every segment.", "已选质量优先，审核全部片段"),
    "write after tool failure":t("Write requested after a tool failure", "工具调用失败后又请求写入"), "edit target not read":t("The file was not read before the edit.", "修改前尚未读取目标文件"), "ambiguous edit":t("The edit location is unclear.", "无法确定修改位置"),
    "edit anchor not unique in observed text":t("The text to replace occurs more than once.", "要替换的原文出现了多次"), "large edit":t("Large edit", "修改范围较大"), "placeholder implementation":t("The code may contain a placeholder.", "代码可能只写了占位内容"), "control flow changed":t("Control flow changed", "代码的执行顺序或分支有变化")
  };
  const fmt = new Intl.NumberFormat(locale);
  const fmtDate = new Intl.DateTimeFormat(locale,{month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
  const count = n => Number.isFinite(n) ? fmt.format(n) : "—";
  const quantity = (n, noun, zh) => en ? `${count(n)} ${noun}${n === 1 ? "" : noun.endsWith("x") ? "es" : "s"}` : `${count(n)} ${zh}`;
  const pct = n => Number.isFinite(n) ? (100*n).toFixed(1) : "—";
  const usd = n => !Number.isFinite(n) ? "—" : "$" + n.toFixed(n > 0 && n < .001 ? 6 : 4);
  const when = time => time && Number.isFinite(Date.parse(time)) ? fmtDate.format(new Date(time)) : "—";
  const ms = n => !Number.isFinite(n) ? "—" : n < 1000 ? Math.round(n) + " ms" : (n/1000).toFixed(1) + " s";
  const config = {models:null};
  const view = {scope:"live",page:"overview",id:"",overview:null,detail:null,route:"all",query:"",status:"all",listPage:1};
  let pending = 0, signature = "", demoPending = false, focusSearch = false, toastTimer;
  function info(text) {
    const el = document.getElementById("notice");
    el.textContent = text;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.textContent = ""; }, 5500);
  }
  async function api(path, options) {
    const response = await fetch(path, {cache:"no-store", ...options});
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(systemText(payload?.error?.message) || t(`Request failed (HTTP ${response.status})`, `请求失败（HTTP ${response.status}）`));
    return payload;
  }
  function url(page = view.page, id = view.id, scope = view.scope) {
    if (page === "chat") return "#chat";
    const path = page === "detail" ? "sessions/" + encodeURIComponent(id) : page;
    return "#" + path + (scope === "demo" ? "?scope=demo" : "");
  }
  function readLocation() {
    const [path, query] = location.hash.slice(1).split("?");
    let id = "";
    const parts = (path || "").split("/");
    if (!path || parts[0] === "chat") {
      try { id = decodeURIComponent(parts.slice(1).join("/")); } catch {}
      return {page:"chat", id, scope:"live"};
    }
    if (["session","sessions","runs"].includes(parts[0]) && parts[1]) {
      try { id = decodeURIComponent(parts.slice(1).join("/")); } catch {}
    }
    return {
      page: id ? "detail" : ["sessions","runs"].includes(path) ? "sessions" : "overview",
      id,
      scope: new URLSearchParams(query).get("scope") === "demo" ? "demo" : "live"
    };
  }
  function navigate(page, id = "", scope = view.scope) {
    const dest = url(page,id,scope);
    if (location.hash === dest) return load();
    location.hash = dest;
  }
  function openSession(id, scope = "live") { if (id) navigate("detail",id,scope === "demo" ? "demo" : "live"); }
  function btn(text, action, glyph, primary = false) {
    return `<button type="button" class="btn ${primary ? "primary" : ""}" data-action="${action}">${glyph ? icon(glyph) : ""}${text}</button>`;
  }
  function callStatus(call) {
    if (call.phase === "classify" && call.status === "invalid") return t("Invalid classification","分类结果无效");
    return statusNames[call.status] || call.status;
  }
  function status(code, label = statusNames[code] || code) {
    const cls = ["success","ok","completed","accepted"].includes(code) ? "" : ["failed","invalid","error"].includes(code) ? "bad" : "neutral";
    return `<span class="status ${cls}">${icon(cls === "bad" ? "x" : cls === "" ? "check" : "clock")}${esc(label || t("Not recorded", "未记录"))}</span>`;
  }
  function routeTag(key) {
    const item = routeInfo[key];
    return item ? `<span class="route-badge ${item.css}">${icon(item.icon)}${item.title}</span>` : `<span class="tiny">${t("Unknown route", "路径未知")}</span>`;
  }
  function costHtml(obj) {
    if (Number.isFinite(obj.cost_usd)) return esc(usd(obj.cost_usd));
    if (obj.known_cost_usd > 0) return `<span title="${t("Some calls lack prices or usage. The actual cost may be higher.", "部分调用缺少单价或用量，实际费用可能更高")}">≥ ${usd(obj.known_cost_usd)}</span>`;
    return `<span title="${t("Missing token prices or usage", "缺少单价或用量，暂时无法估算费用")}">—</span>`;
  }
  function navbar() {
    const chat = view.page === "chat";
    document.querySelector(".search-shortcut").setAttribute("aria-label",chat ? t("Search chats", "搜索会话") : t("Search runs", "搜索记录"));
    document.querySelector(".search-shortcut span").textContent = chat ? t("Search chats", "搜索会话") : t("Search runs", "搜索记录");
    document.querySelectorAll("[data-nav]").forEach(el => {
      el.href = url(el.dataset.nav);
      if (el.classList.contains("nav-item")) {
        const active = el.dataset.nav === (view.page === "detail" ? "sessions" : view.page);
        el.classList.toggle("active", active);
        if (active) el.setAttribute("aria-current","page"); else el.removeAttribute("aria-current");
      }
    });
  }
  function head(title, sub, actions, detail = false) {
    const scope = view.scope;
    return `<div class="page-head"><div class="page-intro"><div class="project-context"><span class="project-name">${icon("git")}${t("Local workspace", "本地工作区")}</span><span class="context-slash" aria-hidden="true">/</span>${detail ? `<a href="${url("sessions")}">${scopeNames[scope]} · ${t("Run history", "运行记录")}</a>` : `<span class="${scope === "demo" ? "demo-label" : ""}">${scopeNames[scope]}</span>`}</div><h1>${esc(title)}</h1>${sub ? `<p>${sub}</p>` : ""}</div><div class="page-actions">${actions}</div></div>`;
  }
  function scopeControl() {
    return `<label class="select-wrap with-icon">${icon("box")}<select data-control="scope" aria-label="${t("Source", "数据来源")}"><option value="live" ${view.scope === "live" ? "selected" : ""}>${t("Live runs", "实际任务")}</option><option value="demo" ${view.scope === "demo" ? "selected" : ""}>${t("Offline demo", "离线演示")}</option></select>${icon("down")}</label>`;
  }
  function overviewInstrument() {
    return `<section class="overview-instrument" aria-labelledby="fabric-title">
      <div class="overview-instrument-copy"><h2 id="fabric-title">${t("Model routing", "步骤路由图")}</h2>
        <div id="fabric-count" class="overview-tally" aria-live="polite" aria-atomic="true"><span class="tally-label"></span><div><b></b><span>${t("steps", "步")}</span></div></div>
        <div class="route-breakdown" hidden role="group" aria-label="${t("Filter steps by route","按路径筛选步骤")}">
          ${Object.entries(routeInfo).map(([key,lane])=>`<button type="button" class="${lane.css}" data-route-filter="${key}" aria-pressed="false">
            ${icon(lane.icon)}<span>${lane.title}</span><i aria-hidden="true"></i><b></b>
          </button>`).join("")}
        </div>
        <p id="overview-route-description"></p></div>
      <div class="overview-instrument-stage"><chat-route-instrument overview></chat-route-instrument></div>
      </section>`;
  }
  function showRoute() {
    const diagram = main.querySelector("chat-route-instrument[overview]");
    const data = view.overview;
    const item = routeInfo[view.route];
    const total = data.metrics.steps;
    const description = diagram.choose(view.route,false);
    const share = main.querySelector(".route-breakdown");
    share.hidden = !total;
    for(const button of share.querySelectorAll("[data-route-filter]")){
      const key=button.dataset.routeFilter;
      const steps=data.routes[key] || 0;
      button.style.setProperty("--share",total?steps/total:0);
      button.querySelector("b").textContent=count(steps);
      button.setAttribute("aria-pressed",String(key===view.route));
      button.setAttribute("aria-label",routeInfo[key].title+" · "+quantity(steps,"step","步"));
    }
    main.querySelector("#fabric-count .tally-label").textContent = item?.title || t("All routes", "全部路径");
    const selectedSteps = item ? data.routes[view.route] : total;
    main.querySelector("#fabric-count b").textContent = count(selectedSteps);
    main.querySelector("#fabric-count b + span").textContent = t(selectedSteps === 1 ? "step" : "steps", "步");
    main.querySelector("#overview-route-description").textContent = description ||
      (total ? t("Pick a route to filter activity. Pick it again to see all steps.", "选择路径可筛选调度记录，再次点击查看全部步骤。") : t("Start a task to see how often each route is used.", "任务开始后，这里会显示每条路径占总步数的比例。"));
    window.SpecActivity.mount(main.querySelector("#step-activity"),data.activity,view.route,item?.title || "");
  }
  function metric(title, glyph, value, unit, note, rate) {
    const gauge=Number.isFinite(rate)?`<svg viewBox="0 0 48 48" class="metric-gauge" aria-hidden="true">
      <circle cx="24" cy="24" r="19"/><circle cx="24" cy="24" r="19" pathLength="100" stroke-dasharray="${rate*100} 100"/></svg>`:"";
    return `<article class="metric"><h2 class="metric-heading">${icon(glyph)}${title}</h2><div class="metric-value">${value}<span class="unit">${unit}</span>${gauge}</div><p class="metric-note">${note}</p></article>`;
  }
  function overview(data) {
    const m = data.metrics;
    const priced = m.steps - m.unpriced_steps;
    const success = data.sessions.filter(s => s.status === "success").length;
    const unit = n => Number.isFinite(n) ? "%" : "";
    const reviewNote = m.reviewed_segments === 0 ? t("No segments reviewed yet", "还没有审核过的片段")
      : !Number.isFinite(m.acceptance_rate) ? t("Some review records are missing", "部分审核记录不完整")
      : t(`${count(m.accepted_segments)} of ${count(m.reviewed_segments)} reviewed segments`, `审核 ${count(m.reviewed_segments)} 段，原样通过 ${count(m.accepted_segments)} 段`);
    const costNote = !m.steps ? t("Estimates appear after the first call", "有调用记录后显示估算值")
      : m.unpriced_steps ? t(`${count(priced)} priced · ${count(m.unpriced_steps)} missing costs`, `已计入 ${count(priced)} 步，另有 ${count(m.unpriced_steps)} 步无法估算`)
      : t(`Based on ${quantity(priced,"step","步")} · USD`, `按 ${count(priced)} 步估算 · USD`);
    const taskNote = m.completed_tasks
      ? t(`${count(success)} of ${count(m.completed_tasks)} rated runs passed`, `已标记 ${count(m.completed_tasks)} 个任务，成功 ${count(success)} 个`)
      : t("No rated runs yet", "仅统计已标记成功或失败的任务");
    return head(t("Overview", "调度总览"),view.scope === "demo" ? t("Demo runs use simulated prices. You won’t be charged.", "这里展示离线演示记录。费用按模拟单价估算，不会实际扣费。") : t("See how work is split between models and what each step costs.", "查看模型如何分工，以及任务的成功率和预估费用。"), scopeControl() + btn(t("Compare strategies", "配对评测"),"evaluation","grid") + (view.scope === "demo" ? btn(t("Run offline demo", "运行离线演示"),"demo","play",true) : btn(t("New chat", "开始对话"),"launch","plus",true))) +
      overviewInstrument() + `<section class="overview-data" aria-label="${t("Run metrics", "累计运行数据")}"><div class="metrics">
        ${metric(t("Accepted as written", "片段原样通过率"),"shield",pct(m.acceptance_rate),unit(m.acceptance_rate),reviewNote,m.acceptance_rate)}
        ${metric(t("Cost per step", "平均每步费用"),"coin",usd(m.avg_step_cost_usd),"",costNote)}
        ${metric(t("Task success rate", "任务成功率"),"checkCircle",pct(m.task_success_rate),unit(m.task_success_rate),taskNote,m.task_success_rate)}
        </div><div class="overview-records"><section class="activity-card" id="step-activity" aria-label="${t("Activity heatmap", "调度热力图")}"></section>
        <section class="recent"><div class="section-head"><h2>${t("Recent runs", "最近的任务")}</h2><a class="panel-link" href="${url("sessions")}">${t("View all runs", "查看全部记录")}</a></div>${runTable(data.sessions.slice(0,5))}</section></div></section>
        ${footer()}`;
  }
  function emptyRuns() {
    if (view.scope === "demo") return `<div class="empty state-empty">${icon("list")}<strong>${t("No demo runs yet", "还没有演示记录")}</strong><p>${t("Try the offline demo to see both models in action.", "试一次离线演示，看看两个模型怎样分工。")}</p>${btn(t("Run offline demo", "运行离线演示"),"demo","play")}</div>`;
    return `<div class="empty state-empty">${icon("list")}<strong>${t("No runs yet", "还没有任务记录")}</strong><p>${t("Send a message to start tracking progress here.", "发出第一条消息后，就能在这里看到任务进度。")}</p><button class="panel-link" data-action="demo">${t("Try the offline demo", "试试离线演示")}</button></div>`;
  }
  function runTable(rows) {
    if (!rows.length) return view.overview?.sessions.length ? '<div class="empty">'+t("No matching runs", "没有符合条件的记录")+'</div>' : emptyRuns();
    return `<div class="table-scroll"><table class="run-table"><thead><tr><th scope="col">${t("Run ID", "任务编号")}</th><th scope="col">${t("Last updated", "最近更新")}</th><th scope="col">${t("Steps", "步骤")}</th><th scope="col">${t("Cost", "费用")}</th><th scope="col">${t("Status", "状态")}</th><th scope="col"><span class="sr-only">${t("Details", "详情")}</span></th></tr></thead><tbody>${rows.map(s => `<tr data-run="${esc(s.id)}"><td><a class="task-title" href="${url("detail",s.id)}" title="${esc(s.id)}">${esc(s.id)}</a></td><td class="run-id"><time datetime="${esc(s.updated_at)}">${when(s.updated_at)}</time></td><td class="tiny">${quantity(s.steps, "step", "步")}</td><td class="run-id">${costHtml(s)}</td><td>${status(s.status)}</td><td><a class="row-open" href="${url("detail",s.id)}" aria-label="${t("View run","查看")} ${esc(s.id)}">${icon("right")}</a></td></tr>`).join("")}</tbody></table></div>`;
  }
  function footer() {
    const modelNames = config.models ? [config.models.weak?.model,config.models.strong?.model].filter(Boolean).map(esc).join(" / ") : "";
    return `<footer class="dashboard-foot"><span class="foot-config">${icon("chip")}${view.scope === "demo" ? t("Demo models", "离线演示模型") : modelNames || t("Local gateway", "本地模型网关")}</span><button class="panel-link" data-action="refresh">${icon("refresh")} ${t("Refresh", "刷新数据")}</button></footer>`;
  }
  function sessions() {
    return head(t("Run history", "运行记录"),t("Search by run ID or open a run to inspect its model calls and reviews.", "按任务编号搜索。打开一条记录，查看每一步的模型调用和审核结果。"),scopeControl()+btn(t("Refresh", "刷新"),"refresh","refresh")) +
      `<div class="filter-bar"><label class="field">${icon("search")}<input type="search" id="session-search" placeholder="${t("Search by run ID", "搜索任务编号")}" aria-label="${t("Search by run ID", "搜索任务编号")}" value="${esc(view.query)}"></label><label class="select-wrap"><select data-control="status" aria-label="${t("Run status", "任务状态")}">${[["all",t("All statuses", "全部状态")],["open",t("Unrated", "未标记")],["success",t("Passed", "成功")],["failed",t("Failed", "失败")]].map(([k,v]) => `<option value="${k}" ${view.status === k ? "selected" : ""}>${v}</option>`).join("")}</select>${icon("down")}</label></div><section id="run-list" aria-label="${t("Runs", "任务列表")}"></section>${footer()}`;
  }
  function list() {
    const el = main.querySelector("#run-list");
    if (!el) return;
    const rows = view.overview.sessions.filter(s => (view.status === "all" || s.status === view.status) && s.id.toLowerCase().includes(view.query.trim().toLowerCase()));
    const max = Math.max(1,Math.ceil(rows.length/12));
    view.listPage = Math.min(max, Math.max(1,view.listPage));
    el.innerHTML = runTable(rows.slice((view.listPage-1)*12,view.listPage*12)) +
      (rows.length ? `<div class="page-controls"><span class="tiny">${en ? quantity(rows.length,"run","条记录") : `共 ${count(rows.length)} 条记录`}</span><div class="card-actions"><button class="btn" data-page="-1" aria-label="${t("Previous page","上一页")}" ${view.listPage===1 ? "disabled" : ""}>${icon("left")}</button><span class="run-id">${view.listPage} / ${max}</span><button class="btn" data-page="1" aria-label="${t("Next page","下一页")}" ${view.listPage===max ? "disabled" : ""}>${icon("right")}</button></div></div>` : "");
  }

  const reasonText = reason => reasons[reason] || reason || t("Not recorded", "未记录");
  function taskAssessment(step, compact = false) {
    const a = step.task_assessment;
    if (!a || step.worker === "delegate") return "";
    const source = taskSources[a.source];
    const summary = [taskKinds[a.kind], taskLevels[a.complexity],
      a.estimated_steps && t(`Est. ${a.estimated_steps} steps`, `预计 ${a.estimated_steps} 步`)].filter(Boolean).join(" · ");
    const suggestion = a.initial_route === "strong" ? t("Large model","大模型") : t("Small model","小模型");
    if (compact) {
      const start = t(`Suggested start · ${suggestion}`, `建议首步 · ${suggestion}`);
      return `<div class="task-assessment">${esc([source, summary, start].filter(Boolean).join(" · "))}</div>`;
    }
    const signals = Array.isArray(a.signals) ? a.signals.map(key => taskSignals[key]).filter(Boolean) : [];
    return `<div class="task-assessment">
      <div><b>${t("Task assessment","任务评估")}</b> · ${esc(source)}</div>
      <div>${esc(summary)}${signals.length ? `<small>${t("Signals","判断依据")} · ${esc(signals.join(en ? ", " : "、"))}</small>` : ""}</div>
      <div class="task-routing"><div>${t("Suggested start","建议首步")} · <b>${suggestion}</b></div>
        <div>${t("Actual route","实际路由")} · <b>${routeInfo[step.route]?.title || t("Unknown","未知")}</b></div></div>
    </div>`;
  }
  function callsTable(calls) {
    if (!calls.length) return '<p class="tiny">'+t("No calls recorded for this step.", "这一步没有模型调用记录。")+'</p>';
    return `<div class="table-scroll"><table class="call-table"><thead><tr><th scope="col">${t("Phase / model", "阶段 / 模型")}</th><th scope="col">${t("Input tokens", "输入 token")}</th><th scope="col">${t("Output tokens", "输出 token")}</th><th scope="col">${t("Cost", "费用")}</th><th scope="col">${t("Status", "状态")}</th></tr></thead><tbody>${calls.map(c => {
      const role = c.role === "weak" ? t("Small model", "小模型") : c.role === "strong" ? t("Large model", "大模型") : t("Model", "模型");
      const error = c.invalid_reason === "invalid task classification" ? t("Used local rules instead.","已改用本地规则。") : systemText(c.invalid_reason);
      return `<tr><td><strong>${esc(phases[c.phase] || c.phase || t("Not recorded", "未记录"))}</strong> <span class="tiny">${role}${c.attempt > 1 ? t(` · Attempt ${count(c.attempt)}`, ` · 第 ${count(c.attempt)} 次`) : ""}</span>${c.model ? '<small class="call-model">'+esc(c.model)+'</small>' : ""}${error ? '<small class="call-error">'+esc(error)+'</small>' : ""}${c.handoff_reason ? '<small class="call-model">'+t("Takeover reason", "接手原因")+' · '+esc(c.handoff_reason)+'</small>' : ""}</td><td class="mono">${count(c.input_tokens)}</td><td class="mono">${count(c.output_tokens)}</td><td class="mono">${usd(c.cost_usd)}</td><td>${status(c.status,callStatus(c))}</td></tr>`;
    }).join("")}</tbody></table></div>`;
  }
  function segmentsView(step) {
    const parts = step.segments || [];
    if (!parts.length) return '<p class="tiny">'+t("No segment reviews recorded.", "这一步没有片段审核记录。")+'</p>';
    return `<ul class="segment-list">${parts.map(p => `<li><div><code>${esc(p.id || "—")}</code> ${esc(p.label || p.kind || "")}</div><span class="seg-state seg-${["repaired","accepted"].includes(p.status) ? p.status : "other"}">${esc(statusNames[p.status] || p.status || t("Not recorded", "未记录"))}</span>${p.reason ? '<p>'+esc(systemText(p.reason))+'</p>' : ""}</li>`).join("")}</ul>`;
  }
  function tracePlot(steps, saved) {
    if (!steps.length) return "";
    const routes = [
      {key:"weak", ...routeInfo.weak}, {key:"review", ...routeInfo.review},
      {key:"strong", ...routeInfo.strong}
    ];
    const keys = steps.map(step => Object.hasOwn(routeInfo,step.route) ? step.route : "unknown");
    if (keys.includes("unknown")) routes.push({key:"unknown",title:t("Unknown route", "路径未知"),css:"unknown"});
    const laneFor = key => routes.findIndex(lane => lane.key === key);
    const width = steps.length * 60, height = routes.length * 38;
    const x = i => 60*i + 30, y = i => 38*laneFor(keys[i]) + 19;
    const ids = steps.map(step => String(step.index));
    const selected = saved && ids.includes(saved.selected) ? saved.selected : ids[0];
    const cursor = saved && ids.includes(saved.cursor) ? saved.cursor : selected;
    let switches = 0;
    let connections = "";
    for (let i = 1; i < steps.length; i++) {
      if (keys[i-1] === "unknown" || keys[i] === "unknown") continue;
      const from = x(i-1), to = x(i), middle = (from+to)/2;
      const same = keys[i] === keys[i-1];
      if (!same) switches++;
      const line = same ? `M${from} ${y(i)} H${to}` :
        `M${from} ${y(i-1)} C${middle} ${y(i-1)},${middle} ${y(i)},${to} ${y(i)}`;
      connections += `<path data-trace-edge="${esc(ids[i])}" class="${same ? routes[laneFor(keys[i])].css : "handoff"}" d="${line}"/>`;
    }
    const controls = steps.length > 10 ? `<label class="trace-picker">${t("Jump to step", "定位步骤")} <select data-trace-picker>${steps.map((s,i) =>
      `<option value="${esc(ids[i])}" ${ids[i] === selected ? "selected" : ""}>${t(`Step ${esc(ids[i])}`, `第 ${esc(ids[i])} 步`)} · ${routes[laneFor(keys[i])].title}</option>`).join("")}</select></label>` : "";
    const nodes = steps.map((s,i) => {
      const lane = routes[laneFor(keys[i])], id = esc(ids[i]);
      const label = t(`Step ${id}, ${lane.title}`,`第 ${id} 步，${lane.title}`);
      return `<button type="button" class="trace-node ${lane.css}" data-trace-node="${id}" style="left:${(i+.5)/steps.length*100}%;top:${y(i)}px" aria-label="${label}${t(", open details","，打开详情")}" title="${label}" aria-controls="trace-step-${id}" ${ids[i] === selected ? 'aria-current="step"' : ""} tabindex="${ids[i] === cursor ? 0 : -1}"><i aria-hidden="true"></i></button>`;
    }).join("");
    const guides = routes.map((r,i) =>
      `<line x1="0" y1="${38*i+19}" x2="${width}" y2="${38*i+19}"/>`).join("");
    return `<section class="route-timeline" aria-labelledby="timeline-title">
      <header class="timeline-head"><div><h2 id="timeline-title">${t("Routing timeline", "模型切换记录")}</h2><p>${t("Select a step to see the calls and review decisions.", "点选图上的步骤，查看模型调用和审核结果。")}</p></div>
      <div class="timeline-tools">${controls}<span class="timeline-total">${icon("route")}<strong>${count(switches)}</strong> ${routes.length > 3 ? t("known route changes","次可确认的路径切换") : t(switches === 1 ? "route change" : "route changes","次路径切换")}</span><button class="chat-preview" data-action="replay">${icon("play")}${t("Replay steps", "回放步骤")}</button></div></header>
      <div class="timeline-frame"><div class="timeline-rail" aria-hidden="true">${routes.map(r =>
        `<div class="${r.css}"><i></i>${r.title}</div>`).join("")}<span>${t("Steps", "步骤")}</span></div>
      <div class="timeline-scroll"><div class="timeline-canvas" style="--columns:${steps.length};--plot-height:${height}px;min-width:${steps.length*46}px">
        <div class="timeline-graph" role="group" aria-label="${t("Select a step with the arrow keys and press Enter for details", "用左右方向键选择步骤，按回车查看详情")}">
          <svg viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" aria-hidden="true" focusable="false"><g class="timeline-guides">${guides}</g><g class="timeline-lines">${connections}</g><path class="timeline-marker" pathLength="1"/></svg>${nodes}
        </div><div class="timeline-indices" aria-hidden="true">${ids.map(id => `<span>${esc(id)}</span>`).join("")}</div>
      </div></div></div><route-replay hidden></route-replay></section>`;
  }

  function highlightTraceEdge(node) {
    if (!node || document.hidden || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const graph = node.parentElement;
    const marker = graph.querySelector(".timeline-marker");
    for (const animation of marker.getAnimations()) animation.cancel();
    const edge = graph.querySelector('[data-trace-edge="'+CSS.escape(node.dataset.traceNode)+'"]');
    if (!edge) return;
    marker.setAttribute("d",edge.getAttribute("d"));
    marker.style.stroke = getComputedStyle(node).color;
    marker.animate([
      {strokeDashoffset:"1",opacity:.85},
      {strokeDashoffset:"0",opacity:.85,offset:.65},
      {strokeDashoffset:"0",opacity:0}
    ],{duration:380,easing:"ease-out"});
  }

  function selectTraceNode(id, moveCursor = true) {
    const plot = main.querySelector(".route-timeline");
    if (!plot) return null;
    const node = plot.querySelector('[data-trace-node="'+CSS.escape(String(id))+'"]');
    if (!node) return null;
    plot.querySelector('[aria-current="step"]')?.removeAttribute("aria-current");
    node.setAttribute("aria-current","step");
    if (moveCursor) {
      const prior = plot.querySelector('.trace-node[tabindex="0"]');
      if (prior) prior.tabIndex = -1;
      node.tabIndex = 0;
    }
    const picker = plot.querySelector("[data-trace-picker]");
    if (picker) picker.value = String(id);
    return node;
  }

  function showTraceStep(id) {
    if (!selectTraceNode(id)) return;
    const detail = document.getElementById("trace-step-"+id);
    if (!detail) return;
    main.querySelector("route-replay")?.close();
    if (detail.hidden) main.querySelector("trace-filter")?.reset();
    detail.open = true;
    const summary = detail.querySelector("summary");
    summary.focus({preventScroll:true});
    if (!document.hidden && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      detail.animate([{boxShadow:"0 0 0 2px #bd775d80"},{boxShadow:"0 0 0 0 transparent"}],
        {duration:380,easing:"ease-out"});
    }
    summary.scrollIntoView({block:"start",behavior:"instant"});
  }

  // Summarize recorded steps only. Playback never re-runs a tool or calls a model.
  function stepCaption(step) {
    const labels = {read_file:t("Read file", "读取文件"),write_file:t("Write file", "写入文件"),edit:t("Edit file", "编辑文件"),run_tests:t("Run tests", "运行测试"),
      glob:t("Find files", "查找文件"),grep:t("Search files", "检索内容"),delegate_readonly:t("Ask a subagent", "交给子 Agent 调查")};
    const tools = [...new Set((step.segments || []).filter(s=>s.kind==="tool_call")
      .map(s=>Object.hasOwn(labels,s.label) ? labels[s.label] : s.label))];
    const fix = step.segments?.find(s=>s.status==="repaired")?.reason;
    const verdict = step.status==="failed" ? t("Step failed", "这一步失败了") : step.repaired_segments ?
      t(`Revised ${quantity(step.repaired_segments,"segment","段")}`,`已修复 ${step.repaired_segments} 个片段`) : step.accepted_segments ?
      t(`Accepted ${quantity(step.accepted_segments,"segment","段")} as written`,`${step.accepted_segments} 个片段原样通过`) : "";
    const reason = verdict && step.reason==="review boundary" ? "" : reasonText(step.reason);
    return [step.worker==="delegate" ? t("Subagent", "子 Agent") : "",tools.join(en ? ", " : "、"),reason,verdict,systemText(fix)].filter(Boolean).join(" · ");
  }

  // Only fetch telemetry for the open conversation when it records a new step.
  class TraceDrawer extends HTMLElement {
    open(chat,trigger) {
      this.trigger = trigger;
      trigger.setAttribute("aria-expanded","true");
      this.hidden = false;
      this.innerHTML = `<header><h2>${t("Run trace", "运行轨迹")}</h2><button class="chat-quiet" aria-label="${t("Close trace", "关闭轨迹")}">${icon("x")}</button></header>
        <div class="drawer-totals" role="status">${t("Loading steps…", "正在读取步骤…")}</div>
        <div class="drawer-steps"></div>
        <a href="${url("detail",chat.id,"live")}">${t("View full run", "查看完整记录")}${icon("right")}</a>`;
      const close = this.querySelector("button");
      close.onclick = ()=>this.close();
      close.focus({preventScroll:true});
      this.life = new AbortController();
      document.addEventListener("keydown",event=>{
        if (event.key==="Escape" && !document.querySelector("dialog[open]")) this.close();
      },{signal:this.life.signal});
      this.sync(chat);
    }
    async sync(chat) {
      const routes = chat.recent_routes || [];
      const key = JSON.stringify(routes);
      if (key===this.last) return;
      this.last = key;
      const totals = this.querySelector(".drawer-totals");
      if (!routes.length) {
        totals.textContent = t("Waiting for the first step", "等待第一步执行");
        return;
      }
      this.req?.abort();
      const req = this.req = new AbortController();
      try {
        const data = await api("/api/sessions/"+encodeURIComponent(chat.id),{signal:req.signal});
        if (req.signal.aborted) return;
        const calls = data.steps.flatMap(s=>s.calls || []);
        totals.innerHTML = `<span>${quantity(data.steps.length,"step","步")} · ${quantity(calls.length,"call","次调用")}</span><span>${t("Est.", "预估")} ${costHtml(data)}</span>`;
        const list = this.querySelector(".drawer-steps");
        const follow = list.scrollHeight - list.scrollTop - list.clientHeight < 60;
        // Append completed steps; preserve expansions, keyboard focus and scroll position.
        for (const s of data.steps.slice(list.childElementCount)) {
          const lane = routeInfo[s.route];
          list.insertAdjacentHTML("beforeend",`<details class="drawer-step ${lane?.css || ""}">
            <summary><strong>${String(s.index).padStart(2,"0")} · ${lane?.title || t("Unknown route", "路径未知")}</strong>
            <span>${ms(s.duration_ms)} ${icon("down")}</span><p>${esc(stepCaption(s))}</p></summary>
            ${taskAssessment(s)}
            ${(s.calls || []).map(call=>`<div class="drawer-call">
              <div>${esc(phases[call.phase] || call.phase)} · ${esc(callStatus(call))}</div>
              <b>${esc(call.model)}</b><small>${t("In", "输入")} ${count(call.input_tokens)} · ${t("Out", "输出")} ${count(call.output_tokens)} token · ${costHtml(call)}</small>
            </div>`).join("")}</details>`);
        }
        if (follow) list.scrollTop = list.scrollHeight;
      } catch(error) {
        if (!req.signal.aborted) {
          totals.textContent = t("Couldn’t load the trace · ", "未能加载运行轨迹 · ")+error.message;
          this.last = null;
        }
      }
    }
    close() {
      this.disconnectedCallback();
      this.hidden = true;
      this.trigger.setAttribute("aria-expanded","false");
      this.trigger.focus({preventScroll:true});
      this.replaceChildren();
    }
    disconnectedCallback() {
      this.last = null;
      this.life?.abort();
      this.req?.abort();
    }
  }
  customElements.define("trace-drawer",TraceDrawer);

  // The offline player has access to the exercise's real drafts and file receipts.
  // Recorded sessions keep their existing metadata-only player.
  function demoEvidence(frame,finished) {
    const item=frame[0], line=source=>esc(source.trim().split("\n").at(-1).trim());
    const changed=frame.find(f=>f.tool==="write_file" && f.draft!==f.written);
    if(changed){
      const kept=frame.find(f=>f.tool==="write_file" && f.draft===f.written);
      return {
        title:t("Corrected before writing","写入前修正草稿"),
        detail:kept && changed.file==="triple_value.py"?
          t("The reviewer kept double() intact and fixed the multiplier in triple().","审核保留了 double() 的实现，只修正了 triple() 的乘数。"):"",
        content:`<div class="demo-file">${icon("layers")}${esc(changed.file)}
          ${kept?`<small>${esc(kept.file)} · ${t("unchanged","原样通过")}</small>`:""}</div>
          <code class="demo-minus"><span>${t("Draft","草稿")}</span><b>−</b>${line(changed.draft)}</code>
          <code class="demo-plus"><span>${t("Reviewed","审核后")}</span><b>+</b>${line(changed.written)}</code>`
      };
    }
    if(item?.tool==="read_file"){
      const lines=item.excerpt?.map(s=>`<code>${esc(s.trim())}</code>`).join("");
      return {
        title:!item.ok?t("Checking test settings","查找测试配置"):
          item.file==="test_math.py"?t("Reading test expectations","读取测试要求"):t("Checking the saved file","核对写入结果"),
        detail:!item.ok?t("The requested settings file is missing from this project.","示例项目中没有找到这份测试配置。"):
          item.file==="test_math.py"?t("The small model reads the checks for double() and triple().","小模型从测试中读取 double() 和 triple() 的预期结果。"):
          t("The small model reads back the implementation saved on disk.","小模型重新读取写入磁盘的实现。"),
        content:`<div class="demo-file">${icon("list")}${esc(item.file)}</div>`+
          (lines || `<code>${t("File not found","未找到文件")}</code>`)
      };
    }
    if(item?.tool==="run_tests"){
      return {
        title:t("Running the tests","运行测试"),
        detail:t("After two missing files, the large model takes over and runs unittest.","连续两次查找文件失败后，大模型接手并运行 unittest。"),
        content:`<div class="demo-file">${icon("chip")}unittest</div>
          <code>$ python -m unittest discover</code>
          <code class="${item.passed?"demo-plus":"demo-minus"}">${item.passed?t("Tests passed","测试通过"):t("Tests failed","测试未通过")}</code>`
      };
    }
    if(!item && finished){
      const passed=finished==="success";
      return {
        title:passed?t("Both functions verified","两个函数都通过验证"):t("Verification failed","验证未通过"),
        detail:passed?t("Both saved files match the expected code and the test suite passed.","两个文件都符合预期，项目测试也已通过。"):t("Open the run to inspect the recorded results.","打开记录，查看本轮执行结果。"),
        content:`<div class="demo-file">${icon("shield")}${t("Final check","最终验收")}</div>
          <code>double_value.py · triple_value.py</code>
          <code class="${passed?"demo-plus":"demo-minus"}">${passed?t("Files and tests passed","文件与测试均通过"):t("Run failed","任务失败")}</code>`
      };
    }
    return null;
  }
  class RouteReplay extends HTMLElement {
    async startDemo(trigger) {
      if (trigger.disabled) return;
      trigger.disabled = true;
      trigger.setAttribute("aria-busy","true");
      try {
        const demo = await api("/api/demo",{method:"POST"});
        const data = await api("/api/sessions/"+encodeURIComponent(demo.session_id)+"?scope=demo");
        if (this.isConnected && trigger.isConnected && !this.closest("[hidden].chat-empty-view")) this.start(data,trigger,demo);
      } catch (error) {
        if (this.isConnected) info(t("The offline demo did not finish · ", "离线演示未完成 · ")+error.message);
      } finally {
        trigger.disabled = false;
        trigger.removeAttribute("aria-busy");
      }
    }
    mountOutline(options) {
      const history=this.closest(".chat-layout")?.querySelector(".chat-history");
      if(!history)return;
      const outline=document.createElement("section");
      outline.className="demo-outline";
      outline.innerHTML=`<h2>${icon("route")}${t("Demo steps","演示步骤")}</h2>`;
      this.steps.forEach((step,i)=>{
        const frame=this.demo.frames[i], first=frame[0];
        const label=!first?t("Verify delivery","确认交付结果"):
          first.tool==="write_file"?t("Review drafts","审核草稿"):
          first.tool==="run_tests"?t("Run tests","运行测试"):first.file;
        const button=document.createElement("button");
        button.type="button";
        button.className=routeInfo[step.route].css;
        button.innerHTML=`<span>${i+1}</span>${esc(label)}`;
        button.addEventListener("click",()=>this.seek(i),options);
        outline.append(button);
      });
      history.after(outline);
      this.outline=outline;
    }
    start(data,trigger,demo) {
      if (!data?.steps?.length) return info(t("No steps to replay yet", "还没有可回放的步骤"));
      this.trigger = trigger;
      trigger.setAttribute("aria-expanded","true");
      this.steps = data.steps;
      this.diagram = this.parentElement.querySelector("chat-route-instrument");
      this.demo = this.diagram && demo?.frames?.length===this.steps.length ? demo : null;
      this.toggleAttribute("data-exercise",!!this.demo);
      this.hidden = false;
      this.innerHTML = `${this.demo?'<div class="demo-inspect" aria-live="off"></div>':""}<div class="replay-bar">
        <div class="replay-controls">
          <button data-move="prev" aria-label="${t("Previous step", "上一步")}">${icon("left")}</button>
          <button data-move="play"></button>
          <button data-move="next" aria-label="${t("Next step", "下一步")}">${icon("right")}</button>
        </div>
        <div class="replay-summary" role="status" aria-atomic="true"></div>
        ${this.diagram ? `<a href="${url("detail",data.id,"demo")}">${t("View run", "查看记录")}${icon("right")}</a>` : ""}
        <button data-move="close" aria-label="${t("Close replay", "关闭回放")}">${icon("x")}</button>
      </div>
      ${this.demo?`<div class="demo-chapters" role="group" aria-label="${t("Jump to step","定位回放步骤")}">
        ${this.steps.map((step,i)=>{
          const lane=routeInfo[step.route];
          const title=t(`Step ${i+1} · ${lane.title}`,`第 ${i+1} 步 · ${lane.title}`);
          return `<button type="button" class="${lane.css}" data-chapter="${i}" aria-label="${title}" title="${title}"><span>${i+1}</span></button>`;
        }).join("")}</div>`:`<input type="range" min="1" max="${this.steps.length}" step="1" aria-label="${t("Jump to step", "定位回放步骤")}">`}`;
      this.life = new AbortController();
      const options = {signal:this.life.signal};
      if(this.demo)this.mountOutline(options);
      this.diagram?.addEventListener("instrument-select",()=>this.close(true),options);
      document.addEventListener("visibilitychange",()=>{if(document.hidden)this.pause();},options);
      matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change",e=>{if(e.matches)this.pause();},options);
      document.addEventListener("keydown",event=>{
        if (event.key==="Escape" && !document.querySelector("dialog[open]")) this.close();
      },options);
      this.addEventListener("click",event=>{
        const chapter=event.target.closest("[data-chapter]");
        if(chapter)return this.seek(Number(chapter.dataset.chapter));
        const move = event.target.closest("[data-move]")?.dataset.move;
        if (move==="close") this.close();
        if (move==="prev" || move==="next") this.seek(this.pos+(move==="next"?1:-1));
        if (move==="play") {
          if (this.timer) this.pause();
          else this.seek(this.pos===this.steps.length-1?0:this.pos,true);
        }
      },options);
      this.addEventListener("keydown",event=>{
        if(!event.target.closest("[data-chapter]"))return;
        const last=this.steps.length-1;
        const moves={ArrowLeft:Math.max(0,this.pos-1),ArrowRight:Math.min(last,this.pos+1),Home:0,End:last};
        if(!Object.hasOwn(moves,event.key))return;
        event.preventDefault();
        this.seek(moves[event.key]);
        this.querySelector("[aria-current=step]").focus();
      },options);
      this.addEventListener("input",e=>this.seek(Number(e.target.value)-1),options);
      this.seek(0,!matchMedia("(prefers-reduced-motion: reduce)").matches && !document.hidden);
      this.querySelector("[data-move=play]").focus({preventScroll:true});
    }
    setPlayButton() {
      const play = this.querySelector("[data-move=play]");
      const label = this.timer ? t("Pause", "暂停回放") : this.pos===this.steps.length-1 ? t("Replay", "重新回放") : t("Play", "播放步骤");
      play.setAttribute("aria-label",label);
      play.title = label;
      play.innerHTML = icon(this.timer ? "pause" : "play");
    }
    pause() {
      clearTimeout(this.timer);
      this.timer = null;
      this.setPlayButton();
    }
    seek(pos,auto=false) {
      clearTimeout(this.timer);
      this.pos = pos;
      const step = this.steps[pos];
      if (!step) return;
      const lane = routeInfo[step.route];
      const last = pos===this.steps.length-1;
      const progress = t(`Step ${pos+1} of ${this.steps.length}`, `第 ${pos+1} / ${this.steps.length} 步`);
      const title = (this.diagram ? t("Offline demo · ", "离线演示 · ") : "")+progress+" · "+(lane?.title || t("Unknown route", "路径未知"));
      const caption = stepCaption(step);
      this.className = lane?.css || "unknown";
      if(this.demo){
        const evidence=demoEvidence(this.demo.frames[pos],last && this.demo.status);
        const inspect=this.querySelector(".demo-inspect");
        inspect.innerHTML=evidence?`<div class="demo-story">
          <div class="demo-lane">${icon(lane.icon)}${esc(lane.title)}</div>
          <strong>${evidence.title}</strong><span>${esc(evidence.detail || caption)}</span>
        </div><div class="demo-code">${evidence.content}</div>`:"";
        this.querySelector(".replay-summary").innerHTML=`<strong>${t("Offline demo","离线演示")}</strong><span>${progress}</span><span class="sr-only">${esc(lane.title+" · "+caption)}</span>`;
        const highlight=(button,i)=>{
          if(i===pos)button.setAttribute("aria-current","step");
          else button.removeAttribute("aria-current");
          if(button.hasAttribute("data-chapter"))button.tabIndex=i===pos?0:-1;
          button.classList.toggle("seen",i<=pos);
        };
        this.querySelectorAll("[data-chapter]").forEach(highlight);
        this.outline?.querySelectorAll("button").forEach(highlight);
      }else{
        this.querySelector(".replay-summary").innerHTML = `<strong>${esc(title)}</strong><span title="${esc(caption)}">${esc(caption)}</span>${taskAssessment(step,true)}`;
        const slider = this.querySelector("input");
        slider.value = pos+1;
        slider.style.setProperty("--progress", (last ? 100 : pos*100/(this.steps.length-1))+"%");
        slider.setAttribute("aria-valuetext",title);
      }
      this.querySelector("[data-move=prev]").disabled = pos===0;
      this.querySelector("[data-move=next]").disabled = last;
      if (this.diagram) this.diagram.choose(step.route,false);
      else {
        const node = selectTraceNode(step.index);
        if (node) {
          const scroll = node.closest(".timeline-scroll");
          scroll.scrollLeft = node.offsetLeft-scroll.clientWidth/2;
          highlightTraceEdge(node);
        }
      }
      const duration=this.demo && step.repaired_segments ? 4200 : 2400;
      this.timer = auto && !last ? setTimeout(()=>this.seek(pos+1,true),duration) : null;
      this.setPlayButton();
    }
    close(manual=false) {
      if (this.hidden) return;
      if (this.contains(document.activeElement)) this.trigger.focus({preventScroll:true});
      this.trigger.setAttribute("aria-expanded","false");
      this.hidden = true;
      if (!manual) this.diagram?.choose("",false);
      this.disconnectedCallback();
      this.replaceChildren();
    }
    disconnectedCallback() {
      this.life?.abort();
      this.outline?.remove();
      this.outline=null;
      clearTimeout(this.timer);
    }
  }
  customElements.define("route-replay",RouteReplay);

  function stepView(step, open) {
    const calls = step.calls || [];
    const repairs = calls.filter(c => c.phase === "postcheck_repair").length;
    const invalid = calls.filter(c => c.phase === "review" && c.status === "invalid").length;
    const summary = [step.reviewed_segments > 0 ? t(`${count(step.reviewed_segments)} reviewed`, `审核 ${count(step.reviewed_segments)} 段`) : "", step.repaired_segments > 0 ? t(`${count(step.repaired_segments)} revised`, `审核时修复 ${count(step.repaired_segments)} 段`) : "", repairs ? t(quantity(repairs,"follow-up fix","次"), `验证后修复 ${count(repairs)} 次`) : "", invalid ? t(quantity(invalid,"invalid review","次"), `审核结果无效 ${count(invalid)} 次`) : ""].filter(Boolean).join(" · ");
    return `<details class="trace-step" id="trace-step-${esc(step.index)}" data-step="${esc(step.index)}" ${open ? "open" : ""}><summary>
      <span class="step-index">${String(step.index).padStart(2,"0")}</span><span class="step-name">${routeTag(step.route)}<span class="step-reason">${esc(reasonText(step.reason))}</span></span>
      <span class="step-meta">${step.status === "failed" ? status("failed") : ""} <span class="mono">${ms(step.duration_ms)}</span><span class="mono">${costHtml(step)}</span></span>${icon("down")}</summary>
      <div class="step-body"><div class="step-context"><time datetime="${esc(step.created_at)}">${when(step.created_at)}</time>${step.worker === "delegate" ? `<span>${t("Subagent","子 Agent")}</span>` : ""}<span>${quantity(calls.length,"model call","次模型调用")}</span>${summary ? '<span>'+summary+'</span>' : ""}<button type="button" class="trace-return" data-trace-return="${esc(step.index)}">${t("Show on timeline", "在图中定位")}</button></div>
      ${taskAssessment(step)}
      <h3>${t("Model calls", "模型调用")}</h3>${callsTable(calls)}<h3>${t("Segment reviews", "片段审核结果")}</h3>${segmentsView(step)}</div></details>`;
  }
  function detail(data, opened, plotState) {
    const steps = data.steps;
    const calls = steps.flatMap(s => s.calls || []);
    const reviews = calls.filter(c => c.phase === "review").length;
    const repairs = calls.filter(c => c.phase === "postcheck_repair").length;
    const partial = data.unpriced_steps ? t(`Missing costs for ${quantity(data.unpriced_steps,"step","步")}`, `${count(data.unpriced_steps)} 步的费用不完整`) : view.scope==="demo" ? t("Simulated prices · USD", "按演示单价估算 · USD") : t("Based on recorded usage · USD", "按已记录用量估算 · USD");
    return head(t("Run details", "运行详情"),esc(data.id),btn(t("Refresh", "刷新"),"refresh","refresh"),true) +
      `<div class="trace-info"><div>${status(data.status)}<span>${t("Created", "创建于")} <time>${when(data.created_at)}</time></span><span>${t("Updated", "更新于")} <time>${when(data.updated_at)}</time></span>${data.elapsed_ms == null ? "" : "<span>" + t("Elapsed ", "总耗时 ") + ms(data.elapsed_ms) + "</span>"}</div>
        <label class="select-wrap"><select data-control="outcome" aria-label="${t("Set outcome", "标记任务结果")}">${[["open",t("Unrated", "未标记")],["success",t("Mark as passed", "标记为成功")],["failed",t("Mark as failed", "标记为失败")]].map(([k,v]) => `<option value="${k}" ${k === data.status ? "selected" : ""}>${v}</option>`).join("")}</select>${icon("down")}</label></div>
      <section class="metrics detail-metrics" aria-label="${t("Run metrics", "运行统计")}">${metric(t("Steps", "调度步骤"),"route",count(steps.length),t("","步"),quantity(calls.length,"model call","次模型调用"))}
      ${metric(t("Reviews and fixes", "审核与修复"),"layers",count(reviews),t(reviews === 1 ? "review" : "reviews","次审核"),t(quantity(repairs,"follow-up fix","次"), `验证后修复 ${count(repairs)} 次`))}
      ${metric(t("Estimated cost", "预估费用"),"coin",costHtml(data),"",partial)}</section>
      ${tracePlot(steps,plotState)}
      <section class="trace-panel"><div class="section-head"><h2>${t("Step details", "步骤轨迹")}</h2><span class="tiny">${t("In order", "按执行顺序")}</span></div>
        ${steps.length ? '<trace-filter></trace-filter>' : ""}
        ${steps.length ? steps.map((s,i) => stepView(s,opened ? opened.has(String(s.index)) : i === 0)).join("") :
        '<div class="state-empty empty">'+icon("clock")+'<strong>'+t("Waiting for the first step", "等待第一步执行")+'</strong><p>'+t("This page updates as calls come in.", "有新的调用记录时，页面会自动更新。")+'</p></div>'}</section>
      <footer class="dashboard-foot"><a class="panel-link" href="${url("sessions")}">${t("Back to run history", "返回运行记录")}</a><span>${scopeNames[view.scope]}</span></footer>`;
  }
  function paint(restore = false) {
    const opened = restore && view.page === "detail" ? new Set([...main.querySelectorAll("details[open]")].map(d => d.dataset.step)) : null;
    const active = document.activeElement;
    const activeStep = active?.closest("summary")?.parentElement.dataset.step;
    const search = active?.id === "session-search";
    const selection = search ? active.selectionStart : 0;
    const focusedLane = active?.closest("chat-route-instrument[overview]") && active.dataset.lane;
    const oldPlot = restore && view.page === "detail" ? main.querySelector(".route-timeline") : null;
    const plotState = oldPlot ? {
      selected: oldPlot.querySelector('[aria-current="step"]')?.dataset.traceNode,
      cursor: oldPlot.querySelector('.trace-node[tabindex="0"]')?.dataset.traceNode,
      left: oldPlot.querySelector(".timeline-scroll").scrollLeft,
      last: oldPlot.querySelector(".trace-node:last-child")?.dataset.traceNode
    } : null;
    if (view.page === "detail") {
      main.innerHTML = detail(view.detail,opened,plotState);
      if (plotState) {
        const scroll = main.querySelector(".timeline-scroll");
        if (scroll) scroll.scrollLeft = plotState.left;
        const last = main.querySelector(".trace-node:last-child");
        if (last && last.dataset.traceNode !== plotState.last && !document.hidden &&
            !matchMedia("(prefers-reduced-motion: reduce)").matches) {
          const box = last.getBoundingClientRect(), clip = scroll.getBoundingClientRect();
          if (box.left >= clip.left && box.right <= clip.right && box.bottom >= 0 && box.top < innerHeight) {
            last.querySelector("i").animate([{opacity:.35},{opacity:1}],{duration:320,easing:"ease-out"});
          }
        }
      }
    }
    else if (view.page === "sessions") { main.innerHTML = sessions(); list(); }
    else {
      const data = view.overview;
      main.innerHTML = overview(data);
      const shares = {};
      for (const key of Object.keys(routeInfo)) {
        shares[key] = data.metrics.steps > 0 && Number.isFinite(data.routes[key])
          ? pct(data.routes[key]/data.metrics.steps)+"%" : "—";
      }
      main.querySelector("chat-route-instrument[overview]").setDistribution(shares);
      showRoute();
    }
    const filter = main.querySelector("trace-filter");
    if (filter) filter.steps = view.detail.steps;
    document.title = ({overview:t("Overview", "调度总览"),sessions:t("Run history", "运行记录"),detail:t("Run details", "运行详情")})[view.page] + " · SpecHarness";
    navbar();
    document.querySelectorAll('[data-action="demo"]').forEach(b => b.disabled = demoPending);
    if (focusSearch || search) {
      const field = document.getElementById("session-search");
      if (field) {
        field.focus({preventScroll:!focusSearch});
        if (search) field.setSelectionRange(selection,selection);
        focusSearch = false;
      }
    } else if (restore && view.page === "detail" && active?.matches("[data-trace-node],[data-trace-return],[data-trace-picker],[data-control=outcome],[data-action=refresh]")) {
      const attr = ["data-trace-node","data-trace-return","data-trace-picker","data-control","data-action"].find(k => active.hasAttribute(k));
      main.querySelector("["+attr+'="'+CSS.escape(active.getAttribute(attr))+'"]')?.focus({preventScroll:true});
    } else if (activeStep && restore) main.querySelector('[data-step="'+CSS.escape(activeStep)+'"] summary')?.focus({preventScroll:true});
    else if (focusedLane && restore) main.querySelector('[overview] [data-lane="'+CSS.escape(focusedLane)+'"]')?.focus({preventScroll:true});
  }
  async function load(quiet = false) {
    const target = readLocation();
    const changed = view.scope !== target.scope || view.page !== target.page || view.id !== target.id;
    if (target.page !== "chat") window.SpecHarnessChat?.unmount();
    document.body.classList.toggle("chat-mode",target.page === "chat");
    document.body.classList.toggle("overview-mode",target.page === "overview");
    if (changed) {
      Object.assign(view,target,{route:"all",overview:null,detail:null,query:"",status:"all",listPage:1});
      signature = "";
      document.body.classList.remove("nav-open");
      document.querySelector(".mobile-menu").setAttribute("aria-expanded","false");
      navbar();
    }
    if (target.page === "chat") {
      ++pending;
      navbar();
      document.title = t("Chat · SpecHarness", "对话 · SpecHarness");
      await window.SpecHarnessChat.mount(main,target.id);
      return;
    }
    if (changed || !signature) main.setAttribute("aria-busy","true");
    if (changed) main.innerHTML = '<div class="initial-loading" role="status">'+t("Loading runs…","正在读取运行数据…")+'</div>';
    const rev = ++pending;
    try {
      const suffix = "?scope="+view.scope;
      const [data, settings] = await Promise.all([
        api(view.page === "detail" ? "/api/sessions/"+encodeURIComponent(view.id)+suffix : "/api/overview"+suffix),
        view.scope === "live" && view.page === "overview" ? api("/api/config").catch(() => null) : null
      ]);
      if (rev !== pending) return;
      if (view.page === "detail") view.detail = data; else view.overview = data;
      if (settings) config.models = {weak:{model:settings.weak?.model},strong:{model:settings.strong?.model}};
      const next = JSON.stringify([target,data,config.models]);
      if (signature !== next || !quiet || focusSearch) paint(Boolean(signature));
      signature = next;
      main.setAttribute("aria-busy","false");
    } catch(error) {
      if (rev !== pending) return;
      main.setAttribute("aria-busy","false");
      if (quiet && signature) { info(t("Couldn’t refresh · ", "自动刷新失败 · ")+error.message); return; }
      signature = "";
      main.innerHTML = head(t("Couldn’t load run history", "无法加载运行记录"),esc(error.message),btn(t("Retry", "重试"),"refresh","refresh")) + '<a class="panel-link" href="'+url("overview")+'">'+t("Back to overview","返回调度总览")+'</a>';
    }
  }
  async function runDemo() {
    if (demoPending) return;
    guide.close();
    demoPending = true;
    document.querySelectorAll('[data-action="demo"]').forEach(b => b.disabled = true);
    info(t("Running the offline demo…", "正在运行离线演示…"));
    try {
      const result = await api("/api/demo",{method:"POST"});
      if (!result.session_id) throw new Error(t("The demo didn’t return a run ID.", "没有收到演示任务编号。"));
      openSession(result.session_id,"demo");
      info(t("Offline demo complete", "离线演示已完成"));
    } catch(e) { info(t("Demo stopped · ", "演示未完成 · ")+e.message); }
    finally {
      demoPending = false;
      document.querySelectorAll('[data-action="demo"]').forEach(b => b.disabled = false);
    }
  }
  function searchRuns() {
    if (view.page === "chat") { window.SpecHarnessChat.search(); return; }
    focusSearch = true;
    if (view.page === "sessions") { main.querySelector("#session-search")?.focus(); focusSearch = false; }
    else navigate("sessions");
  }
  function setup(target) {
    if (guide.open) guide.close();
    closeMenu();
    if (typeof window.SpecHarnessSetup?.open === "function") window.SpecHarnessSetup.open(target);
    else info(t("Couldn’t open model settings. Refresh the page and try again.", "无法打开模型配置，请刷新页面后重试。"));
  }
  function closeMenu() {
    document.body.classList.remove("nav-open");
    document.querySelector(".mobile-menu").setAttribute("aria-expanded","false");
  }
  document.addEventListener("click",event => {
    const routeButton=event.target.closest(".route-breakdown [data-route-filter]");
    if(routeButton){
      main.querySelector("chat-route-instrument[overview]")?.activate(routeButton.dataset.routeFilter);
      return;
    }
    const summary = event.target.closest(".trace-step > summary");
    if (summary) {
      main.querySelector("route-replay")?.close();
      selectTraceNode(summary.parentElement.dataset.step);
    }
    const el = event.target.closest("button,a,tr[data-run]");
    if (!el) return;
    if (el.hasAttribute("data-trace-node")) { showTraceStep(el.dataset.traceNode); return; }
    if (el.hasAttribute("data-trace-return")) {
      main.querySelector("route-replay")?.close();
      const node = selectTraceNode(el.dataset.traceReturn);
      node?.focus({preventScroll:true});
      node?.scrollIntoView({block:"center",inline:"nearest",behavior:"instant"});
      highlightTraceEdge(node);
      return;
    }
    if (el.matches("a[href='#main']")) {event.preventDefault(); main.focus(); return;}
    if (el.dataset.setup) {setup(el.dataset.setup); return;}
    if (el.dataset.nav) {closeMenu(); return;}
    if (el.dataset.page) {view.listPage += Number(el.dataset.page); list(); return;}
    if (el.dataset.run && !event.ctrlKey && !event.metaKey) {openSession(el.dataset.run,view.scope); return;}
    switch (el.dataset.action) {
      case "replay": {
        const replay = main.querySelector("route-replay");
        if (replay.hidden) replay.start(view.detail,el);
        else replay.close();
        break;
      }
      case "demo": runDemo(); break;
      case "evaluation": window.SpecEvaluation.open({api,icon,esc}); break;
      case "launch":
      case "open-chat":
        if (guide.open) guide.close();
        navigate("chat");
        break;
      case "refresh": load(); break;
      case "search": searchRuns(); break;
      case "help": closeMenu(); guide.showModal(); break;
      case "close-help": guide.close(); break;
      case "menu": {
        const open = document.body.classList.toggle("nav-open");
        document.querySelector(".mobile-menu").setAttribute("aria-expanded",String(open));
        break;
      }
    }
  });
  main.addEventListener("overview-route-change", e => {
    if (view.page !== "overview" || view.route === e.detail) return;
    if (e.detail !== "all" && !Object.hasOwn(routeInfo,e.detail)) return;
    view.route = e.detail;
    showRoute();
  });
  document.addEventListener("input", e => { if (e.target.id === "session-search") {view.query=e.target.value; view.listPage=1; list();} });
  document.addEventListener("change", async e => {
    const el = e.target;
    if (el.hasAttribute("data-trace-picker")) { showTraceStep(el.value); return; }
    if (el.dataset.control === "scope") {navigate(view.page === "detail" ? "overview" : view.page,"",el.value); return;}
    if (el.dataset.control === "status") {view.status=el.value; view.listPage=1; list(); return;}
    if (el.dataset.control === "outcome" && !el.disabled) {
      const id = view.id, scope = view.scope;
      el.disabled = true;
      try {
        await api("/api/sessions/"+encodeURIComponent(id)+"/outcome?scope="+scope,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({status:el.value})});
        info(t("Run outcome updated", "任务结果已更新"));
      } catch(error) {info(error.message);}
      finally {if (view.id === id && view.scope === scope) await load();}
    }
  });
  document.addEventListener("keydown", e => {
    if (e.target.matches(".trace-node") && ["ArrowLeft","ArrowRight","Home","End"].includes(e.key)) {
      const buttons = e.target.parentElement.querySelectorAll(".trace-node");
      let next;
      if (e.key === "Home") next = buttons[0];
      else if (e.key === "End") next = buttons[buttons.length-1];
      else next = e.key === "ArrowRight" ? e.target.nextElementSibling : e.target.previousElementSibling;
      e.preventDefault();
      if (!next?.matches(".trace-node")) return;
      e.target.tabIndex = -1;
      next.tabIndex = 0;
      next.focus({preventScroll:true});
      next.scrollIntoView({block:"nearest",inline:"nearest",behavior:"instant"});
      highlightTraceEdge(next);
      return;
    }
    if (e.key === "Escape") closeMenu();
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k" && !document.querySelector("dialog[open]")) {e.preventDefault(); searchRuns();}
  });
  function stopTraceAnimations() {
    for (const animation of document.getAnimations()) {
      if (animation.effect?.target?.matches(".trace-step,.trace-node i,.timeline-marker")) animation.cancel();
    }
  }
  document.addEventListener("visibilitychange", () => { if (document.hidden) stopTraceAnimations(); });
  matchMedia("(prefers-reduced-motion: reduce)").addEventListener("change", e => { if (e.matches) stopTraceAnimations(); });
  guide.addEventListener("click", e => {if (e.target === guide && !e.target.closest(".guide-head,.guide-steps")) {
    const r=guide.getBoundingClientRect();
    if (e.clientX<r.left || e.clientX>r.right || e.clientY<r.top || e.clientY>r.bottom) guide.close();
  }});
  function locationChanged() {
    load();
    if (location.hash.split("?")[0] === "#settings") setup("models");
  }
  window.SpecHarnessDashboard = Object.freeze({refresh:() => load(),openSession});
  window.addEventListener("specharness:config-changed", () => load());
  window.addEventListener("hashchange", locationChanged);
  document.querySelectorAll("[data-glyph]").forEach(el => el.outerHTML = icon(el.dataset.glyph));
  locationChanged();
  setInterval(() => {if (view.page !== "chat" && !document.hidden && !document.querySelector("dialog[open]") && (view.page !== "detail" || view.detail?.status === "open" || !view.detail)) load(true);},7000);
})();

