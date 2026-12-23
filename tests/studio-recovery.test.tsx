import { webcrypto } from "node:crypto";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "../user-portal/src/App";
import type { AssetPromptValue } from "../user-portal/src/AssetPromptEditor";
import { attemptKey, PendingRequests } from "../user-portal/src/pending-requests";
import { PENDING_PREFIX } from "../user-portal/src/tab-access";

vi.mock("../user-portal/src/AssetPromptEditor", () => ({
  default: ({ initialText, onChange }: { initialText?: string; onChange: (value: AssetPromptValue) => void }) => (
    <textarea aria-label="视频提示词" defaultValue={initialText}
      onChange={event => onChange({ text: event.target.value, serialized: "", mentionedAssetIds: [] })} />
  ),
}));

const secret = "vap_live_offline_refresh_fixture";
const prompt = "海边的纸风车";
const identifier = "artist_test_refresh";
const videoPath = "/api/v3/contents/generations/tasks";
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const set = (input: HTMLElement, value: string) => fireEvent.change(input, { target: { value } });
const video = (id: string) => Response.json({ id, status: "succeeded" });
const playable = () => Response.json({ id: "vid_source", status: "succeeded", video_url: "https://sample.invalid/out.mp4" });
const lost = () => new Response("interrupted", { status: 504 });
const writes: { path: string; key: string | null; body: string }[] = [];
const replies: (() => Response | Promise<Response>)[] = [];
const options = { requireId: false, keyId: "original", models: [] as unknown[] };

beforeEach(async () => {
  // jsdom lacks IndexedDB. Supply just the existing device key lookup and
  // exercise the real AES-GCM, serialization, authentication and UI paths.
  const key = await webcrypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
  vi.stubGlobal("crypto", webcrypto);
  vi.stubGlobal("indexedDB", {
    open() {
      const request = { onsuccess: () => {}, result: {
        close() {},
        transaction() {
          const tx = { oncomplete: () => {}, objectStore: () => ({ get: () => ({ result: key }) }) };
          queueMicrotask(() => tx.oncomplete());
          return tx;
        },
      } };
      queueMicrotask(() => request.onsuccess());
      return request;
    },
  });
  vi.stubGlobal("scrollTo", vi.fn());
  options.requireId = false;
  options.keyId = "original";
  options.models = [];
  writes.length = replies.length = 0;
  vi.stubGlobal("fetch", vi.fn(async (url: string, init: RequestInit) => {
    const path = new URL(url, window.location.origin).pathname;
    const headers = new Headers(init.headers);
    if (headers.get("Authorization") !== "Bearer " + secret) throw new Error("Unexpected credential");
    if (path === "/api/auth/me") return Response.json({
      authenticated: true, videoAccess: true, apiKeyId: options.keyId, arkVideoSafetyRequired: options.requireId,
    });
    if (path === "/v1/models") return Response.json({ data: [...options.models, { id: "example_video", modality: "video", capabilities: { supportsUserIdentifier: true } }] });
    if (path === "/v1/pricing") return Response.json({ data: [] });
    if (path === videoPath + "/vid_source" && init.method !== "POST") return playable();
    if (init.method !== "POST") throw new Error("Unexpected read");
    writes.push({ path, key: headers.get("Idempotency-Key"), body: String(init.body) });
    return replies.shift()?.() ?? lost();
  }));
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
  sessionStorage.clear();
  localStorage.clear();
});

async function open(remember = true) {
  const user = userEvent.setup();
  const tree = render(<App />);
  set(screen.getByPlaceholderText("vap_live_..."), secret);
  if (!remember) await user.click(screen.getByRole("checkbox"));
  await user.click(button("登录"));
  const field = await screen.findByLabelText("视频提示词");
  set(field, prompt);
  return { user, tree };
}

it("刷新正在提交的视频只回填参数，补回原脱敏 ID 后才允许手动沿用原键", async () => {
  options.requireId = true;
  let finish!: (response: Response) => void;
  replies.push(() => new Promise(resolve => { finish = resolve; }), () => video("vid_ack"));
  const { user, tree } = await open();
  set(screen.getByLabelText("抽卡师脱敏 ID"), identifier);
  await user.click(button("生成视频"));
  await waitFor(() => expect(writes).toHaveLength(1));
  expect(writes[0].key).toBeTruthy();
  expect(sessionStorage.getItem(PENDING_PREFIX + "create")).toBeTruthy();
  for (const storage of [sessionStorage, localStorage]) {
    for (let i = 0; i < storage.length; i++) {
      const raw = storage.key(i)! + storage.getItem(storage.key(i)!);
      for (const privateText of [secret, identifier, prompt, writes[0].key!]) expect(raw).not.toContain(privateText);
    }
  }
  tree.unmount();
  render(<App />);
  expect(await screen.findByLabelText("视频提示词")).toHaveValue(prompt);
  const field = screen.getByLabelText("抽卡师脱敏 ID");
  expect(field).toHaveValue("");
  expect(writes).toHaveLength(1);
  await act(async () => finish(video("vid_late")));
  set(field, "another_artist");
  await user.click(button("生成视频"));
  expect(await screen.findByRole("alert")).toHaveTextContent("不一致");
  expect(writes).toHaveLength(1);
  set(field, identifier);
  await user.click(button("生成视频"));
  await screen.findByText(/1 个视频任务已加入/);
  expect(writes).toEqual([writes[0], writes[0]]);
  expect(sessionStorage.getItem(PENDING_PREFIX + "create")).toBeNull();
  expect(screen.queryByText("放弃恢复")).toBeNull();
});

it("批量中断后刷新恢复剩余条数和画面比例，首条跳过，最后一条使用独立键", async () => {
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
  try {
    replies.push(() => video("vid_one"), lost, () => video("vid_two"), () => video("vid_three"));
    const { user, tree } = await open();
    await user.click(button(/720P.*1条/));
    await user.click(button("3"));
    await user.click(button("9:16"));
    await user.click(button("完成"));
    set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
    await user.click(button("生成视频"));
    await screen.findByRole("alert");
    tree.unmount();
    render(<App />);
    await screen.findByText(/还剩 2 条/);
    expect(button(/9:16.*2条/)).toBeEnabled();
    expect(screen.queryByText(/100% 生成中/)).toBeNull();
    expect(screen.getByText("暂时没有可预览的视频")).toBeVisible();
    expect(writes).toHaveLength(2);
    set(await screen.findByLabelText("视频提示词"), "修改后的描述");
    set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
    await user.click(button("生成视频"));
    expect(await screen.findByRole("alert")).toHaveTextContent("不一致");
    await user.click(button("还原参数"));
    expect(screen.getByLabelText("视频提示词")).toHaveValue(prompt);
    set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
    await user.click(button("生成视频"));
    await screen.findByText(/2 个视频任务已加入/);
    expect(writes).toHaveLength(4);
    expect(writes[2]).toEqual(writes[1]);
    expect(new Set(writes.map(write => write.key)).size).toBe(3);
    expect(sessionStorage.getItem(PENDING_PREFIX + "create")).toBeNull();
  } finally {
    Reflect.deleteProperty(HTMLDialogElement.prototype, "showModal");
    Reflect.deleteProperty(HTMLDialogElement.prototype, "close");
  }
});

it("从任务记录重新生成后刷新，仍能找到未确认的请求并复用重新生成的键", async () => {
  replies.push(playable, lost, () => video("vid_regenerated"));
  const { user, tree } = await open();
  set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
  await user.click(button("生成视频"));
  await screen.findByText(/1 个视频任务已加入/);
  await user.click(button("任务记录"));
  await user.click(await screen.findByRole("button", { name: "详情" }));
  await user.click(button("重新生成"));
  await screen.findByRole("alert");
  expect(writes).toHaveLength(2);
  expect(writes[1].key).not.toBe(writes[0].key);
  tree.unmount();
  render(<App />);
  await screen.findByRole("heading", { name: "任务记录" });
  await user.click(button("还原参数"));
  expect(await screen.findByLabelText("视频提示词")).toHaveValue(prompt);
  expect(writes).toHaveLength(2);
  set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
  await user.click(button("生成视频"));
  await screen.findByText(/1 个视频任务已加入/);
  expect(writes[2]).toEqual(writes[1]);
  expect(sessionStorage.getItem(PENDING_PREFIX + "create")).toBeNull();
});

it.each([
  { kind: "image", modality: "image", capabilities: { imageInput: true }, path: "/v1/images/generations" },
  { kind: "video", modality: "video", capabilities: { image: true }, path: videoPath },
  { kind: "asr", modality: "audio", capabilities: { transcriptions: true }, path: "/v1/audio/transcriptions" },
])("模型测试 $kind 刷新时不重发，原参数重试成功后清除记录", async ({ kind, modality, capabilities, path }) => {
  options.models = [{ id: "test-" + kind, modality, capabilities }];
  const url = "https://sample.invalid/input?private=temporary";
  replies.push(lost, () => kind === "image" ? Response.json({ data: [{ url: "https://sample.invalid/out" }] }) : video("task_1"));
  const { user, tree } = await open();
  await user.click(button("模型测试"));
  if (kind !== "asr") set(await screen.findByLabelText("测试提示词"), prompt);
  set(await screen.findByRole("textbox", { name: /URL/ }), url);
  if (kind === "video") set(screen.getByLabelText(/视频时长/), "8");
  set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
  await user.click(button("发送真实测试"));
  await screen.findByRole("alert");
  expect(writes[0].path).toBe(path);
  expect(sessionStorage.getItem(PENDING_PREFIX + kind)).not.toContain(url);
  tree.unmount();
  render(<App />);
  expect(await screen.findByDisplayValue(url)).toBeVisible();
  expect(writes).toHaveLength(1);
  set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
  await user.click(button("发送真实测试"));
  await waitFor(() => expect(sessionStorage.getItem(PENDING_PREFIX + kind)).toBeNull());
  expect(writes).toEqual([writes[0], writes[0]]);
  expect(writes[0].key).toBeTruthy();
});

it("刷新时模型的能力发生变更，不把待恢复的录音识别请求发到其他接口", async () => {
  const id = "audio";
  options.models = [{ id, modality: "audio", capabilities: { transcriptions: true } }];
  const { user, tree } = await open();
  await user.click(button("模型测试"));
  set(await screen.findByRole("textbox", { name: /URL/ }), "https://sample.invalid/source.mp3");
  set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
  await user.click(button("发送真实测试"));
  await screen.findByRole("alert");
  tree.unmount();
  options.models = [{ id, modality: "audio", capabilities: { speech: true } }];
  render(<App />);
  await screen.findByText(/原模型的调用方式已变更/);
  expect(screen.queryByRole("button", { name: "发送真实测试" })).toBeNull();
  expect(sessionStorage.getItem(PENDING_PREFIX + "asr")).toBeTruthy();
  expect(writes).toHaveLength(1);
});

it("明确放弃、新对话和断开连接均清除记录，失败重试不会跨越这些边界", async () => {
  const { user, tree } = await open();
  set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
  await user.click(button("生成视频"));
  await screen.findByRole("alert");
  tree.unmount();
  render(<App />);
  await screen.findByText("放弃恢复");
  vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValueOnce(true);
  await user.click(button("放弃恢复"));
  expect(sessionStorage.getItem(PENDING_PREFIX + "create")).toBeTruthy();
  await user.click(button("放弃恢复"));
  expect(sessionStorage.getItem(PENDING_PREFIX + "create")).toBeNull();
  set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
  await user.click(button("生成视频"));
  await screen.findByRole("alert");
  await user.click(button("新对话"));
  expect(sessionStorage.getItem(PENDING_PREFIX + "create")).toBeNull();
  set(screen.getByLabelText("视频提示词"), prompt);
  set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
  await user.click(button("生成视频"));
  await screen.findByRole("alert");
  await user.click(button("退出创作空间"));
  expect(sessionStorage.getItem(PENDING_PREFIX + "create")).toBeNull();
  expect(new Set(writes.map(write => write.key)).size).toBe(3);
});

it("未勾选保持连接时只在内存中匹配重试", async () => {
  const { user, tree } = await open(false);
  set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
  await user.click(button("生成视频"));
  await screen.findByRole("alert");
  set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
  await user.click(button("生成视频"));
  await waitFor(() => expect(writes).toHaveLength(2));
  expect(writes[1]).toEqual(writes[0]);
  expect(sessionStorage.getItem(PENDING_PREFIX + "create")).toBeNull();
  tree.unmount();
  render(<App />);
  expect(screen.getByPlaceholderText("vap_live_...")).toBeVisible();
});

it("刷新后重新验证的业务 Key ID 发生变化，不能回填上一把 Key 的参数", async () => {
  const { user, tree } = await open();
  set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
  await user.click(button("生成视频"));
  await screen.findByRole("alert");
  tree.unmount();
  options.keyId = "changed";
  render(<App />);
  expect(await screen.findByLabelText("视频提示词")).toHaveValue("");
  expect(screen.queryByText("还原参数")).toBeNull();
  expect(screen.getByText(/无法恢复上次的请求/)).toBeVisible();
  expect(writes).toHaveLength(1);
});

it("计算请求摘要期间清空记录或退出，迟到的保存不会覆盖清理结果", async () => {
  const controller = new AbortController();
  const store = new PendingRequests({ scope: "workspace:user:key", signal: controller.signal });
  const draft = { kind: "image", model: "image", prompt } as const;
  const first = store.prepare(draft, prompt);
  store.clear("image");
  await expect(first).rejects.toMatchObject({ name: "AbortError" });
  const second = store.prepare(draft, prompt);
  controller.abort();
  await expect(second).rejects.toMatchObject({ name: "AbortError" });
  expect(store.snapshot().entries).toEqual({});
  expect(sessionStorage.getItem(PENDING_PREFIX + "image")).toBeNull();
});

it("图片请求遇到处理中和空结果时，连续刷新仍要复用原键并等待手动确认", async () => {
  options.models = [{ id: "image", modality: "image", capabilities: {} }];
  replies.push(
    () => Response.json({ error: { code: "idempotency_request_in_progress" } }, { status: 409 }),
    () => Response.json({ data: [{ b64_json: "" }] }),
    () => Response.json({ data: [{ url: "https://sample.invalid/out" }] }),
  );
  const { user, tree } = await open();
  await user.click(button("模型测试"));
  set(await screen.findByLabelText("测试提示词"), prompt);
  set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
  await user.click(button("发送真实测试"));
  await screen.findByRole("alert");
  tree.unmount();
  const retry = render(<App />);
  await screen.findByDisplayValue(prompt);
  expect(writes).toHaveLength(1);
  set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
  await user.click(button("发送真实测试"));
  expect(await screen.findByRole("alert")).toHaveTextContent("未收到完整结果");
  retry.unmount();
  render(<App />);
  await screen.findByDisplayValue(prompt);
  expect(writes).toHaveLength(2);
  set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
  await user.click(button("发送真实测试"));
  await screen.findByText("图片生成成功");
  expect(writes).toEqual([writes[0], writes[0], writes[0]]);
  expect(sessionStorage.getItem(PENDING_PREFIX + "image")).toBeNull();
});

it("存储写满后仍能读取和重试之前的请求", async () => {
  const { user, tree } = await open();
  set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
  await user.click(button("生成视频"));
  await screen.findByRole("alert");
  tree.unmount();
  vi.spyOn(sessionStorage, "setItem").mockImplementation(() => { throw new DOMException("full", "QuotaExceededError"); });
  render(<App />);
  expect(await screen.findByLabelText("视频提示词")).toHaveValue(prompt);
  set(await screen.findByLabelText("抽卡师脱敏 ID"), identifier);
  await user.click(button("生成视频"));
  await screen.findByRole("alert");
  expect(writes[1]).toEqual(writes[0]);
});

it("新请求写入失败时不留下旧记录，并在当前页面内保留新的键", async () => {
  const tab = { scope: "workspace:user:key", signal: new AbortController().signal };
  const memory = new PendingRequests(tab);
  const original = { kind: "asr", model: "audio", url: "https://sample.invalid/old" } as const;
  await memory.prepare(original, JSON.stringify(original));
  expect(sessionStorage.getItem(PENDING_PREFIX + "asr")).toBeTruthy();
  vi.spyOn(sessionStorage, "setItem").mockImplementation(() => { throw new DOMException("full", "QuotaExceededError"); });
  const draft = { kind: "asr", model: "audio", url: "https://sample.invalid/new" } as const;
  const input = JSON.stringify(draft);
  const first = await memory.prepare(draft, input);
  expect(memory.snapshot().warning).toContain("留在本页");
  expect(sessionStorage.getItem(PENDING_PREFIX + "asr")).toBeNull();
  expect(attemptKey(await memory.prepare(draft, input))).toBe(attemptKey(first));
});

it("缺少浏览器加密能力时使用内存，不会将原参数明文写入标签页", async () => {
  vi.stubGlobal("crypto", { getRandomValues: webcrypto.getRandomValues.bind(webcrypto) });
  const store = new PendingRequests({ scope: "workspace:user:key", signal: new AbortController().signal });
  const draft = { kind: "video", model: "video", prompt, needsIdentifier: true } as const;
  const input = JSON.stringify({ ...draft, safety_identifier: identifier });
  const ticket = await store.prepare(draft, input);
  expect(store.snapshot().warning).toContain("留在本页");
  expect(sessionStorage.length).toBe(0);
  expect(attemptKey(await store.prepare(draft, input))).toBe(attemptKey(ticket));
});

it("账号、业务 Key、操作隔离，篡改密文无法恢复", async () => {
  const tab = { scope: "workspace:user1:key1", signal: new AbortController().signal };
  const store = new PendingRequests(tab);
  const draft = { kind: "asr", model: "audio", url: "https://sample.invalid/input" } as const;
  const input = JSON.stringify(draft);
  const ticket = await store.prepare(draft, input);
  const saved = sessionStorage.getItem(PENDING_PREFIX + "asr")!;
  expect(saved).toBeTruthy();
  for (const scope of ["workspace:user1:key2", "workspace:user2:key1"]) {
    const other = new PendingRequests({ ...tab, scope });
    await other.restore();
    expect(other.snapshot().entries.asr).toBeUndefined();
  }
  sessionStorage.setItem(PENDING_PREFIX + "video", saved);
  const restored = new PendingRequests(tab);
  await restored.restore();
  expect(restored.snapshot().entries.video).toBeUndefined();
  expect(attemptKey(await restored.prepare(draft, input))).toBe(attemptKey(ticket));
  sessionStorage.setItem(PENDING_PREFIX + "asr", "{");
  const invalid = new PendingRequests(tab);
  await invalid.restore();
  expect(invalid.snapshot().entries).toEqual({});
  expect(invalid.snapshot().warning).toContain("先核对");
});
