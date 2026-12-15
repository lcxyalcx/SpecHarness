(() => {
  "use strict";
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
    check:'<path d="m4 12 5 5L20 6"/>', copy:'<rect x="8" y="8" width="12" height="13" rx="2"/><path d="M16 6V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h1"/>',
    alert:'<path d="m11 4-8 14a1 1 0 0 0 1 2h16a1 1 0 0 0 1-2L13 4a1 1 0 0 0-2 0z"/><path d="M12 9v4m0 3v.2"/>',
    sliders:'<path d="M4 7h16M4 12h16M4 17h16M8 5v4m8 1v4m-5 1v4"/>', activity:'<path d="M2 12h5l3-8 4 16 3-8h5"/>'
  };
  const icon = key => '<svg class="chat-icon" viewBox="0 0 24 24" aria-hidden="true">'+(paths[key] || "")+'</svg>';
  const esc = value => String(value ?? "").replace(/[&<>"']/g,c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
  const labels = {running:"运行中",waiting:"待确认",idle:"已结束"};
  const stageOf = c => c.status==="idle" && c.last_kind===null ? "empty" : c.status;
  const seenUpdates = new Map();
  let stageFilter = "", outputs, templates;
  const routeNames = {weak:"小模型直出", review:"大模型审核", strong:"大模型接手"};
  const active = value => value === "running" || value === "waiting";
  const link = id => "#chat/" + encodeURIComponent(id);
  const basename = path => String(path || "").replace(/[\\/]+$/,"").split(/[\\/]/).pop() || path;
  const drafts = new Map();
  const policies = {
    quality:["质量优先","小模型起草后，大模型审核全部片段。适合重要交付，可能增加费用和等待时间。"],
    balanced:["均衡","沿用模型配置。默认按工具风险、执行证据和回复长度选择审核片段。"],
    cost:["成本优先","选择性审核时，回复超过 850 字符不会单独触发审核。常规审核时，关闭额外抽查。"]
  };
  const fresh = () => ({text:"",project:"",policy:"balanced",request:null,sending:false,error:""});
  function draftFor(id) {
    if (!drafts.has(id)) drafts.set(id,fresh());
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
    if (!r.ok) throw new Error(data?.error?.message || data?.message || "请求失败（HTTP "+r.status+"）");
    return data;
  }
  function shell() {
    return `<div class="chat-layout">
      <button class="chat-side-shade" data-chat-action="close-side" aria-label="收起会话列表" hidden></button>
      <aside class="chat-side" id="chat-side" aria-label="会话工作区">
        <div class="chat-side-head"><div class="chat-workspace-title">${icon("bubble")}会话</div><button class="chat-quiet close-chat-side" data-chat-action="close-side" aria-label="收起会话列表">${icon("close")}</button></div>
        <button class="chat-new" data-chat-action="new">${icon("pen")}新对话 <span aria-hidden="true">${icon("plus")}</span></button>
        <div class="chat-history-head"><h2>会话历史</h2><button class="chat-text-btn clear-filter" data-chat-action="reset" hidden>清除筛选</button><button class="chat-quiet" data-chat-action="search" title="搜索会话" aria-label="搜索会话历史">${icon("search")}</button></div>
        <div class="chat-stages" role="group" aria-label="按会话状态筛选">
          ${Object.entries(labels).map(([key,title])=>`<button data-stage-filter="${key}" aria-pressed="false">${title} <b>0</b></button>`).join("")}
        </div>
        <label class="chat-filter" hidden>${icon("search")}<input type="search" autocomplete="off" aria-label="筛选会话" placeholder="搜索标题或项目"></label>
        <div class="chat-history" aria-label="历史会话"></div>
        <button class="chat-models" data-setup="models" aria-label="查看或修改模型配置">
          <span>模型配置 ${icon("sliders")}</span>
          <span data-role="weak"><b>小模型</b><span>—</span></span>
          <span data-role="strong"><b>大模型</b><span>—</span></span>
        </button>
      </aside>
      <section class="chat-room" aria-label="当前对话">
        <header class="chat-room-head"><button class="chat-quiet open-chat-side" data-chat-action="open-side" aria-label="展开会话列表" aria-controls="chat-side">${icon("panel")}<b class="waiting-count" hidden></b></button><div class="chat-context"><strong id="chat-name">新对话</strong><span id="chat-project"></span></div><button class="chat-outputs" data-chat-action="outputs" aria-haspopup="dialog" hidden>${icon("code")}产出</button><div id="chat-trace"></div></header>
        <div class="chat-scroll" tabindex="-1"><div class="chat-thread">
          <div class="chat-empty-view"></div><div class="chat-stream" role="log" aria-label="对话消息" aria-live="off"></div><div class="chat-progress" role="status" aria-live="polite" hidden><span class="chat-signal" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></span><span class="chat-progress-label"></span></div>
        </div></div>
        <div class="chat-compose-wrap"><button class="chat-pending" data-chat-action="pending" hidden>${icon("shield")}有操作待确认<span>查看并处理 ↑</span></button><div class="chat-notice" role="status" aria-live="polite"></div>
          <form class="chat-compose"><label class="sr-only" for="chat-input">消息</label><textarea id="chat-input" rows="2" maxlength="12000" placeholder="输入消息，或描述想完成的任务…" autocomplete="off"></textarea>
          <div class="chat-compose-bar"><button class="chat-bind" type="button" data-chat-action="project">${icon("folder")}<span>绑定项目</span></button>
            <button class="chat-policy" type="button" data-chat-action="policy" aria-haspopup="dialog"><span></span>${icon("down")}</button>
            <div class="chat-send-tools"><span class="chat-enter-hint">Enter 发送 · Shift + Enter 换行</span><button class="chat-send" type="submit" title="发送消息" aria-label="发送消息">${icon("arrow")}</button><button class="chat-stop" type="button" data-chat-action="stop" title="停止生成" aria-label="停止生成" hidden>${icon("stop")}</button></div></div></form>
          <div class="chat-starters" hidden>
            ${starters.map(([glyph,title],i)=>`<button data-prompt="${i}">${icon(glyph)}${title}</button>`).join("")}
          </div>
        </div>
      </section>
      <trace-drawer hidden id="trace-drawer" role="complementary" aria-label="会话运行轨迹"></trace-drawer>
      <dialog class="chat-policy-dialog" aria-labelledby="policy-title">
        <div class="chat-dialog-head"><h2 id="policy-title">路由偏好</h2><button class="chat-quiet" data-chat-action="close-policy" aria-label="关闭路由偏好">${icon("close")}</button></div>
        <p class="chat-policy-note"></p>
        ${Object.entries(policies).map(([key,[title,detail]])=>`<button data-policy="${key}"><strong>${title}${icon("check")}</strong><span>${detail}</span></button>`).join("")}
        <p>三种偏好都保留高风险接手、工具授权和已有验证要求。实际质量和费用取决于模型和任务。</p>
      </dialog>
      <dialog class="chat-project-dialog" aria-labelledby="bind-title"><form class="chat-bind-form">
        <div class="chat-dialog-head"><h2 id="bind-title">绑定本机项目</h2><button type="button" class="chat-quiet" data-chat-action="close-project" aria-label="关闭">${icon("close")}</button></div>
        <label for="chat-project-path">项目文件夹路径</label><input id="chat-project-path" autocomplete="off" spellcheck="false" placeholder="例如 C:\\Projects\\my-app 或 ~/Projects/my-app">
        <button class="chat-browse-toggle" type="button" data-chat-action="browse" aria-expanded="false" aria-controls="chat-folder-browser">${icon("folder")} 浏览本机文件夹 ${icon("down")}</button><div id="chat-folder-browser" hidden></div>
        <p>绑定后可以在会话中读取和修改项目文件。需要授权的操作会在对话中向你确认。</p><div class="chat-path-error" role="status"></div>
        <div class="chat-bind-actions"><button type="button" class="btn" data-chat-action="clear-project">使用普通对话</button><button type="submit" class="btn primary">绑定项目</button></div>
      </form></dialog>
    </div>`;
  }
  const starters = [
    ["map","梳理项目","请梳理这个项目的目录结构，找到程序入口，并说明核心模块之间的调用关系。请标出对应文件。"],
    ["code","解释代码","帮我解释下面这段代码的执行流程，并指出可能的边界情况。\n\n"],
    ["search","排查错误","帮我定位下面的报错。请先说明可能的原因和验证方法，再给出最小修复方案。\n\n"],
    ["flask","补充测试","为下面的函数补充测试用例，覆盖正常路径、边界值和异常输入。\n\n"]
  ];
  async function loadModels() {
    const card = find(".chat-models");
    if (!card) return;
    const data = await request("/api/config").catch(()=>null);
    if (!card.isConnected) return;
    for (const row of card.querySelectorAll("[data-role]")) {
      const model = data?.[row.dataset.role]?.model || (data ? "未配置" : "无法读取");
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
    const counts = {running:0, waiting:0, idle:0};
    const rows = [];
    for (const summary of chats) {
      // List and detail are independent snapshots. Keep newer state and only mark seen details.
      const open=summary.id===current?.id;
      const c=open && current.updated_at>summary.updated_at
        ? {...summary,status:current.status,last_kind:current.events.at(-1)?.kind ?? null,updated_at:current.updated_at,title:current.title}
        : summary;
      if (open) seenUpdates.set(c.id,current.updated_at);
      else if (!seenUpdates.has(c.id)) seenUpdates.set(c.id,c.updated_at);
      const stage = stageOf(c);
      if (Object.hasOwn(counts,stage)) ++counts[stage];
      if (stageFilter && stageFilter!==stage) continue;
      if (query && ![c.title,c.project,c.id].join(" ").toLowerCase().includes(query.toLowerCase())) continue;
      const label = stage==="empty" ? "未发送" : stage==="idle" && c.last_kind==="error" ? "出错" :
        stage==="idle" && c.last_kind==="status" ? "中断" : labels[stage];
      rows.push({id:c.id,title:c.title,project:c.project,stage,label,changed:c.updated_at>seenUpdates.get(c.id)});
    }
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
    find(".open-chat-side").setAttribute("aria-label","展开会话列表"+(counts.waiting?"，"+counts.waiting+" 个待确认":""));
    const groups = new Map();
    for (const row of rows) {
      const key=row.project || "";
      if (!groups.has(key)) groups.set(key,[]);
      groups.get(key).push(row);
    }
    let content = "";
    for (const [project,items] of groups) {
      const name = project ? basename(project) : "普通对话";
      const opened = !collapsed.has(project);
      content += `<section class="chat-group"><button class="chat-group-toggle" data-group="${esc(project)}" aria-expanded="${opened}" title="${esc(project || name)}">${icon(project ? "folder" : "bubble")}<span>${esc(name)}</span>${icon("down")}</button>`;
      if (opened) content += items.map(c => {
        const title=esc(c.title || "新对话");
        const state=esc(c.label);
        return `<a href="${link(c.id)}" class="chat-history-item ${c.id===currentId?"selected":""}" ${c.id===currentId?'aria-current="page"':""} title="${title} · ${state}" data-state="${esc(c.stage)}">
          <span>${title}</span>${c.changed?'<i class="chat-history-state" title="有新动态"><span class="sr-only">有新动态</span></i>':""}<small>${state}</small></a>`;
      }).join("");
      content += "</section>";
    }
    if (listError) content += `<div class="chat-list-empty">${esc(listError)} <button class="chat-text-btn" data-chat-action="refresh">重试</button></div>`;
    else if (!content) content = '<div class="chat-list-empty">'+icon("history")+(query ? "未找到匹配的会话" : stageFilter ? "暂无"+labels[stageFilter]+"的会话" : "会话开始后会显示在这里")+"</div>";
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
    box.textContent="正在读取文件夹…";
    try {
      const result=await request("/api/folders"+(path?"?path="+encodeURIComponent(path):""));
      if(!box.isConnected || ticket!==folderRequest)return;
      folderPath=result.path;
      const rootButtons=(result.roots || []).map(r=>'<button type="button" class="chat-folder-root" data-folder="'+esc(r.path)+'" title="'+esc(r.path)+'">'+esc(r.name)+'</button>').join("");
      const children=(result.dirs || []).map(r=>'<button type="button" class="chat-dir" data-folder="'+esc(r.path)+'">'+icon("folder")+'<span>'+esc(r.name)+'</span></button>').join("");
      box.innerHTML='<div class="chat-folder-roots">'+rootButtons+'</div><div class="chat-current-dir"><strong>'+esc(result.path)+'</strong>'+(result.parent?'<button type="button" class="chat-text-btn" data-folder="'+esc(result.parent)+'">上一级</button>':'')+'</div><div class="chat-dir-list">'+(children || '<span class="chat-folder-empty">没有子文件夹</span>')+'</div><button type="button" class="btn chat-use-dir" data-chat-action="use-folder">使用此目录</button>';
    } catch(e) {
      if(!box.isConnected || ticket!==folderRequest)return;
      box.innerHTML='<span class="chat-path-error">'+esc(e.message)+'</span> <button type="button" class="chat-text-btn" data-folder="">返回主目录</button>';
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
    const name = currentId ? current?.title || (detailError ? "会话" : "正在打开会话…") : "新对话";
    find("#chat-name").textContent = name;
    document.title = (current?.title || "对话")+" · SpecHarness";
    const context=find("#chat-project");
    context.textContent = project ? basename(project) : "普通对话";
    context.title = project || "普通对话";
    const trace=find("#chat-trace");
    const href = current?.events?.length ? "#sessions/"+encodeURIComponent(current.id) : "";
    find(".chat-outputs").hidden=!current?.events?.some(e=>e.kind!=="user");
    trace.hidden = !!currentId && !current;
    if (trace.dataset.href !== href) {
      trace.innerHTML = href ? '<a class="chat-trace-link" href="'+href+'">'+icon("trace")+'<span class="chat-route-strip" aria-hidden="true" hidden></span><span class="chat-last-route"></span><span>运行轨迹</span></a>' : '<button class="chat-preview" data-chat-action="preview" title="用脚本化模型在临时项目中演示，不调用模型 API">'+icon("play")+'离线演示</button>';
      trace.dataset.href=href;
    }
    if (href) {
      const toggle = trace.querySelector("a"), drawer = find("trace-drawer");
      toggle.setAttribute("aria-controls",drawer.id);
      toggle.setAttribute("aria-expanded",String(!drawer.hidden));
      updateRouteStrip(toggle, current.recent_routes || []);
      if (!drawer.hidden) drawer.sync(current);
    } else {
      trace.querySelector(".chat-preview").setAttribute("aria-expanded","false");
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
    const caption = link.querySelector(".chat-last-route");
    caption.textContent = latest ? "第 "+latest.index+" 步 · "+(routeNames[latest.route] || "未识别路由")+(latest.status==="failed"?" · 失败":"") : "";
    caption.dataset.route = latest?.route || "";
    link.classList.toggle("has-routes", Boolean(latest));
    if (!latest) {
      link.removeAttribute("title");
      link.removeAttribute("aria-label");
      strip.replaceChildren();
      return;
    }
    const describe = step => "第 "+step.index+" 步 · "+(routeNames[step.route] || "未识别路由")+(step.status==="failed"?" · 失败":"");
    strip.replaceChildren(...steps.map(step => {
      const bar = document.createElement("i");
      bar.title = describe(step);
      bar.dataset.route = Object.hasOwn(routeNames,step.route) ? step.route : "unknown";
      if (step.status === "failed") bar.classList.add("route-failed");
      if (previous && step.index > previous) bar.classList.add("route-new");
      return bar;
    }));
    link.title = steps.map(describe).join("\n");
    link.setAttribute("aria-label","查看运行轨迹，最近一次为"+describe(latest));
  }
  function welcome() {
    const project=currentId?current?.project:draftFor("").project;
    if (currentId && !current) return detailError ? `<div class="chat-error-empty">${icon("alert")}<h1>无法打开会话</h1><p>${esc(detailError)}</p><button class="btn" data-chat-action="refresh">重新加载</button></div>` : '<p class="chat-loading">正在读取会话…</p>';
    return `<div class="chat-welcome"><chat-route-instrument></chat-route-instrument>
      <div class="welcome-caption">
        <h1>${project?"一起处理这个项目":"今天想做什么？"}</h1>
        <p>${project?'已绑定 <strong title="'+esc(project)+'">'+esc(basename(project))+'</strong>，可以开始提问或描述要修改的代码。':"直接提问，或绑定本机项目一起写代码。"}</p>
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
      out.push('<div class="chat-code" data-incomplete="'+incomplete+'"><div class="chat-code-head"><span>'+esc(lang || "代码")+'</span><button type="button" data-chat-action="copy" aria-label="复制代码">'+icon("copy")+'<span>复制</span></button></div><pre><code>'+esc(code.join("\n"))+'</code></pre></div>');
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
    if(e.kind==="user") return '<div class="chat-user-message"><span class="sr-only">你</span><p>'+esc(text)+'</p></div>';
    if(e.kind==="assistant") return '<div class="chat-reply"><img class="chat-avatar" src="/static/mark.svg" alt=""><div class="chat-reply-body"><strong class="chat-author">SpecHarness</strong><div class="chat-prose">'+markdown(text)+'</div></div></div>';
    if(e.kind==="tool") {
      const [first,...rest]=text.split(/\r?\n/);
      const title=first.length<=105 ? first : first.slice(0,102)+"…";
      const more=rest.length ? (first.length>105?text:rest.join("\n")) : (first.length>105?text:"");
      const summary=icon("tool")+'<span>'+esc(title || "工具调用")+'</span>';
      return more ? '<details class="chat-tool" '+(expanded?"open":"")+'><summary>'+summary+icon("down")+'</summary><pre>'+esc(more)+'</pre></details>' : '<div class="chat-tool compact">'+summary+'</div>';
    }
    if(e.kind==="permission"){
      const key=e.permission_id, decision=e.decision==="allowed"?"已允许":e.decision==="denied"?(e.intervention==="denied"?"已拒绝":"未授权"):"";
      const loading=key && permissionBusy.has(String(key));
      return `<section class="chat-permission" data-decision="${e.decision==="allowed"?"allowed":e.decision==="denied"?"denied":"pending"}"><h3>${icon(decision?(e.decision==="allowed"?"check":"close"):"shield")}${decision?"操作授权":"需要你的确认"}</h3><pre>${esc(text)}</pre>
        ${key&&!decision ? `<div class="chat-approval"><button class="btn" data-permission="${esc(key)}" data-answer="no" ${loading?"disabled":""}>拒绝</button><button class="btn primary" data-permission="${esc(key)}" data-answer="yes" ${loading?"disabled":""}>允许此操作</button></div>` : '<div class="chat-permission-result">'+esc(decision || "确认已结束")+'</div>'}</section>`;
    }
    if(e.kind==="error")return '<div class="chat-event-error">'+icon("alert")+'<p>'+esc(text)+'</p></div>';
    return '<div class="chat-status-event">'+icon("activity")+'<span>'+esc(text)+'</span></div>';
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
        entry.node.innerHTML=eventHTML(e,expanded);
        if (resolved && !document.hidden) entry.node.classList.add("chat-just-resolved");
        entry.pendingPermission=Boolean(e.permission_id);
        entry.signature=signature;
      }
    }
    for(const [id,entry] of nodeCache)if(!seen.has(id)){entry.node.remove();nodeCache.delete(id);}
    const progress=find(".chat-progress");
    const stage=current?.status || "idle";
    area.dataset.stage=stage;
    const progressText=stage==="running"?"正在处理…":stage==="waiting"?"正在等待操作确认":"";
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
    const details=event.querySelector("details");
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
    const path=currentId ? current?.project : d.project;
    const bind=find(".chat-bind");
    bind.disabled=!!currentId || d.sending;
    bind.title=path || (currentId?"普通对话":"为新会话绑定本机项目");
    bind.querySelector("span").textContent=path?basename(path):currentId?"普通对话":"绑定项目";
    const policy=currentId ? current?.policy || "balanced" : d.policy;
    const trigger=find(".chat-policy");
    trigger.disabled=d.sending || unavailable;
    trigger.querySelector("span").textContent=unavailable?"…":policies[policy][0];
    trigger.title=(currentId?"查看":"选择")+"路由偏好 · "+policies[policy][0];
    trigger.setAttribute("aria-label",trigger.title);
    for(const option of area.querySelectorAll("button[data-policy]")){
      option.setAttribute("aria-pressed",String(policy===option.dataset.policy));
      option.disabled=!!currentId || d.sending;
    }
    find(".chat-policy-note").textContent=currentId?"本对话的偏好已固定。新建对话可以重新选择。":"首次发送后，本对话将沿用所选偏好。";
    const message=d.error || actionError || (current && detailError ? "刷新失败 · "+detailError : "");
    const notice=find(".chat-notice");
    if(notice.textContent!==message)notice.textContent=message;
    notice.hidden=!message;
  }
  function showDetail(data) {
    if(!data || data.id!==currentId || !area)return;
    current=data; detailError="";
    const signature=JSON.stringify(data);
    if(signature!==detailSignature){detailSignature=signature;renderHeader();renderMessages();}
    renderComposer();
  }
  function schedule() {
    clearTimeout(timer);
    if(!area || document.hidden)return;
    const delay=active(current?.status)?850:chats.some(c=>c.status==="running")?1800:4000;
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
      else listError="会话列表载入失败 · "+list.reason.message;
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
    if(!d.request || d.request.text!==text)d.request={text,id:crypto.randomUUID()};
    let id=from;
    try {
      if(!id){
        const created=await request("/api/chats",{project:d.project,policy:d.policy});
        id=created.id;
        if(!id)throw new Error("服务未返回会话编号。");
        drafts.set(id,d);
        if(drafts.get("")===d)drafts.set("",fresh());
        if(area && generation===gen && !currentId)openChatId(id);
      }
      const result=await request("/api/chats/"+encodeURIComponent(id)+"/messages",{text,request_id:d.request.id});
      ++mutation;
      d.text="";d.request=null;
      if(area && id===currentId && result.id===id)showDetail(result);
    } catch(err){d.error="发送失败 · "+err.message;}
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
    catch(e){if(currentId===id)actionError="停止失败 · "+e.message;}
    finally {if(stopPending===id)stopPending="";if(area && currentId===id){renderComposer();refresh();}}
  }
  async function permission(id,allow) {
    const session=currentId;
    if(!session || permissionBusy.has(id))return;
    permissionBusy.add(id);actionError="";renderMessages();
    try {const data=await request("/api/chats/"+encodeURIComponent(session)+"/permissions/"+encodeURIComponent(id),{allow});++mutation;if(currentId===session && data.id===session)showDetail(data);}
    catch(e){if(currentId===session)actionError="授权提交失败 · "+e.message;}
    finally {permissionBusy.delete(id);if(area && currentId===session){renderMessages();renderComposer();refresh();}}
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
    if(b.dataset.permission){permission(b.dataset.permission,b.dataset.answer==="yes");return;}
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
        try{await navigator.clipboard.writeText(b.closest(".chat-code").querySelector("pre code").textContent);b.querySelector("span").textContent="已复制";}
        catch{b.querySelector("span").textContent="请选择代码复制";}
        break;
      }
    }
  }
  function onInput(e) {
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
        find(".chat-path-error").textContent="请填写本机项目的绝对路径，或以 ~/ 开头的主目录路径。";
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
    outputs=null;
    area=null;current=null;currentId="";nodeCache=new Map();refreshOnce=false;
  }
  async function mount(root,id) {
    if(area===root && currentId===id){return refresh();}
    unmount();++generation;
    area=root;currentId=id;current=null;detailError="";actionError="";nodeCache=new Map();permissionBusy=new Set();
    listSignature="";detailSignature="";historyLoaded=false;
    area.classList.add("native-chat");area.setAttribute("aria-busy","true");area.innerHTML=shell();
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

