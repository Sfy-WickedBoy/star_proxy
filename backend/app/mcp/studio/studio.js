(() => {
  "use strict";
  const el = (id) => document.getElementById(id);
  const all = (selector) => [...document.querySelectorAll(selector)];
  function node(tag, text, className) {
    const element = document.createElement(tag);
    if (text != null) element.textContent = text;
    if (className) element.className = className;
    return element;
  }
  function button(label, handler) {
    const b = node("button", label);
    b.onclick = handler;
    return b;
  }
  function options(select, values, preferred) {
    select.replaceChildren(
      ...values.map((v) => (Array.isArray(v) ? new Option(v[1], v[0]) : new Option(v, v))),
    );
    if ([...select.options].some((o) => o.value === String(preferred))) select.value = preferred;
  }
  function table(target, headers, rows) {
    if (!rows.length) return target.append(node("p", "暂无记录"));
    const wrapper = node("div", null, "scroll");
    const t = node("table");
    const header = t.createTHead().insertRow();
    for (const title of headers) header.append(node("th", title));
    const body = t.createTBody();
    for (const row of rows) {
      const tr = body.insertRow();
      row.forEach((value, index) => {
        const cell = tr.insertCell();
        cell.dataset.label = headers[index];
        cell.append(value ?? "—");
      });
    }
    wrapper.append(t);
    target.append(wrapper);
  }
  const amount = (v) => (v == null ? "待核对" : "¥" + String(v).replace(/(\.\d{2}.*?)0+$/, "$1"));
  const states = {
    queued: "排队中",
    running: "生成中",
    succeeded: "已完成",
    failed: "失败",
    canceled: "已取消",
    cancelled: "已取消",
  };
  const billStates = { estimated: "预估", confirmed: "已确认", partial: "部分费用待核对" };
  const day = new Date(Date.now() + 8 * 3600000).toISOString().slice(0, 10);
  const requestMap = new Map();
  let serial = 0,
    hostOrigin,
    capabilities,
    busy = false;
  let account,
    models = [],
    kind,
    pending,
    taskOffset = 0,
    initialReport,
    initialInput,
    reportTouched = false;
  const drafts = { video: "", image: "", text: "" };
  const navigation = document.querySelector("nav");
  function showWorkspace(visible) {
    navigation.hidden = el("workspace").hidden = !visible;
  }

  // The sandbox never receives a bearer token. Accept only the immediate host, then pin its origin.
  function send(fields) {
    window.parent.postMessage(
      { jsonrpc: "2.0", ...fields },
      hostOrigin && hostOrigin !== "null" ? hostOrigin : "*",
    );
  }
  function request(method, params, timeout = 30000) {
    return new Promise((resolve, reject) => {
      const id = ++serial;
      const timer = setTimeout(() => {
        requestMap.delete(id);
        reject(new Error("宿主未及时响应，请检查连接。"));
      }, timeout);
      requestMap.set(id, { resolve, reject, timer, method });
      send({ id, method, params });
    });
  }
  const home = document.body.hasAttribute("data-home");
  let hostContext = {};
  const assistant = window.createStarAssistant({
    el, all, button, node, options, tool, request, amount,
    caps: () => capabilities,
    hostSession: () => hostContext["doubao/context"]?.session?.conversationRef,
    workspace: assistantWorkspace,
    brief: workspaceBrief,
    apply: applySuggestion,
    busy: () => busy,
  });
  function updateHost(context) {
    hostContext = { ...hostContext, ...context };
    const full = home || hostContext.displayMode === "fullscreen";
    document.body.classList.toggle("wide", full);
    el("expand").hidden = full || !hostContext.availableDisplayModes?.includes("fullscreen");
    if (["light", "dark"].includes(context?.theme)) document.documentElement.style.colorScheme = context.theme;
    assistant.updateHost();
  }
  el("expand").onclick = async () => {
    el("expand").disabled = true;
    try {
      const response = await request("ui/request-display-mode", { mode: "fullscreen" }, 7000);
      if (response?.mode !== "fullscreen") throw new Error();
      updateHost({ displayMode: response.mode });
    } catch {
      notice("客户端未能展开，请从豆包的星辰工作台首页打开。", true);
    } finally {
      el("expand").disabled = false;
    }
  };
  window.addEventListener("message", (event) => {
    const m = event.data;
    if (
      event.source !== window.parent ||
      event.source === window ||
      (hostOrigin !== undefined && event.origin !== hostOrigin) ||
      m?.jsonrpc !== "2.0"
    )
      return;
    if (m.method === "ping") return send({ id: m.id, result: {} });
    if (!m.method) {
      const call = requestMap.get(m.id);
      if (!call) return;
      clearTimeout(call.timer);
      requestMap.delete(m.id);
      if (m.error) {
        const denied = String(m.error.message).includes("api_key_ip_denied");
        if (denied || /mcp_token_invalid|unauthorized|\b401\b/i.test(String(m.error.message))) {
          forgetWorkspace();
          notice("连接已失效，请重新授权后刷新。", true);
        }
        call.reject(
          new Error(
            denied ? "出口 IP 受限，请核对绑定 IP 和白名单。" : "宿主拒绝或未完成操作，请核对授权和连接。",
          ),
        );
      } else {
        if (call.method === "ui/initialize") hostOrigin = event.origin;
        call.resolve(m.result);
      }
      return;
    }
    if (m.method === "ui/notifications/host-context-changed") updateHost(m.params);
    if (m.method === "ui/resource-teardown") {
      forgetWorkspace();
      return send({ id: m.id, result: {} });
    }
    if (document.body.dataset.start !== "billing" || reportTouched) return;
    if (m.method === "ui/notifications/tool-input") initialInput = m.params?.arguments;
    if (m.method === "ui/notifications/tool-result" && m.params?.structuredContent?.start_date) {
      initialReport = m.params.structuredContent;
      if (account && !busy && has("get_usage")) applyInitialReport();
    }
  });
  async function connect() {
    const init = await request(
      "ui/initialize",
      {
        protocolVersion: "2026-01-26",
        appInfo: { name: "star-studio", version: "1.3.0" },
        appCapabilities: { availableDisplayModes: home ? ["fullscreen"] : ["inline", "fullscreen"] },
      },
      5000,
    );
    if (!init?.hostCapabilities) throw new Error("客户端未提供 MCP Apps 支持。");
    capabilities = init.hostCapabilities;
    updateHost(init.hostContext);
    send({ method: "ui/notifications/initialized" });
    if (window.ResizeObserver) {
      new ResizeObserver(
        () =>
          !home &&
          hostContext.displayMode !== "fullscreen" &&
          send({
            method: "ui/notifications/size-changed",
            params: { height: Math.ceil(document.body.getBoundingClientRect().height) },
          }),
      ).observe(document.body);
    }
  }
  async function tool(name, args = {}, timeout) {
    const routed = home && capabilities?.experimental?.["doubao/workbench"]?.serverRouting === true;
    if (!routed && !capabilities?.serverTools)
      throw new Error("当前宿主不支持面板调用工具，请使用支持 MCP Apps 的客户端。");
    const reply = routed
      ? await request("doubao/callServerTool", { server: "star", name, arguments: args }, timeout)
      : await request("tools/call", { name, arguments: args }, timeout);
    const data = reply?.structuredContent;
    if (reply?.isError || !data) {
      const error = new Error(
        (data?.message || "工具未返回有效数据，请检查连接和权限。") +
          (data?.request_id ? " 请求编号 " + data.request_id : ""),
      );
      error.task = data?.task_id;
      error.code = data?.code;
      if (data?.http_status === 401 || data?.code === "mcp_scope_denied") {
        forgetWorkspace();
        notice("连接或权限已变化，请核对授权后刷新。", true);
      }
      throw error;
    }
    return data;
  }
  function notice(text, error = false) {
    el("notice").textContent = text;
    el("notice").className = error ? "error" : "";
    if (error) el("notice").scrollIntoView?.({ block: "nearest" });
  }
  async function run(label, work) {
    if (busy) return;
    busy = true;
    el("workspace").disabled = el("reload").disabled = true;
    for (const tab of all("[data-page]")) tab.disabled = true;
    notice(label);
    try {
      await work();
      notice("");
    } catch (err) {
      notice(err.message, true);
    } finally {
      busy = false;
      el("workspace").disabled = el("reload").disabled = false;
      for (const tab of all("[data-page]")) tab.disabled = false;
    }
  }
  const has = (name) => account?.tools.includes(name);
  function switchPage(page) {
    discardQuote();
    for (const tab of all("[data-page]")) {
      const active = tab.dataset.page === page;
      tab.setAttribute("aria-pressed", String(active));
      el(tab.dataset.page).hidden = !active;
    }
  }
  let latestImages = [], latestTask = null, lastStatus = "";
  function workspaceBrief() {
    const view = assistantWorkspace();
    const labels = { duration: "时长（秒）", ratio: "比例", resolution: "分辨率", size: "尺寸",
      generate_audio: "有声", n: "张数", max_tokens: "输出上限", target_language: "目标语言" };
    const specs = Object.entries(view.parameters || {}).map(([k, v]) =>
      labels[k] + " " + (v === true ? "是" : v === false ? "否" : v));
    const current = view.model ? ["面板选择", view.model, ...specs].join(" · ") : "";
    const quoteState = pending ? "当前报价尚未确认。" : "";
    return [current, lastStatus, quoteState].filter(Boolean).join("\n");
  }
  function forgetWorkspace() {
    assistant.reset();
    account = null;
    models = [];
    latestImages = [];
    latestTask = null;
    lastStatus = "";
    for (const type of Object.keys(drafts)) drafts[type] = "";
    el("prompt").value = "";
    el("account").textContent = "";
    discardQuote();
    resetRefs();
    resetReport();
    resetExample();
    initialReport = initialInput = null;
    for (const id of ["generated", "taskRows", "taskResult", "download", "model", "fields"]) el(id).replaceChildren();
    showWorkspace(false);
  }
  async function load() {
    assistant.reset();
    latestImages = [];
    latestTask = null;
    lastStatus = "";
    for (const type of Object.keys(drafts)) drafts[type] = "";
    el("prompt").value = "";
    discardQuote();
    resetRefs();
    account = null;
    models = [];
    el("account").textContent = "";
    showWorkspace(false);
    resetReport();
    for (const id of ["generated", "taskRows", "taskResult", "download"]) el(id).replaceChildren();
    if (!capabilities) await connect();
    account = await tool("get_account_status");
    el("account").textContent =
      (account.account_type === "personal" ? "个人" : "企业") +
      " · 连接 " +
      account.connection_suffix +
      (account.balance_available_yuan != null ? " · 余额 " + amount(account.balance_available_yuan) : "");
    showWorkspace(true);
    const start = document.body.dataset.start;
    switchPage(start);
    el("editor").hidden = el("counter").hidden = el("inspiration").hidden = true;
    resetExample();
    el("reason").textContent = "";
    updateBillingControls();
    if (account.generation.authorized) {
      let offset = 0;
      while (Number.isSafeInteger(offset)) {
        const batch = await tool("list_models", {
          scope: "available",
          include_official_reference: false,
          offset,
          limit: 30,
        });
        models.push(...batch.items.filter((m) => m.available && m.generation_tool && has(m.generation_tool)));
        if (batch.next_offset == null || batch.next_offset <= offset) break;
        offset = batch.next_offset;
      }
    }
    const first = ["video", "image", "text"].find((k) => models.some((m) => m.modality === k));
    selectKind(first || "text");
    assistant.connect(has("studio_assistant"), home && window.innerWidth >= 1080);
    updateFilter({}, el("filter").value);
    updateBillingControls();
    if (start === "billing") {
      if (initialReport && has("get_usage")) applyInitialReport();
      else if (has("get_usage")) await query();
    }
  }
  function discardQuote() {
    pending = null;
    el("confirmBox").hidden = true;
    el("quote").hidden = false;
    el("quoteInfo").replaceChildren();
  }
  function selectKind(value) {
    discardQuote();
    resetRefs();
    resetExample();
    if (kind) drafts[kind] = el("prompt").value;
    kind = value;
    el("prompt").value = drafts[kind];
    el("generated").replaceChildren();
    for (const b of all("[data-kind]")) b.setAttribute("aria-pressed", String(b.dataset.kind === value));
    const choices = models.filter((m) => m.modality === kind);
    el("editor").hidden = el("counter").hidden = el("inspiration").hidden = !choices.length;
    el("reason").textContent = choices.length
      ? ""
      : !account.generation.authorized
        ? account.generation.next_action
        : account.generation.unavailable[kind] || "暂无可选模型，请刷新连接。";
    if (!choices.length) return;
    const normalize = (name) => name.toLowerCase().replace(/[\s_-]+/g, "");
    const labels = choices.map(({ id, display_name: name }) => {
      if (!name || name === id) return [id, id];
      const distinct = choices.every((m) => m.id === id || (m.display_name || m.id) !== name);
      return [id, distinct && normalize(name) === normalize(id) ? name : name + " · " + id];
    });
    options(el("model"), labels);
    configure();
  }

  // Row-major order in the local two-column artwork. Examples never attach media or call a tool.
  const examples = [
    {
      title: "云海鲸歌",
      image: "一头蓝色座头鲸跃出粉金色的云海，阳光穿过鲸鳍，白鸟掠过。广角仰视，通透的蓝天，梦幻插画。",
      motion: "镜头从云层中缓缓抬升，跟随鲸尾甩出的光点，最后拉远。",
      text: "写一篇 300 字的奇幻短篇，讲述一位飞行员在云层上方听见鲸歌的故事。用一句无线电通话收尾。",
      source: "Above the clouds, the pilot heard a whale singing for the first time.",
    },
    {
      title: "夏日橘汽",
      image: "冰镇橙味汽水罐斜悬在明黄背景前，水珠凝在罐身，鲜橙切片与薄荷叶围绕四周。高调布光，清透的商业摄影。",
      motion: "慢镜头环绕罐身，橙片落入水中激起水花，最后定格在冰凉的水珠上。",
      text: "为一款鲜橙气泡水写 3 条夏日广告语，每条不超过 15 字，分别突出果香、气泡和冰凉口感。",
      source: "A splash of citrus and a rush of bubbles turn a hot afternoon into summer.",
    },
    {
      title: "霓虹追影",
      image: "雨后的东京街头，深蓝复古跑车驶过霓虹倒影，远处红色铁塔亮起。低机位后侧视角，青蓝与玫红的电影色调。",
      motion: "贴地跟拍跑车加速，街灯拖成长长的光轨，镜头逐渐升高俯瞰街区。",
      text: "为一场雨夜追车戏写 5 个分镜，用景别、画面和声音描述紧张感，最后一个镜头留悬念。",
      source: "The last car disappeared around the corner, leaving only neon reflections in the rain.",
    },
    {
      title: "耳机小橘",
      image: "一只毛茸茸的橘猫戴着薄荷绿耳机，闭着眼睛微笑，前爪搭在桌上。柔和的暖色轮廓光，薄荷绿背景，细腻的 3D 动画质感。",
      motion: "镜头缓慢推近，橘猫轻轻点头，耳朵抖动，尾巴从画面边缘扫过。",
      text: "以一只戴耳机的橘猫为第一人称，写一段轻松的电台开场白，邀请听众分享今天的小确幸。",
      source: "With his headphones on and his eyes closed, the little orange cat found his happy place.",
    },
    {
      title: "雪山破晓",
      image: "清晨的雪脊上，一顶橙色帐篷透出暖光，远方的雪山被日出染成金色。蓝调阴影，层叠云雾，户外风光摄影。",
      motion: "从帐篷旁低空向前飞行，越过山脊，第一缕日光沿山峰依次亮起。",
      text: "为一支雪山露营短片写一段 60 字的旁白。从帐篷外的一声风响写到天亮，语言简洁。",
      source: "At dawn, the mountains turned gold before the valley woke up.",
    },
    {
      title: "水下之舞",
      image: "身穿白色长裙的舞者在蓝绿色深水中舒展双臂，裙摆如绸缎漂浮。水面洒下光束，气泡闪烁，水下艺术摄影。",
      motion: "侧面平移跟拍舞者缓缓旋转，白裙在水中展开，气泡向光源升起。",
      text: "为一场以水下舞蹈为主题的摄影展写一段 100 字的前言，以光、水流和呼吸为线索。",
      source: "Underwater, every movement of the dancer left a ribbon of light.",
    },
    {
      title: "林间小屋",
      image: "苔藓与溪流之间藏着一间红瓦小屋，圆窗透着灯光，野花和蘑菇点缀林间。光线穿过树冠，温暖的微缩童话风格。",
      motion: "贴着溪水向前推进，穿过摇晃的叶片，停在小屋刚亮起的圆窗前。",
      text: "以森林中一间只在下雨天开门的小屋为场景，写一个给孩子听的睡前故事，结尾温暖。",
      source: "The little house beside the stream only opened its door on rainy days.",
    },
    {
      title: "星环漫游",
      image: "银色宇航服的探索者站在紫色岩石上，巨大的珊瑚红行星与光环横跨星空。背影视角，冷暖对比，科幻电影概念设计。",
      motion: "镜头从宇航靴的脚印向上摇，掠过探索者的肩头，展现整片壮阔的行星光环。",
      text: "写一封宇航员从行星光环下寄回地球的短信。描述一个前所未见的自然现象，用一件日常小事表达思念。",
      source: "I stood beneath the rings of a distant planet and thought of home.",
    },
  ];
  let galleryOffset = 0;
  let originalDraft;
  function resetExample() {
    originalDraft = undefined;
    el("undoExample").hidden = true;
  }
  function updateCounter() {
    const { value, maxLength } = el("prompt");
    el("counter").textContent = value.length + " / " + maxLength.toLocaleString("zh-CN");
    el("counter").classList.toggle("pending", value.length > maxLength);
  }
  function insertExample(example) {
    const input = el("prompt");
    const sample = kind === "video" ? example.image + example.motion
      : kind === "image" ? example.image
      : current().capabilities.translation ? example.source : example.text;
    // Browsing examples replaces only the suggestion, never the user's draft.
    const draft = originalDraft ?? input.value;
    const value = draft ? draft + "\n" + sample : sample;
    if (value.length > input.maxLength) return notice("加入示例后会超出字数上限，请先精简描述。", true);
    originalDraft = draft;
    el("undoExample").hidden = false;
    input.value = value;
    updateCounter();
    discardQuote();
    notice("");
    input.focus();
  }
  function renderGallery() {
    const cards = examples.slice(galleryOffset, galleryOffset + 4).map((example, index) => {
      const card = button(example.title, () => insertExample(example));
      card.setAttribute("aria-label", "填入示例「" + example.title + "」");
      card.append(node("span", "+"));
      card.style.setProperty("--row", Math.floor((galleryOffset + index) / 2));
      return card;
    });
    el("gallery").replaceChildren(...cards);
    el("gallery").scrollLeft = 0;
  }
  el("shuffle").onclick = () => {
    galleryOffset = (galleryOffset + 4) % examples.length;
    renderGallery();
  };
  el("fold").onclick = () => {
    const folded = !el("gallery").hidden;
    el("gallery").hidden = el("shuffle").hidden = el("inspireHint").hidden = folded;
    el("fold").setAttribute("aria-expanded", String(!folded));
    el("fold").title = folded ? "展开灵感" : "收起灵感";
    el("fold").setAttribute("aria-label", el("fold").title);
  };
  el("undoExample").onclick = () => {
    if (originalDraft == null) return;
    el("prompt").value = originalDraft;
    resetExample();
    updateCounter();
    discardQuote();
    notice("");
    el("prompt").focus();
  };
  el("prompt").oninput = () => {
    resetExample();
    updateCounter();
  };
  renderGallery();

  function selectField(container, key, title, values, preferred) {
    const label = node("label", title);
    const select = node("select");
    select.name = key;
    options(select, values, preferred);
    label.append(select);
    container.append(label);
  }

  const formats = {
    "image/png": "PNG",
    "image/jpeg": "JPG",
    "image/webp": "WebP",
    "video/mp4": "MP4",
    "video/quicktime": "MOV",
    "audio/mpeg": "MP3",
    "audio/wav": "WAV",
  };
  const types = { image: "图片", video: "视频", audio: "音频" };
  const refName = (type) => "reference_" + type + "_urls";
  const refInput = (type) => el("urls").querySelector('[name="' + refName(type) + '"]');
  const bytes = (n) => (n < 1048576 ? Math.ceil(n / 1024) + " KB" : (n / 1048576).toFixed(1) + " MB");
  const refs = [];
  function dropRef(item) {
    if (item.preview) URL.revokeObjectURL(item.preview);
    refs.splice(refs.indexOf(item), 1);
  }
  function resetRefs() {
    for (const item of [...refs]) dropRef(item);
    for (const id of ["library", "picked", "urls"]) el(id).replaceChildren();
    el("file").value = "";
    el("history").hidden = el("transfer").hidden = el("urls").hidden = true;
    for (const id of ["past", "links"]) el(id).setAttribute("aria-expanded", "false");
  }
  function configureRefs() {
    const allowed = Object.keys(formats).filter((m) => refInput(m.split("/")[0]));
    el("refs").hidden = !allowed.length;
    const required = !!el("urls").querySelector('[aria-required="true"]');
    el("refTitle").textContent = required ? "添加参考图（必填）" : "添加参考素材";
    el("pick").hidden = !has("upload_reference");
    el("file").accept = allowed.join(",");
    el("formats").textContent =
      allowed.map((m) => formats[m]).join(" / ") +
      " · 单个最多 24 MB" +
      (refInput("audio") ? "，音频 15 MB" : "");
    el("uploadNote").textContent = has("upload_reference")
      ? ""
      : (required ? "需提供参考图。" : "") + "本地上传需重新授权「生成与任务」及「参考素材上传」。";
    el("art").hidden = !(has("list_tasks") && has("get_task"));
    el("stored").hidden = !has("list_reference_uploads");
    el("past").hidden = !refInput("image") || (el("art").hidden && el("stored").hidden);
  }
  function validateRefs(items = refs, model = current(), n = Number(el("fields").querySelector("[name=n]")?.value)) {
    const caps = model.capabilities, kind = model.modality;
    const switching = model !== current();
    const limits = {
      image:
        kind === "image"
          ? Math.min(
              caps.maxInputImages ?? 1,
              (caps.maxTotalImages ?? 45) - n,
            )
          : (caps.maxImages ?? 30),
      video: caps.maxVideos ?? 10,
      audio: caps.maxAudios ?? 10,
    };
    let total = 0;
    for (const type of Object.keys(types)) {
      const input = switching ? null : refInput(type);
      const count =
        items.filter((x) => x.type === type).length + (input?.value.split(/\s+/).filter(Boolean).length || 0);
      const max = input || switching ? Math.min(type === "image" ? 30 : 10, limits[type]) : 0;
      if (count > max) throw new Error("当前设置最多可引用 " + max + " 个" + types[type] + "。");
      total += count;
    }
    if (kind === "video" && total + 1 > (caps.maxContent ?? 51)) throw new Error("参考素材总数超过模型上限。");
  }
  function drawRefs() {
    discardQuote();
    const pending = refs.filter((x) => x.file);
    el("transfer").hidden = !pending.length;
    el("storageNote").textContent =
      pending.length + " 个待上传 · 将通过客户端上传至公开链接存储，占用额度。移除引用不会删除文件。";
    el("picked").replaceChildren(
      ...refs.map((item) => {
        const row = node("div", null, "asset row");
        if (item.preview) {
          const img = node("img");
          img.alt = "本地预览";
          img.src = item.preview;
          img.onerror = () => img.replaceWith(node("span", types[item.type], "badge"));
          row.append(img);
        } else row.append(node("span", types[item.type], "badge"));
        const title = node("div", item.label);
        title.append(
          node("small", (item.size ? bytes(item.size) + " · " : "") + (item.file ? "待上传" : "已引用")),
        );
        row.append(title);
        if (item.url) row.append(openLink("查看", item.url));
        const remove = button("移除", () => {
          dropRef(item);
          drawRefs();
        });
        remove.setAttribute("aria-label", "移除 " + item.label);
        row.append(remove);
        return row;
      }),
    );
  }
  function addFiles(files) {
    if (busy || !files.length) return;
    try {
      if (!has("upload_reference")) throw new Error("请先授权参考素材上传。");
      const fresh = Array.from(files, (file) => {
        const mime =
          { "audio/x-wav": "audio/wav", "audio/mp3": "audio/mpeg", "image/jpg": "image/jpeg" }[file.type] ||
          file.type;
        const type = mime.split("/")[0];
        if (!formats[mime] || !refInput(type)) throw new Error("当前模型不支持所选文件格式。");
        const limit = Math.min(
          (type === "audio" ? 15 : 24) * 1048576,
          type === "image" ? current().capabilities.maxInputImageBytes || Infinity : Infinity,
        );
        if (!file.size || file.size > limit) throw new Error("文件为空或超过限制（" + bytes(limit) + "）。");
        return { type, mime, file, label: file.name, size: file.size };
      });
      validateRefs([...refs, ...fresh]);
      for (const item of fresh) {
        if (item.type === "image" && URL.createObjectURL) item.preview = URL.createObjectURL(item.file);
        refs.push(item);
      }
      drawRefs();
      notice("");
    } catch (e) {
      notice(e.message, true);
    }
  }
  function readChunk(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result.split(",")[1]);
      reader.onerror = reader.onabort = () => reject(new Error("读取失败，请重新选择本地文件。"));
      reader.readAsDataURL(blob);
    });
  }
  async function uploadFiles() {
    validateRefs();
    for (const item of refs.filter((x) => x.file)) {
      const { transfer, chunk_bytes: step } = await tool("upload_reference", {
        content_type: item.mime,
        size: item.size,
      });
      if (!transfer || !Number.isInteger(step) || step < 1 || step > 147456) throw new Error("上传会话无效。");
      let last = false;
      try {
        for (let offset = 0; offset < item.size; offset += step) {
          const end = Math.min(offset + step, item.size);
          const data = await readChunk(item.file.slice(offset, end));
          last = end === item.size;
          el("storageNote").textContent = item.label + " · " + Math.floor((100 * offset) / item.size) + "%";
          const result = await tool("upload_reference", { transfer, offset, data }, 120000);
          if (last) {
            if (!safeLink(result.url) || result.asset_type?.toLowerCase() !== item.type)
              throw new Error("未收到有效的素材链接。");
            item.url = result.url;
            delete item.file;
          } else if (result.offset !== end) throw new Error("上传进度异常。");
        }
      } catch (error) {
        if (!last) await tool("upload_reference", { transfer, abort: true }, 5000).catch(() => {});
        throw new Error(error.message + (last ? " 请先核对上传记录，避免重复上传。" : ""));
      } finally {
        drawRefs();
      }
    }
  }
  function imageOption(url, label) {
    const row = node("div", null, "row asset");
    const add = button("引用", () => {
      try {
        if (refs.some((x) => x.url === url)) throw new Error("已引用这张图片。");
        const item = { type: "image", label, url };
        validateRefs([...refs, item]);
        refs.push(item);
        drawRefs();
        notice("");
        togglePanel("history", "past", false);
      } catch (e) {
        notice(e.message, true);
      }
    });
    row.append(node("div", label), openLink("查看", url), add);
    return row;
  }
  function library(stored, offset = 0) {
    return run("正在读取历史图片…", async () => {
      const box = el("library");
      box.replaceChildren();
      el("art").setAttribute("aria-pressed", String(!stored));
      el("stored").setAttribute("aria-pressed", String(stored));
      const batch = stored
        ? await tool("list_reference_uploads", { offset })
        : await tool("list_tasks", { completed_images: true, limit: 8, offset });
      if (!batch.items.length) box.append(node("p", "暂无可引用的图片。"));
      for (const r of batch.items) {
        if (stored) {
          if (safeLink(r.url))
            box.append(imageOption(r.url, r.created + " · " + bytes(r.size) + " · " + r.suffix));
          continue;
        }
        const row = node("div", null, "row asset");
        const label = r.model + " · " + r.task_id.slice(-6);
        const title = node("div", label);
        title.append(
          node(
            "small",
            new Date(r.created_at * 1000).toLocaleString("zh-CN", { timeZone: "Asia/Shanghai", hour12: false }),
          ),
        );
        row.append(
          title,
          button("选择图片", () =>
            run("正在读取作品…", async () => {
              const result = await tool("get_task", { task_id: r.task_id }, 60000);
              const images =
                result.operation === "image" && result.status === "succeeded"
                  ? (result.result_urls || []).filter(safeLink)
                  : [];
              row.replaceChildren(node("div", label));
              for (const [i, url] of images.entries()) row.append(imageOption(url, label + " · 图 " + (i + 1)));
              if (!images.length) row.append(node("small", "暂无可用图片，链接可能已过期。"));
            }),
          ),
        );
        box.append(row);
      }
      const pager = node("div", null, "row right");
      if (offset)
        pager.append(button("上一页", () => library(stored, Math.max(0, offset - (stored ? 12 : 8)))));
      if (batch.next_offset != null) pager.append(button("下一页", () => library(stored, batch.next_offset)));
      box.append(pager);
    });
  }
  function togglePanel(id, control, visible) {
    el(id).hidden = !visible;
    el(control).setAttribute("aria-expanded", String(visible));
  }
  el("past").onclick = () => {
    togglePanel("history", "past", el("history").hidden);
    if (!el("history").hidden) library(el("art").hidden);
  };
  el("art").onclick = () => library(false);
  el("stored").onclick = () => library(true);
  el("links").onclick = () => togglePanel("urls", "links", el("urls").hidden);
  el("pick").onclick = () => el("file").click();
  el("file").onchange = (e) => {
    addFiles(e.target.files);
    e.target.value = "";
  };
  el("upload").onclick = () => run("正在上传参考素材…", uploadFiles);
  for (const eventName of ["dragover", "drop"])
    window.addEventListener(eventName, (event) => {
      if (!Array.from(event.dataTransfer?.types || []).includes("Files") && !event.dataTransfer?.files?.length)
        return;
      event.preventDefault();
      if (el("create").hidden || el("editor").hidden || el("workspace").hidden || el("refs").hidden || busy)
        return;
      el("pick").classList.toggle("over", eventName === "dragover");
      if (eventName === "drop") addFiles(event.dataTransfer.files);
    });
  window.addEventListener("dragleave", (e) => {
    if (!e.relatedTarget) el("pick").classList.remove("over");
  });
  function reference(key, title, required = false) {
    const label = node("label", title + (required ? "（必填）" : ""));
    const area = node("textarea");
    area.name = key;
    area.setAttribute("aria-required", String(required));
    area.rows = 2;
    area.placeholder = "公开 HTTPS 地址，每行一个";
    label.append(area);
    el("urls").append(label);
  }
  const current = () => models.find((m) => m.id === el("model").value && m.modality === kind);
  function configure() {
    discardQuote();
    el("fields").replaceChildren();
    resetRefs();
    const model = current();
    const c = model.capabilities;
    resetExample();
    el("model").title = model.id;
    el("prompt").maxLength = Math.min(32000, c.maxPromptCharacters || 32000);
    el("inspireHint").textContent = "点击卡片填入" + {
      image: "画面描述",
      video: "镜头描述",
      text: c.translation ? "翻译原文" : "写作提示",
    }[kind];
    el("prompt").placeholder = {
      image: "描述你想要的画面，可以写下主体、场景、光线和风格…",
      video: "描述你想拍的画面，比如谁在做什么，镜头如何移动…",
      text: c.translation ? "输入需要翻译的原文，再选择目标语言…" : "写下你的想法，告诉我想要的内容、语气和篇幅…",
    }[kind];
    updateCounter();
    buildFields(model, el("fields"));
    if (kind === "video") {
      if (c.image) reference("reference_image_urls", "参考图", c.imageRequired);
      if (c.video) reference("reference_video_urls", "参考视频");
      if (c.audio) reference("reference_audio_urls", "参考音频");
    } else if (kind === "image" && c.imageInput) reference("reference_image_urls", "参考图", c.imageInputRequired);
    configureRefs();
    el("hint").textContent = "查看报价不扣费，确认后才会生成";
  }
  function buildFields(model, container) {
    const c = model.capabilities, limits = model.request_limits || {}, kind = model.modality;
    const range = (lo, hi, unit) =>
      Array.from({ length: hi - lo + 1 }, (_, i) => [lo + i, lo + i + " " + unit]);
    if (kind === "video") {
      const times = range(
        Math.max(1, c.durationMin || 1, limits.minDurationSeconds || 1),
        Math.min(60, c.durationMax || 60, limits.maxDurationSeconds || 60),
        "秒",
      );
      if (c.smartDuration) times.push(["auto", "自动"]);
      selectField(container, "duration", "时长", times, 5);
      selectField(container,
        "resolution",
        "分辨率",
        (c.resolutions || []).filter(
          (x) =>
            ["480p", "720p", "1080p", "4k"].includes(x) &&
            (!limits.supportedResolutions || limits.supportedResolutions.includes(x)),
        ),
        "720p",
      );
      selectField(container,
        "ratio",
        "画面比例",
        ["16:9", "9:16", "1:1", "4:3", "3:4", "21:9", "adaptive"].filter(
          (x) => !c.ratios?.length || c.ratios.includes(x),
        ),
      );
      if (c.generateAudio)
        selectField(container, "generate_audio", "声音", [
          ["", "默认"],
          ["true", "有声"],
          ["false", "静音"],
        ]);
    } else if (kind === "image") {
      const sizes = c.sizes?.length ? c.sizes : ["1024x1024", "1536x1024", "1024x1536"];
      selectField(container, "size", "尺寸", [["", "模型默认"], ...sizes]);
      selectField(container, "n", "数量", range(1, Math.min(c.maxN || 1, limits.maxImagesPerRequest || 15, 15), "张"));
    } else if (c.translation) {
      selectField(container, "target_language", "目标语言", [
        ["zh", "中文"],
        ["en", "英语"],
        ["ja", "日语"],
        ["ko", "韩语"],
        ["fr", "法语"],
        ["es", "西班牙语"],
      ]);
    } else {
      const max = Math.min(c.maxOutputTokens || 8192, limits.maxOutputTokens || 8192, 8192);
      selectField(container,
        "max_tokens",
        "输出上限（Token）",
        [...[512, 1024, 2048, 4096].filter((n) => n < max), max],
        2048,
      );
    }
  }
  function assistantWorkspace() {
    const view = {
      page: all("[data-page]").find((b) => b.getAttribute("aria-pressed") === "true")?.dataset.page || "create",
      result_images: latestImages.length,
      task: latestTask,
    };
    if (!current() || el("editor").hidden) return view;
    view.model = current().id;
    view.parameters = {};
    for (const field of all("#fields select")) {
      if (!field.value) continue;
      view.parameters[field.name] = field.name === "generate_audio" ? field.value === "true"
        : ["duration", "n", "max_tokens"].includes(field.name) && field.value !== "auto"
          ? Number(field.value) : field.value;
    }
    view.prompt = el("includeDraft").checked ? [...el("prompt").value].slice(0, 4000).join("") : "";
    view.references = refs.map((item) => item.type);
    for (const type of Object.keys(types)) {
      const count = refInput(type)?.value.split(/\s+/).filter(Boolean).length || 0;
      for (let i = 0; i < count && view.references.length < 50; i++) view.references.push(type);
    }
    return view;
  }

  async function applySuggestion(edit) {
    if (busy) throw new Error("工作台正在处理请求，请稍后操作。");
    if (edit.page === "tasks" || edit.page === "billing") {
      if (!has(edit.page === "tasks" ? "list_tasks" : "get_usage")) throw new Error("当前连接未授权此功能。");
      document.querySelector('[data-page="' + edit.page + '"]').click();
      return;
    }
    const target = edit.model ? models.find((m) => m.id === edit.model) : current();
    if (!target) throw new Error("请先选择一个可用模型。");
    const switching = target !== current();
    if (switching && (refs.length || all("#urls textarea").some((x) => x.value.trim())))
      throw new Error("切换模型会清空现有素材，请先手动核对并移除素材。");
    if (edit.reference && !latestImages[edit.reference - 1])
      throw new Error("没有这张作品，请从历史素材中选择。");
    if (edit.prompt && edit.prompt.length > Math.min(32000, target.capabilities.maxPromptCharacters || 32000))
      throw new Error("描述超出当前模型的长度限制。");
    // Build the target's real controls off-screen first. Invalid proposals must not partially edit the draft.
    const fields = document.createElement("div");
    buildFields(target, fields);
    for (const [name, value] of Object.entries(edit.parameters || {})) {
      const control = [...fields.querySelectorAll("select")].find((s) => s.name === name);
      if (!control || ![...control.options].some((o) => o.value === String(value)))
        throw new Error("建议包含不兼容参数，请手动选择。");
      control.value = String(value);
    }
    const url = latestImages[edit.reference - 1];
    if (url && !(target.modality === "image" ? target.capabilities.imageInput
                                             : target.modality === "video" && target.capabilities.image))
      throw new Error("此模型无法引用该图片。");
    const added = url && !refs.some((x) => x.url === url)
      ? [{ type: "image", label: "作品 " + edit.reference, url }] : [];
    const nextN = edit.parameters?.n ?? (!switching && el("fields").querySelector("[name=n]")?.value || 1);
    validateRefs([...refs, ...added], target, Number(nextN));
    switchPage("create");
    if (switching) {
      if (target.modality !== kind) selectKind(target.modality);
      el("model").value = target.id;
      configure();
    }
    for (const field of all("#fields select")) {
      const value = edit.parameters?.[field.name];
      if (value != null) field.value = String(value);
    }
    if (edit.prompt) {
      el("prompt").value = edit.prompt;
      resetExample();
      updateCounter();
    }
    if (added.length) {
      refs.push(...added);
      drawRefs();
    }
    discardQuote();
    if (edit.quote) await run("正在核对价格…", quote);
  }

  function parameters() {
    const prompt = el("prompt").value.trim();
    if (!prompt || prompt.length > el("prompt").maxLength) throw new Error("请填写创作描述并核对长度。");
    const args = { model: current().id };
    if (kind === "text") args.messages = [{ role: "user", content: prompt }];
    else args.prompt = prompt;
    for (const field of all("#fields select")) {
      if (!field.options.length) throw new Error("该型号没有兼容参数，请切换模型。");
      const v = field.value;
      if (v)
        args[field.name] =
          field.name === "generate_audio"
            ? v === "true"
            : /^\d+$/.test(v) && field.name !== "size"
              ? Number(v)
              : v;
    }
    if (refs.some((x) => x.file)) throw new Error("请先上传并引用文件，或移除待上传文件。");
    validateRefs();
    for (const input of all("#urls textarea")) {
      const urls = [
        ...refs.filter((x) => refName(x.type) === input.name).map((x) => x.url),
        ...input.value.split(/\s+/).filter(Boolean),
      ];
      if (input.getAttribute("aria-required") === "true" && !urls.length)
        throw new Error("该模型需要参考素材。");
      if (urls.some((url) => !safeLink(url))) throw new Error("请输入有效的公开 HTTPS 素材地址。");
      if (urls.length) args[input.name] = urls;
    }
    if (
      args.reference_audio_urls &&
      !args.reference_image_urls &&
      !args.reference_video_urls &&
      !current().capabilities.audioOnly
    )
      throw new Error("当前模型使用参考音频时，还需添加图片或视频。");
    return args;
  }
  const metric = {
    image: "张",
    video_second: "视频秒",
    input_token: "输入 Token",
    output_token: "输出 Token",
    input_tokens: "输入 Token",
    output_tokens: "输出 Token",
    cached_input_token: "缓存 Token",
    token: "Token",
  };
  async function quote() {
    discardQuote();
    const args = parameters(),
      name = current().generation_tool;
    const started = Date.now();
    const q = await tool(name, args);
    if (q.status !== "awaiting_confirmation" || q.model !== args.model || !q.quote_id || !(q.expires_in > 0))
      throw new Error("报价不完整，请刷新连接。");
    const expire = started + q.expires_in * 1000;
    const target = el("quoteInfo");
    const estimate = node("p", null, "estimate");
    estimate.append(
      node("span", q.model),
      node("b", q.estimated_cost_yuan == null ? "按实际用量计费" : "预估 " + amount(q.estimated_cost_yuan)),
    );
    target.append(estimate);
    if (q.reservation_yuan != null) target.append(node("p", "钱包预占 " + amount(q.reservation_yuan)));
    if (q.prices?.length)
      table(
        target,
        ["计价项", "单位", "单价"],
        q.prices.map((p) => [
          (metric[p.metric] || p.metric) + (p.dimension ? " · " + p.dimension : ""),
          p.unit_size,
          amount(p.effective_price_yuan),
        ]),
      );
    else if (q.estimated_cost_yuan == null) target.append(node("p", "暂无可展示的费率，缺价不代表免费。"));
    target.append(
      node("small", "有效至 " + new Date(expire).toLocaleTimeString("zh-CN") + " · 最终金额以账单为准"),
    );
    pending = { name, args, id: q.quote_id, expire };
    el("quote").hidden = true;
    el("confirmBox").hidden = false;
    el("confirmBox").scrollIntoView?.({ block: "nearest" });
  }
  async function submit() {
    const q = pending;
    discardQuote();
    if (!q || Date.now() >= q.expire || JSON.stringify(parameters()) !== JSON.stringify(q.args))
      throw new Error("报价已过期或参数已修改，请重新询价。");
    el("generated").replaceChildren();
    try {
      const result = await tool(q.name, { ...q.args, confirm_quote: q.id }, 300000);
      showResult(el("generated"), result);
    } catch (e) {
      if (e.task) showResult(el("generated"), { task_id: e.task, status: "待核对" });
      throw new Error(e.message + " 请先核对任务和用量，勿重复提交。");
    }
  }
  function safeLink(value) {
    try {
      const url = new URL(value);
      return url.protocol === "https:" && !url.username && !url.password;
    } catch {
      return false;
    }
  }
  function openLink(title, url) {
    if (!safeLink(url)) return node("small", "链接不可用");
    if (!capabilities.openLinks) return node("small", "宿主无法打开链接，请在星辰工作台查看。");
    return button(title, () =>
      run("正在打开…", async () => {
        const reply = await request("ui/open-link", { url });
        if (reply?.isError) throw new Error("宿主未打开链接，请在星辰工作台查看。");
      }),
    );
  }
  function showResult(target, result) {
    const panel = node("div", null, "panel");
    target.replaceChildren(panel);
    const active = ["running", "queued"].includes(result.status);
    const progress = active && result.progress_percent != null ? " · " + result.progress_percent + "%" : "";
    panel.append(
      node("strong", (result.model || "任务") + " · " + (states[result.status] || result.status) + progress),
    );
    if (result.content) panel.append(node("pre", result.content + (result.truncated ? "（内容已截断）" : "")));
    const cost = result.cost_yuan ?? result.billed_yuan;
    if (cost != null) panel.append(node("p", "本次费用 " + amount(cost)));
    const links = result.result_urls || result.images?.map((i) => i.url) || [];
    latestTask = result.task_id || null;
    lastStatus = "最近查看的结果 · " + (states[result.status] || "待核对") + "。";
    if (result.operation === "image" || result.images || result.task_id?.startsWith("img_"))
      latestImages = links.filter(safeLink);
    if (links.length) {
      panel.append(node("p", "供应商链接可能过期，请及时保存。"));
      const actions = node("div", null, "row");
      links.forEach((url, i) => actions.append(openLink("打开作品 " + (i + 1), url)));
      panel.append(actions);
    }
    if (!links.length && !result.content && result.status === "succeeded")
      panel.append(node("p", "暂无可用链接，请核对原任务。"));
    if (result.task_id && (active || result.status === "待核对")) {
      const controls = node("div", null, "row right");
      controls.append(button("查看进度", () => inspect(target, result.task_id)));
      if (result.task_id.startsWith("vid_") && has("cancel_task") && active) {
        controls.append(
          button("取消任务", () => {
            controls.replaceChildren(
              node("span", "确定取消这个视频任务？"),
              button("保留", () => showResult(target, result)),
              button("确认取消", () =>
                run("正在取消…", async () => {
                  controls.replaceChildren();
                  const reply = await tool("cancel_task", { task_id: result.task_id, confirm: true });
                  showResult(target, { ...reply, model: result.model });
                  if (target === el("taskResult")) await tasks(taskOffset, false);
                }),
              ),
            );
          }),
        );
      }
      panel.append(controls);
    }
    panel.scrollIntoView?.({ block: "nearest" });
  }
  function inspect(target, id) {
    return run("正在更新任务…", async () => {
      target.replaceChildren();
      const result = await tool("get_task", { task_id: id }, 60000);
      showResult(target, result);
      if (target === el("taskResult")) await tasks(taskOffset, false);
    });
  }
  async function tasks(offset, clear = true) {
    const box = el("taskRows");
    box.replaceChildren();
    if (clear) el("taskResult").replaceChildren();
    el("prev").hidden = el("next").hidden = true;
    if (!has("list_tasks"))
      return box.append(
        node(
          "p",
          account.generation.authorized ? "当前没有可查看的图片或视频任务。" : account.generation.next_action,
        ),
      );
    const result = await tool("list_tasks", { offset, limit: 8 });
    taskOffset = offset;
    table(
      box,
      ["模型 / 时间", "状态", "操作"],
      result.items.map((r) => {
        const title = node("div", r.model);
        title.append(
          node(
            "small",
            new Date(r.created_at * 1000).toLocaleString("zh-CN", {
              timeZone: "Asia/Shanghai",
              hour12: false,
            }) +
              " · " +
              r.task_id.slice(-6),
          ),
        );
        return [
          title,
          node("span", states[r.status] || r.status, "badge" +
            (r.status === "succeeded" ? " good" : r.status === "failed" ? " pending" : "")),
          button("查看", () => inspect(el("taskResult"), r.task_id)),
        ];
      }),
    );
    el("prev").hidden = !offset;
    el("next").hidden = result.next_offset == null;
  }
  const quantity = (r) =>
    [
      [r.tokens ?? r.totalTokens, " Token"],
      [r.images ?? r.generatedImages, " 张"],
      [r.videoSeconds, " 秒"],
      [r.audioSeconds, " 音频秒"],
      [r.characters ?? r.inputCharacters, " 字"],
    ]
      .filter(([value]) => value != null)
      .map(([v, u]) => number(v) + u)
      .join(" · ") || "—";

  const number = (v) => (v == null ? "—" : v.toLocaleString("zh-CN", { maximumFractionDigits: 6 }));
  function resetReport(message = "") {
    el("summary").replaceChildren();
    el("billRows").replaceChildren();
    el("billHelp").textContent = message;
    el("breakdown").hidden = true;
  }
  function card(title, value, caption, style = "") {
    const card = node("div");
    card.append(node("small", title), node("strong", value, style), node("small", caption));
    return card;
  }
  function showReport(data) {
    resetReport();
    el("breakdown").hidden = false;
    const summary = el("summary");
    const date = node("div", null, "row range");
    date.append(
      node(
        "small",
        data.start_date === data.end_date ? data.start_date : data.start_date + " 至 " + data.end_date,
      ),
      node(
        "span",
        billStates[data.billing_status] || "待核对",
        "badge " +
          (data.billing_status === "partial" ? "pending" : data.billing_status === "confirmed" ? "good" : ""),
      ),
    );
    const stats = node("div", null, "billSummary");
    const rate = data.request_count
      ? ((data.succeeded * 100) / data.request_count).toFixed(1).replace(/\.0$/, "") + "%"
      : "—";
    stats.append(
      card(
        data.billing_status === "estimated" ? "预估费用" : "账单金额",
        amount(data.total_cost_yuan),
        "人民币 · CNY",
        "money",
      ),
      card("调用次数", number(data.request_count), "成功 " + number(data.succeeded) + " 次"),
      card("成功率", rate, "成功 / 调用"),
      card("失败次数", number(data.failed), "待核对 " + number(data.unknown) + " 次"),
    );
    summary.append(date, stats);
    const detail = data.group_by === "detail";
    if (detail) showDetails(data);
    else showGroups(data);
    const truncated = data.records_truncated || data.truncated || data.billing.some((b) => b.truncated);
    const hint = [
      truncated ? "仅展示部分记录，完整明细请按月导出。" : "",
      detail && account.account_type === "enterprise" ? "企业费用请按模型或按日查看。" : "",
      "调用时间与账期可能不同。— 表示未返回或不可见，缺失费用不代表免费。",
      has("export_bill")
        ? el("period").value === "month"
          ? "导出包含整月全部模型，需本人登录确认。"
          : "切换到「整月」可导出 CSV。"
        : "",
    ];
    el("billHelp").textContent = hint.join("");
  }
  function billTable(headers, rows) {
    const box = el("billRows");
    if (!rows.length) return box.append(node("div", "该时段暂无可见记录，试试其他日期或模型。", "empty"));
    let offset = 0;
    function render() {
      box.replaceChildren();
      table(box, headers, rows.slice(offset, offset + 8));
      const footer = node("div", null, "row billHeading");
      footer.append(node("small", "共 " + rows.length + " 条"));
      if (rows.length > 8) {
        const actions = node("div", null, "row");
        const prev = button("上一页", () => {
          offset -= 8;
          render();
        });
        const next = button("下一页", () => {
          offset += 8;
          render();
        });
        prev.disabled = offset === 0;
        next.disabled = offset + 8 >= rows.length;
        actions.append(prev, node("small", offset / 8 + 1 + " / " + Math.ceil(rows.length / 8)), next);
        footer.append(actions);
      }
      box.append(footer);
    }
    render();
  }
  function showDetails(data) {
    const records = data.records || [];
    const paid = account.account_type === "personal" || records.some((r) => r.billedYuan != null);
    billTable(
      ["模型 / 调用时间", "状态", "用量", ...(paid ? ["已扣费用"] : [])],
      records.map((r) => {
        const title = node("div", r.model);
        title.append(node("small", r.createdAt));
        if (r.requestId || r.taskId) {
          const info = node("details");
          info.append(node("summary", "查看编号"));
          if (r.requestId) info.append(node("small", "请求 " + r.requestId));
          if (r.taskId) info.append(node("small", "任务 " + r.taskId));
          title.append(info);
        }
        const status = node(
          "span",
          states[r.status] || "待核对",
          "badge " + (r.status === "succeeded" ? "good" : "pending"),
        );
        return [
          title,
          status,
          quantity(r.usage),
          ...(paid ? [r.billedYuan == null ? "—" : amount(r.billedYuan)] : []),
        ];
      }),
    );
  }
  // Statement groups may span months. Keep micro-yuan exact and never total missing prices.
  function groupAmount(groups, incomplete) {
    if (!groups.length) return "—";
    if (incomplete || groups.some((g) => g.pending || g.amountYuan == null))
      return node("span", "待核对", "pending");
    let sum = 0n;
    for (const g of groups) {
      const match = /^(-?)(\d+)(?:\.(\d{1,6}))?$/.exec(g.amountYuan);
      if (!match) return "待核对";
      sum += BigInt(match[1] + match[2] + (match[3] || "").padEnd(6, "0"));
    }
    const raw = (sum < 0n ? -sum : sum).toString().padStart(7, "0");
    return amount((sum < 0n ? "-" : "") + raw.slice(0, -6) + "." + raw.slice(-6));
  }
  function showGroups(data) {
    const daily = data.group_by === "day";
    const rows = new Map();
    function entry(key) {
      if (!rows.has(key)) rows.set(key, { key, groups: [] });
      return rows.get(key);
    }
    if (daily) {
      for (const [index, bucket] of (data.series || []).entries()) {
        const key = new Date(Date.parse(data.start_date) + index * data.interval_hours * 3600000)
          .toISOString()
          .slice(0, 10);
        if (!bucket.requests) continue;
        const row = entry(key);
        row.usage ??= {};
        for (const [field, value] of Object.entries(bucket))
          if (typeof value === "number") row.usage[field] = (row.usage[field] ?? 0) + value;
      }
    } else for (const model of data.models || []) entry(model.model).usage = model;
    for (const bill of data.billing) {
      for (const group of bill.groups || []) entry(daily ? group.day : group.model).groups.push(group);
      if (data.group_by === "key")
        entry(bill.month).groups.push({
          amountYuan: bill.totalYuan,
          pending: bill.pending,
          records: bill.count,
        });
    }
    const list = [...rows.values()];
    const max = Math.max(1, ...list.map((r) => r.usage?.requests || 0));
    list.sort((a, b) =>
      daily ? b.key.localeCompare(a.key) : (b.usage?.requests || 0) - (a.usage?.requests || 0),
    );
    const incomplete =
      data.billing.some((b) => b.truncated) ||
      (data.billing_status === "partial" &&
        (!data.billing.some((b) => b.pending) || data.start_date.slice(0, 7) !== data.end_date.slice(0, 7)));
    if (data.group_by === "key")
      return billTable(
        ["账期", "计费记录", "金额"],
        list.map((r) => [r.key, r.groups[0].records, groupAmount(r.groups, incomplete)]),
      );
    billTable(
      [daily ? "日期" : "模型", "成功 / 调用", "实际用量", "计费记录", "金额"],
      list.map(({ key, usage, groups }) => {
        const count = node("div", usage ? number(usage.calls) + " / " + number(usage.requests) : "—");
        if (usage?.requests) {
          const track = node("div", null, "track");
          const bar = node("div");
          bar.style.width = (100 * usage.requests) / max + "%";
          track.append(bar);
          count.append(track);
        }
        const title = node("div", key);
        if (!daily) {
          const model = models.find((m) => m.id === key);
          if (model?.display_name && model.display_name !== key) {
            title.textContent = model.display_name;
            title.append(node("small", key));
          }
        }
        return [
          title,
          count,
          usage ? quantity(usage) : "—",
          groups.length ? number(groups.reduce((sum, g) => sum + g.records, 0)) : "—",
          groupAmount(groups, incomplete),
        ];
      }),
    );
  }
  for (const panel of all("[data-select]")) {
    const field = el(panel.dataset.select);
    for (const option of field.options) {
      const choice = button(option.text, () => {
        if (field.value === option.value) return;
        field.value = option.value;
        field.dispatchEvent(new Event("change"));
      });
      choice.value = option.value;
      panel.append(choice);
    }
  }
  function updateBillingControls() {
    const allowed = has("get_usage");
    const monthly = el("period").value === "month";
    el("monthBox").hidden = !monthly;
    el("exportBox").hidden = !(monthly && has("export_bill"));
    el("download").replaceChildren();
    for (const panel of all("[data-select]"))
      for (const choice of panel.children) {
        choice.setAttribute("aria-pressed", String(choice.value === el(panel.dataset.select).value));
        choice.disabled = !allowed;
      }
    el("query").disabled = el("month").disabled = !allowed;
    el("group").disabled = el("filter").disabled = !allowed;
    if (!allowed) resetReport("当前连接未授权查询用量，请在星辰工作台核对授权。");
  }
  function updateFilter(data, selected) {
    const names = new Set([
      ...models.map((m) => m.id),
      ...(data.models || []).map((m) => m.model),
      ...(data.records || []).map((m) => m.model),
      ...[...el("filter").options].map((o) => o.value),
      selected,
    ]);
    options(el("filter"), [["", "全部模型"], ...[...names].filter(Boolean).sort()], selected);
  }
  function applyInitialReport() {
    const params = initialInput || {};
    const period = params.period || "7d";
    const monthly = /^\d{4}-\d{2}$/.test(period);
    el("period").value = monthly ? "month" : period;
    if (monthly) el("month").value = period;
    el("group").value = initialReport.group_by === "key" ? "" : initialReport.group_by;
    updateFilter(initialReport, params.model);
    updateBillingControls();
    showReport(initialReport);
  }
  function month() {
    const m = el("month").value;
    if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(m) || m > day.slice(0, 7)) throw new Error("请选择有效账期。");
    return m;
  }
  async function query() {
    const period = el("period").value;
    const model = el("filter").value;
    resetReport();
    const result = await tool("get_usage", {
      period: period === "month" ? month() : period,
      group_by: el("group").value || "key",
      limit: 100,
      ...(model ? { model } : {}),
    });
    if (!reportTouched && initialReport) return applyInitialReport();
    updateFilter(result, model);
    showReport(result);
  }
  async function exportBill() {
    el("download").replaceChildren();
    const result = await tool("export_bill", { month: month() });
    const link = result.download;
    if (!safeLink(link.url) || new URL(link.url).origin !== new URL(account.workspace_url).origin)
      throw new Error("账单下载地址无效。");
    el("download").append(
      openLink("登录并下载 " + link.file_name, link.url),
      node("p", "仅可使用一次，有效至 " + new Date(link.expires_at).toLocaleString("zh-CN")),
    );
  }

  el("month").value = el("month").max = day.slice(0, 7);
  for (const tab of all("[data-page]"))
    tab.onclick = () =>
      run("正在加载…", async () => {
        const page = tab.dataset.page;
        switchPage(page);
        if (page === "tasks") await tasks(0);
        if (page === "billing" && has("get_usage")) {
          reportTouched = true;
          await query();
        }
      });
  for (const b of all("[data-kind]"))
    b.onclick = () => {
      if (kind !== b.dataset.kind) selectKind(b.dataset.kind);
    };
  el("model").onchange = configure;
  el("editor").oninput = discardQuote;
  el("editor").onchange = discardQuote;
  el("edit").onclick = discardQuote;
  el("quote").onclick = () => run("正在核对价格…", quote);
  el("submit").onclick = () => run("已提交，请等待结果，勿重复生成。", submit);
  el("prev").onclick = () => run("正在加载任务…", () => tasks(Math.max(0, taskOffset - 8)));
  el("next").onclick = () => run("正在加载任务…", () => tasks(taskOffset + 8));
  el("refreshTasks").onclick = () => run("正在更新任务…", () => tasks(0));
  for (const field of all("#billing select, #billing input"))
    field.onchange = () => {
      reportTouched = true;
      updateBillingControls();
      if (has("get_usage")) run("正在查询用量…", query);
    };
  el("query").onclick = () => {
    reportTouched = true;
    run("正在查询用量…", query);
  };
  el("export").onclick = () => run("正在准备账单…", exportBill);
  el("reload").onclick = () => {
    initialReport = initialInput = null;
    reportTouched = true;
    options(el("filter"), [["", "全部模型"]]);
    run("正在刷新权限…", load);
  };
  run("正在连接星辰…", load);
})();
