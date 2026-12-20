(() => {
  "use strict";
  const languageKey = "specharness.lang";
  const url = new URL(location.href);
  let saved;
  try { saved = localStorage.getItem(languageKey); } catch { /* Storage can be disabled. */ }
  const requested = url.searchParams.get("lang");
  const en = (requested || saved) !== "zh-CN";
  const locale = en ? "en-US" : "zh-CN";
  const t = (english, chinese) => en ? english : chinese;
  const preferences = {
    quality:t("Quality","质量优先"), balanced:t("Balanced","均衡"), cost:t("Economy","成本优先")
  };
  const adaptiveChecks = t("Adaptive checks","按需复验");
  const recoveryNames = {
    F:t("Standard repairs","常规修复"),
    G:t("Detect stalls","识别停滞"),
    H:t("Independent diagnosis","独立诊断"),
    I:t("Diagnose & replan","诊断与重新规划"),
    J:t("Pre-delivery checks","交付前反例复验"),
    K:t("Replan & verify","重规划与反例复验"),
    L:t("Coverage & targeted checks","需求覆盖与定向复验"),
    M:t("Coverage with evidence reuse","需求覆盖与用例复用")
  };
  document.documentElement.lang = en ? "en" : locale;
  if (!en) {
    document.querySelectorAll("[data-zh]").forEach(el => el.textContent = el.dataset.zh);
    document.querySelectorAll("[data-zh-label]").forEach(el => el.setAttribute("aria-label",el.dataset.zhLabel));
    document.querySelectorAll("[data-zh-title]").forEach(el => el.title = el.dataset.zhTitle);
  }
  const control = document.getElementById("language-switch");
  if (control) {
    control.lang = en ? "zh-CN" : "en";
    control.textContent = en ? "中文" : "English";
    control.setAttribute("aria-label", t("Switch to Simplified Chinese","切换到英文"));
    control.addEventListener("click", () => {
      const draft = document.querySelector("#chat-input");
      if (draft?.value && !window.confirm(t("Switching languages will discard your unsent message. Continue?",
        "切换语言后，尚未发送的消息会丢失。要继续吗？"))) return;
      const next = en ? "zh-CN" : "en-US";
      const dest = new URL(location.href);
      try {
        localStorage.setItem(languageKey,next);
        dest.searchParams.delete("lang");
      } catch {
        dest.searchParams.set("lang",next);
      }
      if (dest.href === location.href) location.reload();
      else location.replace(dest.href);
    });
  }

  // Call only for system events, server errors, and the bundled demo's metadata.
  const messages = new Map([
    ["用户目录","Home folder"],
    ["无法找到该用户的主目录。","Couldn’t find your home folder."],
    ["请输入目录的绝对路径。","Enter an absolute folder path."],
    ["无法读取该目录，请检查路径和访问权限。","Couldn’t read the folder. Check the path and permissions."],
    ["无法读取项目目录，请检查路径和访问权限。","Couldn’t read the project folder. Check the path and permissions."],
    ["请输入本机上已存在的项目绝对路径。","Enter the absolute path to an existing local project."],
    ["服务已重新启动，上次回复已结束。","The service restarted and ended the previous reply."],
    ["请选择质量优先、均衡或成本优先。","Choose Quality, Balanced, or Economy."],
    ["项目路径应为文本。","Enter the project path as text."],
    ["对话不存在。","Chat not found."],
    ["未找到对话接口。","Chat endpoint not found."],
    ["请选择实际对话。","Select a live chat."],
    ["请使用固定的会话评价选项。","Use the available feedback options."],
    ["请选择解决程度。","Choose an outcome."],
    ["无效的评价原因。","Choose a valid feedback reason."],
    ["缺少会话版本。","The chat version is missing."],
    ["会话已更新或尚未结束，请刷新后再评价。","The chat changed or is still running. Refresh before leaving feedback."],
    ["请等待对话结束后再下载。","Wait until the chat ends before downloading."],
    ["请输入 1 至 12000 字符的消息。","Enter a message between 1 and 12,000 characters."],
    ["缺少有效的消息标识。","A valid message ID is required."],
    ["消息标识已被其他内容使用。","This message ID was already used for different content."],
    ["请等待当前回复结束。","Wait for the current reply to finish."],
    ["请选择允许或拒绝。","Choose Allow or Deny."],
    ["此操作已处理或过期。","This approval request was already handled or has expired."],
    ["已停止回复。","Reply stopped."],
    ["对话暂时无法继续，请重试。","The chat couldn’t continue. Try again."],
    ["需要项目内的文件模式。","Enter a file pattern within the project."],
    ["请使用项目相对路径。","Use a path relative to the project."],
    ["无法解析项目路径，请检查符号链接和访问权限。","Couldn’t resolve the project path. Check symbolic links and permissions."],
    ["路径超出项目范围。","The path is outside the project."],
    ["请选择 256 KB 以内的文本文件。","Choose a text file of 256 KB or less."],
    ["改动太大，请缩小修改范围。","The change is too large. Narrow its scope."],
    ["原文须在目标文件中恰好出现一次。","The original text must appear exactly once in the target file."],
    ["新文件的原文应为空。","The original text must be empty for a new file."],
    ["文件已是请求的内容。","The file already has the requested content."],
    ["用户拒绝了此次写入，文件未修改。","The write was denied. The file was not changed."],
    ["文件在确认期间已更改，请重新读取。","The file changed while waiting for approval. Read it again."],
    ["测试运行器应为 pytest 或 unittest。","Choose pytest or unittest as the test runner."],
    ["在项目中创建含有测试依赖的 .venv 后可运行 Python 测试。","Create a project .venv with the test dependencies before running Python tests."],
    ["用户拒绝了此次测试，未执行。","The test request was denied. No tests ran."],
    ["自动验收未完成，请查看各项验证依据。","Acceptance checks are incomplete. Review the evidence for each requirement."],
    ["自动验收选项必须为布尔值。","The automatic check setting must be true or false."],
    ["请选择有效的验收方式。","Choose a valid verification mode."],
    ["请选择有效的修复策略。","Choose a valid repair strategy."],
    ["智能恢复需要启用独立验收。","Enable independent verification to use this repair strategy."],
    ["独立诊断 Agent 正在分析停滞原因。","An independent agent is investigating why the repair stalled."],
    ["正在制定替代修复方案。","Planning a different repair."],
    ["已恢复较优的检查点，仍需重新验收。","Restored a better checkpoint. Run the checks again to verify it."],
    ["修复没有进展，请核对失败证据并补充样例。","The repair stalled. Review the failed checks and add a failing example."],
    ["无法安全恢复检查点，请核对项目中的改动。","Couldn’t safely restore the checkpoint. Review the changes in your project."],
    ["未能获得有效的独立诊断。","The independent agent couldn’t provide a valid diagnosis."],
    ["未能获得有效的替代修复方案。","The agent couldn’t provide a valid alternative plan."],
    ["独立验收 Agent 正在设计用例。","The independent agent is designing tests."],
    ["独立验收 Agent 正在设计交付前反例。","The independent agent is looking for missed cases before delivery."],
    ["正在分析需求覆盖与验证缺口。","Checking which requirements still need tests."],
    ["未覆盖的行为超过三项，请拆分需求后重新验收。","More than three behaviors lack tests. Split the request and run verification again."],
    ["正在运行交付前独立反例。","Running independent counterexamples before delivery."],
    ["交付前反例未能完成验证，请核对需求与验收依据。","Pre-delivery checks are incomplete. Review the requirements and test evidence."],
    ["未复现缺陷，独立验收 Agent 正在补充反例。","The defect didn’t reproduce. The independent agent is adding counterexamples."],
    ["未能复现缺陷，尚未修改代码。请补充失败输入、实际结果和预期结果。","The defect didn’t reproduce. No code was changed. Provide the failing input, actual result and expected result."],
    ["修改前的验收用例执行异常或保留行为未通过，尚未修改代码。","The initial checks encountered an error or failed to confirm existing behavior. No code was changed."],
    ["已撤销本轮测试授权。","Test approvals for this task were revoked."],
    ["已取消排队任务。","Queued task canceled."],
    ["请先绑定本机项目。","Attach a local project first."],
    ["项目记忆选项必须为布尔值。","The project notes setting must be true or false."],
    ["项目记忆已变更，请重新核对。","Project notes changed. Review them again."],
    ["每条项目记忆应为 1 至 400 字。","Each project note must be 1–400 characters."],
    ["此项目最多保存 12 条记忆。","This project can have up to 12 notes."],
    ["该记忆已删除或不存在。","This note was already deleted or does not exist."],
    ["请勿在项目记忆中保存凭据。","Keep credentials out of project notes."],
    ["该项目记忆已存在。","This project note already exists."],
    ["此操作不支持本轮授权。","This action requires individual approval."],
    ["后台队列已满，请稍后再试。","The task queue is full. Try again later."],
    ["测试范围已变化，请重新确认。","The test scope has changed. Review it again."],
    ["正在运行修改前的独立验收用例。","Running independent tests before edits."],
    ["正在运行修改后的独立验收用例。","Running independent tests after edits."],
    ["修改前运行独立验收用例。","Run independent tests before edits."],
    ["修改后运行独立验收用例。","Run independent tests after edits."],
    ["运行交付前独立反例。","Run independent counterexamples before delivery."],
    ["独立验收用例生成失败。","Couldn’t generate independent tests."],
    ["已有测试文件发生变更，无法确认回归结果。","Existing tests changed. Regression results can’t be confirmed."],
    ["验证期间项目文件发生变更，请重新验收。","Project files changed during verification. Run the checks again."],
    ["未能获取有效的独立验收回执。","No valid independent test results were received."],
    ["自动验收最多支持 8 项，请拆分剩余要求。","Only eight checks fit in one turn. Send the remaining requirements separately."],
    ["本轮验收测试由工作台执行。","The workbench runs the acceptance tests for this turn."],
    ["正在运行验收测试 · pytest","Running acceptance tests · pytest"],
    ["正在运行验收测试 · unittest","Running acceptance tests · unittest"],
    ["运行全部测试并记录每个用例的结果，用于逐项验收。","Run the full suite and record each test result to verify the requirements."],
    ["测试已停止或超时。","The tests stopped or timed out."],
    ["未发现可执行测试，验证未完成。","No runnable tests were found. Verification is incomplete."],
    ["测试运行失败，验证未完成。","The test run failed. Verification is incomplete."],
    ["无法确认执行过通过的用例，验证未完成。","Couldn’t confirm that any passing tests ran. Verification is incomplete."],
    ["没有实际通过的测试用例，验证未完成。","No tests passed. Verification is incomplete."],
    ["验证未完成。当前项目仍有测试未确认通过。","Verification is incomplete. Some project tests have not been confirmed as passing."],
    ["已达到本轮复检步骤上限。","This turn reached its limit for verification steps."],
    ["已停止连续重复的失败测试。","Stopped after repeated failures in the same tests."],
    ["已按你的选择停止本轮复检。","Stopped verification for this turn at your request."],
    ["测试工具未正常执行。","The test tool didn’t run successfully."],
    ["已达到本轮调度步骤上限。","This turn reached its step limit."],
    ["本轮已达到 32 个调度步骤。可以发送下一条消息继续。","This turn reached 32 steps. Send another message to continue."],
    ["读取偏移量应为文件范围内的非负整数字符位置。","Use a nonnegative character offset within the file."],
    ["未知项目工具。","Unknown project tool."],
    ["当前对话未绑定项目。","No project is attached to this chat."],
    ["工具参数无效。","Invalid tool arguments."],
    ["委派需要有效的任务描述和验收条件。","Delegation requires a task description and acceptance criteria."],
    ["委派复杂度应为 routine 或 critical。","Delegation complexity must be routine or critical."],
    ["子 Agent 已停止。","The subagent stopped."],
    ["子 Agent 模型调用失败。","The subagent’s model call failed."],
    ["子 Agent 未提供带有效项目证据的简要结果。","The subagent didn’t return a brief result backed by project evidence."],
    ["子 Agent 在总结阶段不能继续调用工具。","The subagent can’t call tools while writing its final summary."],
    ["子 Agent 每步仅可执行一项只读操作。","The subagent can run one read-only action per step."],
    ["子 Agent 使用了授权范围以外的项目工具。","The subagent used a tool outside its allowed scope."],
    ["子 Agent 已达到本轮调度步骤上限。","The subagent reached its step limit."],
    ["本轮已达到子 Agent 委派次数上限。","This turn reached its delegation limit."],
    ["子 Agent 已返回调查结果。","The subagent returned its findings."],
    ["编码服务的连接已关闭。","The coding service connection closed."],
    ["编码服务建立连接超时。","Connecting to the coding service timed out."],
    ["编码服务意外断开。","The coding service disconnected unexpectedly."],
    ["编码服务未能完成本次请求。请检查模型连接后重试。","The coding service couldn’t complete the request. Check the model connection and try again."],
    ["模型服务连续未能响应，请检查端点、模型和密钥。","The model service repeatedly failed to respond. Check the endpoint, model, and key."],
    ["编码项目或会话编号无效。","Invalid coding project or chat ID."],
    ["请填写本次编码任务。","Describe the coding task."],
    ["无法恢复此项目的历史编码会话。","Couldn’t restore the coding session for this project."],
    ["此会话使用的本机编码组件暂时不可用。","The local coding component for this chat is unavailable."],
    ["本机尚未安装后台编码组件。","The background coding component is not installed on this device."],
    ["无法读取后台编码配置或任务内容。","Couldn’t read the coding configuration or task."],
    ["暂时无法重新连接已有的编码会话。","Couldn’t reconnect to the coding session."],
    ["无法启动本机后台编码组件。","Couldn’t start the local coding component."],
    ["本机编码组件不支持可恢复的后台会话。","The local coding component doesn’t support resumable background sessions."],
    ["本机编码组件暂时无法建立连接。","Couldn’t connect to the local coding component."],
    ["编码服务未返回会话编号。","The coding service didn’t return a chat ID."],
    ["编码服务未正常完成本轮任务。","The coding service didn’t finish this turn."],
    ["请提交完整的模型配置。","Submit the complete model settings."],
    ["请提供完整的两个模型、抽查率、升级阈值和只读工具列表。","Provide both model configurations, the sampling rate, the escalation threshold, and the read-only tool list."],
    ["任务路由请选择本地规则、小模型分类或关闭。","Choose Local rules, Small model (LLM) or Off for task routing."],
    ["未知的审核策略。","Unknown review policy."],
    ["审核失败时接手的设置必须为布尔值。","Takeover after a failed review must be on or off."],
    ["价格应为每百万 token 的非负美元数，未知时留空。","Enter a nonnegative price in USD per million tokens. Leave it blank if unknown."],
    ["抽查率须介于 0 和 1 之间。","The sampling rate must be between 0 and 1."],
    ["升级阈值须为 1 到 100 的整数。","The escalation threshold must be a whole number from 1 to 100."],
    ["只读工具列表包含无效的名称。","The read-only tool list contains an invalid name."],
    ["无效的临时密钥字段。","Invalid temporary key field."],
    ["临时密钥必须为非空的可打印字符。","Enter a nonempty temporary key with printable characters only."],
    ["审核测试未返回要求的 JSON 裁决。","The review test didn’t return the required JSON verdict."],
    ["同一个 Idempotency-Key 已用于不同请求。","This Idempotency-Key was already used for a different request."],
    ["该请求已处理，原响应已过期。","The request was already processed and its response has expired."],
    ["当前工作区需重新复检，请使用新请求获取终稿。","The workspace needs another verification run. Send a new request to get the final result."],
    ["模型调用或验收失败","Model call or validation failed"],
    ["请选择小模型或大模型。","Choose the small or large model."],
    ["请切换到实际任务。","Switch to live tasks."],
    ["请选择项目并填写任务。","Select a project and describe the task."],
    ["任务不存在。","Task not found."],
    ["离线评测只接受空 JSON 对象，不接受参数。","Offline evaluation accepts only an empty JSON object."],
    ["triple 应乘以 3。","triple should multiply by 3."],
    ["double 与 triple 均已实现，单元测试通过。","Both double and triple are implemented. The unit tests passed."],
    ["实现 double 和 triple，运行测试并汇报结果。","Implement double and triple, run the tests, and report the results."],
  ]);
  const toolNames = new Map([
    ["查找文件","Find files"],["读取文件","Read file"],["搜索文件","Search files"],
    ["编辑文件","Edit file"],["修改文件","Edit file"],["删除文件","Delete file"],
    ["移动文件","Move file"],["执行命令","Run command"],["访问网络","Access network"],
    ["运行工具","Run tool"],["运行测试","Run tests"],["委派子 Agent","Delegate to subagent"],
  ]);
  const toolStatuses = new Map([["准备","Pending"],["完成","Completed"],["失败","Failed"]]);
  const incomplete = "验证未完成。当前项目仍有测试未确认通过。";
  const roleName = role => role==="weak"?"Small model":"Large model";
  const patterns = [
    [/^本轮使用了 (\d+) 条项目记忆。$/, (_,n)=>`Used ${n} project ${n==="1"?"note":"notes"} for this task.`],
    [/^修改 (.+)$/, (_,path)=>`Edit ${path}`],
    [/^恢复检查点 (.+)$/, (_,path)=>`Restore checkpoint for ${path}`],
    [/^已写入 (.+)。$/, (_,path)=>`Wrote ${path}.`],
    [/^在 (.+) 执行项目测试$/, (_,path)=>`Run project tests in ${path}`],
    [/^测试退出码 (-?\d+)$/, (_,code)=>`Test exit code ${code}`],
    [/^通过 (\d+) 个测试用例。$/, (_,count)=>`${count} ${count==="1"?"test":"tests"} passed.`],
    [/^跳过 (\d+) 个用例。$/, (_,count)=>`${count} ${count==="1"?"test":"tests"} skipped.`],
    [/^(weak|strong) 上游缺少环境变量 (.+)。设置后请重启服务。$/, (_,role,key)=>`The ${roleName(role).toLowerCase()} is missing the environment variable ${key}. Set it and restart the service.`],
    [/^(weak|strong) 上游 (.+) 调用失败( HTTP \d+)?。请检查端点配置。$/, (_,role,model,status)=>`${roleName(role)} call to ${model} failed${status || ""}. Check the endpoint settings.`],
    [/^(weak|strong) 的端点配置字段不完整。$/, (_,role)=>`${roleName(role)} endpoint settings are incomplete.`],
    [/^((?:weak|strong)\.[\w]+) 应为文本。$/, (_,field)=>`${field} must be text.`],
    [/^((?:weak|strong)\.base_url) 应为服务根地址，例如 https:\/\/host\/v1。$/, (_,field)=>`${field} must be a service base URL such as https://host/v1.`],
    [/^((?:weak|strong)\.model) 应为有效的模型 ID。$/, (_,field)=>`${field} must be a valid model ID.`],
    [/^((?:weak|strong)\.key_env) 请填写环境变量名，自托管无鉴权端点可留空。$/, (_,field)=>`Set ${field} to an environment variable name. Leave it blank for a self-hosted endpoint without authentication.`],
  ];
  function systemLine(line) {
    if (messages.has(line)) return messages.get(line);
    const [statusOrAction,...parts]=line.split(" · ");
    const [actionOrDetail,...details]=parts;
    if (toolStatuses.has(statusOrAction) && toolNames.has(actionOrDetail)) {
      return [toolStatuses.get(statusOrAction),toolNames.get(actionOrDetail),...details].join(" · ");
    }
    if (toolNames.has(statusOrAction)) {
      return [toolNames.get(statusOrAction),...parts].join(" · ");
    }
    for (const [pattern,translate] of patterns) {
      if (pattern.test(line)) return line.replace(pattern,translate);
    }
    for (const [prefix,label] of [
      ["工具未完成 · ","Tool failed · "],["子 Agent 未完成 · ","Subagent failed · "],
      ["步骤未通过调度或验收：","Step routing or validation failed. "],
      [incomplete,messages.get(incomplete)+" "],
    ]) {
      if (line.startsWith(prefix)) {
        const detail=line.slice(prefix.length);
        return label+(messages.get(detail) ?? detail);
      }
    }
    return line;
  }

  function systemText(text) {
    if (!en || typeof text !== "string") return text;
    const lines=text.split(/(\r?\n)/);
    const testReport=/^测试退出码 -?\d+$/.test(lines[0]);
    const testApproval=/^在 .+ 执行项目测试$/.test(lines[0]);
    lines[0]=systemLine(lines[0]);
    if (testReport && lines.length>2) lines[2]=lines[2].split(/ (?=跳过 \d+ 个用例。$)/).map(systemLine).join(" ");
    if (testApproval && ["运行全部测试并记录每个用例的结果，用于逐项验收。","修改前运行独立验收用例。","修改后运行独立验收用例。","运行交付前独立反例。"].includes(lines[2])) {
      lines[2]=systemLine(lines[2]);
    }
    return lines.join("");
  }
  window.SpecI18n = Object.freeze({t, en, locale, systemText, recoveryNames, preferences, adaptiveChecks});
})();
