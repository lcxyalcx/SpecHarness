// Index only the current conversation. A proposed diff and a tool receipt are separate evidence.
(() => {
  "use strict";
  const categories = {all:"全部",change:"变更",code:"代码",permission:"授权",tool:"工具",assistant:"回复"};
  const firstLine = text => text.split(/\r?\n/,1)[0];
  const duration = ms => ms<1000 ? ms+" 毫秒" : (ms/1000).toFixed(1)+" 秒";

  function interventions(stats) {
    if (!stats) return "早期会话未记录人工介入数据";
    const {allowed,denied,interrupted,confirmation_ms}=stats;
    const time=confirmation_ms==null ? "" : " · 确认共等待 "+duration(confirmation_ms);
    const scope=stats.complete?"":"（仅升级后）";
    return `人工介入${scope} ${allowed+denied+interrupted} 次 · 允许 ${allowed} · 拒绝 ${denied} · 停止 ${interrupted}${time}`;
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
        add(["assistant"],"助手回复",firstLine(text.trim()));
        // Reuse the conversation renderer’s fenced-code boundaries and copy semantics.
        nodeCache.get(id).node.querySelectorAll(".chat-code").forEach((block,i)=>{
          const code=block.querySelector("code").textContent;
          const lang=block.querySelector(".chat-code-head span").textContent;
          const label=block.dataset.incomplete==="true" ? "未闭合代码块" : "回复中的代码";
          add(["code"],label,lang+" · "+firstLine(code.trim()),{key:id+"."+i,block:i,text:code});
        });
      } else if (kind==="permission") {
        const change=/^(?:修改 |(?:修改|移动|删除)文件(?: · |\n|$))/.test(text);
        const pending=Boolean(permission_id && !decision);
        const state=pending?"待确认":decision==="allowed"?"已允许":event.intervention==="denied"?"已拒绝":"未授权";
        const time=event.confirmation_ms==null?"":" · "+duration(event.confirmation_ms);
        add(change?["permission","change"]:["permission"],state+(change?" · 变更请求":" · 授权")+time,firstLine(text),{pending,diff:change});
      } else if (kind==="tool") {
        const path=/^已写入 ([^\r\n]+)。$/.exec(text)?.[1];
        const previous=events[index-1];
        const matched=path && previous?.kind==="permission" && previous.decision==="allowed" &&
          firstLine(previous.text)==="修改 "+path;
        const change=path || /^完成 · (?:修改|删除|移动)文件(?: · |$)/.test(text);
        const label=matched?"工具报告已写入":change?"变更记录":"工具记录";
        // Never infer a write from permission alone or attach the nearest unrelated diff.
        add(change?["tool","change"]:["tool"],label,path || firstLine(text),matched ? {
          text:text+"\n\n"+previous.text, diff:true, written:path
        } : {});
      } else {
        add(["tool"],kind==="error"?"错误":"状态",firstLine(text));
      }
    }
    return items.reverse();
  }

  window.SpecHarnessOutputs = (root,{icon,esc,locate,nodeCache,saveFeedback}) => {
    const dialog=document.createElement("dialog");
    dialog.className="output-dialog";
    dialog.setAttribute("aria-labelledby","output-heading");
    dialog.innerHTML=`<header><h2 id="output-heading">会话产出</h2><span></span>
      <button data-feedback aria-haspopup="dialog">评价与导出</button>
      <button class="chat-quiet" data-close aria-label="关闭会话产出">${icon("close")}</button></header>
      <div class="output-interventions" title="从服务发出请求到收到允许或拒绝为止。停止和过期不计入等待时长。"></div>
      <div role="group" class="output-tabs" aria-label="按产出内容筛选">
        ${Object.entries(categories).map(([key,label])=>`<button data-category="${key}">${label}<small></small></button>`).join("")}
      </div>
      <div class="output-body">
        <div class="output-list" aria-label="按轮次排列的会话记录"></div>
        <section class="output-detail" aria-label="记录预览">
          <div class="output-actions"><strong></strong>
            <button data-jump></button>
            <button data-copy>${icon("copy")}<span role="status">复制</span></button>
          </div>
          <pre tabindex="0"></pre>
        </section>
      </div>
      <footer><span>仅显示会话记录。变更请求和代码块不代表已写入，工具返回可能已截断。</span>
        <button data-summary hidden></button></footer>`;
    root.querySelector(".chat-layout").append(dialog);
    const find=selector=>dialog.querySelector(selector);
    const list=find(".output-list"), pre=find("pre"), copy=find("[data-copy] span");
    let records=[], category="all", selected;
    const summary=find("[data-summary]");
    const outcomes={resolved:"已解决",partial:"部分解决",unresolved:"未解决"};
    const reasons={inaccurate:"结果不准",tool_failure:"工具失败",slow:"等待过久",manual_check:"需要手动核验",cost:"费用过高",other:"其他"};
    const options=obj=>Object.entries(obj).map(([value,text])=>`<option value="${value}">${text}</option>`).join("");
    const feedback=document.createElement("dialog");
    feedback.className="chat-feedback";
    feedback.setAttribute("aria-labelledby","feedback-title");
    feedback.innerHTML=`<form>
      <div class="chat-dialog-head"><h2 id="feedback-title">会话评价</h2><button type="button" class="chat-quiet" data-cancel aria-label="关闭评价">${icon("close")}</button></div>
      <p>仅记录你的主观判断，测试结果以工具回执为准。评价保存在本机，发送新消息后清除。</p>
      <label>任务解决程度<select name="outcome" required><option value="">请选择</option>${options(outcomes)}</select></label>
      <label>主要原因（可选）<select name="reason"><option value="">不填写</option>${options(reasons)}</select></label>
      <div class="feedback-actions"><button type="button" class="btn" data-clear>清除评价</button><button class="btn primary" type="submit">保存评价</button></div>
      <p role="status"></p>
      <p data-accounting hidden>后台请求尚未结算。当前摘要仅含已记录的步数，费用暂为空。请稍后重新下载。</p>
      <a download="chat-feedback.json">下载去身份摘要 · JSON</a>
      <p>仅含已保存的评价、路由偏好、介入统计、步数和估算费用。不含消息、路径或会话编号，不会上传。</p>
    </form>`;
    dialog.after(feedback);
    const form=feedback.querySelector("form"), fields=form.elements;
    const status=form.querySelector("[role=status]"), trigger=find("[data-feedback]");
    const clear=form.querySelector("[data-clear]"), download=form.querySelector("a");
    let current, version;
    function syncFeedback(chat) {
      current=chat;
      form.querySelector("[data-accounting]").hidden=!chat.accounting_pending;
      trigger.disabled=chat.status!=="idle";
      trigger.title=trigger.disabled?"对话结束后可评价和下载":"评价与导出";
      trigger.textContent=chat.feedback ? outcomes[chat.feedback.outcome]+" · 导出" : "评价与导出";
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
      }catch(error){status.textContent=error.message;}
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
        status.textContent="请先保存评价，再下载摘要。";
      }
    };

    function select(item) {
      const changed=selected?.key!==item?.key;
      const redraw=changed || selected?.text!==item?.text;
      selected=item;
      find(".output-detail").hidden=!item;
      if (!item) {pre.replaceChildren();return;}
      for (const row of list.querySelectorAll("button")) {
        row.setAttribute("aria-pressed",String(row.dataset.entry===item.key));
      }
      find(".output-actions strong").textContent=(item.turn?"第 "+item.turn+" 轮 · ":"")+item.label;
      find("[data-jump]").hidden=!item.id;
      find("[data-jump]").textContent=item.pending?"去确认":"定位原文";
      find("[data-copy]").disabled=!item.text;
      if (!redraw) return;
      copy.textContent="复制";
      const top=changed?0:pre.scrollTop;
      if (item.diff) {
        pre.innerHTML=item.text.split("\n").map(line=>{
          const tone=line.startsWith("@@")?"hunk":line.startsWith("+")?"add":line.startsWith("-")?"remove":"";
          return tone?'<span class="'+tone+'">'+esc(line)+'</span>':esc(line);
        }).join("\n");
      } else pre.textContent=item.text;
      pre.scrollTop=top;
      if (changed) pre.scrollLeft=0;
    }

    function render() {
      for (const tab of dialog.querySelectorAll("[data-category]")) {
        const key=tab.dataset.category;
        const count=key==="all"?records.length:records.filter(r=>r.tags.includes(key)).length;
        tab.setAttribute("aria-pressed",String(key===category));
        tab.querySelector("small").textContent=count;
      }
      // Include only exact, adjacent receipt pairs. Retain repeated edits in chronological order.
      const writes=records.filter(r=>r.written);
      const paths=new Set(writes.map(r=>r.written));
      summary.hidden=!writes.length || (category!=="change" && category!=="all");
      summary.textContent="复制写入摘要 · "+paths.size+" 个文件";
      const rows=records.filter(r=>category==="all" || r.tags.includes(category));
      const focus=list.contains(document.activeElement)?document.activeElement.dataset.entry:null;
      const html=rows.map((r,i)=>{
        const group=i && rows[i-1].turn===r.turn ? "" :
          `<h3>第 ${r.turn} 轮 · ${esc(r.prompt)}</h3>`;
        return group+`<button data-entry="${esc(r.key)}" data-type="${r.tags[0]}">
          <small>${esc(r.label)}</small><span>${esc(r.title.slice(0,140) || r.label)}</span></button>`;
      }).join("");
      list.innerHTML=html || '<p role="status">本次会话暂无'+categories[category]+'记录</p>';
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
        const lines=records.filter(r=>r.written).reverse().map(r=>"第 "+r.turn+" 轮 · "+firstLine(r.text));
        const value="会话中的写入回执（未核对当前文件）\n"+lines.join("\n");
        try {
          await navigator.clipboard.writeText(value);
          summary.textContent="已复制写入摘要";
        } catch {
          // Keep the generated summary selectable when clipboard permissions are unavailable.
          select({key:"summary",label:"写入摘要",text:value});
        }
      }
      if (button.hasAttribute("data-copy") && selected) {
        const item=selected;
        try {
          await navigator.clipboard.writeText(item.text);
          if (selected?.key===item.key && selected.text===item.text) copy.textContent="已复制";
        } catch {
          if (selected?.key!==item.key || selected.text!==item.text) return;
          pre.focus();
          getSelection().selectAllChildren(pre);
          copy.textContent="请手动复制";
        }
      }
    });
    dialog.addEventListener("close",()=>{
      records=[];
      selected=null;
      list.replaceChildren();
      pre.replaceChildren();
    });
    return {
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
