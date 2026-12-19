// Index only the current conversation. A proposed diff and a tool receipt are separate evidence.
(() => {
  "use strict";
  const {t,systemText} = window.SpecI18n;
  const categories = {
    all:t("All","全部"),acceptance:t("Checks","验收"),change:t("Changes","变更"),code:t("Code","代码"),
    permission:t("Approvals","授权"),tool:t("Tools","工具"),assistant:t("Replies","回复")
  };
  const firstLine = text => text.split(/\r?\n/,1)[0];
  const duration = ms => ms<1000 ? t(`${ms} ms`,`${ms} 毫秒`) : t(`${(ms/1000).toFixed(1)} s`,`${(ms/1000).toFixed(1)} 秒`);
  const round = turn => t(`Turn ${turn}`,`第 ${turn} 轮`);
  const checksTitle=t("Acceptance checks","自动验收");
  const phases={
    planning:t("Planning checks","拆解验收项"), implementing:t("Implementing","实现中"),
    checking:t("Checking","验证中"),
    repairing:t("Repairing","修复中"), complete:t("Complete","验收完成"),
    incomplete:t("Incomplete","验收未完成"), stopped:t("Stopped","已停止")
  };
  const states={
    pending:t("Pending","待验证"), passed:t("Passed","通过"), failed:t("Failed","失败"),
    unverified:t("Unverified","未验证"), skipped:t("Skipped","已跳过"), error:t("Error","出错")
  };
  const checkReasons={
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
  function acceptanceRecord(data) {
    const items=(data.items || []).map(item=>{
      const status=Object.hasOwn(states,item.status)?item.status:"unverified";
      const reason=Object.hasOwn(checkReasons,item.reason)?checkReasons[item.reason]:"";
      const evidence=(item.evidence || []).map(e=>{
        const attempt=e.attempt?t(`After repair ${e.attempt}`,`第 ${e.attempt} 轮修复后`):t("Initial run","初次运行");
        const status=Object.hasOwn(states,e.status)?e.status:"unverified";
        return {status,label:[attempt,e.runner,states[status]].filter(Boolean).join(" · "),test:e.test,detail:e.detail};
      }).reverse();
      const name=item.target || item.test;
      const target=name?t(`Expected test · ${name}`,`预期测试 · ${name}`):"";
      return {...item,status,reason,evidence,target};
    });
    let phase=Object.hasOwn(phases,data.phase)?data.phase:"incomplete";
    const passed=items.filter(item=>item.status==="passed").length;
    // A project-wide failure can coexist with green results for every named requirement.
    if(phase==="complete" && (data.truncated || !items.length || passed!==items.length || (data.suite && data.suite!=="passed")))phase="incomplete";
    const warning=data.truncated?t("Only eight checks fit in one turn. Send the remaining requirements separately.","单次最多验收 8 项，请拆分剩余要求。"):"";
    const count=items.length ? t(`${passed}/${items.length} passed`,`通过 ${passed}/${items.length} 项`) : "";
    const meta=[
      data.runner,Object.hasOwn(suites,data.suite)?suites[data.suite]:"",
      data.suite==="unverified" ? (data.unverified_tests || []).join(", ") : "",
      data.source==="local"?t("Local plan","本地方案"):data.source==="model"?t("Model plan","模型方案"):"",
      t(`Repairs ${data.repairs || 0}/2`,`修复 ${data.repairs || 0}/2 轮`)
    ].filter(Boolean).join(" · ");
    const suiteProblem=data.suite!=="passed" && Object.hasOwn(suites,data.suite)?suites[data.suite]:"";
    const title=[suiteProblem || phases[phase],count].filter(Boolean).join(" · ");
    const text=[checksTitle,title,meta,warning,...items.flatMap(item=>[
      `${item.id} · ${states[item.status]} · ${item.text}`,item.reason,item.target,
      ...item.evidence.flatMap(e=>[e.label,e.test,e.detail])
    ])].filter(Boolean).join("\n");
    return {title,phase,count,meta,items,text,warning};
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
        add(["acceptance"],checksTitle,record.title,{text:record.text,acceptance:record});
      } else if (kind==="permission") {
        const change=/^(?:修改 |(?:修改|移动|删除)文件(?: · |\n|$))/.test(text);
        const pending=Boolean(permission_id && !decision);
        const state=pending?t("Pending","待确认"):decision==="allowed"?t("Allowed","已允许"):event.intervention==="denied"?t("Denied","已拒绝"):t("Not approved","未授权");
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
    function showChecks(target,record,reset=false) {
      const {phase,count,meta,items}=record;
      const open=new Set(reset?[]:[...target.querySelectorAll("details[open]")].map(el=>el.dataset.check));
      const focused=target.contains(document.activeElement) ? document.activeElement.closest("details")?.dataset.check : null;
      const glyph={pending:"history",passed:"check",failed:"close",unverified:"alert",error:"alert",skipped:"history"};
      target.innerHTML=`<section class="acceptance-card" data-phase="${phase}" aria-label="${checksTitle}">
        <div class="acceptance-title" role="status">${icon("flask")}<h3>${checksTitle}</h3><span>${phases[phase]}</span><strong>${esc(count)}</strong></div>
        <div class="acceptance-meter" aria-hidden="true">${items.map(item=>`<i data-result="${item.status}"></i>`).join("")}</div>
        <p class="acceptance-meta">${esc(meta)}</p>
        ${record.warning?`<p class="acceptance-warning">${icon("alert")}${record.warning}</p>`:""}
        ${items.map(item=>`<details class="acceptance-item" data-check="${esc(item.id)}" data-result="${item.status}" ${open.has(String(item.id))?"open":""}>
          <summary><span class="check-state">${icon(glyph[item.status])}${states[item.status]}</span>
            <span class="check-text"><b>${esc(item.id)}</b> ${esc(item.text)}${item.reason?`<small>${esc(item.reason)}</small>`:""}</span>${icon("down")}
          </summary>
          <div class="check-evidence">
            ${item.target?`<code>${esc(item.target)}</code>`:""}
            ${item.evidence.map(e=>`<div data-result="${e.status}"><strong>${esc(e.label)}</strong><code>${esc(e.test)}</code>${e.detail?`<p>${esc(e.detail)}</p>`:""}</div>`).join("") ||
              `<span>${t("No test results yet.","暂无测试结果。")}</span>`}
          </div>
        </details>`).join("")}
      </section>`;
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
