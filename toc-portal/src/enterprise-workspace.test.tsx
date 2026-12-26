import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import publicCatalog from "../catalog.public.json";
import App from "./App";
import "./auth-page";
import { clearCustomerSessionState } from "./api";

const account = { id: "client", email: "owner@example.test", enterprise: { id: "corp", name: "星河影业" } };
const session = { authenticated: true, account, csrfToken: "test-only" };
const usage = [{ model: "studio-model", calls: 8, tokens: 24, images: null, videoSeconds: null, audioSeconds: null, characters: null }];
const totals = { ...usage[0], requests: 10, failed: 2 };
const statistics = {
  startDate: "2026-12-01", endDate: "2026-12-02", intervalHours: 24, models: [totals],
  series: [{ ...totals, requests: 9, calls: 7, tokens: 0 }, { ...totals, requests: 1, calls: 1, failed: 0 }],
};
const summary = {
  month: "2026-12", currentMonth: "2026-12", billing: { count: 1, pendingCount: 0, totalYuan: "2.000001" },
  projects: [
    { name: "studio", displayName: "短剧制作", fullProject: true, keyCount: 1, usage,
      statement: { status: "estimated", totalYuan: "2.000001", subtotalYuan: "3.000001", discountYuan: "1.000000", adjustmentYuan: "0.000000" } },
    { name: "commercial", displayName: "商业广告", fullProject: false, keyCount: 1, usage: [], statement: null },
  ],
};
const catalog = {
  month: "2026-12",
  data: [
    { id: "demo-image", displayName: "图像模型", manufacturer: "示例", modality: "image",
      capabilities: { generations: true }, prices: [{ metric: "image", unit: "张", effectivePriceYuan: "1.2", unitSize: 1 }] },
    { id: "studio-model", displayName: "示例模型", manufacturer: "示例", modality: "text",
      capabilities: { chat: true, responses: true }, prices: [], requestLimits: { maxReservationYuan: "10.00" } },
  ],
};
const record = {
  id: "inference", requestId: "request-studio", taskId: "task-1", model: "studio-model", apiKeyId: "studio-key",
  apiKeyName: "studio 服务", modality: "text", status: "succeeded", usageStatus: "known", usageUnit: "tokens",
  usage: { inputTokens: 0, outputTokens: 24, totalTokens: 24 }, createdAt: "2026-12-01 12:30:00",
};
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
function detail(name: string) {
  return {
    ...summary.projects.find((project) => project.name === name), month: summary.month,
    dailyUsage: Array.from({ length: 31 }, (_, day) => {
      const used = name === "studio" && day === 0;
      return { calls: used ? 8 : 0, tokens: used ? 24 : null, images: null, videoSeconds: null, audioSeconds: null, characters: null };
    }),
    keys: [{ name: name + " 服务", id: name + "-key", status: "active", keyPrefix: "masked…", quota: { readQpm: 10 } }],
    models: name === "studio"
      ? [{ id: "studio-model", displayName: "示例模型", modality: "text", capabilities: { chat: true, responses: false } }]
      : [{ ...catalog.data[0] }],
    logs: name === "commercial" ? [] : [{ id: 1, requestId: "test-request", keyId: "studio-key", statusCode: 200, durationMs: 120, model: "studio-model" }],
    nextBefore: null, quota: { readQpm: 15 },
  };
}

const api = vi.fn(async (path: string, init?: RequestInit): Promise<Response> => {
  const url = new URL(path, window.location.href);
  if (url.pathname === "/api/customer/auth/session") return json(session);
  if (url.pathname === "/api/public/models" || url.pathname === "/api/customer/models") return json(catalog);
  if (url.pathname === "/api/customer/wallet") return json({ wallet: { availableYuan: "9.00" }, ledger: [], reservations: [] });
  if (url.pathname === "/api/customer/keys") return json({ apiKeys: [] });
  if (url.pathname === "/api/customer/key-requests") return json({ requests: [], unread: 0, hasMore: false });
  if (url.pathname === "/api/customer/security/events") return json({ events: [], hasMore: false });
  if (url.pathname === "/api/customer/enterprise/usage") {
    const studio = url.searchParams.get("projectName") === "studio";
    return json({ limit: 1, usage: studio ? [record] : [], statistics: studio ? statistics : null });
  }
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

const button = (name: string) => screen.getByRole("button", { name });
function noPersonalRequests() {
  const paths = api.mock.calls.map(([path]) => path);
  expect(paths.some((p) => /^\/api\/customer\/(wallet|keys|usage|models)\b/.test(p))).toBe(false);
  expect(paths.some((p) => p.startsWith("/v1/"))).toBe(false);
}
it.each(["deepseek-v4.1-flash", "deepseek-v4.1-flash-1017", "deepseek-v4.1-flash-1214"])(
  "企业项目仅开通 %s 时，项目可用列表不包含其他版本",
  async (granted) => {
    const user = userEvent.setup();
    const data = publicCatalog.data.filter((item) => item.id.startsWith("deepseek-v4.1-flash"));
    vi.stubGlobal("fetch", (path: string, init?: RequestInit) => {
      const url = new URL(path, window.location.href);
      if (url.pathname === "/api/public/models") return Promise.resolve(json({ month: catalog.month, data }));
      if (url.pathname === "/api/customer/enterprise/project") {
        return Promise.resolve(json({ ...detail("studio"), models: data.filter((item) => item.id === granted) }));
      }
      return api(path, init);
    });
    render(<App />);
    const available = await screen.findByRole("button", { name: "项目可用 1" });
    expect(screen.getAllByRole("link", { name: /Flash (1017|1214) 模型详情/ })).toHaveLength(2);
    await user.click(available);
    const links = screen.getAllByRole("link", { name: /Flash.*模型详情/ });
    expect(links).toHaveLength(1);
    expect(links[0]).toHaveAttribute("href", "/workspace/app/models/" + granted);
    noPersonalRequests();
  },
);

it("企业默认进入同一模型广场，筛选、对比、详情和使用范围独立于目录价格", async () => {
  const user = userEvent.setup();
  render(<App />);
  await screen.findByRole("heading", { name: "模型广场" });
  expect(screen.getByText(/同一项目的有效业务 Key 共享已开通的模型/)).toBeInTheDocument();
  const nav = screen.getByRole("navigation", { name: "工作台导航" });
  expect(within(nav).getByRole("link", { name: "API 文档" })).toHaveAttribute("href", "/workspace/docs/");
  for (const name of ["模型广场", "API Keys", "额度与用量", "快速接入", "账号安全"]) {
    expect(within(nav).getByRole("button", { name })).toBeVisible();
  }
  await user.click(await screen.findByRole("button", { name: "项目可用 1" }));
  expect(screen.queryByText("图像模型")).toBeNull();
  expect(screen.getByText("示例模型")).toBeVisible();
  expect(api.mock.calls.find(([path]) => path === "/api/public/models")?.[1]?.credentials).toBe("omit");
  await user.click(button("项目可用 1"));
  await user.click(button("列表"));
  await user.click(screen.getByLabelText("对比 图像模型"));
  await user.click(screen.getByLabelText("对比 示例模型"));
  await user.click(button("对比模型（2/3）"));
  expect(screen.getByRole("dialog")).toBeVisible();
  expect(screen.queryByText(/单次预占/)).toBeNull();
  await user.click(button("关闭对比"));
  await user.click(screen.getByRole("link", { name: "示例模型 模型详情" }));
  expect(screen.getByText(/公开标价仅供参考/)).toBeVisible();
  expect(screen.queryByRole("heading", { name: "项目销售价" })).toBeNull();
  expect(screen.getByText("POST /v1/chat/completions")).toBeVisible();
  expect(screen.queryByRole("button", { name: "Responses" })).toBeNull();
  await user.click(button("查看用量"));
  expect(await screen.findByText("request-studio")).toBeVisible();
  expect(screen.getByRole("combobox", { name: "模型" })).toHaveValue("studio-model");
  expect(api.mock.calls.some(([url]) => url.includes("model=studio-model&projectName=studio"))).toBe(true);
  noPersonalRequests();
});

it("切换项目只改变模型卡片的优先级，分类控件顺序保持不变", async () => {
  const user = userEvent.setup();
  render(<App />);
  const types = () => within(screen.getByRole("group", { name: "筛选模型类型" }))
    .getAllByRole("button").slice(2).map((element) => element.textContent);
  const first = () => screen.getAllByRole("link", { name: /模型详情$/ })[0];
  await screen.findByRole("button", { name: "项目可用 1" });
  const before = types();
  expect(first()).toHaveAccessibleName("示例模型 模型详情");
  await user.selectOptions(screen.getByLabelText("切换项目"), "commercial");
  await screen.findByRole("button", { name: "项目可用 1" });
  expect(first()).toHaveAccessibleName("图像模型 模型详情");
  expect(types()).toEqual(before);
  noPersonalRequests();
});

it("权限升级只在企业账号安全中显示，换项目或切回个人时清空申请和授权信息", async () => {
  const user = userEvent.setup();
  const checked: string[] = [];
  vi.stubGlobal("fetch", async (path: string, init?: RequestInit) => {
    const url = new URL(path, window.location.href);
    if (url.pathname === "/api/customer/auth/session") {
      return json({ ...session, account: { ...account, personalWorkspaceReady: true } });
    }
    if (url.pathname === "/api/customer/enterprise/access") {
      const project = url.searchParams.get("projectName")!;
      checked.push(project);
      return json({ owner: true, enabled: false, status: null, commitment: project + " 的责任条款。" });
    }
    return api(path, init);
  });
  window.history.replaceState(null, "", "/workspace/app/?view=usage");
  render(<App />);
  await screen.findByRole("region", { name: "项目用量与账单" });
  expect(screen.queryByText(/权限升级|专项服务|责任书/)).toBeNull();
  expect(checked).toEqual([]);

  await user.click(button("账号安全"));
  const trigger = await screen.findByRole("button", { name: "权限升级" });
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(screen.queryByText(/责任条款|统一社会信用代码/)).toBeNull();
  await user.click(trigger);
  const dialog = within(screen.getByRole("dialog"));
  expect(dialog.getByText(account.enterprise.name)).toBeVisible();
  expect(dialog.getByText("studio 的责任条款。")).toBeVisible();
  await user.click(button("填写申请资料"));
  await user.type(screen.getByLabelText("负责人姓名"), "李明");
  fireEvent.change(screen.getByLabelText("切换项目"), { target: { value: "commercial" } });
  await user.click(await screen.findByRole("button", { name: "权限升级" }));
  expect(screen.getByText("commercial 的责任条款。")).toBeVisible();
  expect(screen.queryByText("studio 的责任条款。")).toBeNull();
  await user.click(button("填写申请资料"));
  expect(screen.getByLabelText("负责人姓名")).toHaveValue("");
  await user.click(button("关闭权限升级"));
  await user.click(button("个人工作台"));
  await screen.findByText("返回企业工作台");
  expect(screen.queryByRole("button", { name: "权限升级" })).toBeNull();
  expect(checked).toEqual(["studio", "commercial"]);
});

it("企业复用快速接入和账号安全，授权模型排在前面，平台示例不触发真实请求", async () => {
  const user = userEvent.setup();
  window.history.replaceState(null, "", "/workspace/app/?view=quickstart");
  render(<App />);
  await screen.findByRole("option", { name: /示例模型.*项目可用/ });
  expect(screen.getByLabelText("选择接入模型")).toHaveValue("studio-model");
  const guide = screen.getByRole("link", { name: "企业接入指南" });
  expect(guide).toHaveAttribute("href", "/workspace/guide/");
  expect(guide).toHaveAttribute("target", "_blank");
  expect(guide).toHaveAttribute("rel", "noopener noreferrer");
  await user.click(button("cURL"));
  expect(screen.getByText(/curl -X POST/)).toHaveTextContent("studio-model");
  await user.selectOptions(screen.getByLabelText("选择接入模型"), "demo-image");
  expect(screen.getByText(/示例仅供参考/)).toBeVisible();
  await user.selectOptions(screen.getByLabelText("切换项目"), "commercial");
  expect(await screen.findByRole("option", { name: /图像模型.*项目可用/ })).toBeVisible();
  expect(screen.queryByText(/示例仅供参考/)).toBeNull();
  await user.click(button("账号安全"));
  expect(await screen.findByText(account.email)).toBeVisible();
  expect(button("退出登录")).toBeVisible();
  noPersonalRequests();
});

it("企业项目沿用 Key 卡片、请求记录和日期筛选，保留原有月度日志、账单及项目切换", async () => {
  const user = userEvent.setup();
  render(<App />);
  await user.click(await screen.findByRole("button", { name: "项目概览" }));
  await user.click(await screen.findByRole("button", { name: "查看项目 短剧制作" }));
  expect(await screen.findByText("studio 服务")).toBeVisible();
  for (const name of ["新建 API Key", "停用", "访问设置", "轮换"]) expect(screen.queryByText(name)).toBeNull();
  expect(screen.getByText("15")).toBeVisible();
  expect(screen.getByText("10")).toBeVisible();
  await user.click(button("查看 studio 服务 用量"));
  expect(await screen.findByText("request-studio")).toBeVisible();
  expect(screen.getByRole("region", { name: "用量趋势" })).toHaveTextContent("10 次");
  expect(screen.getByRole("region", { name: "模型请求记录" })).toHaveTextContent("1 条");
  await user.click(button("Token"));
  await user.click(screen.getByRole("button", { name: /^studio-model/ }));
  expect(await screen.findByText("request-studio")).toBeVisible();
  expect(screen.getByRole("group", { name: "Token时间柱状图" })).toBeVisible();
  expect(api.mock.calls.at(-1)?.[0]).toContain("keyId=studio-key&model=studio-model&projectName=studio");
  expect(screen.getByText("0 输入 · 24 输出 Token")).toBeVisible();
  expect(screen.queryByText("实际扣款")).toBeNull();
  expect(screen.queryByText("预占记录")).toBeNull();
  await user.click(screen.getByText("请求详情"));
  expect(screen.getByText("task-1")).toBeVisible();
  await user.click(button("近 7 天"));
  await screen.findByText("request-studio");
  expect(api.mock.calls.some(([url]) => url.includes("/enterprise/usage?startDate=") &&
    url.includes("keyId=studio-key") && url.includes("projectName=studio"))).toBe(true);
  fireEvent.change(screen.getByLabelText("在当前记录中搜索"), { target: { value: "NOT-FOUND" } });
  expect(screen.queryByText("request-studio")).toBeNull();
  expect(screen.getByRole("region", { name: "用量趋势" })).toHaveTextContent("24 Token");
  await user.click(button("月度用量与调用记录"));
  expect(await screen.findByText("test-request")).toBeVisible();
  expect(screen.getByRole("group", { name: "成功调用模型对比" })).toHaveTextContent("8 次");
  expect(screen.getByRole("button", { name: /2026-12-01 北京时间.*成功调用 8 次/ })).toBeVisible();
  expect(screen.getByText("24 Token")).toBeVisible();
  fireEvent.change(screen.getByLabelText("选择月份"), { target: { value: "2026-10" } });
  expect(await screen.findByLabelText("按 Key 筛选")).toHaveValue("studio-key");
  expect(api.mock.calls.at(-1)?.[0]).toContain("projectName=studio&month=2026-10&keyId=studio-key");
  await user.click(button("刷新数据"));
  expect(await screen.findByLabelText("按 Key 筛选")).toHaveValue("studio-key");
  await user.selectOptions(screen.getByLabelText("切换项目"), "commercial");
  expect(await screen.findByText("没有符合条件的记录")).toBeVisible();
  expect(screen.queryByText("test-request")).toBeNull();
  expect(screen.queryByRole("region", { name: "用量趋势" })).toBeNull();
  expect(screen.queryByText("studio 服务")).toBeNull();
  expect(api.mock.calls.at(-1)?.[0]).not.toContain("keyId");
  await user.click(button("企业账单"));
  expect(screen.getByText("原价 ¥3.000001")).toBeVisible();
  expect(screen.getByText("未授权整张账单")).toBeVisible();
  fireEvent.change(screen.getByLabelText("选择月份"), { target: { value: "2026-11" } });
  await waitFor(() => expect(api.mock.calls.some(([url]) => url === "/api/customer/enterprise/overview?month=2026-11")).toBe(true));
  expect(api.mock.calls.every(([, init]) => init?.method === "GET")).toBe(true);
  noPersonalRequests();
});

it("同时开放用户名和受邀邮箱时，两个入口分别显示登录和注册说明", async () => {
  const user = userEvent.setup();
  api.mockResolvedValueOnce(json({}, 401)).mockResolvedValueOnce(json({ username: true, email: true, enterpriseOnly: true }));
  render(<App />);
  expect(await screen.findByText("使用用户名和密码登录。", {}, { timeout: 5000 })).toBeVisible();
  expect(screen.getByRole("button", { name: "个人用户" })).toHaveAttribute("aria-pressed", "true");
  await user.click(screen.getByRole("button", { name: "企业用户" }));
  expect(screen.getByText(/请用已授权的企业邮箱登录/)).toBeVisible();
  expect(screen.getByLabelText("邮箱地址")).toBeVisible();
  await user.click(screen.getByText("立即注册"));
  expect(screen.getByRole("button", { name: "企业用户" })).toHaveAttribute("aria-pressed", "true");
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
  let denied = false;
  vi.stubGlobal("fetch", (path: string, init?: RequestInit) => {
    if (!denied && path.startsWith("/api/customer/enterprise/overview")) {
      denied = true;
      return Promise.resolve(json({ error: { message: "无权访问" } }, 403));
    }
    return api(path, init);
  });
  render(<App />);
  expect(await screen.findByRole("alert")).toHaveTextContent("无权访问");
  await user.click(screen.getByText("重试"));
  await screen.findByRole("button", { name: "项目可用 1" });
  await user.click(button("项目概览"));
  api.mockResolvedValueOnce(json({}, 401));
  await user.click(screen.getByText("刷新"));
  expect(await screen.findByText(/登录已过期/)).toBeVisible();
  expect(screen.queryByText("星河影业")).toBeNull();
});

it("切换身份时个人钱包独立加载，回到企业重新授权原项目，撤销后只显示剩余项目", async () => {
  const user = userEvent.setup();
  api.mockResolvedValueOnce(json({ ...session, account: { ...account, personalWorkspaceReady: true } }));
  render(<App />);
  await screen.findByRole("button", { name: "项目可用 1" });
  await user.selectOptions(screen.getByLabelText("切换项目"), "commercial");
  await user.click(button("API Keys"));
  expect(await screen.findByText("commercial 服务")).toBeVisible();
  await user.click(screen.getByText("个人工作台"));
  expect(await screen.findByText("返回企业工作台")).toBeVisible();
  expect(screen.queryByText("commercial 服务")).toBeNull();
  expect(api.mock.calls.some(([url]) => url === "/api/customer/wallet")).toBe(true);
  await user.click(screen.getByText("返回企业工作台"));
  expect(await screen.findByText("commercial 服务")).toBeVisible();
  expect(api.mock.calls.filter(([url]) => url.startsWith("/api/customer/enterprise/project?") &&
    url.includes("projectName=commercial"))).toHaveLength(2);
  expect(api.mock.calls.filter(([url]) => url === "/api/customer/enterprise/access?projectName=commercial")).toHaveLength(1);
  expect(screen.queryByText("新建 API Key")).toBeNull();
  api.mockResolvedValueOnce(json({ ...summary, projects: [summary.projects[0]] }));
  await user.click(button("刷新项目授权"));
  expect(await screen.findByText("studio 服务")).toBeVisible();
  expect(screen.queryByText("commercial 服务")).toBeNull();
  expect(screen.getByLabelText("切换项目")).toHaveValue("studio");
  expect(window.location.href).not.toContain("commercial");
});

it("模型深链接按企业权限打开，仍能浏览未开通的模型和示例，手动选择身份后刷新保留选择", async () => {
  const user = userEvent.setup();
  const dual = { ...session, account: { ...account, personalWorkspaceReady: true } };
  window.history.replaceState(null, "", "/workspace/app/models/demo-image");
  api.mockResolvedValueOnce(json(dual));
  const first = render(<App />);
  expect(await screen.findByText(/当前项目暂不可调用此模型/)).toBeVisible();
  expect(screen.getByRole("heading", { name: "公开标价" })).toBeVisible();
  expect(screen.getByText("POST /v1/images/generations")).toBeVisible();
  noPersonalRequests();
  await user.click(button("查看项目 Key"));
  expect(await screen.findByText("studio 服务")).toBeVisible();
  await user.click(button("个人工作台"));
  expect(await screen.findByRole("heading", { name: "新建 API Key" })).toBeVisible();
  expect(screen.queryByText("studio 服务")).toBeNull();
  first.unmount();
  api.mockResolvedValueOnce(json(dual));
  render(<App />);
  expect(await screen.findByRole("heading", { name: "新建 API Key" })).toBeVisible();
  await user.click(button("返回企业工作台"));
  expect(await screen.findByText("studio 服务")).toBeVisible();
  expect(window.location.href).not.toContain("studio-key");
});

it("切换项目时丢弃上一个项目迟到的用量响应，局部授权不显示项目总额度或整张账单", async () => {
  const user = userEvent.setup();
  let done: (response: Response) => void = () => {};
  const pending = new Promise<Response>((resolve) => { done = resolve; });
  let signal: AbortSignal | null | undefined;
  vi.stubGlobal("fetch", (path: string, init: RequestInit) => {
    if (path.includes("/enterprise/usage?") && path.includes("projectName=studio")) {
      signal = init.signal;
      return pending;
    }
    return api(path, init);
  });
  window.history.replaceState(null, "", "/workspace/app/?view=usage");
  render(<App />);
  await waitFor(() => expect(signal).toBeDefined());
  expect(screen.getByText("正在汇总用量…")).toBeVisible();
  await user.selectOptions(screen.getByLabelText("切换项目"), "commercial");
  expect(await screen.findByText("没有符合条件的记录")).toBeVisible();
  expect(signal?.aborted).toBe(true);
  done(json({ usage: [record], limit: 100, statistics }));
  expect(await screen.findByText("未授权整张账单")).toBeVisible();
  expect(screen.getByText(/仅授权部分数据/)).toBeVisible();
  expect(screen.queryByText("request-studio")).toBeNull();
  expect(screen.queryByRole("region", { name: "按模型汇总" })).toBeNull();
  expect(screen.queryByText("15")).toBeNull();
  expect(screen.queryByText("¥2.000001")).toBeNull();
  noPersonalRequests();
});

it("仅浏览的个人账号保留相同导航，不能通过链接进入 Key 创建表单", async () => {
  const user = userEvent.setup();
  vi.stubGlobal("fetch", (path: string, init: RequestInit) => {
    if (path.endsWith("/auth/session")) return Promise.resolve(json({ ...session, account: { id: "viewer", username: "user" } }));
    if (path.endsWith("/customer/models")) return Promise.resolve(json({ ...catalog, accountOnly: true }));
    return api(path, init);
  });
  window.history.replaceState(null, "", "/workspace/app/?view=keys");
  render(<App />);
  expect(await screen.findByText(/个人 API Key 暂未开放创建/)).toBeVisible();
  expect(screen.queryByText("新建 API Key")).toBeNull();
  expect(screen.queryByRole("button", { name: "企业账单" })).toBeNull();
  await user.click(button("快速接入"));
  expect(screen.getByText("了解 API Key")).toBeVisible();
  expect(api.mock.calls.some(([path]) => path === "/api/customer/keys" || path.includes("/enterprise/"))).toBe(false);
});

it("没有项目或模型权限查询异常时可继续查看平台目录，不显示可调用或个人写操作", async () => {
  const user = userEvent.setup();
  vi.stubGlobal("fetch", (path: string, init: RequestInit) => {
    if (path.includes("/enterprise/overview")) return Promise.resolve(json({ ...summary, projects: [] }));
    return api(path, init);
  });
  render(<App />);
  expect(await screen.findByText(/暂无可查看的企业项目/)).toBeVisible();
  expect(await screen.findByRole("link", { name: "图像模型 模型详情" })).toBeVisible();
  expect(button("项目可用 —")).toBeDisabled();
  await user.click(button("API Keys"));
  expect(screen.queryByRole("textbox", { name: "Key 名称" })).toBeNull();
  expect(screen.queryByText("新建 API Key")).toBeNull();
  noPersonalRequests();
});


it("负责人按项目授权子用户，并可申请独立项目", async () => {
  const user = userEvent.setup();
  let saved: Record<string, unknown> | undefined;
  vi.stubGlobal("fetch", async (path: string, init?: RequestInit) => {
    if (path === "/api/customer/enterprise/members") {
      if (init?.method === "PUT") saved = JSON.parse(String(init.body));
      return json({ revision: 1, members: [] });
    }
    return api(path, init);
  });
  render(<App />);
  await user.click(await screen.findByRole("button", { name: "管理子用户" }));
  await waitFor(() => expect(button("添加子用户")).toBeEnabled());
  await user.click(button("添加子用户"));
  expect(button("保存授权")).toBeDisabled();
  fireEvent.change(screen.getByLabelText("子用户邮箱"), { target: { value: "member@example.test" } });
  await user.click(screen.getByRole("checkbox", { name: /短剧制作/ }));
  fireEvent.change(screen.getByLabelText("负责人当前密码"), { target: { value: crypto.randomUUID() } });
  await user.click(button("保存授权"));
  await screen.findByText(/已保存。请通知/);
  expect(saved).toMatchObject({ email: "member@example.test", projectNames: ["studio"], revision: 1 });
  await user.click(button("关闭子用户管理"));
  await user.click(button("API Keys"));
  await user.click(await screen.findByRole("button", { name: "申请新项目" }));
  expect(screen.getByRole("heading", { name: "申请新项目和首把 Key" })).toBeVisible();
  expect(screen.queryByLabelText("企业全称")).toBeNull();
});

it("子用户可用项目 Key 和查询账单，无开通或管理入口", async () => {
  const user = userEvent.setup();
  vi.stubGlobal("fetch", async (path: string, init?: RequestInit) => {
    if (path === "/api/customer/auth/session") return json({ ...session,
      account: { ...account, enterprise: { ...account.enterprise, isMember: true } } });
    return api(path, init);
  });
  render(<App />);
  await screen.findByText("项目子用户");
  await user.click(button("API Keys"));
  await screen.findByText(/开通或更换 Key 请联系企业负责人/);
  expect(screen.getByText("masked…")).toBeVisible();
  for (const name of ["管理子用户", "申请增发", "申请新项目", "我的申请", "个人工作台"]) {
    expect(screen.queryByRole("button", { name })).toBeNull();
  }
  await user.click(button("企业账单"));
  expect(screen.getByText("原价 ¥3.000001")).toBeVisible();
  expect(api.mock.calls.some(([path]) => path.includes("key-requests"))).toBe(false);
  noPersonalRequests();
});

it.each([false, true])("直连客户通过企业账单查看官 Key，平台费用隔离（有平台项目 %s）", async (mixed) => {
  const requests: string[] = [];
  vi.stubGlobal("fetch", async (path: string, init?: RequestInit) => {
    requests.push(path);
    const url = new URL(path, window.location.href);
    if (url.pathname === "/api/customer/enterprise/overview") return json({ ...summary, arkKeyCount: 1,
      projects: mixed ? summary.projects : [], month: url.searchParams.get("month") || summary.month });
    if (url.pathname === "/api/customer/enterprise/ark-bills") {
      const amounts = { original: "5.000000", discounted: "3.500000", payable: "3.000000" };
      return json({ latest: "2026-12-22", totals: amounts, keys: [{ id: "direct", label: "方舟直连组", cloudProject: "studio",
        ...amounts, lines: 1, days: 1, dueDays: 1, review: "matched", status: "ready" }] });
    }
    return api(path, init);
  });
  render(<App />);
  const billing = await screen.findAllByRole("button", { name: "企业账单" });
  fireEvent.click(billing[0]);
  if (mixed) {
    expect(await screen.findByText("平台项目账单")).toBeVisible();
    expect(screen.queryByText("方舟直连组")).toBeNull();
    fireEvent.click(button("火山官 Key 分账 · 1"));
  }
  expect(await screen.findByText("方舟直连组")).toBeVisible();
  expect(screen.getAllByText("¥3.500000")).toHaveLength(2);
  expect(screen.queryByText("¥2.000001")).toBeNull();
  fireEvent.change(screen.getByLabelText("选择月份"), { target: { value: "2026-11" } });
  await waitFor(() => expect(requests).toContain("/api/customer/enterprise/ark-bills?month=2026-11"));
  if (!mixed) expect(requests.some(p => p.startsWith("/api/customer/enterprise/project?"))).toBe(false);
  noPersonalRequests();
});
