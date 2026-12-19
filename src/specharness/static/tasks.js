// Background work is shared across chats. Notes and test grants belong to the open project.
(() => {
  "use strict";
  const {t}=window.SpecI18n;
  const tasksTitle=t("Background tasks","后台任务"), notesTitle=t("Project notes","项目记忆");
  window.SpecHarnessTasks=(root,{icon,esc,labels,queueReason,request,taskRequest,renderComposer,newChat,setSide})=>{
    const find=s=>root.querySelector(s);
    function dialog(name,title,body) {
      const el=document.createElement("dialog");
      el.className="task-dialog "+name;
      el.setAttribute("aria-labelledby",name+"-title");
      el.innerHTML=`<div class="chat-dialog-head"><h2 id="${name}-title">${icon(name==="task-queue"?"activity":"pen")}${title}</h2>
        <button class="chat-quiet" aria-label="${t("Close","关闭")}">${icon("close")}</button></div>${body}`;
      el.querySelector(".chat-quiet").onclick=()=>el.close();
      find(".chat-layout").append(el);
      return el;
    }
    const queueDialog=dialog("task-queue",tasksTitle,`
      <div class="task-capacity"><div class="task-load"><strong></strong><span></span></div><div class="slot-meter" aria-hidden="true"></div>
      <p>${t("Tasks awaiting approval keep their slot. Tasks in the same or nested folders run one at a time.",
        "待确认的任务占用并行名额。同一目录或上下级目录中的任务依次执行。")}</p></div>
      <div class="task-list"></div><p role="alert"></p>
      <button class="btn primary" data-start>${icon("plus")}${t("Start another chat","新建对话")}</button>`);
    const list=queueDialog.querySelector(".task-list"),queueError=queueDialog.querySelector("[role=alert]");
    let queueKey="";
    queueDialog.querySelector("[data-start]").onclick=()=>{queueDialog.close();newChat();};
    list.onclick=async event=>{
      if(event.target.closest("a")){
        queueDialog.close();
        setSide(false);
        return;
      }
      const stop=event.target.closest("[data-stop-task]");
      if(!stop || stop.disabled)return;
      stop.disabled=true;
      queueError.textContent="";
      try { await taskRequest(stop.dataset.stopTask,"stop",{}); }
      catch(err){queueError.textContent=err.message;stop.disabled=false;}
    };
    function queue(tasks) {
      const running=tasks.filter(c=>c.status!=="queued");
      const waiting=tasks.filter(c=>c.status==="queued").sort((a,b)=>a.queue_position-b.queue_position);
      const rows=[...running,...waiting];
      const key=JSON.stringify(rows.map(c=>[c.id,c.title,c.project,c.status,c.queue_position,c.queue_reason]));
      if(key===queueKey)return;
      queueKey=key;
      find(".chat-background b").textContent=rows.length;
      find(".chat-background").dataset.busy=String(rows.length>0);
      queueDialog.querySelector(".task-load strong").textContent=t(`${running.length} of 3 slots in use`,`使用中 ${running.length}/3`);
      queueDialog.querySelector(".task-load span").textContent=t(`${waiting.length} queued`,`排队中 ${waiting.length}`);
      queueDialog.querySelector(".slot-meter").innerHTML=[0,1,2].map(i=>
        `<i data-state="${esc(running[i]?.status || "free")}"></i>`).join("");
      const focus=list.contains(document.activeElement)?document.activeElement:null;
      list.innerHTML=rows.map(c=>{
        const queued=c.status==="queued";
        const action=queued?t("Cancel","取消排队"):t("Stop","停止");
        const status=queued?[labels.queued,c.queue_position,queueReason(c)].filter(Boolean).join(" · "):
          c.status==="waiting"?t("Approval needed","待确认"):labels[c.status];
        return `<div data-task-state="${esc(c.status)}">
          <a href="#chat/${encodeURIComponent(c.id)}">
            <i>${icon(queued?"history":c.status==="waiting"?"shield":"activity")}</i>
            <span>${esc(status)}</span><strong>${esc(c.title)}</strong><small>${esc(c.project || t("General chat","普通对话"))}</small>
          </a><button data-stop-task="${esc(c.id)}" aria-label="${esc(action+" · "+c.title)}">${action}</button></div>`;
      }).join("") || `<p>${t("No active tasks. Start another chat to submit a task.","暂无进行中的任务。新建对话即可提交任务。")}</p>`;
      if(focus){
        const next=[...list.querySelectorAll("a,button")].find(el=>focus.href?el.href===focus.href:el.dataset.stopTask===focus.dataset.stopTask);
        (next || queueDialog.querySelector("[data-start]")).focus({preventScroll:true});
      }
    }

    const notes=dialog("project-notes",notesTitle,`
      <p class="notes-project"></p>
      <p>${t("Notes stay on this device until you include them in a message. Only the coding agent receives them.",
        "记忆保存在本机。勾选后仅随下一条消息发给编码 Agent，独立验收不会读取。")}</p>
      <label class="notes-use"><input type="checkbox">${t("Include all notes in my next message","下一条消息使用全部项目记忆")}</label>
      <div class="notes-list"></div>
      <form><div class="note-editor"><label for="note-draft">${t("New note","新记忆")}</label>
        <textarea id="note-draft" rows="3" maxlength="400" required placeholder="${t("A project convention or a verified fix","项目约定或已验证的修复经验")}"></textarea>
        <p>${t("Up to 400 characters. Leave out credentials and sensitive data.","最多 400 字。请勿填写凭据或敏感信息。")}</p></div>
        <p role="status"></p>
        <div class="notes-actions"><span></span><button type="button" class="btn" data-done>${t("Done","完成")}</button>
        <button type="submit" class="btn primary">${t("Save note","保存记忆")}</button></div>
      </form>`);
    const noteList=notes.querySelector(".notes-list"),use=notes.querySelector("input");
    const status=notes.querySelector("[role=status]"),form=notes.querySelector("form"),input=form.querySelector("textarea");
    const save=form.querySelector("[type=submit]"),trigger=find(".chat-notes");
    const firstTrigger=find(".chat-preview-notes");
    let chat,draft,version=null,editing=false;
    let firstProject="",preview=null,loading=null;
    function cancelPreview(){
      loading?.abort();
      loading=null;
    }
    notes.onclose=()=>{if(!notes.open)cancelPreview();};
    notes.querySelector("[data-done]").onclick=()=>notes.close();
    use.onchange=()=>{draft.notes=use.checked?version:null;renderComposer();};
    function refreshNotes(){
      const memory=(chat || preview).memory;
      const key=JSON.stringify(memory.map(n=>n.id));
      if(draft.notes && draft.notes!==key)draft.notes=null;
      if(version!==key){
        version=key;
        noteList.innerHTML=memory.map(n=>`<div>${icon("folder")}<p>${esc(n.text)}</p>
          ${chat?`<button data-remove="${esc(n.id)}">${t("Delete","删除")}</button>`:""}</div>`).join("") ||
          `<p>${t("No notes saved yet.","尚未保存项目记忆。")}</p>`;
      }
      use.disabled=!memory.length || draft.sending || editing;
      use.checked=!!draft.notes;
      save.disabled=memory.length>=12 || editing;
      notes.querySelector(".notes-actions span").textContent=memory.length+"/12";
      trigger.disabled=draft.sending;
      trigger.dataset.enabled=String(use.checked);
      trigger.querySelector("span").textContent=use.checked?t(`Notes on · ${memory.length}`,`已启用记忆 · ${memory.length}`):notesTitle;
    }
    async function previewNotes(){
      cancelPreview();
      loading=new AbortController();
      const {signal}=loading;
      const project=firstProject,selected=draft.notes;
      notes.querySelector(".notes-project").textContent=project;
      status.textContent=t("Loading project notes…","正在加载项目记忆…");
      notes.querySelector(".notes-actions span").textContent="";
      use.disabled=true;use.checked=false;
      noteList.replaceChildren();version=null;
      preview=null;draft.notes=null;
      renderComposer();
      notes.showModal();
      try{
        const data=await request("/api/project-notes",{project},signal);
        if(signal.aborted || !notes.open || project!==firstProject)return;
        if(!data.project || !Array.isArray(data.memory))throw new Error();
        preview=data;
        draft.notes=selected;
        notes.querySelector(".notes-project").textContent=data.project;
        status.textContent="";
        renderComposer();
      }catch{
        if(!signal.aborted)status.textContent=t("Couldn’t load project notes. You can send without them.","无法加载项目记忆，仍可直接发送消息。");
      }
    }
    async function edit(payload) {
      if(editing || !chat)return;
      editing=true;
      status.textContent="";
      input.disabled=true;
      refreshNotes();
      try {
        await taskRequest(chat.id,"memory",payload);
        if(payload.text)input.value="";
        status.textContent=payload.text?t("Note saved.","记忆已保存。"):t("Note deleted.","记忆已删除。");
      }catch(err){status.textContent=err.message;}
      finally{editing=false;input.disabled=false;refreshNotes();}
    }
    form.onsubmit=e=>{
      e.preventDefault();
      if(input.value.trim())edit({text:input.value.trim()});
      else input.focus();
    };
    noteList.onclick=event=>{
      const button=event.target.closest("[data-remove]");
      if(!button || editing)return;
      if(button.dataset.confirm==="yes")edit({remove:button.dataset.remove});
      else {
        button.dataset.confirm="yes";
        button.textContent=t("Confirm deletion","确认删除");
        button.onblur=()=>{delete button.dataset.confirm;button.textContent=t("Delete","删除");};
      }
    };
    return {
      queue,
      dispose:cancelPreview,
      openQueue(){queueError.textContent="";queueDialog.showModal();},
      openNotes(text){
        form.querySelector(".note-editor").hidden=save.hidden=!!firstProject;
        if(firstProject)return previewNotes();
        if(trigger.hidden)return;
        status.textContent="";
        notes.querySelector(".notes-project").textContent=chat.project;
        input.value=(text || "").slice(0,400);
        notes.showModal();
        if(text)input.focus();
      },
      sync(current,d,project){
        chat=current;
        draft=d;
        if(firstProject!==project){
          cancelPreview();
          firstProject=project;
          preview=null;version=null;draft.notes=null;
        }
        trigger.hidden=!chat?.project || !Array.isArray(chat.memory);
        if(!trigger.hidden || preview)refreshNotes();
        else draft.notes=null;
        firstTrigger.hidden=!firstProject;
        if(firstProject){
          firstTrigger.disabled=draft.sending;
          firstTrigger.dataset.enabled=String(!!draft.notes);
          firstTrigger.querySelector("span").textContent=draft.notes
            ?t(`Project notes for the first message · ${preview.memory.length} selected`,`首条消息将附带 ${preview.memory.length} 条项目记忆`)
            :t("Review project notes for the first message","查看并选择是否在首条消息中附带项目记忆");
        }
        const grants=find(".chat-grants");
        grants.hidden=!chat?.test_grants?.length;
        if(!grants.hidden){
          const names=chat.test_grants.map(g=>g==="suite"?t("project suite","项目测试"):t("independent tests","独立用例"));
          grants.querySelector("span").textContent=t("Automatic reruns · ","本轮自动复跑 · ")+names.join(" + ");
        }
      }
    };
  };
})();
