import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "./App";
import "./auth-page";
import { clearCustomerSessionState } from "./api";

const account = { id: "client", email: "owner@example.test", enterprise: { id: "corp", name: "星河影业" } };
const session = { authenticated: true, account, csrfToken: "test-only" };
const usage = [{ model: "studio-model", calls: 8, tokens: 24, images: null, videoSeconds: null, audioSeconds: null, characters: null }];
const summary = {
  month: "2026-12", currentMonth: "2026-12", billing: { count: 1, pendingCount: 0, totalYuan: "2.000001" },
  projects: [
    { name: "studio", displayName: "短剧制作", fullProject: true, keyCount: 1, usage,
      statement: { status: "estimated", totalYuan: "2.000001", subtotalYuan: "3.000001", discountYuan: "1.000000", adjustmentYuan: "0.000000" } },
    { name: "commercial", displayName: "商业广告", fullProject: false, keyCount: 1, usage: [], statement: null },
  ],
};
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
function detail(name: string) {
  return {
    ...summary.projects.find((project) => project.name === name),
    keys: [{ name: name + " 服务", id: name + "-key", status: "active", keyPrefix: "masked…", quota: { readQpm: 10 } }],
    models: [{ id: "studio-model", displayName: "示例模型", modality: "text" }],
    logs: [{ id: 1, requestId: "test-request", keyId: "studio-key", statusCode: 200, durationMs: 120, model: "studio-model" }],
    nextBefore: null, quota: { readQpm: 15 },
  };
}

const api = vi.fn(async (path: string, init?: RequestInit): Promise<Response> => {
  const url = new URL(path, window.location.href);
  if (url.pathname === "/api/customer/auth/session") return json(session);
  if (url.pathname === "/api/customer/enterprise/overview") return json({ ...summary, month: url.searchParams.get("month") || summary.month });
  if (url.pathname === "/api/customer/enterprise/project") return json(detail(url.searchParams.get("projectName")!));
  if (url.pathname === "/api/customer/auth/logout" && init?.method === "POST") return json({});
  if (url.pathname === "/api/customer/auth/methods") return json({ enterpriseOnly: true, email: true });
  return json({}, 404);
});
beforeEach(() => {
  window.history.replaceState(null, "", "/workspace/app/");
  vi.stubGlobal("fetch", api);
  vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);
});
afterEach(() => {
  cleanup();
  clearCustomerSessionState();
  vi.unstubAllGlobals();
  api.mockClear();
});

it("企业账号只加载授权项目，按项目和 Key 查看用量，切换项目不残留上一个项目数据", async () => {
  const user = userEvent.setup();
  render(<App />);
  await user.click(await screen.findByRole("button", { name: "查看项目 短剧制作" }, { timeout: 5000 }));
  expect(await screen.findByText("studio 服务")).toBeVisible();
  expect(screen.queryByText("新建 API Key")).toBeNull();
  await user.click(screen.getByText("模型与额度"));
  expect(screen.getByText("示例模型")).toBeVisible();
  expect(screen.getByText("15")).toBeVisible();
  await user.click(screen.getByText("API Keys"));
  await user.click(screen.getByText("查看用量"));
  expect(await screen.findByText("24 Token")).toBeVisible();
  expect(screen.getByText("test-request")).toBeVisible();
  expect(api.mock.calls.some(([url]) => url.includes("projectName=studio&month=2026-12&keyId=studio-key"))).toBe(true);
  fireEvent.change(screen.getByLabelText("选择月份"), { target: { value: "2026-10" } });
  expect(await screen.findByLabelText("按 Key 筛选")).toHaveValue("studio-key");
  expect(api.mock.calls.at(-1)?.[0]).toContain("projectName=studio&month=2026-10&keyId=studio-key");
  await user.click(screen.getByText("刷新"));
  expect(await screen.findByLabelText("按 Key 筛选")).toHaveValue("studio-key");
  await user.selectOptions(screen.getByLabelText("切换项目"), "commercial");
  expect(await screen.findByText("commercial 服务")).toBeVisible();
  expect(screen.queryByText("test-request")).toBeNull();
  expect(screen.queryByText("studio 服务")).toBeNull();
  expect(api.mock.calls.at(-1)?.[0]).not.toContain("keyId");
  await user.click(screen.getByRole("button", { name: "企业账单" }));
  expect(screen.getByText("原价 ¥3.000001")).toBeVisible();
  expect(screen.getByText("未授权整张账单")).toBeVisible();
  fireEvent.change(screen.getByLabelText("选择月份"), { target: { value: "2026-11" } });
  await waitFor(() => expect(api.mock.calls.at(-1)?.[0]).toBe("/api/customer/enterprise/overview?month=2026-11"));
  expect(api.mock.calls.every(([url, init]) => (url.includes("/enterprise/") || url.endsWith("/auth/session")) && init?.method === "GET")).toBe(true);
});

it("同时开放用户名和受邀邮箱时，两个入口分别显示登录和注册说明", async () => {
  const user = userEvent.setup();
  api.mockResolvedValueOnce(json({}, 401)).mockResolvedValueOnce(json({ username: true, email: true, enterpriseOnly: true }));
  render(<App />);
  expect(await screen.findByText("使用用户名和密码登录。", {}, { timeout: 5000 })).toBeVisible();
  await user.click(screen.getByRole("button", { name: "企业邮箱" }));
  expect(screen.getByText(/请用已授权的企业邮箱登录/)).toBeVisible();
  expect(screen.getByLabelText("邮箱地址")).toBeVisible();
  await user.click(screen.getByText("立即注册"));
  expect(screen.getByRole("button", { name: "企业邮箱注册" })).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByText(/请用管理员授权的企业邮箱注册/)).toBeVisible();
});

it("无个人项目也能通过受邀邮箱登录，退出后清除企业信息", async () => {
  const user = userEvent.setup();
  api.mockResolvedValueOnce(json({}, 401));
  render(<App />);
  expect(await screen.findByText(/仅开放企业工作台/, {}, { timeout: 5000 })).toBeVisible();
  fireEvent.change(screen.getByLabelText("邮箱地址"), { target: { value: account.email } });
  fireEvent.change(screen.getByLabelText("密码"), { target: { value: "test-only" } });
  api.mockResolvedValueOnce(json(session));
  await user.click(screen.getByRole("button", { name: "登录工作台" }));
  expect(await screen.findByText("星河影业")).toBeVisible();
  expect(screen.queryByText("个人工作台")).toBeNull();
  await user.click(screen.getByLabelText("退出企业工作台"));
  expect(await screen.findByText(/已退出工作台/)).toBeVisible();
  expect(screen.queryByText("星河影业")).toBeNull();
  expect(screen.queryByText("短剧制作")).toBeNull();
});

it("授权已撤销时清除企业资料，刷新失败可以重试", async () => {
  const user = userEvent.setup();
  api.mockResolvedValueOnce(json(session)).mockResolvedValueOnce(json({ error: { message: "无权访问" } }, 403));
  render(<App />);
  expect(await screen.findByRole("alert")).toHaveTextContent("无权访问");
  await user.click(screen.getByText("重试"));
  await screen.findByText("短剧制作");
  api.mockResolvedValueOnce(json({}, 401));
  await user.click(screen.getByText("刷新"));
  expect(await screen.findByText(/登录已过期/)).toBeVisible();
  expect(screen.queryByText("星河影业")).toBeNull();
});

it("有双重身份时可切换回个人空间，个人钱包独立加载", async () => {
  const user = userEvent.setup();
  api.mockResolvedValueOnce(json({ ...session, account: { ...account, personalWorkspaceReady: true } }));
  render(<App />);
  await screen.findByText("短剧制作");
  await user.click(screen.getByText("个人工作台"));
  expect(await screen.findByText("返回企业工作台")).toBeVisible();
  expect(api.mock.calls.some(([url]) => url === "/api/customer/wallet")).toBe(true);
  await user.click(screen.getByText("返回企业工作台"));
  expect(await screen.findByText("短剧制作")).toBeVisible();
  expect(screen.queryByText("新建 API Key")).toBeNull();
});
