(() => {
  "use strict";

  const { t, en, systemText } = window.SpecI18n;
  const roles = ["weak", "strong"];
  const titles = {weak: t("Small model", "小模型"), strong: t("Large model", "大模型"), policy: t("Routing", "调度策略")};
  const icons = {
    sliders: '<g><path d="M3 5h4m4 0h10"/><circle cx="9" cy="5" r="2"/></g>' +
      '<g><path d="M3 12h11m4 0h3"/><circle cx="16" cy="12" r="2"/></g>' +
      '<g><path d="M3 19h6m4 0h8"/><circle cx="11" cy="19" r="2"/></g>',
    close: '<path d="m6 6 12 12M18 6 6 18"/>',
    weak: '<path d="M14 2 4 14h7l-1 8 10-13h-7z"/>',
    strong: '<rect x="5" y="5" width="14" height="14" rx="3"/><rect x="9" y="9" width="6" height="6" rx="1"/><path d="M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3"/>',
    policy: '<circle cx="5" cy="12" r="2.3"/><circle cx="19" cy="5" r="2.3"/><circle cx="19" cy="19" r="2.3"/><path d="M7.3 12H9c4 0 3-7 7.7-7M9 12c4 0 3 7 7.7 7"/>',
    base_url: '<path d="M10 13a5 5 0 0 0 7.5.6l3-3a5 5 0 0 0-7-7l-1.8 1.8M14 11a5 5 0 0 0-7.5-.6l-3 3a5 5 0 0 0 7 7l1.8-1.8"/>',
    model: '<path d="m12 2.5 8.5 4.8v9.4L12 21.5l-8.5-4.8V7.3zM3.5 7.3 12 12l8.5-4.7M12 12v9.5"/>',
    api_key: '<circle cx="16" cy="8" r="5.5"/><path d="m12 12-9 9m3-3 2 2m1-5 2 2M17 7h.1"/>',
    key_env: '<rect x="2.5" y="4" width="19" height="16" rx="3"/><path d="m6.5 9 3 3-3 3m6.5 0h4"/>',
    pulse: '<path d="M2 12h5l3-8 4 16 3-8h5"/>',
    check: '<path d="m5 12 4.5 4.5L19 7"/>',
    down: '<path d="m6 9 6 6 6-6"/>'
  };
  function icon(name) {
    return '<svg class="shs-icon shs-' + name + '-icon" viewBox="0 0 24 24" aria-hidden="true">' + icons[name] + '</svg>';
  }
  let current = null;

  async function request(path, method = "GET", body) {
    const options = {method, credentials: "same-origin", cache: "no-store", headers: {Accept: "application/json"}};
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    const response = await fetch(path, options);
    const value = await response.json().catch(() => null);
    if (!response.ok) {
      const error = value?.error?.message || value?.message;
      if (error) throw new Error(systemText(error));
      throw new Error(en
        ? `Request failed (HTTP ${response.status}). Please try again.`
        : `请求失败（HTTP ${response.status}）。请稍后重试。`);
    }
    if (!value || typeof value !== "object") {
      throw new Error(t("Unexpected server response. Reopen Model settings and try again.", "无法识别服务返回的数据。请重新打开模型配置。"));
    }
    return value;
  }

  function field(name, label, options = {}) {
    const {type = "text", attrs = "", hint = "", wide = false} = options;
    const glyph = name.split(".")[1];
    const input = '<input type="' + type + '" name="' + name + '" ' + attrs + '>';
    return '<label class="shs-field' + (wide ? " shs-wide" : "") + '"><span>' + label + '</span>' +
      (icons[glyph] ? '<span class="shs-control">' + icon(glyph) + input + '</span>' : input) +
      (hint ? '<small>' + hint + '</small>' : "") + '</label>';
  }

  function button(text, action, primary = false) {
    return '<button type="button" class="shs-button' + (primary ? " shs-primary" : "") +
      '" data-shs="' + action + '">' + (action.startsWith("test-") ? icon("pulse") : "") + text + '</button>';
  }

  function showStatus(ctx, message = "", state = "success") {
    const box = ctx.dialog.querySelector(".shs-status");
    box.dataset.state = state;
    box.textContent = message;
    box.hidden = !message;
  }

  function close(ctx) {
    if (!ctx.busy && ctx.dialog.open) ctx.dialog.close();
  }

  function switchTab(ctx, key, focus = false) {
    ctx.tab = key;
    ctx.dialog.dataset.active = key;
    for (const node of ctx.dialog.querySelectorAll("[data-tab]")) {
      const selected = node.dataset.tab === key;
      node.setAttribute("aria-selected", String(selected));
      node.tabIndex = selected ? 0 : -1;
      if (selected && focus) node.focus();
    }
    for (const panel of ctx.dialog.querySelectorAll("[data-panel]")) panel.hidden = panel.dataset.panel !== key;
    ctx.dialog.querySelector(".shs-scroll").scrollTop = 0;
    showStatus(ctx);
  }

  function tabList(keys, labels) {
    return '<div class="shs-tabs" role="tablist" aria-label="' + t("Settings tabs", "设置分区") + '">' +
      keys.map(key => '<button type="button" id="shs-tab-' + key + '" role="tab" aria-controls="shs-panel-' +
        key + '" data-tab="' + key + '">' + icon(key) + labels[key] + '</button>').join("") + '</div>';
  }

  function panel(key, contents) {
    return '<section class="shs-panel" id="shs-panel-' + key + '" role="tabpanel" ' +
      'aria-labelledby="shs-tab-' + key + '" data-panel="' + key + '" hidden>' + contents + '</section>';
  }

  function endpoint(role, secret) {
    const key = role + ".";
    return '<div class="shs-heading"><h3>' + t("Connection", "模型服务") + '</h3><span class="shs-key-state" data-key-state="' + role +
      '"></span></div><div class="shs-grid">' +
      field(key + "base_url", t("API base URL", "服务地址"), {wide: true, type: "url", attrs: 'required spellcheck="false" placeholder="https://api.example.com/v1"'}) +
      field(key + "model", t("Model ID", "模型 ID"), {wide: true, attrs: 'required maxlength="256" spellcheck="false" placeholder="' + t("Provider’s model ID", "填写服务商提供的模型 ID") + '"'}) +
      field(key + "api_key", t("Temporary API key", "临时 API 密钥"), {type: "password", attrs: 'autocomplete="new-password" spellcheck="false" placeholder="' +
        (secret.session_key_set ? t("Leave blank to keep it", "地址不变时，留空可沿用") : t("Paste your API key", "在此粘贴 API 密钥")) + '"',
        hint: t("This key overrides the environment variable. It stays in memory until the service restarts.", "临时密钥优先于环境变量，只保存在内存中，重启服务后失效。")}) +
      field(key + "key_env", t("API key environment variable", "密钥环境变量"), {attrs: 'spellcheck="false" pattern="[A-Za-z_][A-Za-z0-9_]*" placeholder="MODEL_API_KEY"',
        hint: t("Enter only the variable name. Never paste a key here. Leave blank if no key is needed.", "只填变量名，请勿粘贴密钥。服务无需密钥时可留空。")}) +
      (secret.session_key_set ? '<label class="shs-check shs-wide"><input type="checkbox" name="' + key +
        'clear_key">' + t("Clear temporary key", "清除已设置的临时密钥") + '</label>' : '') +
      '<p class="shs-wide shs-tip" data-address-note="' + role + '" hidden>' + t("Saving a new URL clears the previous temporary key. Enter a new key or check that the key in your environment variable is safe to send to this URL.", "保存新地址会清除原来的临时密钥。请填写新密钥，或确认环境变量中的密钥适用于新地址。") + '</p></div>' +
      '<div class="shs-heading shs-divider"><h3>' + t("Model pricing", "调用价格") + '</h3><span>' + t("USD per million tokens", "美元 / 百万 token") + '</span></div><div class="shs-grid">' +
      field(key + "input_price", t("Input price", "输入单价"), {type: "number", attrs: 'min="0" step="any" placeholder="' + t("Unknown", "未知") + '"'}) +
      field(key + "output_price", t("Output price", "输出单价"), {type: "number", attrs: 'min="0" step="any" placeholder="' + t("Unknown", "未知") + '"'}) +
      '</div><p class="shs-help">' + t("Enter prices for cost estimates. Leave blank if unknown, or enter 0 for free usage.", "填写单价后可估算费用。价格未知时留空，免费时填 0。") + '</p><div class="shs-test">' +
      button(t("Test connection", "测试连接"), "test-" + role) +
      '<p class="shs-help">' + t("Tests use your saved settings and send requests to your provider. Small API charges may apply.", "测试使用已保存的配置。请求会发给模型服务商，可能产生少量 API 费用。") + '</p></div>';
  }

  function policy() {
    return '<div class="shs-heading"><h3>' + t("First step of each turn", "每轮首步") + '</h3></div>' +
      '<label class="shs-field"><span id="shs-task-label">' + t("Task routing", "任务路由") + '</span><span class="shs-control">' +
      '<select name="task_routing" aria-labelledby="shs-task-label" aria-describedby="shs-task-hint">' +
      '<option value="local">' + t("Local rules", "本地规则") + '</option>' +
      '<option value="llm">' + t("Small model (LLM)", "小模型分类（LLM）") + '</option>' +
      '<option value="off">' + t("Off", "关闭") + '</option></select>' + icon("down") + '</span>' +
      '<small id="shs-task-hint">' + t("Complex tasks can start with the large model. LLM routing sends the task to the small model once per turn. This request may cost extra. If classification fails, local rules take over.", "复杂任务可由大模型起步。选择小模型分类后，每轮评估会把任务文本发送给小模型一次，可能产生额外费用。分类失败时改用本地规则。") + '</small></label>' +
      '<div class="shs-heading shs-divider"><h3>' + t("Review and escalation", "审核与升级") + '</h3></div><div class="shs-grid">' +
      '<label class="shs-field shs-wide"><span>' + t("Review mode", "审核模式") + '</span><span class="shs-control"><select name="review_mode"><option value="selective">' + t("Flagged sections only", "仅审核有疑点的片段") + '</option>' +
      '<option value="broad">' + t("Standard with spot checks", "常规审核与抽查") + '</option></select>' + icon("down") + '</span><small>' + t("Standard review checks file changes and final answers. It also checks a sample of other sections at the rate below.", "选择常规审核后，系统会检查写入操作和最终结论，并按下方比例抽查其他片段。") + '</small></label>' +
      field("sample_rate", t("Spot check rate (%)", "常规抽查率（%）"), {type: "number", attrs: 'required min="0" max="100" step="any"'}) +
      field("escalate_after", t("Consecutive failures before switching to the large model", "连续失败几次后由大模型接手"), {type: "number", attrs: 'required min="1" max="100" step="1"'}) +
      '<label class="shs-check shs-wide"><input type="checkbox" name="fallback_on_invalid">' +
      t("Let the large model retry this step if the draft or review is invalid", "草稿或审核结果无效时，让大模型重新生成这一步") + '</label>' +
      '<label class="shs-field shs-wide"><span>' + t("Read-only tools", "只读工具") + '</span><textarea name="readonly_tools" rows="5" spellcheck="false"></textarea>' +
      '<small>' + t("List only tools that never modify data. Enter one tool name per line or separate names with commas.", "只填写不会修改数据的工具名。每行一个，也可用逗号分隔。") + '</small></label></div>';
  }

  function updateAuth(ctx, role) {
    const f = ctx.form.elements;
    const cred = ctx.data.credentials[role];
    const env = f[role + ".key_env"].value.trim();
    const changedURL = f[role + ".base_url"].value.trim() !== ctx.data.config[role].base_url;
    const clear = f[role + ".clear_key"];
    const typed = Boolean(f[role + ".api_key"].value.trim());
    if (clear) clear.disabled = typed;
    const retains = cred.session_key_set && !clear?.checked && !changedURL;
    const unchangedEnv = env === ctx.data.config[role].key_env;
    const state = ctx.dialog.querySelector('[data-key-state="' + role + '"]');
    state.textContent = typed ? t("New key not saved", "新密钥尚未保存") :
      retains ? t("Temporary key set", "临时密钥已设置") :
      !env ? t("No key set", "未设置密钥") :
      !unchangedEnv ? t("Save to check the variable", "保存后检查环境变量") :
      cred.env_key_set ? t("Environment variable set", "环境变量已设置") :
      t("No key found in this variable", "未找到环境变量中的密钥");
    state.classList.toggle("shs-ready", Boolean(!typed && (retains || (env && unchangedEnv && cred.env_key_set))));
    ctx.dialog.querySelector('[data-address-note="' + role + '"]').hidden = !cred.session_key_set || !changedURL;
  }

  function fillModels(ctx, data) {
    if (!data.config || !data.credentials || roles.some(r => !data.config[r] || !data.credentials[r])) {
      throw new Error(t("Some settings are missing. Reopen Model settings and try again.", "未能读取完整配置。请关闭后重新打开模型配置。"));
    }
    ctx.data = data;
    ctx.body.innerHTML = tabList([...roles, "policy"], titles) +
      '<form id="shs-model-form" autocomplete="off" novalidate class="shs-scroll">' +
      roles.map(role => panel(role, endpoint(role, data.credentials[role]))).join("") + panel("policy", policy()) + '</form>';
    ctx.footer.innerHTML = button(t("Close", "关闭"), "close") + '<button form="shs-model-form" class="shs-button shs-primary" type="submit">' + icon("check") + t("Save settings", "保存配置") + '</button>';
    ctx.form = ctx.dialog.querySelector("#shs-model-form");
    const f = ctx.form.elements;
    for (const role of roles) {
      for (const key of ["base_url", "model", "key_env", "input_price", "output_price"]) {
        f[role + "." + key].value = data.config[role][key] ?? "";
      }
      updateAuth(ctx, role);
    }
    f.task_routing.value = data.config.task_routing ?? "local";
    f.review_mode.value = data.config.review_mode || "broad";
    f.fallback_on_invalid.checked = data.config.fallback_on_invalid ?? true;
    f.sample_rate.value = Number((data.config.sample_rate * 100).toFixed(10));
    f.escalate_after.value = data.config.escalate_after;
    f.readonly_tools.value = (data.config.readonly_tools || []).join("\n");
    f.sample_rate.disabled = f.review_mode.value === "selective";
    switchTab(ctx, ctx.tab || "weak");
  }

  async function loadModels(ctx) {
    try {
      const data = await request("/api/setup");
      if (current === ctx) fillModels(ctx, data);
    } catch (err) {
      if (current !== ctx) return;
      ctx.body.innerHTML = '<div class="shs-scroll"></div>';
      ctx.footer.innerHTML = button(t("Close", "关闭"), "close") + button(t("Reload", "重新读取"), "reload", true);
      showStatus(ctx, err.message, "error");
    }
  }

  function configBody(ctx) {
    const f = ctx.form.elements;
    const config = {task_routing: f.task_routing.value,
      review_mode: f.review_mode.value, sample_rate: Number(f.sample_rate.value) / 100,
      fallback_on_invalid: f.fallback_on_invalid.checked,
      escalate_after: Number(f.escalate_after.value),
      readonly_tools: [...new Set(f.readonly_tools.value.split(/[\n,，]+/).map(s => s.trim()).filter(Boolean))]};
    const api_keys = {};
    for (const role of roles) {
      const ep = {};
      for (const k of ["base_url", "model", "key_env"]) ep[k] = f[role + "." + k].value.trim();
      for (const k of ["input_price", "output_price"]) {
        const s = f[role + "." + k].value.trim();
        ep[k] = s === "" ? null : Number(s);
      }
      config[role] = ep;
      const secret = f[role + ".api_key"].value.trim();
      if (secret) api_keys[role] = secret;
      else if (f[role + ".clear_key"]?.checked) api_keys[role] = null;
    }
    return {config, api_keys};
  }

  function setBusy(ctx, busy) {
    ctx.busy = busy;
    ctx.body.inert = busy;
    ctx.footer.inert = busy;
    ctx.dialog.querySelector(".shs-close").disabled = busy;
  }

  async function testProvider(ctx, role, trigger) {
    setBusy(ctx, true);
    trigger.setAttribute("aria-busy", "true");
    showStatus(ctx, en ? `Testing the ${titles[role].toLowerCase()} with saved settings…` : `正在用已保存的配置测试${titles[role]}…`, "pending");
    trigger.closest(".shs-test").scrollIntoView({block: "nearest"});
    try {
      const {checks} = await request("/api/setup/test", "POST", {role});
      const messages = [];
      let failed = false;
      for (const [phase, check] of Object.entries(checks)) {
        const label = phase === "chat" ? t("Chat test", "对话测试")
          : phase === "classify" ? t("Task classification test", "任务分类测试")
          : t("Review format test", "审核格式测试");
        failed ||= !check.ok;
        messages.push(label + (check.ok
          ? t(` passed (${check.elapsed_ms} ms)`, `通过（${check.elapsed_ms} ms）`)
          : t(" failed. ", "失败。") + systemText(check.error)));
      }
      showStatus(ctx, messages.join(" · "), failed ? "error" : "success");
    } catch (err) {
      showStatus(ctx, err.message, "error");
    } finally {
      trigger.removeAttribute("aria-busy");
      setBusy(ctx, false);
      trigger.focus();
    }
  }

  async function saveModels(ctx) {
    for (const el of ctx.form.elements) {
      if (el.willValidate && !el.checkValidity()) {
        switchTab(ctx, el.closest("[data-panel]").dataset.panel);
        el.reportValidity();
        return;
      }
    }
    const body = configBody(ctx);
    setBusy(ctx, true);
    showStatus(ctx, t("Saving settings…", "正在保存…"), "pending");
    try {
      const data = await request("/api/setup", "PUT", body);
      if (current !== ctx) return;
      fillModels(ctx, data);
      showStatus(ctx, t("Settings saved. The next request will use them. You can now test each connection.", "已保存。下次请求将使用新配置。现在可以分别测试两个模型。"));
      window.dispatchEvent(new Event("specharness:config-changed"));
    } catch (err) {
      let message = err.message;
      for (const secret of Object.values(body.api_keys)) {
        if (secret) message = message.split(secret).join("••••");
      }
      showStatus(ctx, t("Couldn’t save settings. ", "配置未保存。") + message, "error");
    } finally {
      setBusy(ctx, false);
      ctx.dialog.querySelector('[form="shs-model-form"]')?.focus();
    }
  }

  function open() {
    if (current?.dialog.open) {
      if (current.busy) return;
      close(current);
    }
    const dialog = document.createElement("dialog");
    dialog.className = "shs-window";
    dialog.setAttribute("aria-labelledby", "shs-title");
    dialog.innerHTML = '<div class="shs-frame"><header class="shs-header">' + icon("sliders") +
      '<div><h2 id="shs-title">' + t("Model settings", "模型配置") + '</h2><p>' + t("Enter the API base URL and model ID for each model. Save before testing.", "填写两个模型的服务地址和模型 ID，保存后可分别测试。") + '</p></div>' +
      '<button type="button" class="shs-close" aria-label="' + t("Close model settings", "关闭对话框") + '" data-shs="close">' + icon("close") + '</button></header>' +
      '<div class="shs-body"><div class="shs-scroll"><p class="shs-loading" role="status">' + t("Loading settings…", "正在读取设置…") + '</p></div></div>' +
      '<div class="shs-status" role="status" aria-live="polite" hidden></div><footer class="shs-footer"></footer></div>';
    const opener = document.activeElement;
    const ctx = {dialog, body:dialog.querySelector(".shs-body"), footer:dialog.querySelector(".shs-footer"), tab:null, busy:false};
    current = ctx;
    document.body.append(dialog);
    dialog.addEventListener("cancel", e => { if (ctx.busy) e.preventDefault(); });
    dialog.addEventListener("close", () => {
      for (const input of dialog.querySelectorAll('input[type="password"]')) input.value = "";
      dialog.remove();
      if (current === ctx) {
        current = null;
        if (opener instanceof HTMLElement && opener.isConnected) opener.focus({preventScroll:true});
      }
    }, {once:true});
    dialog.addEventListener("click", e => {
      if (ctx.busy) return;
      if (e.target === dialog) { close(ctx); return; }
      const el = e.target.closest("button");
      if (!el) return;
      if (el.dataset.tab) { switchTab(ctx, el.dataset.tab); return; }
      const action = el.dataset.shs || "";
      if (action === "close") close(ctx);
      else if (action === "reload") loadModels(ctx);
      else if (action.startsWith("test-")) testProvider(ctx, action.slice(5), el);
    });
    dialog.addEventListener("keydown", e => {
      if (!e.target.matches("[role=tab]") || !["ArrowLeft","ArrowRight","Home","End"].includes(e.key)) return;
      const tabs = [...dialog.querySelectorAll("[role=tab]")];
      const n = tabs.indexOf(e.target);
      const i = e.key === "Home" ? 0 : e.key === "End" ? tabs.length-1 : (n + (e.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
      e.preventDefault();
      switchTab(ctx, tabs[i].dataset.tab, true);
    });
    dialog.addEventListener("input", e => {
      if (!ctx.form) return;
      const name = e.target.name || "";
      if (name === "review_mode") ctx.form.elements.sample_rate.disabled = e.target.value === "selective";
      if (roles.includes(name.split(".")[0])) updateAuth(ctx, name.split(".")[0]);
      showStatus(ctx);
    });
    dialog.addEventListener("submit", e => {
      e.preventDefault();
      if (ctx.busy) return;
      saveModels(ctx);
    });
    dialog.showModal();
    dialog.querySelector(".shs-close").focus();
    loadModels(ctx);
  }

  window.SpecHarnessSetup = {open};
})();
