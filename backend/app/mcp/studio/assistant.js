// Only explicit handoff buttons can address the host conversation. All inference goes to star.
window.createStarAssistant = function (api) {
  "use strict";
  const { el, all, button, node, options, tool, request, amount } = api;
  let state, enabled = false, epoch = 0, working = false, advanced = false;
  let pending, pass, draftSession, blocked = false;
  const say = (s) => { el("answerStatus").textContent = s; };
  const turnId = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (n) =>
    n.toString(16).padStart(2, "0")).join("");
  const currentMode = () => el("aiModel").value + "/" + advanced;
  const bottom = () => { el("assistantBody").scrollTop = el("assistantBody").scrollHeight; };
  function clearQuote() {
    pending = null;
    el("aiQuote").hidden = true;
    el("aiQuote").replaceChildren();
  }
  function reset() {
    epoch++;
    working = enabled = advanced = blocked = false;
    state = pass = draftSession = null;
    el("drawer").setAttribute("aria-busy", "false");
    clearQuote();
    for (const id of ["question", "preference", "handoffText"]) el(id).value = "";
    for (const id of ["messages", "suggestion", "aiModel"]) el(id).replaceChildren();
    for (const id of ["drawer", "assistant", "askBox", "aiControls", "handoffPanel"]) el(id).hidden = true;
    el("aiSettings").open = false;
    el("refreshChat").hidden = true;
    el("refreshChat").disabled = false;
    el("aiStats").textContent = el("aiUsage").textContent = el("aiMode").textContent = "";
    el("assistant").setAttribute("aria-expanded", "false");
    document.body.classList.remove("withAssistant");
    el("assistantGuide").textContent = "";
    say("");
  }
  function updateHost() {
    const caps = api.caps();
    const messages = caps?.message;
    const canSend = !!(messages && (messages.text != null || !Object.keys(messages).length)
      && caps.experimental?.["doubao/message"]);
    el("draftHost").hidden = el("sendHost").hidden = !canSend;
    el("hostHint").textContent = canSend
      ? "也可仅共享这段摘要，供同一连接按需读取。"
      : "当前客户端不支持写入草稿，可手动复制或限时共享摘要。";
    if (!el("handoffPanel").hidden && draftSession !== api.hostSession()) {
      el("handoffPanel").hidden = true;
      say("豆包会话已切换，请重新核对交接对象。");
    }
  }
  function lock(value) {
    working = value;
    el("refreshChat").disabled = value;
    el("drawer").setAttribute("aria-busy", String(value));
    for (const control of all("#aiControls button, #aiControls textarea, #aiModel, #askBox button, #askBox textarea, #includeDraft"))
      control.disabled = value;
    el("ask").disabled = value || blocked || !state?.allowance.remaining || !!pending || !!state?.busy;
  }
  function drawer(open, focus = true) {
    el("drawer").hidden = !open;
    el("assistant").setAttribute("aria-expanded", String(open));
    document.body.classList.toggle("withAssistant", open);
    if (open && enabled && !state) refresh();
    if (focus) (open ? (el("askBox").hidden ? el("collapse") : el("question")) : el("assistant")).focus();
  }
  function connect(allowed, visible) {
    enabled = allowed;
    el("assistant").hidden = false;
    el("refreshChat").hidden = !allowed;
    el("assistantGuide").textContent = allowed ? "正在读取星辰会话…"
      : "星辰助手需要「生成与任务」权限和已启用的助手服务。请核对连接，再刷新工作台。";
    if (visible) drawer(true, false);
  }
  async function run(fn) {
    if (working) return;
    const generation = epoch;
    lock(true);
    try {
      await fn(() => generation === epoch);
    } catch (error) {
      if (generation === epoch) say(error.message || "未能完成，请刷新核对。");
    } finally {
      if (generation === epoch) lock(false);
    }
  }
  const call = (args) => tool("studio_assistant", args, 300000);
  function refresh() {
    return run(async (live) => {
      const data = await call({ action: "read" });
      if (live()) {
        blocked = false;
        render(data);
        say(data.busy ? "上一轮仍在处理，请稍后刷新。" : "");
      }
    });
  }
  function updateMode() {
    clearQuote();
    const free = state.allowance.free_left && state.standard === el("aiModel").value && !advanced;
    const auto = pass === currentMode() && state.pass_remaining;
    el("advanced").setAttribute("aria-pressed", String(advanced));
    el("aiMode").textContent = !state.allowance.remaining ? "今天的次数已用完"
      : free ? "平台承担 · 余 " + state.allowance.free_left + " 次"
      : auto ? "连续付费 · 余 " + state.pass_remaining + " 次" : "先询价，确认后计费";
    el("ask").textContent = free ? "发送" : auto ? "付费发送" : "询价";
    lock(working);
  }
  function render(data) {
    const old = el("aiModel").value;
    state = data;
    if (!state.pass_remaining) pass = null;
    const usage = state.allowance;
    const hasModels = !!state.models.length;
    el("assistantGuide").textContent = hasModels ? "星辰平台推理 · 经工作台调用，不自动发起豆包对话"
      : "当前没有已授权的通用文本模型。请核对模型权限并刷新连接。";
    el("aiControls").hidden = false;
    el("askBox").hidden = !hasModels;
    el("aiModel").parentElement.hidden = !hasModels;
    options(el("aiModel"), state.models, state.models.includes(old) ? old : state.standard);
    el("aiStats").textContent = "今日 " + usage.today + " 次 · 余 " + usage.remaining + " 次 · 偏好与用量";
    el("aiUsage").textContent = "北京时间，按账号统计受理次数，含平台承担 " + usage.sponsored_today +
      " 次。当前 Key 付费通道成功 " + usage.successful + " 次" + (usage.tokens == null ? "" : "，实报 " + usage.tokens + " Token") +
      "。次数不等于扣费，费用以实际用量为准。";
    el("stopPass").hidden = !data.pass_remaining;
    el("preference").value = data.preference;
    el("topics").hidden = !!data.history.length || !hasModels;
    el("messages").replaceChildren();
    for (const entry of data.history) {
      const text = entry.sponsored ? "平台承担" : entry.cost_yuan != null ? amount(entry.cost_yuan) : "费用以账单为准";
      el("messages").append(node("p", entry.user, "aiUser"), node("p", entry.answer, "aiReply"),
        node("small", entry.model + " · " + text + (entry.tokens == null ? "" : " · " + entry.tokens + " Token")));
    }
    el("handoff").hidden = !data.history.length;
    el("revokeBrief").hidden = !data.shared;
    el("shareBrief").textContent = data.shared ? "更新共享摘要（30 分钟）" : "允许本连接读取摘要 30 分钟";
    el("clearChat").textContent = "清空对话并撤销共享";
    el("suggestion").hidden = true;
    el("handoffPanel").hidden = true;
    updateMode();
    bottom();
  }
  function manage(action, text, success) {
    return run(async (live) => {
      const result = await call({ action, text, revision: state.revision });
      if (!live()) return;
      render(result);
      if (action === "clear") el("question").value = el("handoffText").value = "";
      say(success);
    });
  }
  function snapshot() {
    return JSON.stringify([api.workspace(), el("prompt").value, el("includeDraft").checked,
      all("#urls textarea").map((area) => area.value), el("picked").textContent]);
  }
  function suggestion(edit, original) {
    if (!edit) return;
    const panel = el("suggestion");
    panel.hidden = false;
    const dest = { tasks: "打开任务中心", billing: "查看用量账单" }[edit.page];
    const parts = [edit.model, ...Object.values(edit.parameters || {}), edit.reference && "作品 " + edit.reference];
    const label = dest || (edit.quote ? "应用并查看报价" : "应用到创作面板");
    const apply = button(label, () => run(async (live) => {
      if (!dest && original !== snapshot()) throw new Error("创作内容已变化，请重新询问，避免覆盖修改。");
      await api.apply(edit);
      if (!live()) return;
      panel.hidden = true;
      say(dest || "已应用，请核对参数。尚未提交创作。");
      if (window.innerWidth < 900) drawer(false);
    }));
    panel.replaceChildren(node("strong", "操作建议"));
    if (!dest && parts.filter(Boolean).length) panel.append(node("small", parts.filter(Boolean).join(" · ")));
    if (!dest && edit.prompt) panel.append(node("p", edit.prompt));
    panel.append(apply);
    bottom();
  }
  function showPrice(q, args, original) {
    const box = el("aiQuote");
    pending = q.quote_id;
    box.hidden = false;
    box.replaceChildren(node("strong", "助手推理 · " + q.model));
    const labels = { input_tokens: "输入", output_tokens: "输出", cached_input_tokens: "缓存输入" };
    for (const rate of q.prices || []) {
      box.append(node("small", [labels[rate.metric] || rate.metric, rate.dimension,
        amount(rate.effective_price_yuan) + " / " + rate.unit_size + " Token"].filter(Boolean).join(" · ")));
    }
    if (!q.prices?.length) box.append(node("small", "价格待核对，仍可能产生费用。"));
    if (q.reservation_yuan != null) box.append(node("small", "本次钱包预占 " + amount(q.reservation_yuan)));
    box.append(node("small", "未含税 · 按实际用量结算 · 5 分钟内有效。仅支付本次推理，作品另行确认。"));
    const pay = (multi) => {
      if (pending !== q.quote_id || original !== snapshot() || args.message !== el("question").value.trim()) {
        clearQuote();
        lock(false);
        return say("内容已变化，请重新询价。");
      }
      submit({ ...args, confirm_quote: q.quote_id, start_pass: multi }, original);
    };
    const once = button("确认本次并计费", () => pay(false));
    once.className = "primary";
    box.append(once);
    if (q.allow_pass) {
      box.append(node("small", "也可授权 15 分钟内同型号、同费率共 5 次（含本次）。每次按实际输入和输出计费，输出上限 "
        + q.max_tokens + " Token。可随时停止。"),
        button("授权 5 次并付费发送", () => pay(true)));
    }
    box.append(button("取消询价", () => { clearQuote(); lock(false); say(""); }));
    bottom();
  }
  function submit(args, original) {
    return run(async (live) => {
      const preview = !args.confirm_quote && !args.sponsored && !args.use_pass;
      clearQuote();
      say(preview ? "正在核对助手价格…" : "星辰正在思考…");
      let result;
      try {
        result = await call(args);
      } catch (err) {
        if (live()) {
          pass = null;
          if (!preview || err.code === "mcp_assistant_changed") {
            blocked = true;
            say(err.message + " 请刷新核对会话与用量，勿重复提交。");
          } else say(err.message);
        }
        return;
      }
      if (!live()) return;
      if (result.status === "awaiting_confirmation") {
        if (original !== snapshot()) return say("创作内容已变化，请重新询价。");
        showPrice(result, args, original);
        say("未调用推理模型。");
        return;
      }
      if (args.start_pass) pass = currentMode();
      el("question").value = "";
      render(result);
      suggestion(result.suggestion, original);
      say(args.sponsored && !result.allowance.free_left ? "免费次数已用完。继续前请核对价格。" : "");
    });
  }
  el("ask").onclick = () => {
    const message = el("question").value.trim();
    if (working || !state || pending || blocked || !message || !el("aiModel").value) return;
    if (/^(?:查看|打开|进入)(?:任务中心|用量账单)$/.test(message)) {
      const page = message.endsWith("任务中心") ? "tasks" : "billing";
      return run(async (live) => {
        await api.apply({ page });
        if (!live()) return;
        el("question").value = "";
        say("已打开对应页面，本次未调用模型。");
        if (window.innerWidth < 900) drawer(false);
      });
    }
    if (api.busy()) return say("请等待工作台完成当前操作。");
    const model = el("aiModel").value;
    const sponsored = !!(state.allowance.free_left && model === state.standard && !advanced);
    submit({ action: "ask", revision: state.revision, message, model, advanced, sponsored,
      use_pass: !sponsored && !!state.pass_remaining && pass === currentMode(),
      workspace: api.workspace(), turn_id: turnId() }, snapshot());
  };
  el("advanced").onclick = () => {
    advanced = !advanced;
    if (advanced && state.advanced) el("aiModel").value = state.advanced;
    if (!advanced && state.standard) el("aiModel").value = state.standard;
    updateMode();
    say(advanced ? "优先使用深度模型，推理强度取决于所选型号。" : "");
  };
  el("aiModel").onchange = updateMode;
  el("includeDraft").onchange = el("question").oninput = () => {
    if (pending) { clearQuote(); lock(false); say("输入已变化，请重新询价。"); }
  };
  el("question").onkeydown = (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      el("ask").click();
    }
  };
  el("savePref").onclick = () => manage("preference", el("preference").value, "偏好已保存，仅用于本连接。");
  el("forgetPref").onclick = () => manage("preference", "", "偏好已清除。");
  el("stopPass").onclick = () => manage("stop", "", "已停止连续付费授权。");
  el("clearChat").onclick = () => {
    if (el("clearChat").textContent === "确认清空并撤销") return manage("clear", "", "对话已清空。");
    el("clearChat").textContent = "确认清空并撤销";
  };
  el("handoff").onclick = () => {
    draftSession = api.hostSession();
    el("handoffText").value = [state.summary.slice(0, 720), api.brief(),
      "请先核对当前进度。此摘要不包含任何付费或操作授权。"].filter(Boolean).join("\n").slice(0, 1000);
    el("handoffPanel").hidden = !el("handoffPanel").hidden;
    updateHost();
    bottom();
  };
  el("shareBrief").onclick = () => manage("share", el("handoffText").value, "已共享核对后的摘要，30 分钟后到期。");
  el("revokeBrief").onclick = () => manage("revoke", "", "已停止通过 MCP 读取摘要。");
  function deliver(send) {
    return run(async (live) => {
      const text = el("handoffText").value.trim();
      if (/(?:https?:\/\/|bearer\s+|(?:api[_-]?key|密码|密钥|令牌)\s*[:=：]|(?:vap|mcpa|mcpr)_)/i.test(text))
        return say("请移除摘要中的链接或凭证后再交接。");
      if (!text || draftSession !== api.hostSession() || el("handoffPanel").hidden || el("draftHost").hidden) return;
      say("正在请求豆包工作…");
      let result;
      try {
        result = await request("ui/message", { role: "user", content: [{ type: "text", text }],
          _meta: { "doubao/message": { target: "active", send } } });
      } catch {
        if (live()) say("未确认是否交接，请先查看豆包，避免重复发送。");
        return;
      }
      if (!live()) return;
      const status = result?._meta?.["doubao/message"]?.status;
      if (status === "drafted" || status === "submitted") {
        el("handoffPanel").hidden = true;
        say(status === "drafted" ? "已写入豆包草稿，尚未发送。" : "已发送，请在豆包中继续。");
      } else say(status === "cancelled" ? "已取消，摘要仍保留。" : "请在豆包中核对交接结果。");
    });
  }
  el("draftHost").onclick = () => deliver(false);
  el("sendHost").onclick = () => deliver(true);
  el("refreshChat").onclick = refresh;
  el("assistant").onclick = () => drawer(el("drawer").hidden);
  el("collapse").onclick = () => drawer(false);
  el("drawer").onkeydown = (e) => { if (e.key === "Escape") drawer(false); };
  for (const topic of all("#topics button"))
    topic.onclick = () => {
      el("question").value = topic.textContent;
      el("question").oninput();
      el("question").focus();
    };
  return { reset, updateHost, connect };
};
