import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import { AdminApiError } from "../app/admin-api";
import KeyRequestPanel from "../app/key-request-panel";
import { OrderDetail } from "../app/onboarding-order";
import { emptySpec } from "../app/onboarding";

const base = "/api/internal/key-requests";
const item = {
  id: "kr_first", kind: "enterprise_first", name: "预览服务", revision: 3, purpose: "素材预览", status: "pending",
  applicant: "owner@example.test", company: "演示公司", allowedIps: ["192.0.2.3"], days: 30, createdAt: 100, updatedAt: 100,
};
const scope = {
  projectName: "studio", customerRef: "C-10", models: [{ model: "demo", defaultQps: 2, maxQps: 6, existingQps: 5 }],
  quotas: { readQpm: 12 }, rateEnabled: true, billingTerms: [], activeKeyCount: 1, scopeVersion: "x".repeat(64),
  usesOnboarding: true, onboardingCustomer: "演示公司",
};
const detail = {
  request: item, projects: [{ name: "studio", displayName: "制片", stage: "issue" }], events: [],
  applicant: item.applicant, activity: { keyCount: 1, successfulCalls30d: 12, openRisks: 1 }, accountId: "account",
};
const queue = { pending: 1, hasMore: false, requests: [item] };

it("first grant is blocked until scoped, confirmed and reauthenticated, and never delivers a secret", async () => {
  const user = userEvent.setup();
  let saved = false;
  const api = vi.fn(async (path: string, init?: RequestInit) => {
    if (init?.method === "POST") { saved = true; return { request: { ...item, status: "approved" } }; }
    if (path === base + "/kr_first") return { ...detail, scope: null, blocked: "请指定项目" };
    if (path === base + "/kr_first?projectName=studio") return { ...detail, scope };
    return saved ? { pending: 0, requests: [] } : queue;
  });
  const count = vi.fn();
  render(<KeyRequestPanel adminApi={api} onPending={count} onPrepare={vi.fn()} />);
  await user.click(await screen.findByRole("button", { name: "查看申请 预览服务" }));
  expect(await screen.findByText("批准申请")).toBeDisabled();
  expect(screen.getByText("请指定项目")).toBeVisible();
  await user.selectOptions(screen.getByLabelText(/分配独立项目/), "studio");
  await user.click(await screen.findByText("批准申请"));
  expect(screen.getByText("待核查风险 1")).toBeVisible();
  const qps = screen.getByLabelText(/每模型 QPS/);
  await user.type(qps, "3");
  expect(screen.getByText("8")).toBeVisible();
  await user.click(screen.getByText("确认批准申请"));
  expect(saved).toBe(false);
  await user.click(screen.getByRole("checkbox", { name: /核验企业主体/ }));
  await user.type(screen.getByLabelText("当前管理员密码"), "test");
  await user.click(screen.getByText("确认批准申请"));
  expect(await screen.findByText(/领取时才会签发/)).toBeVisible();
  expect(await screen.findByText("暂时没有申请")).toBeVisible();
  expect(count).toHaveBeenLastCalledWith(0);
  const writes = api.mock.calls.filter(([, init]) => init?.method === "POST");
  expect(writes).toHaveLength(1);
  expect(writes[0][0]).toBe(base + "/kr_first/decision");
  expect(JSON.parse(String(writes[0][1]?.body))).toMatchObject({
    action: "approve", revision: 3, projectName: "studio", scopeVersion: scope.scopeVersion, days: 30, qps: 3, confirmed: true,
  });
  expect(document.body.textContent).not.toContain("vap_live_");
}, 20000);

it("a stale credit decision clears password and requires a new review without retry", async () => {
  const user = userEvent.setup();
  const credit = { ...item, kind: "credit", company: null, days: null, amountYuan: "10.000000" };
  const api = vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === "POST") throw new AdminApiError("申请状态已变化", 409, "key_request_conflict");
    return url.includes("?") ? { ...queue, requests: [credit] } : { ...detail, request: credit, scope };
  });
  render(<KeyRequestPanel adminApi={api} onPending={vi.fn()} onPrepare={vi.fn()} />);
  await user.click(await screen.findByText("查看申请"));
  await user.click(await screen.findByText("批准申请"));
  expect(screen.getByLabelText(/核准试用额度/)).toHaveValue("10.000000");
  expect(screen.queryByText("标记待配置")).toBeNull();
  await user.click(screen.getByRole("checkbox"));
  const password = screen.getByLabelText("当前管理员密码");
  await user.type(password, "test");
  await user.click(screen.getByText("确认批准申请"));
  expect(await screen.findByRole("alert")).toHaveTextContent("申请状态已变化");
  expect(password).toHaveValue("");
  expect(screen.getByText("确认批准申请")).toBeDisabled();
  await user.click(screen.getByText("重新核对"));
  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
  expect(api.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(1);
});

it("shows a failed read and retries only the list, then requires a public explanation for returns", async () => {
  const user = userEvent.setup();
  const api = vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === "POST") return {};
    return url.includes("?") ? queue : { ...detail, scope: null, blocked: "待核对" };
  });
  api.mockRejectedValueOnce(new Error("暂时不可用"));
  render(<KeyRequestPanel adminApi={api} onPending={vi.fn()} onPrepare={vi.fn()} />);
  expect(await screen.findByRole("alert")).toHaveTextContent("暂时不可用");
  await user.click(screen.getByLabelText("刷新开通申请"));
  await user.click(await screen.findByText("查看申请"));
  await user.click(await screen.findByText("退回补充"));
  const reason = screen.getByLabelText(/给申请人的回复/);
  expect(reason).toBeRequired();
  await user.type(reason, "补充用途");
  await user.type(screen.getByLabelText("当前管理员密码"), "test");
  await user.click(screen.getByText("确认退回补充"));
  expect(await screen.findByText(/已完成操作/)).toBeVisible();
  const write = api.mock.calls.find(([, init]) => init?.method === "POST");
  expect(JSON.parse(String(write?.[1]?.body))).toMatchObject({ action: "return", message: "补充用途" });
});

it("keeps reserved onboarding orders out of the manual issue flow", () => {
  render(<OrderDetail catalog={[]} order={{ id: "on", stage: "issue", awaitingClaim: true, spec: emptySpec, keyId: null, channelId: null,
    createdAt: "2026-12-01", updatedAt: "2026-12-01" }} busy={false} supervisor={false} onAction={vi.fn()} />);
  expect(screen.getByText(/等待负责人领取/)).toBeVisible();
  expect(screen.queryByRole("button", { name: /签发 Key/ })).toBeNull();
});
