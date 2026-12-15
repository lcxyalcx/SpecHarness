(() => {
  "use strict";

  const storageKey = "specharness.taskTemplates.v1";
  const maxTemplates = 32;
  const maxTitle = 80;
  const maxBody = 6000;
  const command = "/templates";
  const builtIns = [
    {
      id: "explain",
      title: "解释代码",
      body: "请解释下方代码的执行流程、输入输出和容易忽略的边界条件。\n\n代码或文件位置：",
    },
    {
      id: "diagnose",
      title: "定位报错",
      body: "请根据下方信息定位报错，按可能性排序并给出可验证的检查步骤。\n\n报错：\n复现步骤：\n预期结果：",
    },
    {
      id: "review",
      title: "审查变更",
      body: "请审查下方变更，优先指出功能回归、边界条件和缺失的验证，说明严重性与依据。\n\n变更或文件位置：",
    },
    {
      id: "test-plan",
      title: "制定测试计划",
      body: "请根据下方需求列出正常、边界和失败场景，并写明每个场景的验收条件。\n\n需求和现有测试：",
    },
  ];

  function validTemplate(row) {
    return typeof row?.id === "string" && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(row.id)
      && typeof row.title === "string" && row.title.trim() && row.title.length <= maxTitle
      && !/[\u0000-\u001f\u007f]/.test(row.title)
      && typeof row.body === "string" && row.body.trim() && row.body.length <= maxBody
      && !row.body.includes("\0");
  }

  function readTemplates() {
    let raw;
    try { raw = localStorage.getItem(storageKey); }
    catch { throw new Error("无法读取浏览器中的模板。请检查此站点的本地存储设置。"); }
    if (raw === null) return [];
    try {
      if (raw.length > maxTemplates * (6 * (maxTitle + maxBody) + 100)) throw new Error();
      const rows = JSON.parse(raw);
      if (!Array.isArray(rows) || rows.length > maxTemplates || !rows.every(validTemplate)
        || new Set(rows.map(row => row.id)).size !== rows.length) throw new Error();
      return rows;
    } catch {
      throw new Error("浏览器中的模板数据格式异常，暂时无法修改模板库。");
    }
  }

  function writeTemplates(rows) {
    try {
      localStorage.setItem(storageKey, JSON.stringify(rows));
    } catch {
      throw new Error("保存失败。请检查浏览器是否允许本地存储，或是否还有可用空间。");
    }
  }

  function downloadTemplate(row) {
    const name = row.title.replace(/[\\/:*?"<>|]+/g, "-").replace(/[. ]+$/, "") || "template";
    const url = URL.createObjectURL(new Blob([row.body], {type: "text/markdown;charset=utf-8"}));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `spec-template-${name}.md`;
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  window.SpecHarnessTemplates = (composer, icon) => {
    const input = composer.querySelector("#chat-input");
    const trigger = document.createElement("button");
    trigger.type = "button";
    trigger.className = "chat-templates-trigger";
    trigger.title = "任务模板 · 在空草稿输入 /templates 后按 Enter";
    trigger.setAttribute("aria-haspopup", "dialog");
    trigger.setAttribute("aria-controls", "chat-templates");
    trigger.innerHTML = `${icon("copy")}<span>任务模板</span>`;
    composer.querySelector(".chat-bind").after(trigger);

    const dialog = document.createElement("dialog");
    dialog.id = "chat-templates";
    dialog.className = "chat-template-dialog";
    dialog.setAttribute("aria-labelledby", "chat-templates-title");
    dialog.innerHTML = `
      <header class="chat-template-head">
        <h2 id="chat-templates-title">任务模板</h2>
        <button type="button" class="chat-quiet" data-template-action="close" aria-label="关闭任务模板">${icon("close")}</button>
      </header>
      <div class="chat-template-browse">
        <div class="chat-template-toolbar">
          <button type="button" class="btn" data-template-action="new">${icon("plus")}新建模板</button>
          <button type="button" class="btn" data-template-action="import">导入 Markdown</button>
          <input type="file" aria-label="导入 Markdown" accept=".md,.markdown,text/markdown" hidden>
        </div>
        <div class="chat-template-grid">
          <div class="chat-template-list">
            <h3>内置模板</h3><div data-template-list="built-in"></div>
            <h3>我的模板</h3><div data-template-list="local"></div>
          </div>
          <section class="chat-template-preview" aria-labelledby="chat-template-name">
            <h3 id="chat-template-name"></h3>
            <pre tabindex="0" aria-label="模板预览"></pre>
            <div class="chat-template-actions">
              <button type="button" class="btn primary" data-template-action="insert">插入草稿</button>
              <button type="button" class="btn" data-template-action="edit">编辑</button>
              <button type="button" class="btn" data-template-action="export">导出 Markdown</button>
              <button type="button" class="btn chat-template-delete" data-template-action="delete">删除</button>
            </div>
          </section>
        </div>
      </div>
      <form class="chat-template-editor" hidden>
        <h3></h3>
        <label for="chat-template-title-input">名称</label>
        <input id="chat-template-title-input" maxlength="${maxTitle}" required autocomplete="off">
        <label for="chat-template-body-input">文本</label>
        <textarea id="chat-template-body-input" maxlength="${maxBody}" rows="7" required></textarea>
        <div class="chat-template-actions">
          <button type="submit" class="btn primary">保存模板</button>
          <button type="button" class="btn" data-template-action="cancel">取消</button>
        </div>
      </form>
      <p class="chat-template-status" role="status"></p>`;
    document.body.append(dialog);

    const find = selector => dialog.querySelector(selector);
    const action = name => find(`[data-template-action="${name}"]`);
    const browse = find(".chat-template-browse");
    const editor = find(".chat-template-editor");
    const title = find("#chat-template-title-input");
    const body = find("#chat-template-body-input");
    const status = find(".chat-template-status");
    const picker = find("input[type=file]");
    const events = new AbortController();
    const options = {signal: events.signal};
    let local = [], selected = builtIns[0], editing = null, returnTo = trigger;
    let importRevision = 0;

    function select(row) {
      selected = row;
      find("#chat-template-name").textContent = row.title;
      find(".chat-template-preview pre").textContent = row.body;
      const personal = local.includes(row);
      action("edit").hidden = !personal;
      action("delete").hidden = !personal;
      for (const button of dialog.querySelectorAll("[data-template-id]")) {
        button.setAttribute("aria-pressed", String(button.dataset.templateId === row.id));
      }
    }

    function renderList(group, rows) {
      const container = find(`[data-template-list="${group}"]`);
      if (!rows.length) {
        const empty = document.createElement("p");
        empty.textContent = "尚无本机模板";
        container.replaceChildren(empty);
        return;
      }
      container.replaceChildren(...rows.map(row => {
        const button = document.createElement("button");
        button.type = "button";
        button.dataset.templateId = row.id;
        button.textContent = row.title;
        return button;
      }));
    }

    function showBrowse(id = selected.id) {
      ++importRevision;
      browse.hidden = false;
      editor.hidden = true;
      renderList("built-in", builtIns);
      renderList("local", local);
      select([...builtIns, ...local].find(row => row.id === id) || builtIns[0]);
    }

    function showEditor(heading, values = {}, existing = null) {
      ++importRevision;
      status.textContent = "";
      editing = existing;
      browse.hidden = true;
      editor.hidden = false;
      find(".chat-template-editor h3").textContent = heading;
      title.value = values.title ?? "";
      body.value = values.body ?? "";
      title.focus();
    }

    function open(opener) {
      returnTo = opener;
      status.textContent = "";
      try { local = readTemplates(); }
      catch (error) { local = []; status.textContent = error.message; }
      showBrowse();
      dialog.showModal();
      find('[aria-pressed="true"]').focus();
    }

    function publishDraft(value) {
      input.value = value;
      input.dispatchEvent(new Event("input", {bubbles: true}));
    }

    function insert() {
      if (input.disabled || input.readOnly) throw new Error("消息编辑器暂不可用，请稍后再插入。");
      const draft = input.value;
      const separator = !draft || draft.endsWith("\n\n") ? "" : draft.endsWith("\n") ? "\n" : "\n\n";
      const text = draft + separator + selected.body;
      if (input.maxLength >= 0 && text.length > input.maxLength) {
        throw new Error(`插入后将超过 ${input.maxLength} 个字符。请先缩短草稿。`);
      }
      returnTo = input;
      publishDraft(text);
      input.setSelectionRange(text.length, text.length);
      dialog.close();
      // The close event is queued. Resume typing immediately after inserting a template.
      input.focus({preventScroll: true});
    }

    function latest() {
      const current = readTemplates();
      if (editing) {
        const before = current.find(row => row.id === editing.id);
        if (!before || before.title !== editing.title || before.body !== editing.body) {
          throw new Error("此模板已在另一个页面更改。请重新打开模板后重试。");
        }
      }
      return current;
    }

    editor.addEventListener("submit", event => {
      event.preventDefault();
      try {
        const current = latest();
        if (!editing && current.length >= maxTemplates) throw new Error(`最多保存 ${maxTemplates} 个模板。`);
        const row = {id: editing?.id ?? crypto.randomUUID(), title: title.value.trim(), body: body.value};
        if (!validTemplate(row)) throw new Error("请输入有效的名称和非空文本。");
        const rows = editing ? current.map(previous => previous.id === row.id ? row : previous) : [...current, row];
        writeTemplates(rows);
        local = rows;
        showBrowse(row.id);
        find('[aria-pressed="true"]').focus();
        status.textContent = "已保存在当前浏览器。";
      } catch (error) { status.textContent = error.message; }
    }, options);

    picker.addEventListener("change", async () => {
      const file = picker.files[0];
      picker.value = "";
      if (!file) return;
      const revision = ++importRevision;
      const isCurrent = () => revision === importRevision && dialog.open && !events.signal.aborted;
      try {
        if (!/\.(md|markdown)$/i.test(file.name) || file.size > maxBody * 3 + 3) {
          throw new Error(`请选择不超过 ${maxBody} 个字符的 Markdown 文件。`);
        }
        const bytes = await file.arrayBuffer();
        if (!isCurrent()) return;
        let text;
        try { text = new TextDecoder("utf-8", {fatal: true}).decode(bytes).replace(/\r\n?/g, "\n"); }
        catch { throw new Error("请选择使用 UTF-8 编码的 Markdown 文件。"); }
        if (text.length > maxBody || !text.trim() || text.includes("\0")) {
          throw new Error(`文件须包含非空文本，且不超过 ${maxBody} 个字符。`);
        }
        const name = file.name.replace(/\.(md|markdown)$/i, "").slice(0, maxTitle);
        showEditor("导入 Markdown", {title: name, body: text});
      } catch (error) { if (isCurrent()) status.textContent = error.message; }
    }, options);

    dialog.addEventListener("click", event => {
      const button = event.target.closest("button");
      if (!button) return;
      if (button.dataset.templateId) {
        select([...builtIns, ...local].find(row => row.id === button.dataset.templateId));
        status.textContent = "";
        return;
      }
      try {
        switch (button.dataset.templateAction) {
          case "close": dialog.close(); break;
          case "new": showEditor("新建模板"); break;
          case "import": picker.click(); break;
          case "insert": insert(); break;
          case "edit": showEditor("编辑模板", selected, selected); break;
          case "export": downloadTemplate(selected); break;
          case "cancel":
            showBrowse();
            find('[aria-pressed="true"]').focus();
            status.textContent = "";
            break;
          case "delete": {
            if (!window.confirm(`删除本机模板「${selected.title}」？`)) break;
            editing = selected;
            const remaining = latest().filter(row => row.id !== selected.id);
            writeTemplates(remaining);
            local = remaining;
            showBrowse();
            find('[aria-pressed="true"]').focus();
            status.textContent = "已删除本机模板。";
            break;
          }
        }
      } catch (error) { status.textContent = error.message; }
    }, options);

    dialog.addEventListener("close", () => {
      ++importRevision;
      if (!dialog.open && returnTo.isConnected) returnTo.focus({preventScroll: true});
    }, options);
    trigger.addEventListener("click", () => open(trigger), options);
    input.addEventListener("keydown", event => {
      if (event.key !== "Enter" || input.value !== command || event.isComposing || event.keyCode === 229
        || event.shiftKey || event.altKey || event.ctrlKey || event.metaKey) return;
      event.preventDefault();
      event.stopPropagation();
      open(input);
      publishDraft("");
    }, options);

    return () => {
      events.abort();
      dialog.close();
      dialog.remove();
      trigger.remove();
    };
  };
})();
