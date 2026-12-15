(() => {
  "use strict";

  const roles = ["weak", "strong"];
  const titles = {weak: "小模型", strong: "大模型", policy: "调度策略"};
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
      throw new Error(value?.error?.message || value?.message || "请求失败（HTTP " + response.status + "）。");
    }
    if (!value || typeof value !== "object") throw new Error("服务返回的数据格式有误。");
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
    return '<div class="shs-tabs" role="tablist" aria-label="设置分区">' +
      keys.map(key => '<button type="button" id="shs-tab-' + key + '" role="tab" aria-controls="shs-panel-' +
        key + '" data-tab="' + key + '">' + icon(key) + labels[key] + '</button>').join("") + '</div>';
  }

  function panel(key, contents) {
    return '<section class="shs-panel" id="shs-panel-' + key + '" role="tabpanel" ' +
      'aria-labelledby="shs-tab-' + key + '" data-panel="' + key + '" hidden>' + contents + '</section>';
  }

  function endpoint(role, secret) {
    const key = role + ".";
    return '<div class="shs-heading"><h3>上游端点</h3><span class="shs-key-state" data-key-state="' + role +
      '"></span></div><div class="shs-grid">' +
      field(key + "base_url", "服务地址", {wide: true, type: "url", attrs: 'required spellcheck="false" placeholder="https://api.example.com/v1"'}) +
      field(key + "model", "模型 ID", {wide: true, attrs: 'required maxlength="256" spellcheck="false" placeholder="填写提供商返回的模型 ID"'}) +
      field(key + "api_key", "临时 API 密钥", {type: "password", attrs: 'autocomplete="new-password" spellcheck="false" placeholder="' +
        (secret.session_key_set ? "已设置，留空保留" : "输入密钥") + '"',
        hint: "仅在本次服务进程中使用，优先于环境变量。"}) +
      field(key + "key_env", "密钥环境变量", {attrs: 'spellcheck="false" pattern="[A-Za-z_][A-Za-z0-9_]*" placeholder="MODEL_API_KEY"',
        hint: "填写变量名。无鉴权端点可留空。"}) +
      (secret.session_key_set ? '<label class="shs-check shs-wide"><input type="checkbox" name="' + key +
        'clear_key">清除已设置的临时密钥</label>' : '') +
      '<p class="shs-wide shs-tip" data-address-note="' + role + '" hidden>地址已更改。保存后原端点的临时密钥会被清除，可在上方填写新密钥。</p></div>' +
      '<div class="shs-heading shs-divider"><h3>调用价格</h3><span>USD / 百万 token</span></div><div class="shs-grid">' +
      field(key + "input_price", "输入单价", {type: "number", attrs: 'min="0" step="any" placeholder="未知"'}) +
      field(key + "output_price", "输出单价", {type: "number", attrs: 'min="0" step="any" placeholder="未知"'}) +
      '</div><p class="shs-help">留空表示价格未知，免费端点可填 0。</p><div class="shs-test">' +
      button("测试已保存的端点", "test-" + role) +
      '<p class="shs-help">发送简短的测试请求，可能产生少量 API 费用。</p></div>';
  }

  function policy() {
    return '<div class="shs-heading"><h3>审核与升级</h3></div><div class="shs-grid">' +
      '<label class="shs-field shs-wide"><span>审核模式</span><span class="shs-control"><select name="review_mode"><option value="selective">仅审核有疑点的片段</option>' +
      '<option value="broad">常规审核与抽查</option></select>' + icon("down") + '</span><small>选择性审核只检查触发条件的片段。常规审核会检查写入及最终结论。</small></label>' +
      field("sample_rate", "常规抽查率（%）", {type: "number", attrs: 'required min="0" max="100" step="any"'}) +
      field("escalate_after", "连续失败升级阈值（次）", {type: "number", attrs: 'required min="1" max="100" step="1"'}) +
      '<label class="shs-check shs-wide"><input type="checkbox" name="fallback_on_invalid">' +
      '草稿或审核无法交付时，由大模型重新生成一步</label>' +
      '<label class="shs-field shs-wide"><span>只读工具</span><textarea name="readonly_tools" rows="5" spellcheck="false"></textarea>' +
      '<small>填写工具名，每行一个，也可用逗号分隔。</small></label></div>';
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
    state.textContent = typed ? "待保存新密钥" : retains ? "临时密钥已设置" :
      !env ? "无鉴权" : !unchangedEnv ? "保存后读取环境变量" : cred.env_key_set ? "环境变量已设置" : "环境变量未设置";
    state.classList.toggle("shs-ready", Boolean(!typed && (retains || (env && unchangedEnv && cred.env_key_set))));
    ctx.dialog.querySelector('[data-address-note="' + role + '"]').hidden = !cred.session_key_set || !changedURL;
  }

  function fillModels(ctx, data) {
    if (!data.config || !data.credentials || roles.some(r => !data.config[r] || !data.credentials[r])) {
      throw new Error("服务返回的模型设置不完整。");
    }
    ctx.data = data;
    ctx.body.innerHTML = tabList([...roles, "policy"], titles) +
      '<form id="shs-model-form" autocomplete="off" novalidate class="shs-scroll">' +
      roles.map(role => panel(role, endpoint(role, data.credentials[role]))).join("") + panel("policy", policy()) + '</form>';
    ctx.footer.innerHTML = button("关闭", "close") + '<button form="shs-model-form" class="shs-button shs-primary" type="submit">' + icon("check") + '保存配置</button>';
    ctx.form = ctx.dialog.querySelector("#shs-model-form");
    const f = ctx.form.elements;
    for (const role of roles) {
      for (const key of ["base_url", "model", "key_env", "input_price", "output_price"]) {
        f[role + "." + key].value = data.config[role][key] ?? "";
      }
      updateAuth(ctx, role);
    }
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
      ctx.footer.innerHTML = button("关闭", "close") + button("重新读取", "reload", true);
      showStatus(ctx, err.message, "error");
    }
  }

  function configBody(ctx) {
    const f = ctx.form.elements;
    const config = {review_mode: f.review_mode.value, sample_rate: Number(f.sample_rate.value) / 100,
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
    showStatus(ctx, "正在测试已保存的" + titles[role] + "端点…", "pending");
    trigger.closest(".shs-test").scrollIntoView({block: "nearest"});
    try {
      const {checks} = await request("/api/setup/test", "POST", {role});
      const messages = [];
      let failed = false;
      for (const [phase, check] of Object.entries(checks)) {
        const label = phase === "chat" ? "对话" : "结构化审核";
        failed ||= !check.ok;
        messages.push(label + (check.ok ? "通过（" + check.elapsed_ms + " ms）" : "失败。 " + check.error));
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
    showStatus(ctx, "正在保存…", "pending");
    try {
      const data = await request("/api/setup", "PUT", body);
      if (current !== ctx) return;
      fillModels(ctx, data);
      showStatus(ctx, "已保存，后续请求将使用这些设置。");
      window.dispatchEvent(new Event("specharness:config-changed"));
    } catch (err) {
      let message = err.message;
      for (const secret of Object.values(body.api_keys)) {
        if (secret) message = message.split(secret).join("••••");
      }
      showStatus(ctx, "保存失败。" + message, "error");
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
      '<div><h2 id="shs-title">模型配置</h2><p>配置大小模型和审核策略。</p></div>' +
      '<button type="button" class="shs-close" aria-label="关闭对话框" data-shs="close">' + icon("close") + '</button></header>' +
      '<div class="shs-body"><div class="shs-scroll"><p class="shs-loading" role="status">正在读取设置…</p></div></div>' +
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
