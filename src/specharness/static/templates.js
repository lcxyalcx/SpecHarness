(() => {
  "use strict";

  const { t, en } = window.SpecI18n;
  const storageKey = "specharness.taskTemplates.v1";
  const maxTemplates = 32;
  const maxTitle = 80;
  const maxBody = 6000;
  const command = "/templates";
  const builtIns = [
    {
      id: "explain",
      title: t("Explain code", "解释代码"),
      body: t(
        "Walk me through this code using one concrete example. Show how the input becomes the output and point out any edge cases I might miss.\n\n[Code or file path]\n",
        "请用一个具体输入，逐步说明这段代码如何得到输出。再指出容易忽略的边界情况。\n\n【代码或文件路径】\n"
      ),
    },
    {
      id: "diagnose",
      title: t("Diagnose an error", "定位报错"),
      body: t(
        "Start with the most likely cause of this error. For each possible cause, explain what to check and how to interpret the result.\n\n[Error message]\n\n[Steps to reproduce]\n\n[Expected result]\n",
        "请从最可能的报错原因开始排查。逐项说明如何验证、怎样判断结果。\n\n【报错信息】\n\n【复现步骤】\n\n【预期结果】\n"
      ),
    },
    {
      id: "review",
      title: t("Review changes", "审查变更"),
      body: t(
        "Review these changes for regressions and untested edge cases. List findings in order of severity, explain the evidence, and show how to verify each one.\n\n[Changes or file path]\n",
        "请审查这次改动，优先指出可能破坏原有功能的问题和缺少测试的边界情况。按严重程度排序，说明依据和验证方法。\n\n【变更内容或文件路径】\n"
      ),
    },
    {
      id: "test-plan",
      title: t("Plan tests", "制定测试计划"),
      body: t(
        "Use the requirements and existing tests to plan checks for typical use, edge cases, and failures. For each check, include the steps, expected result, and pass criteria.\n\n[Requirements]\n\n[Existing tests]\n",
        "请根据需求和已有测试制定测试计划，覆盖正常使用、边界情况和操作失败。每项写明操作步骤、预期结果和通过条件。\n\n【需求】\n\n【已有测试】\n"
      ),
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
    catch {
      throw new Error(t(
        "Can’t load your templates. Check that your browser allows this site to store data.",
        "无法读取「我的模板」。请检查浏览器是否允许此站点保存数据。"
      ));
    }
    if (raw === null) return [];
    try {
      if (raw.length > maxTemplates * (6 * (maxTitle + maxBody) + 100)) throw new Error();
      const rows = JSON.parse(raw);
      if (!Array.isArray(rows) || rows.length > maxTemplates || !rows.every(validTemplate)
        || new Set(rows.map(row => row.id)).size !== rows.length) throw new Error();
      return rows;
    } catch {
      throw new Error(t(
        "Your saved templates couldn’t be read. Saving and deleting are disabled to protect them. Built-in templates are still available.",
        "模板数据格式异常。为保留原有内容，已暂停保存和删除。内置模板仍可用。"
      ));
    }
  }

  function writeTemplates(rows) {
    try {
      localStorage.setItem(storageKey, JSON.stringify(rows));
    } catch {
      throw new Error(t(
        "Couldn’t save the template. Check the storage permissions for this site and the space available in your browser.",
        "无法保存模板。请检查浏览器是否允许此站点保存数据，以及存储空间是否充足。"
      ));
    }
  }

  function downloadTemplate(row) {
    const name = row.title.replace(/[\\/:*?"<>|]+/g, "-").replace(/[. ]+$/, "") || t("template", "模板");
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
    trigger.title = t(
      "Open templates. You can also type /templates in an empty draft and press Enter.",
      "打开任务模板。也可在空白输入框中输入 /templates 后按 Enter。"
    );
    trigger.setAttribute("aria-haspopup", "dialog");
    trigger.setAttribute("aria-controls", "chat-templates");
    trigger.innerHTML = `${icon("copy")}<span>${t("Templates", "任务模板")}</span>`;
    composer.querySelector(".chat-bind").after(trigger);

    const dialog = document.createElement("dialog");
    dialog.id = "chat-templates";
    dialog.className = "chat-template-dialog";
    dialog.setAttribute("aria-labelledby", "chat-templates-title");
    dialog.innerHTML = `
      <header class="chat-template-head">
        <h2 id="chat-templates-title">${t("Templates", "任务模板")}</h2>
        <button type="button" class="chat-quiet" data-template-action="close" aria-label="${t("Close templates", "关闭任务模板")}">${icon("close")}</button>
      </header>
      <div class="chat-template-browse">
        <div class="chat-template-toolbar">
          <button type="button" class="btn" data-template-action="new">${icon("plus")}${t("New template", "新建模板")}</button>
          <button type="button" class="btn" data-template-action="import">${t("Import Markdown", "导入 Markdown")}</button>
          <input type="file" aria-label="${t("Import Markdown", "导入 Markdown")}" accept=".md,.markdown,text/markdown" hidden>
        </div>
        <div class="chat-template-grid">
          <div class="chat-template-list">
            <h3>${t("Built-in templates", "内置模板")}</h3><div data-template-list="built-in"></div>
            <h3>${t("My templates", "我的模板")}</h3><div data-template-list="local"></div>
          </div>
          <section class="chat-template-preview" aria-labelledby="chat-template-name">
            <h3 id="chat-template-name"></h3>
            <pre tabindex="0" aria-label="${t("Template preview", "模板预览")}"></pre>
            <div class="chat-template-actions">
              <button type="button" class="btn primary" data-template-action="insert">${t("Insert into draft", "插入草稿")}</button>
              <button type="button" class="btn" data-template-action="edit">${t("Edit", "编辑")}</button>
              <button type="button" class="btn" data-template-action="export">${t("Export Markdown", "导出 Markdown")}</button>
              <button type="button" class="btn chat-template-delete" data-template-action="delete">${t("Delete", "删除")}</button>
            </div>
          </section>
        </div>
      </div>
      <form class="chat-template-editor" hidden>
        <h3></h3>
        <label for="chat-template-title-input">${t("Name", "名称")}</label>
        <input id="chat-template-title-input" maxlength="${maxTitle}" required autocomplete="off">
        <label for="chat-template-body-input">${t("Template text", "模板正文")}</label>
        <textarea id="chat-template-body-input" maxlength="${maxBody}" rows="7" required></textarea>
        <div class="chat-template-actions">
          <button type="submit" class="btn primary">${t("Save template", "保存模板")}</button>
          <button type="button" class="btn" data-template-action="cancel">${t("Cancel", "取消")}</button>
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
        empty.textContent = t(
          "Create a template or import a Markdown file.",
          "可新建模板，或导入 Markdown 文件。"
        );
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
      if (input.disabled || input.readOnly) throw new Error(t("You can’t edit this draft right now. Try inserting the template again later.", "暂时无法编辑草稿，请稍后再插入模板。"));
      const draft = input.value;
      const separator = !draft || draft.endsWith("\n\n") ? "" : draft.endsWith("\n") ? "\n" : "\n\n";
      const text = draft + separator + selected.body;
      if (input.maxLength >= 0 && text.length > input.maxLength) {
        throw new Error(en
          ? `Your draft would exceed ${input.maxLength} characters. Shorten it before inserting this template.`
          : `插入模板后，草稿会超过 ${input.maxLength} 个字符。请先缩短草稿。`);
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
          throw new Error(t(
            "This template changed in another tab. Copy any text you want to keep, then reopen the template.",
            "模板已在另一个页面更改。请先复制要保留的内容，再重新打开模板。"
          ));
        }
      }
      return current;
    }

    editor.addEventListener("submit", event => {
      event.preventDefault();
      try {
        const current = latest();
        if (!editing && current.length >= maxTemplates) throw new Error(en
          ? `You’ve reached the limit of ${maxTemplates} templates. Export any you want to keep, then delete one to make space.`
          : `已达到 ${maxTemplates} 个模板的上限。请先导出要保留的模板，再删除不需要的模板。`);
        const row = {id: editing?.id ?? crypto.randomUUID(), title: title.value.trim(), body: body.value};
        if (!validTemplate(row)) throw new Error(t(
          "Enter a template name and some text. Neither field can contain only spaces.",
          "请填写模板名称和正文，两项都不能只含空格。"
        ));
        const rows = editing ? current.map(previous => previous.id === row.id ? row : previous) : [...current, row];
        writeTemplates(rows);
        local = rows;
        showBrowse(row.id);
        find('[aria-pressed="true"]').focus();
        status.textContent = t(
          "Template saved in this browser for this site only.",
          "模板已保存在当前浏览器，仅在本站可用。"
        );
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
          throw new Error(en
            ? `Choose a .md or .markdown file with up to ${maxBody} characters.`
            : `请选择 .md 或 .markdown 文件，正文不超过 ${maxBody} 个字符。`);
        }
        const bytes = await file.arrayBuffer();
        if (!isCurrent()) return;
        let text;
        try { text = new TextDecoder("utf-8", {fatal: true}).decode(bytes).replace(/\r\n?/g, "\n"); }
        catch {
          throw new Error(t(
            "Couldn’t read this file. Save it as UTF-8 and try importing it again.",
            "无法读取文件内容。请将文件另存为 UTF-8 编码，再重新导入。"
          ));
        }
        if (text.length > maxBody || !text.trim() || text.includes("\0")) {
          throw new Error(en
            ? `Choose a file with 1 to ${maxBody} characters. Remove any null characters.`
            : `请确认文件有正文，不含空字符，且不超过 ${maxBody} 个字符。`);
        }
        const name = file.name.replace(/\.(md|markdown)$/i, "").slice(0, maxTitle);
        showEditor(t("Import Markdown", "导入 Markdown"), {title: name, body: text});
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
          case "new": showEditor(t("New template", "新建模板")); break;
          case "import": picker.click(); break;
          case "insert": insert(); break;
          case "edit": showEditor(t("Edit template", "编辑模板"), selected, selected); break;
          case "export": downloadTemplate(selected); break;
          case "cancel":
            showBrowse();
            find('[aria-pressed="true"]').focus();
            status.textContent = "";
            break;
          case "delete": {
            if (!window.confirm(en
              ? `Delete “${selected.title}” from this browser? This can’t be undone.`
              : `从当前浏览器删除模板「${selected.title}」？删除后无法撤销。`)) break;
            editing = selected;
            const remaining = latest().filter(row => row.id !== selected.id);
            writeTemplates(remaining);
            local = remaining;
            showBrowse();
            find('[aria-pressed="true"]').focus();
            status.textContent = t("Template deleted from this browser.", "已从当前浏览器删除模板。");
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
