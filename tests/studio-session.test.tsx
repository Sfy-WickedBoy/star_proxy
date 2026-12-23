import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "../user-portal/src/App";
import type { AssetPromptValue } from "../user-portal/src/AssetPromptEditor";
import { connectTool, testRelayAudioGeneration, testRelaySpeech, testRelayTextStream, uploadAssetFile } from "../user-portal/src/api";

vi.mock("../user-portal/src/api", async importOriginal => ({
  ...await importOriginal<typeof import("../user-portal/src/api")>(), EMBEDDED: true,
}));
vi.mock("../user-portal/src/AssetPromptEditor", () => ({
  default: ({ onChange }: { onChange: (value: AssetPromptValue) => void }) =>
    <textarea aria-label="视频提示词" onChange={event => onChange({ text: event.target.value, serialized: "", mentionedAssetIds: [] })} />,
}));

const prefix = "/api/customer/studio";
const videoPath = prefix + "/api/v3/contents/generations/tasks";
const csrf = "unit-only-csrf";
const keyA = { id: "key-a", name: "分镜", keyPrefix: "prefix-a…", scope: "enterprise", project: "样片" };
const keyB = { id: "key-b", name: "个人创作", keyPrefix: "prefix-b…", scope: "personal", availableYuan: "5.00" };
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const controls = { keys: [keyA, keyB], account: "owner", listOwner: "", fail: 0, revoke: false };
const calls: { path: string; method: string; key: string | null }[] = [];

beforeEach(() => {
  window.history.replaceState(null, "", "/workspace/studio/tools/?view=create");
  document.cookie = "toc_csrf=hint; Path=/";
  controls.keys = [keyA, keyB];
  controls.account = "owner";
  controls.listOwner = "";
  controls.fail = 0;
  controls.revoke = false;
  calls.length = 0;
  vi.stubGlobal("scrollTo", vi.fn());
  vi.stubGlobal("fetch", vi.fn(async (path: string, init: RequestInit) => {
    const headers = new Headers(init.headers);
    const key = headers.get("X-Studio-Key-Id");
    calls.push({ path, key, method: init.method || "GET" });
    if (init.credentials !== "same-origin" || headers.has("Authorization") || init.cache !== "no-store")
      throw new Error("incorrect authentication");
    if (path === "/api/customer/auth/session") return Response.json({
      authenticated: true, csrfToken: csrf, account: { id: controls.account, username: "工作台用户" },
    });
    if (path === prefix + "/keys") return Response.json({ accountId: controls.listOwner || controls.account, keys: controls.keys });
    if (!key || headers.get("X-CSRF-Token") !== csrf) throw new Error("missing key ID or CSRF");
    if (controls.revoke) return Response.json({ error: { code: "studio_key_unavailable" } }, { status: 404 });
    if (path === prefix + "/api/auth/me") return controls.fail ?
      Response.json({}, { status: controls.fail }) : Response.json({ authenticated: true, apiKeyId: key, videoAccess: true });
    if (path === prefix + "/v1/models") return Response.json({ data: [{id:"example",modality:"video"}] });
    if (path === videoPath && init.method === "POST" && headers.has("Idempotency-Key"))
      return Response.json({ id: "job-a", status: "queued" });
    if (path === videoPath + "/job-a") return Response.json({
      id: "job-a", status: "succeeded", video_url: "https://example.invalid/example.mp4",
    });
    if (path === prefix + "/v1/chat/completions")
      return new Response('data: {"choices":[{"delta":{"content":"hello"}}]}\n\ndata: [DONE]\n\n');
    if (path === prefix + "/v1/audio/speech") return new Response("fixture");
    if (path.startsWith(prefix + "/")) return Response.json({ data: [] });
    throw new Error("unexpected path");
  }));
});

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  localStorage.clear();
  document.cookie = "toc_csrf=; Max-Age=0; Path=/";
  window.history.replaceState(null, "", "/");
});

async function start() {
  const user = userEvent.setup();
  const tree = render(<App />);
  await user.click(await screen.findByRole("button", { name: /分镜/ }));
  await screen.findByLabelText("视频提示词");
  return { user, tree };
}

it("登录工作台后选择业务 Key，跨四项工具、刷新和轮询只提交一次，切换 Key 隔离历史", async () => {
  const { user, tree } = await start();
  expect(screen.queryByPlaceholderText("vap_live_...")).toBeNull();
  expect(button(/切换业务 Key/)).toHaveTextContent("分镜");
  expect(screen.getByRole("link", { name: /返回工作台/ })).not.toHaveAttribute("target");
  fireEvent.change(screen.getByLabelText("视频提示词"), { target: { value: "山间的云" } });
  fireEvent.change(screen.getByLabelText("抽卡师脱敏 ID"), { target: { value: "test-user" } });
  await user.click(button("生成视频"));
  await screen.findByText("山间的云");
  await user.click(button("素材库"));
  await user.click(button("模型测试"));
  await user.click(button("视频生成"));
  tree.unmount();
  const again = render(<App />);
  await screen.findByText("山间的云");
  await user.click(button("任务记录"));
  await screen.findByRole("link", { name: "下载" });
  expect(calls.filter(call => call.method !== "GET")).toEqual([{ path: videoPath, method: "POST", key: keyA.id }]);
  expect(calls.filter(call => call.key).every(call => call.key === keyA.id)).toBe(true);
  for (const storage of [sessionStorage, localStorage]) {
    for (let i = 0; i < storage.length; i++)
      expect(storage.getItem(storage.key(i)!)).not.toContain(csrf);
  }
  expect(window.location.href).not.toMatch(/key-a|vap_live_|csrf/);
  await user.click(button(/切换业务 Key/));
  await user.click(await screen.findByRole("button", { name: /个人创作/ }));
  await screen.findByText("还没有视频任务");
  expect(screen.queryByText("山间的云")).toBeNull();
  expect(calls.filter(c => c.key === keyB.id && c.path.includes("job-a"))).toHaveLength(0);
  again.unmount();
  controls.account = "another";
  render(<App />);
  await screen.findByRole("heading", { name: "选择业务 Key" });
  expect(sessionStorage.getItem("star-studio:selection:v1")).toBeNull();
});

it("临时网关故障可重试恢复选择，停用后清空私有内容并且不重放生成", async () => {
  const { user, tree } = await start();
  tree.unmount();
  controls.fail = 503;
  render(<App />);
  await screen.findByRole("button", { name: "重新连接" });
  expect(sessionStorage.getItem("star-studio:selection:v1")).toBeTruthy();
  controls.fail = 0;
  await user.click(button("重新连接"));
  const prompt = await screen.findByLabelText("视频提示词");
  fireEvent.change(prompt, { target: { value: "只提交一次" } });
  controls.revoke = true;
  fireEvent.change(screen.getByLabelText("抽卡师脱敏 ID"), { target: { value: "test-user" } });
  await user.click(button("生成视频"));
  await screen.findByRole("heading", { name: "选择业务 Key" });
  expect(screen.getByRole("alert")).toHaveTextContent("失效");
  expect(screen.queryByDisplayValue("只提交一次")).toBeNull();
  expect(sessionStorage.getItem("star-studio:selection:v1")).toBeNull();
  expect(calls.filter(call => call.method === "POST")).toHaveLength(1);
});

it("无授权、受限和空列表不自动选择或发起调用", async () => {
  controls.keys = [];
  const user = userEvent.setup();
  render(<App />);
  await screen.findByText(/暂无业务 Key/);
  controls.keys = [Object.assign({}, keyA, { unavailableReason: "已停用" })];
  await user.click(button("刷新列表"));
  expect(await screen.findByRole("button", { name: /分镜/ })).toBeDisabled();
  expect(calls.filter(c => c.key)).toHaveLength(0);
});

it("账号失效和浏览器后退不恢复过期的工具状态", async () => {
  await start();
  document.cookie = "toc_csrf=; Max-Age=0; Path=/";
  await act(async () => { window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true })); });
  await screen.findByPlaceholderText("vap_live_...");
  await waitFor(() => expect(sessionStorage.getItem("star-studio:selection:v1")).toBeNull());
  expect(screen.queryByLabelText("视频提示词")).toBeNull();
});

it("读取会话和 Key 列表之间切换账号时，不展示错误账号的业务 Key", async () => {
  controls.listOwner = "new-owner";
  render(<App />);
  await screen.findByRole("button", { name: "重新连接" });
  expect(screen.queryByText("分镜")).toBeNull();
  expect(calls.filter(c => c.key)).toHaveLength(0);
});

it("流式、语音、上传均使用同一个私有请求通道，断开后拒绝继续批量提交", async () => {
  const connection = connectTool({ accountId: "owner", keyId: keyA.id, csrfToken: csrf }, vi.fn());
  const create = vi.fn(() => "blob:mock");
  vi.stubGlobal("URL", class extends URL { static createObjectURL = create; });
  await testRelayTextStream(connection, "test-user", "model", "test");
  await testRelaySpeech(connection, "test-user", "model", "test", "voice");
  await uploadAssetFile(new File(["TEST"], "test.png"), connection);
  expect(calls.map(c => c.path)).toEqual(["/v1/chat/completions", "/v1/audio/speech", "/api/asset/upload-file"].map(p => prefix + p));
  connection.close();
  await expect(testRelayAudioGeneration(connection, "test-user", "model", "fixture")).rejects.toThrow();
  expect(calls).toHaveLength(3);
});
