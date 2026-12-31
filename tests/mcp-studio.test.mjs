import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { JSDOM } from "jsdom";
import { studioHTML, mockTools, preview } from "../tools/doubao-mcp/preview-studio.mjs";
import { homeHTML, homePreview, workbenchFiles } from "../tools/doubao-mcp/build-workbench.mjs";

function setup(
  t,
  {
    page = "create",
    handle = mockTools(),
    tools = true,
    caps,
    context = {},
    mode = "fullscreen",
    chat = "submitted",
  } = {},
) {
  const { window: host } = new JSDOM("<iframe></iframe>", {
    runScripts: "dangerously",
    url: "https://host.example.test/",
  });
  t.after(() => host.close());
  const frame = host.document.querySelector("iframe").contentWindow;
  const doc = frame.document;
  const calls = [];
  const send = (data) =>
    frame.dispatchEvent(
      new frame.MessageEvent("message", {
        data: { jsonrpc: "2.0", ...data },
        source: host,
        origin: host.origin,
      }),
    );
  host.postMessage = (msg, origin) => {
    const { method, id, params } = msg;
    if (method === "ui/initialize") {
      assert.equal(params.protocolVersion, "2026-01-26");
      assert.equal(params.appInfo.version, "1.2.0");
      if (page === "home") assert.deepEqual([...params.appCapabilities.availableDisplayModes], ["fullscreen"]);
      return send({
        id,
        result: {
          hostCapabilities: caps ?? (tools ? { serverTools: {}, openLinks: {} } : {}),
          hostContext: { theme: "dark", ...context },
        },
      });
    }
    assert.equal(origin, host.origin);
    if (method === "ui/request-display-mode" || method === "ui/message") {
      calls.push({ method, params });
      return send({
        id,
        result: method === "ui/message" ? { _meta: { "doubao/message": { status: chat } } } : { mode },
      });
    }
    if (method === "tools/call" || method === "doubao/callServerTool") {
      calls.push(params);
      const data = handle(params.name, params.arguments);
      if (data === null) return send({ id, error: { message: "refused" } });
      send({ id, result: { structuredContent: data, isError: !!data.code } });
    }
    if (method === "ui/open-link") {
      calls.push(params);
      send({ id, result: {} });
    }
  };
  doc.open();
  doc.write(page === "home" ? homeHTML() : studioHTML(page));
  doc.close();
  const q = (selector) => doc.querySelector(selector);
  async function wait() {
    for (let i = 0; i < 30 && q("#reload").disabled; i++) await new Promise((r) => setTimeout(r, 5));
    assert(!q("#reload").disabled, "stalled");
  }
  async function click(selector) {
    q(selector).click();
    await wait();
  }
  function set(selector, value) {
    const target = q(selector);
    target.value = value;
    target.dispatchEvent(new frame.Event("input", { bubbles: true }));
    target.dispatchEvent(new frame.Event("change", { bubbles: true }));
  }
  return { calls, q, wait, click, set, send };
}

test("takeover package references a real full-page home and keeps all mock data outside the bundle", () => {
  const files = workbenchFiles();
  assert.equal(JSON.parse(files["plugin.json"]).version, "1.2.0");
  const folder = "com.doubao/workbench/";
  const home = JSON.parse(files[folder + "manifest.json"]).reconfig.home;
  assert.equal(home.mode, "takeover");
  assert.equal(home.conversationOpenMode, "right-workspace");
  assert.equal(home.entrypoint.target.type, "html");
  assert.equal(files[folder + home.entrypoint.target.html.path], homeHTML());
  const artwork = homeHTML().match(/data:image\/avif;base64,([a-zA-Z0-9+/=]+)/);
  assert(artwork, "The gallery should work in the sandbox without access to external images");
  assert.deepEqual(
    Buffer.from(artwork[1], "base64"),
    readFileSync(new URL("../backend/app/mcp/studio/inspiration.avif", import.meta.url)),
  );
  assert(!/mockTools|demoChat|example\.invalid|vap_live_|fetch\(/.test(JSON.stringify(files)));
  assert.equal(JSON.parse(files["mcp.json"]).mcpServers.star.type, "streamable-http");
  const preview = new JSDOM(homePreview());
  assert.match(preview.window.document.querySelector("iframe").srcdoc, /示例对话/);
  preview.window.close();
});

test("gallery edits only the draft, can be undone and never reuses an existing quote", async (t) => {
  const { calls, q, wait, click, set } = setup(t);
  await wait();
  set("#prompt", "我的开场");
  await click("#quote");
  assert(!q("#confirmBox").hidden);
  const before = calls.length;
  await click("#gallery button");
  assert(q("#confirmBox").hidden);
  assert.match(q("#prompt").value, /^我的开场\n.*镜头/);
  assert(q("#counter").textContent.startsWith(q("#prompt").value.length + " / "));
  await click("#gallery button:nth-child(2)");
  assert.match(q("#prompt").value, /^我的开场\n.*汽水/);
  assert(!q("#prompt").value.includes("鲸"));
  await click("#undoExample");
  assert.equal(q("#prompt").value, "我的开场");
  assert(q("#undoExample").hidden);
  await click("#gallery button");
  set("#prompt", "我又改过的内容");
  assert(q("#undoExample").hidden);
  await click("#shuffle");
  await click("#gallery button");
  assert.match(q("#prompt").value, /^我又改过的内容\n.*雪山/);
  await click("#fold");
  assert(q("#gallery").hidden && q("#shuffle").hidden);
  assert.equal(q("#fold").getAttribute("aria-expanded"), "false");
  await click("#fold");
  assert(!q("#gallery").hidden && !q("#shuffle").hidden);
  assert.equal(calls.length, before);
});

test("examples match the active modality without uploading artwork or overwriting other drafts", async (t) => {
  const { calls, q, wait, click, set } = setup(t);
  await wait();
  set("#prompt", "视频草稿");
  await click('[data-kind="image"]');
  await click("#gallery button");
  const image = q("#prompt").value;
  assert.match(image, /座头鲸/);
  assert.doesNotMatch(image, /镜头/);
  await click('[data-kind="text"]');
  await click("#gallery button");
  assert.match(q("#prompt").value, /短篇/);
  set("#model", "翻译模型");
  set("#prompt", "");
  await click("#gallery button");
  assert.match(q("#prompt").value, /^Above the clouds/);
  await click('[data-kind="video"]');
  assert.equal(q("#prompt").value, "视频草稿");
  assert(q("#undoExample").hidden);
  await click('[data-kind="image"]');
  assert.equal(q("#prompt").value, image);
  assert.equal(calls.length, 2);
  await click("#quote");
  assert.equal(calls.at(-1).arguments.prompt, image);
  assert.equal(calls.at(-1).arguments.reference_image_urls, undefined);
});

test("model display names preserve the real ID and samples respect the prompt limit", async (t) => {
  const mock = mockTools();
  const { calls, q, wait, click, set } = setup(t, {
    handle: (name, args) => {
      const result = mock(name, args);
      if (name === "list_models") {
        const image = result.items.find((m) => m.modality === "image");
        image.id = "doubao-seedream-4.0";
        image.display_name = "Doubao Seedream 4.0";
        image.capabilities.maxPromptCharacters = 10;
      }
      return result;
    },
  });
  await wait();
  await click('[data-kind="image"]');
  assert.equal(q("#model").selectedOptions[0].textContent, "Doubao Seedream 4.0");
  assert.equal(q("#model").title, "doubao-seedream-4.0");
  set("#prompt", "保留");
  await click("#gallery button");
  assert.equal(q("#prompt").value, "保留");
  assert.equal(q("#counter").textContent, "2 / 10");
  assert.match(q("#notice").textContent, /超出字数上限/);
  assert.equal(calls.length, 2);
  await click("#quote");
  assert.equal(calls.at(-1).arguments.model, "doubao-seedream-4.0");
});

test("fullscreen request preserves the chosen content, including when the host refuses expansion", async (t) => {
  for (const mode of ["inline", "fullscreen"]) {
    const { calls, q, wait, click, set, send } = setup(t, {
      mode,
      context: { displayMode: "inline", availableDisplayModes: ["fullscreen", "inline"] },
    });
    await wait();
    set("#prompt", "原始内容");
    await click("#expand");
    assert.equal(calls.at(-1).method, "ui/request-display-mode");
    assert.equal(calls.at(-1).params.mode, "fullscreen");
    assert.equal(q("body").classList.contains("wide"), mode === "fullscreen");
    assert.equal(q("#expand").hidden, mode === "fullscreen");
    assert.equal(q("#prompt").value, "原始内容");
    send({ method: "ui/notifications/host-context-changed", params: { displayMode: "inline" } });
    assert(!q("#expand").hidden);
  }
});

const workbenchCaps = {
  message: { text: {} },
  experimental: { "doubao/workbench": { serverRouting: true }, "doubao/message": { version: 1 } },
};
test("workspace routes to star and sends only explicit text to the active session once", async (t) => {
  const { calls, q, wait, click, set } = setup(t, { page: "home", caps: workbenchCaps });
  await wait();
  assert(q("body").classList.contains("wide"));
  assert.equal(calls.length, 2);
  assert(calls.every((c) => c.server === "star"));
  set("#prompt", "私有创作草稿");
  await click("#assistant");
  set("#question", "继续上一个问题");
  await click("#collapse");
  await click("#assistant");
  assert.equal(q("#question").value, "继续上一个问题");
  assert.equal(calls.length, 2);
  q("#ask").click();
  await click("#ask");
  assert.equal(calls.length, 3);
  assert.deepEqual(JSON.parse(JSON.stringify(calls[2])), {
    method: "ui/message",
    params: {
      role: "user",
      content: [{ type: "text", text: "继续上一个问题" }],
      _meta: { "doubao/message": { target: "active", send: true } },
    },
  });
  assert(q("#drawer").hidden);
  assert.equal(q("#prompt").value, "私有创作草稿");
  await click('[data-page="billing"]');
  assert.equal(calls.at(-1).server, "star");
  assert.match(q("#summary").textContent, /5\.31/);
});

test("missing messaging capabilities and cancelled messages never auto-send", async (t) => {
  const standalone = setup(t, { page: "home" });
  await standalone.wait();
  await standalone.click("#assistant");
  assert(standalone.q("#askBox").hidden);
  assert.match(standalone.q("#assistantGuide").textContent, /输入框/);
  const { q, wait, click, set, calls } = setup(t, { page: "home", caps: workbenchCaps, chat: "cancelled" });
  await wait();
  await click("#assistant");
  set("#question", "不应重试");
  await click("#ask");
  assert.equal(q("#question").value, "不应重试");
  assert.match(q("#answerStatus").textContent, /取消/);
  assert.equal(calls.length, 3);
});

test("workbench entry points and offline preview use the real static app", () => {
  const read = (name) =>
    JSON.parse(readFileSync(new URL("../tools/doubao-workbench/" + name, import.meta.url), "utf8"));
  const manifest = read("com.doubao/workbench/manifest.json");
  const targets = manifest.reconfig["nav.rail"].items.map((row) => row.entrypoint.target.tool);
  assert.deepEqual(
    targets.map((t) => t.name),
    ["open_studio", "get_usage"],
  );
  for (const target of targets)
    assert.deepEqual(Object.keys(read("mcp.json").mcpServers[target.server]), ["type", "url"]);
  const dom = new JSDOM(preview());
  assert.equal(dom.window.document.querySelector("iframe").srcdoc, studioHTML());
  dom.window.close();
});

test("model selection, invalidation, exactly one confirmed submission, task progress and cancellation", async (t) => {
  const { calls, q, wait, click, set } = setup(t);
  await wait();
  assert.equal(q("#notice").textContent, "");
  assert.equal(q("#model").options.length, 2);
  set("#prompt", "海边");
  await click("#quote");
  assert(!q("#confirmBox").hidden);
  assert.equal(calls.at(-1).arguments.confirm_quote, undefined);
  set('[name="duration"]', "10");
  assert(q("#confirmBox").hidden);
  await click("#quote");
  const quoted = calls.at(-1).arguments;
  assert.equal(quoted.duration, 10);
  q("#submit").click();
  await click("#submit");
  assert.equal(calls.filter((c) => c.arguments?.confirm_quote).length, 1);
  assert.deepEqual({ ...calls.at(-1).arguments }, { ...quoted, confirm_quote: "demo" });
  await click('[data-page="tasks"]');
  assert.equal(q("#taskRows tbody").rows.length, 2);
  await click("#taskRows button");
  assert.match(q("#taskResult").textContent, /40%/);
  await click("#taskResult button:last-child");
  assert.match(q("#taskResult").textContent, /确认取消/);
  assert(!calls.some((c) => c.name === "cancel_task"));
  await click("#taskResult button:last-child");
  assert.equal(calls.filter((c) => c.name === "cancel_task").length, 1);
  assert.match(q("#taskRows").textContent, /已取消/);
});

test("input handling, model-only fields and no replay on ambiguous errors", async (t) => {
  const mock = mockTools();
  const { calls, q, wait, click, set } = setup(t, { handle: (n, a) => (a.confirm_quote ? null : mock(n, a)) });
  await wait();
  await click('[data-kind="image"]');
  set("#prompt", "海报");
  set('[name="reference_image_urls"]', "javascript:bad");
  await click("#quote");
  assert.equal(calls.at(-1).name, "list_models");
  set('[name="reference_image_urls"]', "https://example.test/ref.jpg");
  await click("#quote");
  assert.equal(calls.at(-1).arguments.n, 1);
  assert.equal(calls.at(-1).arguments.duration, undefined);
  await click('[data-kind="text"]');
  set("#model", "翻译模型");
  set("#prompt", "test");
  await click("#quote");
  assert.equal(calls.at(-1).arguments.target_language, "zh");
  assert.equal(calls.at(-1).arguments.max_tokens, undefined);
  await click("#submit");
  assert.match(q("#notice").textContent, /勿重复提交/);
  assert(q("#confirmBox").hidden);
  assert.equal(calls.filter((c) => c.arguments?.confirm_quote).length, 1);
});

test("monthly filters, scoped export and explicit open-link", async (t) => {
  const { calls, q, wait, click, set } = setup(t, { page: "billing" });
  await wait();
  assert.match(q("#report").textContent, /5\.31/);
  await click('[data-select="period"] [value="month"]');
  set("#month", "2026-01");
  await wait();
  set("#filter", "Seedream 4.0");
  await wait();
  await click('[data-select="group"] [value="detail"]');
  await click("#query");
  assert.deepEqual(
    { ...calls.at(-1).arguments },
    { period: "2026-01", model: "Seedream 4.0", limit: 100, group_by: "detail" },
  );
  assert.match(q("#report").textContent, /0\.30/);
  assert.equal(q("#report tbody").rows.length, 1);
  await click("#export");
  assert.deepEqual({ ...calls.at(-1).arguments }, { month: "2026-01" });
  await click("#download button");
  assert.equal(calls.at(-1).url, "https://example.invalid/workspace/#demo");
});

test("read-only, unavailable host and text-only result safety", async (t) => {
  const unavailable = setup(t, { tools: false });
  await unavailable.wait();
  assert.match(unavailable.q("#notice").textContent, /不支持/);
  const mock = mockTools();
  const { calls, q, wait, click } = setup(t, {
    handle: (n, a) => ({ ...mock(n, a), tools: [], generation: { authorized: false, next_action: "请授权" } }),
  });
  await wait();
  assert(q("#editor").hidden);
  assert(q("#inspiration").hidden && q("#counter").hidden);
  assert.equal(q("#reason").textContent, "请授权");
  await click('[data-page="billing"]');
  assert(q("#query").disabled && q("#exportBox").hidden);
  assert.equal(calls.length, 1);
});

test("empty pricing is never free, markup and untrusted result URLs stay inert", async (t) => {
  const mock = mockTools();
  const { q, wait, click, set } = setup(t, {
    handle: (n, a) =>
      a.confirm_quote
        ? { content: "<img src=x>", status: "succeeded", result_urls: ["javascript:foo"] }
        : mock(n, a),
  });
  await wait();
  await click('[data-kind="text"]');
  set("#prompt", "test");
  await click("#quote");
  assert.match(q("#quoteInfo").textContent, /按实际用量/);
  await click("#submit");
  assert.equal(q("img"), null);
  assert.equal(q("#generated button"), null);
  assert.match(q("#generated pre").textContent, /<img/);
});

test("an inline report uses the actual tool input and pending bills stay unknown", async (t) => {
  const { q, send, wait } = setup(t, { page: "billing" });
  await wait();
  const args = { period: "2026-01", model: "Seedance 2.0 Mini", group_by: "day" };
  const data = mockTools()("get_usage", args);
  data.billing_status = "partial";
  data.total_cost_yuan = null;
  data.billing[0].pending = 1;
  data.billing[0].groups[0].pending = 1;
  send({ method: "ui/notifications/tool-input", params: { arguments: args } });
  send({ method: "ui/notifications/tool-result", params: { structuredContent: data } });
  assert.equal(q("#month").value, args.period);
  assert.equal(q("#filter").value, args.model);
  assert.equal(q("#group").value, args.group_by);
  assert.equal(q("#report .money").textContent, "待核对");
  assert(!q("#report").textContent.includes("¥0.00"));
});

test("a second model page is loaded and the capability-specific selector is rebuilt", async (t) => {
  const mock = mockTools();
  const { q, calls, wait } = setup(t, {
    handle: (name, args) => {
      if (name !== "list_models") return mock(name, args);
      const page = mock(name, args);
      return args.offset ? { items: page.items.slice(1) } : { items: page.items.slice(0, 1), next_offset: 1 };
    },
  });
  await wait();
  assert.equal(q("#model").options.length, 2);
  assert.equal(calls.at(-1).arguments.offset, 1);
});

function pick(q, drop = false, type = "image/png", size = 150000) {
  const input = q("#file"),
    w = input.ownerDocument.defaultView;
  const files = [new w.File([new Uint8Array(size)], "sample.png", { type })];
  if (drop) {
    const event = new w.Event("drop", { bubbles: true, cancelable: true });
    Object.defineProperty(event, "dataTransfer", { value: { files, types: ["Files"] } });
    q("#pick").dispatchEvent(event);
    assert(event.defaultPrevented);
  } else {
    Object.defineProperty(input, "files", { value: files, configurable: true });
    input.dispatchEvent(new w.Event("change", { bubbles: true }));
  }
}

test("selection and drop require explicit upload, chunk, reuse, remove and invalidate the quote", async (t) => {
  const { q, calls, click, set, wait } = setup(t);
  await wait();
  set("#prompt", "海岸");
  await click("#quote");
  assert(!q("#confirmBox").hidden);
  pick(q);
  assert(q("#confirmBox").hidden);
  pick(q, true, "video/mp4", 20);
  assert.equal(q("#picked").childElementCount, 2);
  await click("#quote");
  assert.match(q("#notice").textContent, /请先上传/);
  assert(!calls.some((c) => c.name === "upload_reference"));
  await click("#upload");
  assert.equal(q("#notice").textContent, "");
  const uploads = calls.filter((c) => c.name === "upload_reference");
  assert.equal(uploads.length, 5);
  assert.equal(uploads[1].arguments.data.length, 196608);
  assert.equal(uploads[2].arguments.offset, 147456);
  assert(q("#transfer").hidden);
  await click("#quote");
  assert.equal(calls.at(-1).arguments.reference_image_urls.length, 1);
  assert.equal(calls.at(-1).arguments.reference_video_urls.length, 1);
  assert(!JSON.stringify(calls.at(-1)).includes("sample.png"));
  await click('#picked [aria-label^="移除"]');
  assert(q("#confirmBox").hidden);
  assert.equal(q("#picked").childElementCount, 1);
  await click("#reload");
  assert.equal(q("#picked").childElementCount, 0);
});

test("past uploads and completed generated images are selected without reuploading", async (t) => {
  const { q, calls, click, set, wait } = setup(t);
  await wait();
  set("#prompt", "夜景");
  await click("#past");
  assert.equal(calls.at(-1).arguments.completed_images, true);
  await click("#library button");
  assert.equal(calls.at(-1).name, "get_task");
  await click("#library .asset .asset:last-child button:last-child");
  await click("#past");
  await click("#stored");
  await click("#library .asset button:last-child");
  assert.equal(q("#picked").childElementCount, 2);
  await click("#quote");
  assert.deepEqual(
    [...calls.at(-1).arguments.reference_image_urls],
    ["https://example.invalid/still.jpg", "https://example.invalid/upload.jpg"],
  );
  assert(!calls.some((c) => c.name === "upload_reference"));
});

test("denied upload, unsupported format, broken chunks and lost final response never auto-submit", async (t) => {
  const mock = mockTools();
  let allowed = false,
    failFirst = true;
  const { q, wait, click, calls } = setup(t, {
    handle: (name, args) => {
      const result = mock(name, args);
      if (name === "get_account_status" && !allowed)
        result.tools = result.tools.filter((tool) => !tool.includes("upload"));
      if (name === "upload_reference" && args.data && (failFirst || args.offset)) return null;
      return result;
    },
  });
  await wait();
  assert(q("#pick").hidden);
  pick(q, true);
  assert.equal(q("#picked").childElementCount, 0);
  allowed = true;
  await click("#reload");
  pick(q, true, "application/pdf");
  assert.match(q("#notice").textContent, /格式/);
  pick(q, true);
  await click("#upload");
  assert(calls.at(-1).arguments.abort);
  failFirst = false;
  await click("#upload");
  assert.match(q("#notice").textContent, /避免重复上传/);
  assert.equal(calls.filter((c) => c.arguments?.offset === 147456).length, 1);
  assert(!calls.some((c) => c.name === "generate_video"));
});

test("monthly groups merge exact micro-yuan with visible usage, and daily view follows real buckets", async (t) => {
  const mock = mockTools();
  const { q, wait, click } = setup(t, {
    page: "billing",
    handle: (name, args) => {
      const result = mock(name, args);
      if (name === "get_usage" && args.group_by === "model") {
        result.billing.push({
          month: "2025-12",
          groups: [{ ...result.billing[0].groups[0], amountYuan: "0.000001" }],
        });
        result.total_cost_yuan = "5.310001";
      }
      return result;
    },
  });
  await wait();
  assert.equal(q("#report tbody").rows.length, 4);
  assert.match(q("#report tbody").textContent, /1\.200001/);
  assert.match(q("#report .money").textContent, /5\.310001/);
  await click('[data-select="group"] [value="day"]');
  assert.equal(q("#report tbody").rows.length, 4);
  await click('[data-select="period"] [value="today"]');
  assert.equal(q("#report tbody").rows.length, 1);
  assert.match(q("#report tbody").textContent, /9 \/ 9/);
  assert.match(q("#report tbody").textContent, /5\.31/);
  await click('[data-select="group"] [value="detail"]');
  assert.equal(q("#report tbody").rows.length, 8);
  await click("#billRows button:last-child");
  assert.equal(q("#report tbody").rows.length, 1);
  assert.equal(q("#report tbody td:last-child").dataset.label, "已扣费用");
});
