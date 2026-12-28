import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { clearCustomerSessionState, setCustomerCsrfToken } from "./api";
import { McpPage } from "./mcp-page";
import { mcpWechatDestination, rememberWechatView } from "./studio-navigation";
import { completeWechat } from "./wechat-session";

const app = "/workspace/app/?view=mcp";
const root = "/api/customer/mcp";
const redirect = "https://client.example.test/callback?source=workspace";
const consent = { client: "第三方连接器", redirect, scopes: ["catalog", "generate"] };
const listing = {
  endpoint: "https://api.example.test/mcp", oauth: true,
  keys: [
    { id: "personal", name: "开发", project: null, bound: false, restricted: false, bill: true },
    { id: "enterprise", name: "项目", project: "工作室", bound: true, restricted: true, bill: false },
  ],
  connections: [],
};
const request = "a".repeat(32);
const generation = {
  model_counts: { text: 0, image: 0, video: 0 }, video_approval_required: true,
  unavailable: { text: "请联系管理员开通文本模型。", video: "请企业负责人申请视频授权。" },
};
const api = vi.fn<(url: string, init: RequestInit) => Promise<Response>>();

function selectKey(value = "personal") {
  fireEvent.change(screen.getByRole("combobox"), { target: { value } });
}

function checkWrite(path: string, method: string) {
  const [url, init] = api.mock.calls.find(([p, r]) => p === root + path && r.method === method)!;
  expect(url).toBe(root + path);
  expect(init.credentials).toBe("same-origin");
  expect(new Headers(init.headers).get("x-csrf-token")).toBe("test-value");
  return JSON.parse(String(init.body ?? "null"));
}

beforeEach(() => {
  history.replaceState(null, "", app);
  setCustomerCsrfToken("test-value");
  api.mockReset().mockImplementation(async () => Response.json(listing));
  vi.stubGlobal("fetch", api);
});

afterEach(() => {
  cleanup();
  clearCustomerSessionState();
  rememberWechatView("");
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  history.replaceState(null, "", "/");
});

it("returns to the consent view after WeChat login without retaining a ticket or arbitrary destination", () => {
  rememberWechatView("?view=mcp&request=" + request + "&state=private");
  expect(mcpWechatDestination()).toBe(app + "&request=" + request);
  expect(sessionStorage.getItem(sessionStorage.key(0)!)).toBe("mcp:" + request);
  rememberWechatView("?view=mcp", "#bill=private");
  expect(mcpWechatDestination()).toBe(app + "&resume=bill");
  expect(sessionStorage.getItem(sessionStorage.key(0)!)).toBe("mcp:bill");
  rememberWechatView("?view=mcp&request=https://untrusted.example.test/");
  expect(mcpWechatDestination()).toBe(app);
  rememberWechatView("");
  expect(mcpWechatDestination()).toBe("/workspace/app/");
});

it("restores the consent route when the login callback succeeds and clears the navigation marker", async () => {
  rememberWechatView("?view=mcp&request=" + request);
  history.replaceState(null, "", "/workspace/wechat?client_state=l" + "a".repeat(48) + "&ticket=mock");
  api.mockResolvedValueOnce(Response.json({ account: { id: "fixture" } }));
  const response = await completeWechat();
  expect(response.session.account.id).toBe("fixture");
  expect(location.pathname + location.search).toBe(app + "&request=" + request);
  expect(sessionStorage.length).toBe(0);
});

it("defaults to the catalog, constrains billing and shows a new credential only once", async () => {
  const secret = crypto.randomUUID();
  api.mockImplementation(async (url, r) => Response.json(url.endsWith("/generation") ? generation :
    r.method === "POST" ? { secret } : listing));
  render(<McpPage account="A" />);
  expect(screen.getByRole("status")).toHaveTextContent("核对连接权限");
  const create = await screen.findByRole("button", { name: "创建专用 Key" });
  expect(create).toBeDisabled();
  selectKey("enterprise");
  expect(screen.getByText(/已绑定出口 IP/)).toHaveTextContent("白名单");
  expect(screen.getByRole("checkbox", { name: /月度账单/ })).toBeDisabled();
  const upload = screen.getByRole("checkbox", { name: /参考素材上传/ });
  expect(upload).toBeDisabled();
  expect(upload).not.toBeChecked();
  fireEvent.click(screen.getByRole("checkbox", { name: /生成与任务/ }));
  expect(upload).toBeEnabled();
  fireEvent.click(upload);
  expect(upload).toBeChecked();
  selectKey();
  expect(upload).not.toBeChecked();
  expect(screen.getByRole("checkbox", { name: /生成与任务/ })).not.toBeChecked();
  expect(screen.getByRole("checkbox", { name: /模型与价格/ })).toBeChecked();
  fireEvent.click(screen.getByRole("checkbox", { name: /用量与额度/ }));
  fireEvent.click(create);
  await screen.findByText("Bearer " + secret);
  expect(checkWrite("/connections", "POST")).toEqual({ key_id: "personal", scopes: ["catalog", "usage_read"] });
  expect(localStorage.length + sessionStorage.length).toBe(0);
  fireEvent.click(screen.getByText("已保存，关闭"));
  await screen.findByText(/暂无连接/);
  expect(document.body.textContent).not.toContain(secret);
});

it.each([false, true])("consent displays the actual domain and limits scopes, deny=%s", async (deny) => {
  history.replaceState(null, "", app + "&request=" + request);
  api.mockImplementation(async (url, r) => Response.json(url.endsWith("connections") ? listing :
    url.endsWith("/generation") ? generation :
    r.method === "POST" ? { redirect: "https://unregistered.test/callback" } : consent));
  render(<McpPage account="A" />);
  await screen.findByText("client.example.test");
  expect(screen.queryByText("用量与额度")).not.toBeInTheDocument();
  expect(screen.getByText("同意并返回应用")).toBeDisabled();
  expect(api.mock.calls.every(([, r]) => r.method === "GET")).toBe(true);
  if (!deny) selectKey();
  fireEvent.click(screen.getByText(deny ? "拒绝" : "同意并返回应用"));
  expect(await screen.findByRole("alert")).toHaveTextContent("回调地址");
  expect(checkWrite("/consents/" + request, "POST")).toEqual({ selection: deny ? null : { key_id: "personal", scopes: ["catalog"] } });
});

it("confirms revocation separately and reloads the listing", async () => {
  api.mockResolvedValueOnce(Response.json({ ...listing, connections: [
    { id: "unique", keyId: "personal", client: "客户端", redirect, scopes: ["catalog"], active: true, expires: 2000000000 },
  ] }));
  render(<McpPage account="A" />);
  expect(await screen.findByText(/请从 OAuth 应用重新授权/)).toBeVisible();
  expect(screen.queryByText("开启生成")).not.toBeInTheDocument();
  fireEvent.click(await screen.findByText("断开连接"));
  expect(api).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByText("确认断开"));
  await screen.findByText(/暂无连接/);
  checkWrite("/connections/unique", "DELETE");
});

it("previews only the selected Key, gives an actionable empty state and recovers on refresh", async () => {
  let version = 0;
  api.mockImplementation(async (url) => {
    if (url.endsWith("/keys/enterprise/generation")) {
      version++;
      if (version === 1) return Response.json({ error: { message: "稍后重试" } }, { status: 503 });
      if (version === 2) return Response.json(generation);
      return Response.json({ model_counts: { text: 4, image: 2, video: 1 }, unavailable: {}, video_approval_required: false });
    }
    return Response.json(listing);
  });
  render(<McpPage account="A" />);
  await screen.findByRole("combobox");
  expect(api).toHaveBeenCalledTimes(1);
  selectKey("enterprise");
  fireEvent.click(await screen.findByText("重新检查"));
  expect(await screen.findByText(/暂无可用模型/)).toBeVisible();
  expect(screen.getByText(/如需文本、图片模型/)).toHaveTextContent("项目模型");
  expect(screen.getByRole("link", { name: "查看项目权限" })).toHaveAttribute("href", "/workspace/app/?view=security");
  fireEvent.click(screen.getByText("刷新"));
  expect(await screen.findByText("4")).toBeVisible();
  expect(screen.queryByText("查看项目权限")).not.toBeInTheDocument();
  expect(screen.getByRole("checkbox", { name: /生成与任务/ })).not.toBeChecked();
  expect(api.mock.calls.every(([, r]) => r.method === "GET")).toBe(true);
});

it("enables and disables generation on the same credential only after explicit confirmation", async () => {
  const connection = { id: "old", keyId: "enterprise", scopes: ["catalog", "usage_read"], active: true, expires: 2000000000 };
  const route = "/connections/old/generation";
  api.mockImplementation(async (url, r) => {
    if (url.endsWith("/keys/enterprise/generation")) return Response.json(generation);
    if (url === root + route && r.method === "PUT") {
      const enabled = JSON.parse(String(r.body)).enabled;
      connection.scopes = enabled ? ["catalog", "usage_read", "generate"] : ["catalog", "usage_read"];
      return Response.json({ enabled });
    }
    return Response.json({ ...listing, connections: [connection] });
  });
  render(<McpPage account="A" />);
  fireEvent.click(await screen.findByText("开启生成"));
  expect(await screen.findByText(/持有此专用 Key 的应用/)).toBeVisible();
  fireEvent.click(screen.getByText("取消"));
  expect(api.mock.calls.every(([, r]) => r.method === "GET")).toBe(true);
  fireEvent.click(screen.getByText("开启生成"));
  fireEvent.click(screen.getByText("确认开启生成"));
  expect(await screen.findByText(/原 Authorization 保持不变/)).toBeVisible();
  expect(checkWrite(route, "PUT")).toEqual({ enabled: true });
  fireEvent.click(screen.getByText("查看可用模型"));
  expect(await screen.findByText(/暂无可用模型/)).toBeVisible();
  fireEvent.click(screen.getByText("关闭生成"));
  expect(screen.getByText(/报价会失效/)).toBeVisible();
  fireEvent.click(screen.getByText("确认关闭生成"));
  expect(await screen.findByText(/生成权限已关闭/)).toBeVisible();
  expect(screen.getByText("开启生成")).toBeVisible();
  const writes = api.mock.calls.filter(([, r]) => r.method !== "GET");
  expect(writes.map(([url, r]) => [url, r.method, JSON.parse(String(r.body))])).toEqual([
    [root + route, "PUT", { enabled: true }], [root + route, "PUT", { enabled: false }],
  ]);
});

it("does not offer permission changes for an inactive credential", async () => {
  api.mockResolvedValueOnce(Response.json({ ...listing, connections: [
    { id: "expired", keyId: "enterprise", scopes: ["catalog"], active: false, expires: 2000000000 },
  ] }));
  render(<McpPage account="A" />);
  expect(await screen.findByText("已失效")).toBeVisible();
  expect(screen.queryByText("开启生成")).not.toBeInTheDocument();
  expect(screen.queryByText("查看可用模型")).not.toBeInTheDocument();
});

it("blocks member delegation and handles empty keys, retry and session expiration", async () => {
  const expire = vi.fn();
  window.addEventListener("customer-session-expired", expire, { once: true });
  api.mockResolvedValueOnce(Response.json({}, { status: 401 }))
    .mockResolvedValueOnce(Response.json({ ...listing, keys: [], oauth: false }));
  const { rerender } = render(<McpPage account="A" member />);
  expect(screen.getByText(/项目子用户/)).toBeVisible();
  expect(api).not.toHaveBeenCalled();
  rerender(<McpPage account="B" />);
  fireEvent.click(await screen.findByText("重新加载"));
  await screen.findByText(/暂无可授权/);
  expect(expire).toHaveBeenCalledOnce();
  expect(screen.queryByText(/OAuth/)).not.toBeInTheDocument();
  expect(screen.getByText("创建专用 Key")).toBeDisabled();
});

it("keeps the export ticket out of the request URL and requires an explicit CSRF protected download", async () => {
  history.replaceState(null, "", app + "#bill=opaque");
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  api.mockResolvedValueOnce(new Response("csv", { headers: { "content-type": "text/csv;charset=utf-8" } }));
  render(<McpPage account="A" />);
  expect(location.hash).toBe("");
  expect(api).not.toHaveBeenCalled();
  fireEvent.click(screen.getByText("确认下载 CSV"));
  await waitFor(() => expect(click).toHaveBeenCalledOnce());
  expect(checkWrite("/download", "POST")).toEqual({ ticket: "opaque" });
  expect(screen.queryByText("确认下载 CSV")).not.toBeInTheDocument();
  expect(api).toHaveBeenCalledOnce();
});
