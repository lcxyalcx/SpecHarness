(() => {
  "use strict";
  const {t,systemText,recoveryNames,preferences,adaptiveChecks} = window.SpecI18n;
  const paths = {
    play:'<path d="m8 5 11 7-11 7z" fill="currentColor"/>',
    code:'<path d="m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16"/>',
    flask:'<path d="M8 3h8m-6 0v7L4 19q-1 2 1 2h14q2 0 1-2l-6-9V3M8 14h8"/>',
    map:'<path d="m3 6 6-2 6 2 6-2v14l-6 2-6-2-6 2zM9 4v14m6-12v14"/>',
    plus:'<path d="M12 5v14M5 12h14"/>', pen:'<path d="m15 4 5 5M4 20l5-1 11-11a2 2 0 0 0-4-4L5 15z"/>',
    search:'<circle cx="10.5" cy="10.5" r="6.3"/><path d="m15.7 15.7 4.8 4.8"/>', bubble:'<path d="M20.5 11.5a8.4 8.4 0 0 1-8.5 8.2c-1.5 0-2.7-.2-3.8-.7l-4.9 1.3 1.3-4.7a8.1 8.1 0 0 1-.9-4.1 8.4 8.4 0 0 1 16.8 0Z"/>',
    folder:'<path d="M3.5 7a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/>',
    history:'<path d="M3 10a9 9 0 1 1 2 8m-2-8V5m0 5h5m4-3v5l3 2"/>', panel:'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M9 4v16"/>',
    arrow:'<path d="M12 19V5m-6 6 6-6 6 6"/>', stop:'<rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" stroke="none"/>',
    trace:'<circle cx="5" cy="12" r="2"/><circle cx="18" cy="5" r="2"/><circle cx="18" cy="19" r="2"/><path d="M7 12h2c4 0 3-7 7-7m-7 7c4 0 3 7 7 7"/>',
    close:'<path d="m6 6 12 12M18 6 6 18"/>', down:'<path d="m6 9 6 6 6-6"/>', tool:'<path d="m4 5 6 6-6 6m8 1h7"/>',
    shield:'<path d="m12 3 8 3v5c0 5-3 8-8 10-4-2-8-5-8-10V6z"/><path d="M12 8v5m0 3v.1"/>',
    target:'<path d="M20.8 10A9 9 0 1 1 14 3.2M16.8 11A5 5 0 1 1 13 7.2M12 12l5-5m0 0V4l3-2v2h2l-2 3z"/>',
    check:'<path d="m4 12 5 5L20 6"/>', copy:'<rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 6V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h1"/>',
    alert:'<path d="m11 4-8 14a1 1 0 0 0 1 2h16a1 1 0 0 0 1-2L13 4a1 1 0 0 0-2 0z"/><path d="M12 9v4m0 3v.2"/>',
    sliders:'<path d="M4 7h16M4 12h16M4 17h16M8 5v4m8 1v4m-5 1v4"/>', activity:'<path d="M2 12h5l3-8 4 16 3-8h5"/>'
  };
  const icon = key => '<svg class="chat-icon" viewBox="0 0 24 24" aria-hidden="true">'+(paths[key] || "")+'</svg>';
  const esc = value => String(value ?? "").replace(/[&<>"']/g,c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
  const labels = {running:t("Running","运行中"),waiting:t("Pending","待确认"),queued:t("Queued","排队中"),idle:t("Finished","已结束")};
  const newChatLabel = t("New chat","新对话");
  const generalChat = t("General chat","普通对话");
  const attachProject = t("Attach project","绑定项目");
  const stageOf = c => c.status==="idle" && c.last_kind===null ? "empty" : c.status;
  const seenUpdates = new Map();
  let stageFilter = "", outputs, templates, tasks;
  const routeNames = {
    weak:t("Small model","小模型直出"),review:t("Large model review","大模型审核"),
    strong:t("Large model takeover","大模型接手")
  };
  const active = value => value === "running" || value === "waiting" || value === "queued";
  const queueReason = c => c.queue_reason==="project"?t("Waiting for an overlapping project","等待同一项目或上下级目录的任务完成")
    :t("Waiting for a free slot","等待空闲执行名额");
  const link = id => "#chat/" + encodeURIComponent(id);
  const basename = path => String(path || "").replace(/[\\/]+$/,"").split(/[\\/]/).pop() || path;
  const drafts = new Map();
  const routingHelp = {
    quality:t("The large model reviews the entire draft. This can take longer and cost more.","大模型逐段审核草稿，可能需要更多时间和费用。"),
    balanced:t("Use your model settings. By default, review depends on risk, tool results and reply length.","沿用模型配置。默认根据风险、工具结果和回复长度决定审核范围。"),
    cost:t("Skip length-only reviews and extra spot checks.","不因回复长度单独触发审核，省去额外抽查。")
  };
  const adaptiveHelp = {
    quality:t("Always check requirement coverage and test for missed cases.","每次都核对需求覆盖，并补充反例。"),
    balanced:t("Probe bug fixes for missed cases. Check coverage for complex changes or weak evidence.","修复缺陷后补充反例，变更复杂或依据不足时核对需求覆盖。"),
    cost:t("Skip extra checks for simple fixes with enough evidence. High-risk changes still get coverage checks.","简单修复且依据充足时省去复验，高风险变更仍核对需求覆盖。")
  };
  const adaptiveNotice=t("Extra checks can add up to two large-model calls and cost more. New scripts and restores need separate approval.",
    "复验最多增加两次大模型调用和相应费用。新脚本和回退需单独确认。");
  const checkModes = {
    auto:[t("Auto","自动选择"),t("An independent agent tests multiple scenarios. For bugs, it tries extra examples if needed to reproduce the failure, then retests the fix.","多场景独立验收。修复缺陷时先复现，再复测，必要时补充反例。")],
    standard:[t("Standard","标准验收"),t("Check each requirement against project tests only.","仅使用项目测试逐项验收。")],
    independent:[t("Independent","独立验收"),t("An independent agent designs additional tests to run after edits.","独立验收 Agent 设计额外用例，在修改后运行。")],
    compare:[t("Before & after","前后对照"),t("Run independent tests before and after edits. Each bug must fail before and pass after.","修改前后都运行独立用例。每项缺陷都需先复现，再通过复测。")]
  };
  const recoveryHelp = {
    F:t("Retry up to twice. Repeated failures can switch to the large model.","最多修复两轮。重复失败时可切换到大模型。"),
    G:t("Stop and ask for your input if the first repair makes no progress.","首轮修复没有进展时停止，请你补充信息。"),
    H:t("If progress stalls, ask a separate agent to diagnose the failure before retrying. This adds a model call.",
        "若进展停滞，先请独立 Agent 诊断，再尝试修复。这会增加模型调用。"),
    I:t("If progress stalls, diagnose and try a new plan. Extra model calls may cost more. Restoring a better checkpoint always needs separate approval.",
        "若进展停滞，先独立诊断，再按新计划修复。额外模型调用可能增加费用。恢复更好的检查点始终需要单独确认。"),
    J:t("After the original checks pass, an independent agent looks for missed cases. Extra model calls may cost more. Any fixes share the two repair attempts.",
        "原有验收通过后，独立 Agent 会寻找遗漏的反例。额外调用可能增加费用。修复反例仍共用原有的两轮机会。"),
    K:t("Run the same pre-delivery checks as J. If a repair stalls, diagnose and try a new plan. Extra model calls may cost more. Restores require separate approval.",
        "与 J 一样在交付前复验反例。若修复停滞，先独立诊断，再换方案。额外调用可能增加费用，恢复检查点需单独确认。"),
    L:t("Map each behavior to tests. Always request new checks for gaps or key risks before delivery. Includes K’s repair strategy. Extra calls may cost more. Restores require approval.",
        "逐项核对需求与用例，交付前始终针对缺口或重点风险补充反例。沿用 K 的修复策略。额外调用可能增加费用，恢复检查点需单独确认。"),
    M:t("Use L’s checks unless every behavior has low risk and test evidence, each requirement has at least two distinct inputs and no repairs were needed. Extra calls may cost more. Restores require approval.",
        "逐项核对需求覆盖。仅当所有行为均为低风险且有验证依据、每项需求至少覆盖两个不同输入且无需修复时，才省去额外反例。其余同 L。额外调用可能增加费用，恢复检查点需单独确认。")
  };
  const fresh = () => ({text:"",project:"",policy:"balanced",acceptance:true,mode:"auto",recovery:"adaptive",request:null,sending:false,error:""});
  function draftFor(id) {
    if (!drafts.has(id)) drafts.set(id,{...fresh(),restoreStrategy:!!id});
    return drafts.get(id);
  }
  let area = null, generation = 0, timer = null, controller = null, chats = [], listSignature = "", detailSignature = "";
  let currentId = "", current = null, listError = "", detailError = "", query = "", stopPending = "", actionError = "", refreshOnce = false;
  let permissionBusy = new Set(), nodeCache = new Map(), collapsed = new Set();
  let folderPath = "", folderRequest = 0, mutation = 0;
  let historyLoaded = false;
  const find = selector => area?.querySelector(selector);
  async function request(path, payload, signal) {
    const options = {cache:"no-store",signal};
    if (payload !== undefined) Object.assign(options,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
    const r = await fetch(path,options);
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(systemText(data?.error?.message || data?.message || t(`Request failed (HTTP ${r.status})`,`请求失败（HTTP ${r.status}）`)));
    return data;
  }
  function shell() {
    return `<div class="chat-layout">
      <button class="chat-side-shade" data-chat-action="close-side" aria-label="${t("Close chat list","收起会话列表")}" hidden></button>
      <aside class="chat-side" id="chat-side" aria-label="${t("Chat list","会话列表")}">
        <div class="chat-side-head"><div class="chat-workspace-title">${icon("bubble")}${t("Chat","会话")}</div><button class="chat-quiet close-chat-side" data-chat-action="close-side" aria-label="${t("Close chat list","收起会话列表")}">${icon("close")}</button></div>
        <button class="chat-new" data-chat-action="new">${icon("pen")}${newChatLabel} <span aria-hidden="true">${icon("plus")}</span></button>
        <button class="chat-background" data-chat-action="queue" aria-haspopup="dialog">${icon("activity")}${t("Background tasks","后台任务")}<b></b>${icon("down")}</button>
        <div class="chat-history-head"><h2>${t("Chat history","会话历史")}</h2><button class="chat-text-btn clear-filter" data-chat-action="reset" hidden>${t("Clear filters","清除筛选")}</button><button class="chat-quiet" data-chat-action="search" title="${t("Search chats","搜索会话")}" aria-label="${t("Search chat history","搜索会话历史")}">${icon("search")}</button></div>
        <div class="chat-stages" role="group" aria-label="${t("Filter chats by status","按会话状态筛选")}">
          ${Object.entries(labels).map(([key,title])=>`<button data-stage-filter="${key}" aria-pressed="false">${title} <b>0</b></button>`).join("")}
        </div>
        <label class="chat-filter" hidden>${icon("search")}<input type="search" autocomplete="off" aria-label="${t("Filter chats","筛选会话")}" placeholder="${t("Search titles or projects","搜索标题或项目")}"></label>
        <div class="chat-history" aria-label="${t("Past chats","历史会话")}"></div>
        <button class="chat-models" data-setup="models" aria-label="${t("View or edit model settings","查看或修改模型配置")}">
          <span>${t("Model settings","模型配置")} ${icon("sliders")}</span>
          <span data-role="weak"><b>${t("Small model","小模型")}</b><span>—</span></span>
          <span data-role="strong"><b>${t("Large model","大模型")}</b><span>—</span></span>
        </button>
      </aside>
      <section class="chat-room" aria-label="${t("Current chat","当前对话")}">
        <header class="chat-room-head"><button class="chat-quiet open-chat-side" data-chat-action="open-side" aria-label="${t("Open chat list","展开会话列表")}" aria-controls="chat-side">${icon("panel")}<b class="waiting-count" hidden></b></button><div class="chat-context"><strong id="chat-name">${newChatLabel}</strong><span id="chat-project"></span></div><button class="chat-outputs" data-chat-action="outputs" aria-haspopup="dialog" hidden>${icon("code")}${t("Outputs","产出")}</button><div id="chat-trace"></div></header>
        <div class="chat-scroll" tabindex="-1"><div class="chat-thread">
          <div class="chat-empty-view"></div><div class="chat-stream" role="log" aria-label="${t("Chat messages","对话消息")}" aria-live="off"></div><div class="chat-progress" role="status" aria-live="polite" hidden><span class="chat-signal" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></span><span class="chat-progress-label"></span></div>
        </div></div>
        <div class="chat-compose-wrap"><button class="chat-pending" data-chat-action="pending" hidden>${icon("shield")}${t("Approval needed","有操作待确认")}<span>${t("Review action ↑","查看并处理 ↑")}</span></button>
          <div class="chat-grants" hidden>${icon("shield")}<span></span><button data-chat-action="revoke">${t("Revoke","撤销授权")}</button></div>
          <div class="chat-notice" role="status" aria-live="polite"></div>
          <form class="chat-compose"><label class="sr-only" for="chat-input">${t("Message","消息")}</label><textarea id="chat-input" rows="2" maxlength="12000" placeholder="${t("Ask a question or paste some code…","输入问题，或粘贴一段代码…")}" autocomplete="off"></textarea>
          <div class="chat-acceptance-option" hidden>
            <button type="button" role="switch" aria-checked="true" aria-describedby="acceptance-help" class="chat-acceptance-toggle" data-chat-action="acceptance"><span aria-hidden="true"></span>${t("Auto-check code","自动验收")}</button>
            <select id="chat-acceptance-mode" aria-label="${t("Verification mode","验收方式")}" aria-describedby="acceptance-help">
              ${Object.entries(checkModes).map(([key,[label]])=>`<option value="${key}">${label}</option>`).join("")}
            </select>
            <details><summary><span></span><small hidden>${t("Extra calls may cost more","额外调用可能增加费用")}</small>${icon("down")}</summary>
              <div class="chat-recovery-option" hidden>
                <label for="chat-recovery-policy">${t("Advanced strategy","高级策略")}</label>
                <select id="chat-recovery-policy" aria-describedby="recovery-help">
                  <option value="adaptive">${adaptiveChecks}</option>
                  <optgroup label="${t("Manual overrides","手动指定策略")}">
                    ${Object.entries(recoveryNames).map(([key,label])=>`<option value="${key}">${key} · ${label}</option>`).join("")}
                  </optgroup>
                </select>
                <p id="recovery-help" aria-live="polite"></p>
              </div>
              <p id="acceptance-help"><strong></strong> ${t("Planning uses one extra small-model call. Independent tests need additional calls. By default you approve each edit and Python test run, including up to two rounds of fixes. You can allow repeat tests for one task.","额外调用一次小模型拆解需求，独立用例另需调用。默认逐次确认修改和 Python 测试，最多两轮修复。可授权本轮重复测试。")}</p>
            </details>
            <button type="button" data-chat-action="notes" class="chat-preview-notes" aria-haspopup="dialog" hidden>${icon("pen")}<span></span></button>
          </div>
          <div class="chat-compose-bar"><button class="chat-bind" type="button" data-chat-action="project">${icon("folder")}<span>${attachProject}</span></button>
            <button class="chat-notes" type="button" data-chat-action="notes" aria-haspopup="dialog" hidden>${icon("pen")}<span></span></button>
            <button class="chat-policy" type="button" data-chat-action="policy" aria-haspopup="dialog"><span></span>${icon("down")}</button>
            <div class="chat-send-tools"><span class="chat-enter-hint">${t("Enter to send · Shift + Enter for a new line","Enter 发送 · Shift + Enter 换行")}</span><button class="chat-send" type="submit" title="${t("Send message","发送消息")}" aria-label="${t("Send message","发送消息")}">${icon("arrow")}</button><button class="chat-stop" type="button" data-chat-action="stop" title="${t("Stop","停止生成")}" aria-label="${t("Stop","停止生成")}" hidden>${icon("stop")}</button></div></div></form>
          <div class="chat-starters" hidden>
            ${starters.map(([glyph,title],i)=>`<button data-prompt="${i}">${icon(glyph)}${title}</button>`).join("")}
          </div>
        </div>
      </section>
      <trace-drawer hidden id="trace-drawer" role="complementary" aria-label="${t("Chat run trace","会话运行轨迹")}"></trace-drawer>
      <dialog class="chat-policy-dialog" aria-labelledby="policy-title">
        <div class="chat-dialog-head"><h2 id="policy-title"></h2><button class="chat-quiet" data-chat-action="close-policy" aria-label="${t("Close preferences","关闭偏好设置")}">${icon("close")}</button></div>
        <p class="chat-policy-note"></p>
        ${Object.entries(preferences).map(([key,title])=>`<button data-policy="${key}"><strong>${title}${icon("check")}</strong><span>${routingHelp[key]}</span><span class="policy-checks">${adaptiveHelp[key]}</span></button>`).join("")}
        <p class="chat-policy-scope"></p>
      </dialog>
      <dialog class="chat-project-dialog" aria-labelledby="bind-title"><form class="chat-bind-form">
        <div class="chat-dialog-head"><h2 id="bind-title">${attachProject}</h2><button type="button" class="chat-quiet" data-chat-action="close-project" aria-label="${t("Close","关闭")}">${icon("close")}</button></div>
        <label for="chat-project-path">${t("Project folder path","项目文件夹路径")}</label><input id="chat-project-path" autocomplete="off" spellcheck="false" placeholder="${t("e.g. C:\\Projects\\my-app or ~/Projects/my-app","例如 C:\\Projects\\my-app 或 ~/Projects/my-app")}">
        <button class="chat-browse-toggle" type="button" data-chat-action="browse" aria-expanded="false" aria-controls="chat-folder-browser">${icon("folder")} ${t("Browse local folders","浏览本机文件夹")} ${icon("down")}</button><div id="chat-folder-browser" hidden></div>
        <p>${t("The assistant can read files in the attached project. It asks before editing files or running tests.","绑定后，助手可以读取项目文件。修改文件或运行测试前，会先请你确认。")}</p><div class="chat-path-error" role="status"></div>
        <div class="chat-bind-actions"><button type="button" class="btn" data-chat-action="clear-project">${t("Chat without a project","使用普通对话")}</button><button type="submit" class="btn primary">${attachProject}</button></div>
      </form></dialog>
    </div>`;
  }
  const starters = [
    ["map",t("Explore a project","梳理项目"),t("Map this project's folders, find the entry point, and explain how the main modules call each other. Name the relevant files.","请梳理这个项目的目录结构，找到程序入口，并说明核心模块之间的调用关系。请标出对应文件。")],
    ["code",t("Explain code","解释代码"),t("Explain how the code below runs and point out any edge cases.\n\n","帮我解释下面这段代码的执行流程，并指出可能的边界情况。\n\n")],
    ["search",t("Debug an error","排查错误"),t("Help me find the cause of the error below. Explain what might be wrong, how to test it, and the smallest fix.\n\n","帮我定位下面的报错。请先说明可能的原因和验证方法，再给出最小修复方案。\n\n")],
    ["flask",t("Add tests","补充测试"),t("Add tests for the function below. Cover normal behavior, boundary values, and invalid input.\n\n","为下面的函数补充测试用例，覆盖正常路径、边界值和异常输入。\n\n")]
  ];
  async function loadModels() {
    const card = find(".chat-models");
    if (!card) return;
    const data = await request("/api/config").catch(()=>null);
    if (!card.isConnected) return;
    for (const row of card.querySelectorAll("[data-role]")) {
      const model = data?.[row.dataset.role]?.model || (data ? t("Not configured","未配置") : t("Unavailable","无法读取"));
      row.querySelector("span").textContent = model;
      row.title = model;
    }
  }
  function setSide(open) {
    area?.classList.toggle("chat-side-open",open);
    const shade = find(".chat-side-shade");
    if (shade) shade.hidden = !open;
    find(".open-chat-side")?.setAttribute("aria-expanded",String(open));
    if (open) find(".chat-new")?.focus();
  }
  function search() {
    if (!area) return;
    if (matchMedia("(max-width: 760px)").matches) setSide(true);
    const box = find(".chat-filter");
    box.hidden = false;
    box.querySelector("input").focus();
  }
  function renderHistory() {
    const target = find(".chat-history");
    if (!target) return;
    const counts = {running:0, waiting:0, queued:0, idle:0};
    const background=[];
    const rows = [];
    for (const summary of chats) {
      // List and detail are independent snapshots. Keep newer state and only mark seen details.
      const open=summary.id===current?.id;
      const c=open && current.updated_at>summary.updated_at
        ? {...summary,...current,last_kind:current.events.at(-1)?.kind ?? null}
        : summary;
      if (open) seenUpdates.set(c.id,current.updated_at);
      else if (!seenUpdates.has(c.id)) seenUpdates.set(c.id,c.updated_at);
      const stage = stageOf(c);
      if (Object.hasOwn(counts,stage)) ++counts[stage];
      if(active(stage))background.push(c);
      if (stageFilter && stageFilter!==stage) continue;
      if (query && ![c.title,c.project,c.id].join(" ").toLowerCase().includes(query.toLowerCase())) continue;
      const label = stage==="queued" && c.queue_position ? labels.queued+" · "+c.queue_position :
        stage==="empty" ? t("Unsent","未发送") : stage==="idle" && c.last_kind==="error" ? t("Error","出错") :
        stage==="idle" && c.last_kind==="status" ? t("Stopped","中断") : labels[stage];
      const title=stage==="empty" && c.title==="新对话" ? newChatLabel : c.title;
      rows.push({id:c.id,title,project:c.project,stage,label,changed:c.updated_at>seenUpdates.get(c.id)});
    }
    tasks.queue(background);
    const signature = JSON.stringify([rows,counts,currentId,listError,query,stageFilter,[...collapsed]]);
    if (signature===listSignature) return;
    listSignature=signature;
    for (const button of area.querySelectorAll("[data-stage-filter]")) {
      const stage=button.dataset.stageFilter;
      button.setAttribute("aria-pressed",String(stageFilter===stage));
      button.querySelector("b").textContent=counts[stage];
    }
    find(".clear-filter").hidden=!query && !stageFilter;
    const badge=find(".waiting-count");
    badge.hidden=!counts.waiting;
    badge.textContent=counts.waiting;
    const waiting=counts.waiting;
    find(".open-chat-side").setAttribute("aria-label",waiting
      ? t(`Open chat list, ${waiting} ${waiting===1?"chat needs":"chats need"} approval`,`展开会话列表，${waiting} 个待确认`)
      : t("Open chat list","展开会话列表"));
    const groups = new Map();
    for (const row of rows) {
      const key=row.project || "";
      if (!groups.has(key)) groups.set(key,[]);
      groups.get(key).push(row);
    }
    let content = "";
    for (const [project,items] of groups) {
      const name = project ? basename(project) : generalChat;
      const opened = !collapsed.has(project);
      content += `<section class="chat-group"><button class="chat-group-toggle" data-group="${esc(project)}" aria-expanded="${opened}" title="${esc(project || name)}">${icon(project ? "folder" : "bubble")}<span>${esc(name)}</span>${icon("down")}</button>`;
      if (opened) content += items.map(c => {
        const title=esc(c.title || newChatLabel);
        const state=esc(c.label);
        const updated=t("Chat updated","会话有更新");
        return `<a href="${link(c.id)}" class="chat-history-item ${c.id===currentId?"selected":""}" ${c.id===currentId?'aria-current="page"':""} title="${title} · ${state}" data-state="${esc(c.stage)}">
          <span>${title}</span>${c.changed?`<i class="chat-history-state" title="${updated}"><span class="sr-only">${updated}</span></i>`:""}<small>${state}</small></a>`;
      }).join("");
      content += "</section>";
    }
    if (listError) content += `<div class="chat-list-empty">${esc(listError)} <button class="chat-text-btn" data-chat-action="refresh">${t("Try again","重试")}</button></div>`;
    else if (!content) {
      const empty=t("No chats match your filters.","没找到符合条件的会话");
      const message=query ? empty : stageFilter ? t("No chats with this status.",`没有${labels[stageFilter]}的会话`)
        : t("Send a message to start your first chat.","发出第一条消息后，会话会出现在这里。");
      content=`<div class="chat-list-empty" ${!query && !stageFilter?"data-first":""}>${icon("history")}${message}</div>`;
    }
    const focus = document.activeElement;
    const restore = target.contains(focus) && focus.matches("a,[data-group]");
    target.innerHTML = content;
    if (restore) {
      const next=[...target.querySelectorAll("a,[data-group]")].find(n=>focus.href ? n.href===focus.href : n.dataset.group===focus.dataset.group);
      (next || find('[data-stage-filter][aria-pressed="true"]') || find(".chat-new")).focus({preventScroll:true});
    }
  }
  function filterHistory(stage, text) {
    stageFilter=stage;
    query=text.trim();
    collapsed.clear();
    find(".chat-history").scrollTop=0;
    renderHistory();
  }
  function newChat() {
    setSide(false);
    if (currentId) {location.hash="#chat";return;}
    find("#chat-input")?.focus();
  }
  function projectDialog() {
    if (currentId || draftFor("").sending) return;
    const dialog=find(".chat-project-dialog");
    find("#chat-project-path").value = draftFor("").project;
    find(".chat-path-error").textContent = "";
    find("#chat-folder-browser").hidden=true;
    find(".chat-browse-toggle").setAttribute("aria-expanded","false");
    dialog.showModal();find("#chat-project-path").focus();
  }
  async function browse(path = "") {
    const box=find("#chat-folder-browser"), ticket=++folderRequest;
    box.hidden=false;
    find(".chat-browse-toggle").setAttribute("aria-expanded","true");
    box.textContent=t("Reading folders…","正在读取文件夹…");
    try {
      const result=await request("/api/folders"+(path?"?path="+encodeURIComponent(path):""));
      if(!box.isConnected || ticket!==folderRequest)return;
      folderPath=result.path;
      const rootButtons=(result.roots || []).map(r=>'<button type="button" class="chat-folder-root" data-folder="'+esc(r.path)+'" title="'+esc(r.path)+'">'+esc(systemText(r.name))+'</button>').join("");
      const children=(result.dirs || []).map(r=>'<button type="button" class="chat-dir" data-folder="'+esc(r.path)+'">'+icon("folder")+'<span>'+esc(r.name)+'</span></button>').join("");
      box.innerHTML=`<div class="chat-folder-roots">${rootButtons}</div><div class="chat-current-dir"><strong>${esc(result.path)}</strong>
        ${result.parent?`<button type="button" class="chat-text-btn" data-folder="${esc(result.parent)}">${t("Up one level","上一级")}</button>`:""}</div>
        <div class="chat-dir-list">${children || `<span class="chat-folder-empty">${t("No subfolders","没有子文件夹")}</span>`}</div>
        <button type="button" class="btn chat-use-dir" data-chat-action="use-folder">${t("Use this folder","使用此目录")}</button>`;
    } catch(e) {
      if(!box.isConnected || ticket!==folderRequest)return;
      box.innerHTML=`<span class="chat-path-error">${esc(e.message)}</span> <button type="button" class="chat-text-btn" data-folder="">${t("Back to home folder","返回主目录")}</button>`;
    }
  }
  function setProject(path) {
    const d=draftFor("");
    d.project=path;d.error="";
    find(".chat-project-dialog")?.close();
    renderHeader();renderMessages();renderComposer();find("#chat-input")?.focus();
  }
  function renderHeader() {
    const project = currentId ? current?.project : draftFor("").project;
    const title=current?.events?.length===0 && current.title==="新对话" ? newChatLabel : current?.title;
    const name = currentId ? title || (detailError ? t("Chat","会话") : t("Opening chat…","正在打开会话…")) : newChatLabel;
    find("#chat-name").textContent = name;
    document.title = (title || t("Chat","对话"))+" · SpecHarness";
    const context=find("#chat-project");
    context.textContent = project ? basename(project) : generalChat;
    context.title = project || generalChat;
    const trace=find("#chat-trace");
    const href = current?.events?.length ? "#sessions/"+encodeURIComponent(current.id) : "";
    find(".chat-outputs").hidden=!current?.events?.some(e=>e.kind!=="user");
    trace.hidden = !!currentId && !current;
    if (trace.dataset.href !== href) {
      trace.innerHTML = href
        ? `<a class="chat-trace-link" href="${href}">${icon("trace")}<span class="chat-route-strip" aria-hidden="true" hidden></span><span class="chat-last-route"></span><span>${t("Run trace","运行轨迹")}</span></a>`
        : `<button class="chat-preview" data-chat-action="preview" title="${t("Runs in a temporary project with scripted replies and no model API calls","在临时项目中用预设回复演示，不调用模型 API")}">${icon("play")}${t("Offline demo","离线演示")}</button>`;
      trace.dataset.href=href;
    }
    if (href) {
      const toggle = trace.querySelector("a"), drawer = find("trace-drawer");
      toggle.setAttribute("aria-controls",drawer.id);
      toggle.setAttribute("aria-expanded",String(!drawer.hidden));
      updateRouteStrip(toggle, current.recent_routes || []);
      if (!drawer.hidden) drawer.sync(current);
    } else {
      const playing=find("route-replay:not([hidden])");
      trace.querySelector(".chat-preview").setAttribute("aria-expanded",String(!!playing));
    }
  }
  function updateRouteStrip(link, steps) {
    const strip = link.querySelector(".chat-route-strip");
    const signature = JSON.stringify(steps);
    if (strip.dataset.routes === signature) return;
    const previous = Number(strip.dataset.last || 0);
    const latest = steps.at(-1);
    strip.dataset.routes = signature;
    strip.dataset.last = latest?.index || 0;
    strip.hidden = !latest;
    const describe = step => [
      t(`Step ${step.index}`,`第 ${step.index} 步`),routeNames[step.route] || t("Unknown route","未识别路由"),
      ...(step.status==="failed" ? [t("Failed","失败")] : [])
    ].join(" · ");
    const caption = link.querySelector(".chat-last-route");
    caption.textContent = latest ? describe(latest) : "";
    caption.dataset.route = latest?.route || "";
    link.classList.toggle("has-routes", Boolean(latest));
    if (!latest) {
      link.removeAttribute("title");
      link.removeAttribute("aria-label");
      strip.replaceChildren();
      return;
    }
    strip.replaceChildren(...steps.map(step => {
      const bar = document.createElement("i");
      bar.title = describe(step);
      bar.dataset.route = Object.hasOwn(routeNames,step.route) ? step.route : "unknown";
      if (step.status === "failed") bar.classList.add("route-failed");
      if (previous && step.index > previous) bar.classList.add("route-new");
      return bar;
    }));
    link.title = steps.map(describe).join("\n");
    link.setAttribute("aria-label",t("Run trace. Most recent, ","查看运行轨迹，最近一步是")+describe(latest));
  }
  function welcome() {
    const project=currentId?current?.project:draftFor("").project;
    if (currentId && !current) return detailError
      ? `<div class="chat-error-empty">${icon("alert")}<h1>${t("Couldn’t open this chat","无法打开会话")}</h1><p>${esc(detailError)}</p><button class="btn" data-chat-action="refresh">${t("Reload","重新加载")}</button></div>`
      : `<p class="chat-loading">${t("Loading chat…","正在读取会话…")}</p>`;
    const folder=project ? `<strong title="${esc(project)}">${esc(basename(project))}</strong>` : "";
    return `<div class="chat-welcome"><chat-route-instrument></chat-route-instrument>
      <div class="welcome-caption">
        <h1>${project?t("What should we change?","想改进项目的哪一处？"):t("What are you working on?","今天从哪儿开始？")}</h1>
        <p>${project?t(`Working in ${folder}. Describe what should happen and what should stay the same.`,`已绑定 ${folder}。说说期望的结果，以及哪些行为需要保留。`):t("Attach a project to review changes, run tests and verify each requirement.","绑定项目后，可以审查改动、运行测试，逐项核对交付结果。")}</p>
      </div>
      <route-replay hidden></route-replay>
    </div>`;
  }


  function inline(text) {
    const matches = /(`[^`\n]+`|\*\*[^*\n]+\*\*|\[[^\]\n]+\]\(https?:\/\/[^\s()]+\))/gi;
    let out="", start=0;
    for (const item of text.matchAll(matches)) {
      const word=item[0];
      out+=esc(text.slice(start,item.index));
      if (word[0]==="`") out+="<code>"+esc(word.slice(1,-1))+"</code>";
      else if (word.startsWith("**")) out+="<strong>"+esc(word.slice(2,-2))+"</strong>";
      else {
        const split=word.indexOf("]("), raw=word.slice(split+2,-1);
        out+='<a target="_blank" rel="noopener noreferrer" href="'+esc(raw)+'">'+esc(word.slice(1,split))+'</a>';
      }
      start=item.index+word.length;
    }
    return out+esc(text.slice(start));
  }
  function markdown(value) {
    const lines=String(value || "").replace(/\r\n?/g,"\n").split("\n");
    const out=[], para=[], items=[];
    let list="",fence="",lang="",code=[];
    function flushPara() { if (para.length) {out.push("<p>"+para.map(inline).join("<br>")+"</p>");para.length=0;} }
    function flushList() { if(items.length){out.push("<"+list+">"+items.map(item=>"<li>"+inline(item)+"</li>").join("")+"</"+list+">");items.length=0;} }
    function codeBlock(incomplete=false) {
      out.push(`<div class="chat-code" data-incomplete="${incomplete}"><div class="chat-code-head"><span>${esc(lang || t("Code","代码"))}</span><button type="button" data-chat-action="copy" aria-label="${t("Copy code","复制代码")}">${icon("copy")}<span>${t("Copy","复制")}</span></button></div><pre><code>${esc(code.join("\n"))}</code></pre></div>`);
      code=[];fence="";lang="";
    }
    for (const line of lines) {
      const mark=line.match(/^ {0,3}(`{3,}|~{3,})\s*([A-Za-z0-9_+#.-]*)\s*$/);
      if(fence) {if(mark && !mark[2] && mark[1][0]===fence[0] && mark[1].length>=fence.length)codeBlock();else code.push(line);continue;}
      if(mark) {flushPara();flushList();fence=mark[1];lang=mark[2];continue;}
      if(!line.trim()) {flushPara();flushList();continue;}
      const heading=line.match(/^#{1,6}\s+(.+)$/);
      if(heading){flushPara();flushList();out.push("<h3>"+inline(heading[1])+"</h3>");continue;}
      const bullet=line.match(/^\s*([-*+]|\d+[.)])\s+(.+)$/);
      if(bullet){flushPara();const next=/^\d/.test(bullet[1])?"ol":"ul";if(list!==next)flushList();list=next;items.push(bullet[2]);continue;}
      flushList();para.push(line);
    }
    if(fence)codeBlock(true);flushPara();flushList();
    return out.join("");
  }
  function eventHTML(e,expanded) {
    const text=String(e.text || "");
    if(e.kind==="user") return `<div class="chat-user-message"><span class="sr-only">${t("You","你")}</span><p>${esc(text)}</p></div>`;
    if(e.kind==="assistant") return '<div class="chat-reply"><img class="chat-avatar" src="/static/mark.svg" alt=""><div class="chat-reply-body"><strong class="chat-author">SpecHarness</strong><div class="chat-prose">'+markdown(text)+'</div></div></div>';
    if(e.kind==="tool") {
      const display=systemText(text);
      const [first,...rest]=display.split(/\r?\n/);
      const title=first.length<=105 ? first : first.slice(0,102)+"…";
      const more=rest.length ? (first.length>105?display:rest.join("\n")) : (first.length>105?display:"");
      const summary=icon("tool")+'<span>'+esc(title || t("Tool call","工具调用"))+'</span>';
      return more ? '<details class="chat-tool" '+(expanded?"open":"")+'><summary>'+summary+icon("down")+'</summary><pre>'+esc(more)+'</pre></details>' : '<div class="chat-tool compact">'+summary+'</div>';
    }
    if(e.kind==="permission"){
      const key=e.permission_id, decision=e.decision==="allowed"?(e.scope==="automatic"?t("Automatic rerun · Task approval","自动复跑 · 已获本轮授权")
        :e.scope==="task"?t("Allowed for this task","本轮已授权"):t("Allowed","已允许"))
        :e.decision==="denied"?(e.intervention==="denied"?t("Denied","已拒绝"):t("Not approved","未授权")):"";
      const loading=key && permissionBusy.has(String(key));
      if(e.decision==="allowed" && ["automatic","task"].includes(e.scope)){
        const body=systemText(text),action=body.split(/\r?\n/)[1];
        return `<details class="chat-tool task-receipt" ${expanded?"open":""}>
          <summary>${icon("shield")}<span>${esc(decision)}${action?" · "+esc(action):""}</span>${icon("down")}</summary>
          <pre>${esc(body)}</pre></details>`;
      }
      const restore=text.startsWith("恢复检查点 ");
      const offer=restore?"":e.scope_offer==="independent"?t("the same independent test script","同一独立测试脚本")
        :e.scope_offer==="suite"?t("the same project suite","同一项目测试套件"):"";
      const scope=restore?t("Review the diff. This approval only restores the file shown here.","请核对差异，本次授权仅恢复所示文件。")
        :offer?t(`Task approval lets ${offer} rerun locally. Project code may change. Revoke at any time to stop future reruns.`,
        `选择本轮授权后，工作台可在本机自动复跑${offer}。每次运行的项目代码可能不同，可随时撤销后续授权。`):"";
      return `<section class="chat-permission" data-decision="${e.decision==="allowed"?"allowed":e.decision==="denied"?"denied":"pending"}"><h3>${icon(decision?(e.decision==="allowed"?"check":"close"):"shield")}${decision?t("Approval decision","授权结果"):t("Approve this action?","请确认此操作")}</h3><pre>${esc(systemText(text))}</pre>
        ${key&&!decision ? `${scope?`<p class="chat-scope">${scope}</p>`:""}<div class="chat-approval">
          <button class="btn" data-permission="${esc(key)}" data-answer="no" ${loading?"disabled":""}>${t("Deny","拒绝")}</button>
          ${offer?`<button class="btn" data-permission="${esc(key)}" data-answer="task" ${loading?"disabled":""}>${t("Allow for this task","本轮授权")}</button>`:""}
          <button class="btn primary" data-permission="${esc(key)}" data-answer="yes" ${loading?"disabled":""}>${restore?t("Restore file","恢复文件"):offer?t("Allow once","仅允许这次"):t("Allow action","允许此操作")}</button></div>` : '<div class="chat-permission-result">'+esc(decision || t("Approval request closed","确认已结束"))+'</div>'}</section>`;
    }
    if(e.kind==="error")return '<div class="chat-event-error">'+icon("alert")+'<p>'+esc(systemText(text))+'</p></div>';
    return '<div class="chat-status-event">'+icon("activity")+'<span>'+esc(systemText(text))+'</span></div>';
  }
  function renderMessages() {
    const scroll=find(".chat-scroll"),stream=find(".chat-stream"),empty=find(".chat-empty-view");
    if(!stream)return;
    const events=Array.isArray(current?.events)?current.events:[];
    const nearBottom=scroll.scrollHeight-scroll.clientHeight-scroll.scrollTop<95;
    const emptyKey=JSON.stringify([currentId,!!current,current?.project,draftFor("").project,detailError]);
    if(!events.length && empty.dataset.key!==emptyKey){empty.innerHTML=welcome();empty.dataset.key=emptyKey;}
    empty.hidden=events.length>0;
    area.classList.toggle("chat-start",!events.length && (!currentId || !!current));
    if(events.length) empty.querySelector("route-replay")?.close();
    scroll.classList.toggle("is-empty",!events.length);
    const seen=new Set();
    for(const [index,e] of events.entries()){
      const id=String(e.id ?? index),signature=JSON.stringify([e,e.permission_id?permissionBusy.has(String(e.permission_id)):false]);
      seen.add(id);
      let entry=nodeCache.get(id);
      if(!entry){
        const node=document.createElement("article");
        node.className="chat-event";
        node.dataset.kind=e.kind;
        if (historyLoaded && !document.hidden) node.classList.add("chat-event-new");
        node.dataset.event=id;
        entry={node,signature:""};
        nodeCache.set(id,entry);stream.append(node);
      }
      if(signature!==entry.signature){
        const expanded=!!entry.node.querySelector("details[open]");
        const resolved=entry.pendingPermission && Boolean(e.decision);
        if(e.kind==="acceptance" && e.acceptance) outputs.renderAcceptance(entry.node,e.acceptance);
        else entry.node.innerHTML=eventHTML(e,expanded);
        if (resolved && !document.hidden) entry.node.classList.add("chat-just-resolved");
        entry.pendingPermission=Boolean(e.permission_id);
        entry.signature=signature;
      }
    }
    for(const [id,entry] of nodeCache)if(!seen.has(id)){entry.node.remove();nodeCache.delete(id);}
    const progress=find(".chat-progress");
    const stage=current?.status || "idle";
    area.dataset.stage=stage;
    const progressText=stage==="queued"?[labels.queued,current.queue_position,queueReason(current)].filter(Boolean).join(" · ")
      :stage==="running"?t("Working…","正在处理…"):stage==="waiting"?t("Waiting for your approval","等待你确认操作"):"";
    find(".chat-pending").hidden=!events.some(e=>e.permission_id && !e.decision);
    outputs.sync(current);
    progress.classList.toggle("sr-only",stage==="waiting");
    progress.hidden=!progressText;
    const label=progress.querySelector(".chat-progress-label");
    if(label.textContent!==progressText)label.textContent=progressText;
    if(nearBottom)scroll.scrollTop=scroll.scrollHeight;
    if(current) historyLoaded=true;
  }
  function locate(id,block) {
    const event=nodeCache.get(String(id))?.node;
    if (!event) return;
    const details=event.querySelector("details.chat-tool");
    if (details) details.open=true;
    const target=(block!=null && event.querySelectorAll(".chat-code")[block]) || event;
    target.tabIndex=-1;
    target.focus({preventScroll:true});
    target.scrollIntoView({block:"start",behavior:"instant"});
  }
  function grow() {
    const input=find("#chat-input");
    if(input){input.style.height="auto";input.style.height=Math.min(154, Math.max(53,input.scrollHeight))+"px";}
  }
  function renderComposer() {
    if(!area)return;
    const d=draftFor(currentId), input=find("#chat-input");
    const running=active(current?.status),unavailable=!!currentId && !current;
    if(input.value!==d.text){input.value=d.text;grow();}
    input.disabled=unavailable || d.sending;
    const startersRow=find(".chat-starters");
    startersRow.hidden=!!currentId;
    startersRow.inert=!!d.text || d.sending;
    const send=find(".chat-send"),stop=find(".chat-stop");
    send.hidden=running;send.disabled=d.sending || unavailable || !d.text.trim();
    stop.hidden=!running;stop.disabled=stopPending===currentId;
    stop.title=current?.status==="queued"?t("Cancel queued task","取消排队"):t("Stop","停止生成");
    stop.setAttribute("aria-label",stop.title);
    const path=currentId ? current?.project : d.project;
    const policy=currentId ? current?.policy || "balanced" : d.policy;
    const toggle=find(".chat-acceptance-toggle");
    toggle.parentElement.hidden=!path;
    toggle.setAttribute("aria-checked",String(d.acceptance));
    toggle.disabled=d.sending || unavailable || running;
    const mode=find("#chat-acceptance-mode");
    mode.disabled=toggle.disabled || !d.acceptance;
    mode.value=d.mode;
    const help=find("#acceptance-help strong");
    if(help.textContent!==checkModes[d.mode][1])help.textContent=checkModes[d.mode][1];
    const hint=toggle.parentElement.querySelector("summary span");
    const showRecovery=d.acceptance && d.mode!=="standard";
    const adaptive=!!path && showRecovery && d.recovery==="adaptive";
    const recovery=find("#chat-recovery-policy");
    recovery.parentElement.hidden=!showRecovery;
    recovery.disabled=mode.disabled || !showRecovery;
    recovery.value=d.recovery;
    const description=find("#recovery-help");
    const helpText=d.recovery==="adaptive"?preferences[policy]+" · "+adaptiveHelp[policy]+" "+adaptiveNotice:recoveryHelp[d.recovery];
    if(description.textContent!==helpText)description.textContent=helpText;
    hint.parentElement.dataset.badge=showRecovery?d.recovery:"?";
    hint.parentElement.querySelector("small").hidden=!adaptive;
    const hintText=adaptive?adaptiveChecks:showRecovery?t("Strategy · ","验收策略 · ")+d.recovery
      :d.acceptance?t("Extra model calls","额外模型调用"):t("How checks work","验收说明");
    if(hint.textContent!==hintText)hint.textContent=hintText;
    const bind=find(".chat-bind");
    tasks.sync(current,d,currentId?"":d.project);
    bind.hidden=!find(".chat-notes").hidden;
    bind.disabled=!!currentId || d.sending;
    bind.title=path || (currentId?generalChat:t("Attach a local project to this chat","为新会话绑定本机项目"));
    bind.querySelector("span").textContent=path?basename(path):currentId?generalChat:attachProject;
    const trigger=find(".chat-policy");
    trigger.disabled=d.sending || unavailable;
    trigger.querySelector("span").textContent=unavailable?"…":preferences[policy];
    const title=adaptive?t("Routing & verification","路由与验收"):t("Routing preference","路由偏好");
    find("#policy-title").textContent=title;
    trigger.title=title+" · "+preferences[policy];
    trigger.setAttribute("aria-label",trigger.title);
    for(const option of area.querySelectorAll("button[data-policy]")){
      option.setAttribute("aria-pressed",String(policy===option.dataset.policy));
      option.disabled=!!currentId || d.sending;
      option.querySelector(".policy-checks").hidden=!adaptive;
    }
    find(".chat-policy-scope").textContent=adaptive?adaptiveNotice:
      t("The large model still handles high-risk steps. Your approval and test requirements stay in place.","高风险步骤仍由大模型接手。授权和测试要求保持不变。");
    find(".chat-policy-note").textContent=currentId?t("Start a new chat to change this preference.","要更换偏好，请新建对话。")
      :t("This chat keeps the preference you choose before sending your first message.","发送第一条消息后，本次对话将一直使用这个偏好。");
    const message=d.error || actionError || (current && detailError ? t("Couldn’t refresh. ","刷新失败 · ")+detailError : "");
    const notice=find(".chat-notice");
    if(notice.textContent!==message)notice.textContent=message;
    notice.hidden=!message;
  }
  function showDetail(data) {
    if(!data || data.id!==currentId || !area)return;
    // Restore the last independent strategy once, without replacing an unsent choice on refresh.
    const draft=draftFor(currentId);
    if(draft.restoreStrategy){
      const previous=data.events.findLast(e=>e.kind==="acceptance" && e.acceptance?.mode!=="standard");
      const key=previous?.acceptance?.recovery_policy;
      if(Object.hasOwn(recoveryNames,key))draft.recovery=key;
      draft.restoreStrategy=false;
    }
    current=data; detailError="";
    const signature=JSON.stringify(data);
    if(signature!==detailSignature){detailSignature=signature;renderHeader();renderMessages();}
    renderComposer();
  }
  function schedule() {
    clearTimeout(timer);
    if(!area || document.hidden)return;
    const delay=active(current?.status)?850:chats.some(c=>active(c.status))?1800:4000;
    timer=setTimeout(()=>refresh(),delay);
  }
  async function refresh() {
    if(!area)return;
    if(controller){refreshOnce=true;return;}
    const gen=generation,revId=currentId,atMutation=mutation;
    const ctl=new AbortController();
    controller=ctl;clearTimeout(timer);
    try {
      const [list,detail]=await Promise.allSettled([
        request("/api/chats",undefined,ctl.signal),
        revId?request("/api/chats/"+encodeURIComponent(revId),undefined,ctl.signal):Promise.resolve(null)
      ]);
      if(gen!==generation || !area)return;
      if(list.status==="fulfilled"){chats=Array.isArray(list.value.chats)?list.value.chats:[];listError="";}
      else listError=t("Couldn’t load the chat list. ","无法加载会话列表。")+list.reason.message;
      if(detail.status==="fulfilled" && revId && atMutation===mutation)showDetail(detail.value);
      else if(detail.status==="rejected" && atMutation===mutation){detailError=detail.reason.message;renderMessages();renderComposer();renderHeader();}
      renderHistory();
      area.setAttribute("aria-busy","false");
    } finally {
      if(controller===ctl)controller=null;
      if(area && gen===generation){
        if(refreshOnce){refreshOnce=false;queueMicrotask(refresh);}
        else schedule();
      }
    }
  }
  function openChatId(id) {
    if(location.hash!==link(id))location.hash=link(id);
  }
  async function send() {
    const from=currentId, d=draftFor(from), text=d.text.trim(), gen=generation;
    if(!text || d.sending || active(current?.status) || (from && !current))return;
    d.sending=true;d.error="";actionError="";renderComposer();
    const acceptance=(from?current.project:d.project) ? d.acceptance : undefined;
    const acceptance_mode=acceptance ? d.mode : undefined;
    const recovery_policy=acceptance && d.mode!=="standard" ? d.recovery : undefined;
    const memory_ids=d.notes?JSON.parse(d.notes):undefined;
    const use_memory=memory_ids?.length?true:undefined;
    if(!d.request || d.request.text!==text || d.request.acceptance!==acceptance || d.request.acceptance_mode!==acceptance_mode ||
      d.request.recovery_policy!==recovery_policy || d.request.notes!==d.notes){
      d.request={text,id:crypto.randomUUID(),acceptance,acceptance_mode,recovery_policy,notes:d.notes};
    }
    let id=from;
    try {
      if(!id){
        const created=await request("/api/chats",{project:d.project,policy:d.policy});
        id=created.id;
        if(!id)throw new Error(t("The server didn’t return a chat ID.","服务未返回会话编号。"));
        drafts.set(id,d);
        if(drafts.get("")===d)drafts.set("",fresh());
        if(area && generation===gen && !currentId)openChatId(id);
      }
      const result=await request("/api/chats/"+encodeURIComponent(id)+"/messages",{text,request_id:d.request.id,acceptance,acceptance_mode,recovery_policy,use_memory,memory_ids});
      ++mutation;
      d.text="";d.request=null;d.notes=null;
      if(area && id===currentId && result.id===id)showDetail(result);
    } catch(err){d.error=t("Couldn’t send the message. ","发送失败 · ")+err.message;}
    finally {
      d.sending=false;
      if(area && (id===currentId || generation===gen)){renderComposer();refresh();}
    }
  }
  async function stop() {
    const id=currentId;
    if(!id || stopPending===id)return;
    stopPending=id;actionError="";renderComposer();
    try {const data=await request("/api/chats/"+encodeURIComponent(id)+"/stop",{});++mutation;if(currentId===id && data.id===id)showDetail(data);}
    catch(e){if(currentId===id)actionError=t("Couldn’t stop the reply. ","停止回复失败。")+e.message;}
    finally {if(stopPending===id)stopPending="";if(area && currentId===id){renderComposer();refresh();}}
  }
  async function permission(id,answer) {
    const session=currentId;
    if(!session || permissionBusy.has(id))return;
    permissionBusy.add(id);actionError="";renderMessages();
    const payload=answer==="task"?{allow:true,scope:"task"}:{allow:answer==="yes"};
    try {await taskRequest(session,"permissions/"+encodeURIComponent(id),payload);}
    catch(e){if(currentId===session)actionError=t("Couldn’t submit your decision. ","未能提交你的选择。")+e.message;}
    finally {permissionBusy.delete(id);if(area && currentId===session){renderMessages();renderComposer();refresh();}}
  }

  async function taskRequest(id,path,payload){
    const data=await request("/api/chats/"+encodeURIComponent(id)+"/"+path,payload);
    ++mutation;
    showDetail(data);
    if(area)refresh();
  }

  async function onClick(event) {
    const b=event.target.closest("button,a");
    if(!b)return;
    if (b.matches(".chat-trace-link") && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
      event.preventDefault();
      const drawer=find("trace-drawer");
      if (drawer.hidden) drawer.open(current,b);
      else drawer.close();
      return;
    }
    if(b.classList.contains("chat-history-item")){setSide(false);return;}
    if (b.dataset.policy && !currentId && !draftFor("").sending) {
      draftFor("").policy=b.dataset.policy;
      find(".chat-policy-dialog").close();
      renderComposer();
      find("#chat-input").focus();
      return;
    }
    if(b.hasAttribute("data-stage-filter")){
      filterHistory(stageFilter===b.dataset.stageFilter?"":b.dataset.stageFilter,query);
      return;
    }
    if(b.hasAttribute("data-folder")){browse(b.dataset.folder);return;}
    if(b.hasAttribute("data-group")){
      const key=b.dataset.group;
      if(collapsed.has(key))collapsed.delete(key);else collapsed.add(key);
      renderHistory();return;
    }
    if(b.dataset.permission){permission(b.dataset.permission,b.dataset.answer);return;}
    if (b.hasAttribute("data-prompt")) {
      const draft = draftFor("");
      if (currentId || draft.text || draft.sending) return;
      draft.text = starters[Number(b.dataset.prompt)][2];
      renderComposer();
      find("#chat-input").focus();
      if (b.dataset.prompt==="0" && !draft.project) projectDialog();
      return;
    }
    switch(b.dataset.chatAction){
      case "preview": {
        const reel=find(".chat-welcome route-replay");
        if (reel?.hidden) reel.startDemo(b);
        else reel?.close();
        break;
      }
      case "outputs":outputs.open(current);break;
      case "queue":tasks.openQueue();break;
      case "notes":tasks.openNotes();break;
      case "draft-note":tasks.openNotes(b.dataset.draft);break;
      case "revoke":{
        const id=currentId;
        b.disabled=true;actionError="";
        try { await taskRequest(id,"revoke",{}); }
        catch(e){if(currentId===id){actionError=e.message;renderComposer();}}
        finally{b.disabled=false;}
        break;
      }
      case "pending":locate(current.events.find(e=>e.permission_id && !e.decision)?.id);break;
      case "reset":
        find(".chat-filter input").value="";
        find(".chat-filter").hidden=true;
        filterHistory("","");
        find('[data-chat-action="search"]').focus();
        break;
      case "new":newChat();break;
      case "search":search();break;
      case "open-side":setSide(true);break;
      case "close-side":setSide(false);find(".open-chat-side")?.focus();break;
      case "project":projectDialog();break;
      case "acceptance":{
        const draft=draftFor(currentId);
        draft.acceptance=!draft.acceptance;
        renderComposer();
        break;
      }
      case "policy":find(".chat-policy-dialog").showModal();break;
      case "close-policy":find(".chat-policy-dialog").close();break;
      case "close-project":find(".chat-project-dialog").close();break;
      case "clear-project":setProject("");break;
      case "browse":{
        const box=find("#chat-folder-browser");
        if(box.hidden)browse(find("#chat-project-path").value.trim());
        else{++folderRequest;box.hidden=true;b.setAttribute("aria-expanded","false");}
        break;
      }
      case "use-folder":if(folderPath)setProject(folderPath);break;
      case "stop":stop();break;
      case "refresh":refresh();break;
      case "copy":{
        try{await navigator.clipboard.writeText(b.closest(".chat-code").querySelector("pre code").textContent);b.querySelector("span").textContent=t("Copied","已复制");}
        catch{b.querySelector("span").textContent=t("Select and copy the code","请选中代码后复制");}
        break;
      }
    }
  }
  function onInput(e) {
    if(e.target.id==="chat-recovery-policy"){
      draftFor(currentId).recovery=e.target.value;
      renderComposer();
    }
    if(e.target.id==="chat-acceptance-mode"){
      draftFor(currentId).mode=e.target.value;
      renderComposer();
    }
    if(e.target.id==="chat-input"){
      const d=draftFor(currentId);
      d.text=e.target.value;
      if(d.error){d.error="";}grow();renderComposer();
    }
    if(e.target.matches(".chat-filter input")){filterHistory(stageFilter,e.target.value);}
  }
  function onSubmit(e){
    if(e.target.matches(".chat-compose")){e.preventDefault();send();}
    if(e.target.matches(".chat-bind-form")){
      e.preventDefault();
      const path=find("#chat-project-path").value.trim();
      if(!/^(?:[a-z]:[\\/]|[\\/]{2}[^\\/]|\/|~(?:[\\/]|$))/i.test(path)){
        find(".chat-path-error").textContent=t("Enter an absolute path or start the folder path with ~/.","请输入项目文件夹的绝对路径，也可以用 ~/ 开头。");
        find("#chat-project-path").focus();return;
      }
      setProject(path);
    }
  }
  function onKey(e) {
    if(e.isComposing || e.keyCode===229)return;
    if(e.target.id==="chat-input" && e.key==="Enter" && !e.shiftKey && !e.altKey && !e.ctrlKey && !e.metaKey){
      e.preventDefault();send();
    } else if(e.key==="Escape" && area?.classList.contains("chat-side-open")){setSide(false);find(".open-chat-side")?.focus();}
  }
  function unmount() {
    if(!area)return;
    ++generation;
    controller?.abort();controller=null;clearTimeout(timer);
    area.removeEventListener("click",onClick); area.removeEventListener("input",onInput);
    area.removeEventListener("submit",onSubmit); area.removeEventListener("keydown",onKey);
    area.classList.remove("chat-side-open","native-chat","chat-start");
    delete area.dataset.stage;
    templates?.();templates=null;
    tasks?.dispose();
    outputs=null;tasks=null;
    area=null;current=null;currentId="";nodeCache=new Map();refreshOnce=false;
  }
  async function mount(root,id) {
    if(area===root && currentId===id){return refresh();}
    unmount();++generation;
    area=root;currentId=id;current=null;detailError="";actionError="";nodeCache=new Map();permissionBusy=new Set();
    listSignature="";detailSignature="";historyLoaded=false;
    area.classList.add("native-chat");area.setAttribute("aria-busy","true");area.innerHTML=shell();
    tasks=window.SpecHarnessTasks(area,{icon,esc,labels,queueReason,request,taskRequest,renderComposer,newChat,setSide});
    outputs=window.SpecHarnessOutputs(area,{icon,esc,locate,nodeCache,saveFeedback:async (id,values)=>{
      const data=await request("/api/chats/"+encodeURIComponent(id)+"/feedback",values);
      ++mutation;
      showDetail(data);
      refresh();
    }});
    templates=window.SpecHarnessTemplates?.(find(".chat-compose"),icon);
    if (query) {
      find(".chat-filter").hidden=false;
      find(".chat-filter input").value=query;
    }
    area.addEventListener("click",onClick);area.addEventListener("input",onInput);area.addEventListener("submit",onSubmit);area.addEventListener("keydown",onKey);
    area.querySelector(".chat-project-dialog").addEventListener("click",e=>{
      if(e.target!==e.currentTarget)return;
      const r=e.currentTarget.getBoundingClientRect();
      if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)e.currentTarget.close();
    });
    renderHistory();renderHeader();renderMessages();renderComposer();loadModels();
    return refresh();
  }
  function syncVisibility() {
    document.documentElement.toggleAttribute("data-page-hidden",document.hidden);
    if (area && !document.hidden) refresh();
  }
  document.addEventListener("visibilitychange",syncVisibility);
  window.addEventListener("specharness:config-changed",loadModels);
  syncVisibility();
  window.SpecHarnessChat=Object.freeze({mount,unmount,search});
})();

