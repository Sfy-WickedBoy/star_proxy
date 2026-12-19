import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import App from "./App";
import "./auth-page";
import { clearCustomerSessionState, setCustomerCsrfToken } from "./api";
import { RequestCenter } from "./key-requests";

const path = "/api/customer/key-requests";
const auth = "/api/customer/auth/";
const email = "owner@example.test";
const session = { csrfToken: "testing", account: { id: "user", email, applicationOnly: true } };
const item = {
  id: "kr_1", name: "服务", purpose: "批处理", days: 14, revision: 1, kind: "personal_key", status: "pending",
  updatedAt: 100, allowedIps: [], unread: false,
};
const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status });
const page = (requests: unknown[]) => json({ requests, hasMore: false, unread: 0, passwordRequired: true });
const button = (name: string) => screen.getByRole("button", { name });

beforeEach(() => {
  window.history.replaceState(null, "", "/workspace/app/");
  setCustomerCsrfToken("testing");
  vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);
});
afterEach(() => { cleanup(); clearCustomerSessionState(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

it("submits personal Key and credit once and reuses the nonce after network loss", async () => {
  const user = userEvent.setup();
  const writes: RequestInit[] = [];
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    if (url === path && init.method === "POST") {
      writes.push(init);
      if (writes.length === 1) throw new Error("响应中断");
      return json({ requests: [item, { ...item, kind: "credit" }] }, 201);
    }
    return page([item]);
  });
  render(<RequestCenter mode="personal" />);
  await user.click(button("申请开通"));
  await user.type(screen.getByLabelText("Key 名称"), "服务");
  await user.type(screen.getByLabelText("用途说明"), "批处理");
  await user.type(screen.getByLabelText(/同时申请试用额度/), "1.25");
  await user.click(button("提交申请"));
  expect(await screen.findByRole("alert")).toHaveTextContent("响应中断");
  expect(writes).toHaveLength(1);
  await user.click(button("提交申请"));
  expect(await screen.findByText(/两份申请/)).toBeVisible();
  expect(await screen.findByText("待审核")).toBeVisible();
  expect(writes).toHaveLength(2);
  expect(writes[0].body).toBe(writes[1].body);
  expect(new Headers(writes[0].headers).get("x-csrf-token")).toBe("testing");
  expect(JSON.parse(String(writes[0].body))).toMatchObject({ amountYuan: "1.25", kind: "personal_key", name: "服务", days: 30 });
});

it("keeps first-time applicants on the application page when returning from studio", async () => {
  window.history.replaceState(null, "", "/workspace/app/?studio=create");
  const user = userEvent.setup();
  clearCustomerSessionState();
  const calls: string[] = [];
  const api = vi.fn(async (url: string, init: RequestInit): Promise<Response> => {
    calls.push(url);
    if (url === auth + "session") return json({}, 401);
    if (url === auth + "methods") return json({ username: true });
    if (url === auth + "methods?application=enterprise") return json({ email: true });
    if (url === auth + "register?application=enterprise") return json({ message: "已发送" }, 202);
    if (url === auth + "verify-email-code?application=enterprise") return json(session);
    if (url === path && init.method === "POST") return json({ requests: [item] }, 201);
    if (url.startsWith(path + "?")) return page([]);
    return json({}, 404);
  });
  vi.stubGlobal("fetch", api);
  render(<App />);
  await user.click(await screen.findByRole("button", { name: "企业首次接入" }));
  fireEvent.change(await screen.findByLabelText("邮箱地址"), { target: { value: email } });
  const password = crypto.randomUUID();
  fireEvent.change(screen.getByLabelText("密码"), { target: { value: password } });
  fireEvent.change(screen.getByLabelText("确认密码"), { target: { value: password } });
  await user.click(button("发送验证码"));
  await user.type(await screen.findByRole("textbox", { name: /验证码/ }), "123456");
  await user.click(button("验证并进入申请页"));
  await user.click(await screen.findByRole("button", { name: "申请首把 Key" }));
  expect(screen.queryByText("申请额度")).toBeNull();
  expect(screen.queryByText("企业账单")).toBeNull();
  await user.type(screen.getByLabelText("企业全称"), "演示公司");
  await user.type(screen.getByLabelText("Key 名称"), "片场");
  await user.type(screen.getByLabelText("用途说明"), "预览");
  expect(screen.getByLabelText("出口 IP 或 CIDR")).toBeRequired();
  await user.type(screen.getByLabelText("出口 IP 或 CIDR"), "192.0.2.2");
  await user.click(button("提交申请"));
  expect(await screen.findByText(/申请已提交/)).toBeVisible();
  expect(calls.every((url) => url.startsWith(auth) || url.startsWith(path))).toBe(true);
  const body = api.mock.calls.find(([url]) => url === path)![1];
  expect(JSON.parse(String(body.body))).toEqual({
    name: "片场", kind: "enterprise_first", purpose: "预览", company: "演示公司", days: 30,
    allowedIps: ["192.0.2.2"], nonce: expect.any(String),
  });
  expect(new Headers(body.headers).get("x-csrf-token")).toBe("testing");
}, 25000);

it("only offers extra keys for the selected enterprise project, edits returned fields and withdraws", async () => {
  const user = userEvent.setup();
  let status = "needs_info";
  const api = vi.fn(async (url: string, init: RequestInit) => {
    if (url.endsWith("/supplement")) { status = "pending"; return json({}); }
    if (url.endsWith("/withdraw")) { status = "withdrawn"; return json({}); }
    if (url === path && init.method === "POST") return json({ error: { message: "已有同类申请" } }, 409);
    return page([{ ...item, projectName: "studio", kind: "enterprise_key", status, message: "请核对地址" }]);
  });
  vi.stubGlobal("fetch", api);
  render(<RequestCenter mode="enterprise" project="studio" />);
  expect(screen.queryByText("申请额度")).toBeNull();
  await user.click(button("申请增发"));
  await user.type(screen.getByLabelText("Key 名称"), "服务");
  await user.type(screen.getByLabelText("用途说明"), "批处理");
  await user.type(screen.getByLabelText("出口 IP 或 CIDR"), "192.0.2.2");
  await user.click(button("提交申请"));
  expect(await screen.findByRole("alert")).toHaveTextContent("已有同类申请");
  expect(JSON.parse(String(api.mock.calls.find(([url]) => url === path)![1].body))).toMatchObject({ projectName: "studio", kind: "enterprise_key" });
  await user.click(button("取消"));
  await user.click(await screen.findByText("补充资料"));
  await user.type(screen.getByLabelText("出口 IP 或 CIDR"), "192.0.2.2,192.0.2.3");
  await user.click(button("提交申请"));
  expect(await screen.findByText("待审核")).toBeVisible();
  const update = api.mock.calls.find(([url]) => url.endsWith("/supplement"))![1];
  expect(JSON.parse(String(update.body))).toEqual({ name: item.name, purpose: item.purpose, allowedIps: ["192.0.2.2", "192.0.2.3"], days: 14, revision: 1 });
  await user.click(button("撤回"));
  await user.click(button("确认撤回"));
  expect(await screen.findByText("已撤回")).toBeVisible();
  expect(screen.queryByText("撤回")).toBeNull();
});

it("clears a failed password, shows the claim once and never caches it in browser storage", async () => {
  const user = userEvent.setup();
  const value = "synthetic-" + crypto.randomUUID();
  const issued = vi.fn();
  let attempts = 0;
  vi.stubGlobal("fetch", async (url: string) => {
    if (url.endsWith("/claim")) {
      attempts += 1;
      if (attempts === 1) return json({ error: { message: "验证失败" } }, 403);
      return json({ secret: value });
    }
    return page([{ ...item, status: attempts === 2 ? "issued" : "approved", approvedDays: 7, claimDeadline: 2000000000 }]);
  });
  render(<RequestCenter mode="personal" unread={1} onIssued={issued} />);
  await user.click(await screen.findByText("领取 Key"));
  const field = screen.getByLabelText("当前登录密码");
  await user.type(field, "wrong");
  await user.click(button("确认领取"));
  expect(await screen.findByRole("alert")).toHaveTextContent("验证失败");
  await waitFor(() => expect(field).toHaveValue(""));
  await user.type(field, "test");
  await user.click(button("确认领取"));
  const modal = await screen.findByRole("dialog", { name: "保存 API Key" });
  expect(within(modal).getByText(value)).toBeInTheDocument();
  await user.click(button("复制完整 API Key"));
  expect(await navigator.clipboard.readText()).toBe(value);
  await user.click(button("已安全保存"));
  expect(screen.queryByText(value)).toBeNull();
  expect(issued).toHaveBeenCalledOnce();
  expect(attempts).toBe(2);
  expect(JSON.stringify([localStorage, sessionStorage])).not.toContain(value);
});

it("approval-only accounts have a reminder and no self-service key creation", async () => {
  const user = userEvent.setup();
  vi.stubGlobal("fetch", async (url: string) => {
    if (url === auth + "session") return json({ ...session, account: { email, id: "user", keyApprovalRequired: true } });
    if (url.includes("summary=true")) return json({ unread: 1 });
    if (url.startsWith(path)) return page([{ ...item, status: "needs_info" }]);
    if (url === "/api/customer/models") return json({ data: [] });
    if (url === "/api/customer/keys") return json({ apiKeys: [] });
    if (url === "/api/customer/wallet") return json({ wallet: { availableYuan: "1" } });
    return json({});
  });
  render(<App />);
  await user.click(await screen.findByText(/查看我的申请/));
  expect(await screen.findByText("补充资料")).toBeVisible();
  expect(screen.queryByRole("button", { name: /新建 API Key/ })).toBeNull();
  expect(button("申请开通")).toBeEnabled();
});
