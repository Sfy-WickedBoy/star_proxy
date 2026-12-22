import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { AdminApiError, type AdminApi } from "../app/admin-api";
import BillingPanel from "../app/billing-panel";
import EnterpriseCreditPanel from "../app/enterprise-credit";

const path = "/api/internal/billing/credits";
const project = {
  name: "demo", displayName: "动画", monthly: true, keyGroups: [{ customerRef: "team", count: 3 }],
  models: [
    { model: "seedance", automatic: true, units: ["video_second", "request"] },
    { model: "text", automatic: false, units: ["tokens", "request"] },
  ],
};
const account = {
  id: "ec_test", name: "测试企业", enabled: true, revision: 3, limitYuan: "5000.000000",
  openingYuan: "1000", dailyPlanYuan: "500", peakTenMinutesYuan: "100", throttle: false, costBps: 10000,
  scopes: [{ projectName: "demo", customerRef: "team" }], rules: [],
  unpaidYuan: "3000", reservedYuan: "200", usedYuan: "4200", availableYuan: "800",
  todayYuan: "100", lastTenMinutesYuan: "50", reviewCount: 1,
};
const overview = { projects: [project], accounts: [account], webhook: false };
const entry = {
  requestId: "vid_123", model: "seedance", keyPrefix: "masked…", projectName: "demo",
  createdAt: 1800000000, state: "review", reason: "usage_unknown", reserveYuan: "55", costYuan: null,
  statementId: null, canRegisterPayment: false,
};
const button = (name: string) => screen.getByRole("button", { name });
const field = (name: string, value: string) => fireEvent.change(screen.getByLabelText(name), { target: { value } });

describe("企业授信", () => {
  it("加载时不可写，权限失败可刷新，空项目不能误建账户", async () => {
    const api = vi.fn<AdminApi>().mockRejectedValueOnce(new AdminApiError("forbidden", 403))
      .mockResolvedValue({ projects: [], accounts: [], webhook: false });
    render(<EnterpriseCreditPanel adminApi={api} />);
    expect(button("刷新企业授信")).toBeDisabled();
    expect(await screen.findByRole("alert")).toHaveTextContent("仅普通管理员");
    await userEvent.click(button("刷新企业授信"));
    expect(await screen.findByText("尚未设置授信")).toBeVisible();
    expect(button("新增授信")).toBeDisabled();
  });

  it("仅给企业 Key 授信，历史项目失去资格后须先移除或更换", async () => {
    const api = vi.fn<AdminApi>().mockResolvedValue({
      ...overview, accounts: [{ ...account, scopes: [...account.scopes, { projectName: "old-personal", customerRef: null }] }],
    });
    const user = userEvent.setup();
    render(<EnterpriseCreditPanel adminApi={api} />);
    expect(await screen.findByText(/个人 Key 使用个人钱包/)).toBeVisible();
    expect(await screen.findByText("old-personal · 整项目 · 不可授信")).toBeVisible();
    expect(screen.getByText("demo · team")).toBeVisible();
    await user.click(await screen.findByRole("button", { name: "编辑授信" }));
    expect(screen.getByText(/整项目仅覆盖当前和以后签发的企业 Key/)).toBeVisible();
    expect(screen.getByText(/已有项目不再符合企业授信条件/)).toBeVisible();
    expect(screen.getByRole("option", { name: "old-personal · 不可授信" })).toBeDisabled();
    expect(button("保存并启用保护")).toBeDisabled();
    await user.click(button("移除范围 2"));
    expect(screen.queryByText(/已有项目不再符合企业授信条件/)).not.toBeInTheDocument();
    expect(button("保存并启用保护")).toBeEnabled();
    expect(api).toHaveBeenCalledTimes(1);
  });

  it("使用未启用的试算值，选择客户范围、添加成本、核对阈值并验证密码", async () => {
    let attempt = 0;
    const user = userEvent.setup();
    const api = vi.fn<AdminApi>(async (url, options) => {
      expect(url).toBe(path);
      if (!options?.method) return { ...overview, accounts: attempt > 1 ? [account] : [] };
      if (++attempt === 1) throw new Error("授信范围重复");
      return account;
    });
    render(<EnterpriseCreditPanel adminApi={api} />);
    await screen.findByText("尚未设置授信");
    expect(screen.getByText(/未配置站外通知/)).toBeVisible();
    await user.click(button("新增授信"));
    expect(screen.getByLabelText("启用授信保护")).not.toBeChecked();
    expect(screen.getByLabelText("授信上限（元）")).toHaveValue(5000);
    await user.click(screen.getByLabelText("启用授信保护"));
    expect(button("保存并启用保护")).toBeDisabled();
    await user.click(button("添加项目"));
    await user.selectOptions(screen.getByLabelText("项目 1"), "demo");
    await user.selectOptions(screen.getByLabelText("客户范围 1"), "team");
    expect(screen.getByText(/以下模型缺少采购价/)).toHaveTextContent("text");
    expect(screen.getByText(/使用方舟参考价/)).toHaveTextContent("seedance");
    await user.selectOptions(screen.getByLabelText("选择模型采购价"), "text");
    await user.click(button("添加采购价"));
    expect(screen.queryByText(/以下模型缺少采购价/)).not.toBeInTheDocument();
    field("账户名称", "试算");
    field("正常日成本（元）", "500");
    field("启用前仍需垫付（元）", "1000");
    field("单次预占（元）", "5");
    field("每百万输入 Token（元）", "0");
    field("每百万输出 Token（元）", "2");
    field("方舟参考价采购比例（%）", "90");
    expect(screen.getByText(/可覆盖 8 个生产日/)).toHaveTextContent("¥4,000.00");
    field("距下一次回款的生产日（仅试算）", "20");
    expect(screen.getByText(/扣除已有占用后还差/)).toHaveTextContent("¥6,000.00");
    field("距下一次回款的生产日（仅试算）", "7");
    expect(screen.getByText(/回款前还剩/)).toHaveTextContent("¥500.00");
    expect(screen.getByText(/当日达到/)).toHaveTextContent("¥650.00");
    await user.click(screen.getByLabelText(/近 10 分钟超过三倍峰值/));
    field("当前管理员密码", "dummy");
    await user.click(button("保存并启用保护"));
    expect(await screen.findByRole("alert")).toHaveTextContent("授信范围重复");
    expect(screen.getByLabelText("当前管理员密码")).toHaveValue("");
    field("当前管理员密码", "dummy");
    await user.click(button("保存并启用保护"));
    expect(await screen.findByText(/已启用授信保护/)).toBeVisible();
    const writes = api.mock.calls.filter(([, options]) => options?.method === "POST");
    expect(writes).toHaveLength(2);
    expect(JSON.parse(String(writes[1][1]?.body))).not.toHaveProperty("productionDays");
    expect(JSON.parse(String(writes[1][1]?.body))).toMatchObject({
      enabled: true, scopes: account.scopes, name: "试算", revision: 0, costBps: 9000, throttle: true,
      openingYuan: "1000", rules: [{ model: "text", unit: "tokens", unitPriceYuan: "2", inputPriceYuan: "0", reserveYuan: "5" }],
    });
  });

  it("金额恰好达到三倍峰值时与后端按微元判断的结果一致", async () => {
    const api = vi.fn<AdminApi>().mockResolvedValue({
      ...overview, accounts: [{ ...account, peakTenMinutesYuan: "0.100000", lastTenMinutesYuan: "0.300000" }],
    });
    render(<EnterpriseCreditPanel adminApi={api} />);
    expect(await screen.findByText("短时高峰")).toBeVisible();
  });

  it("按客户检索，修改时携带版本且关闭保护有明确提示", async () => {
    const api = vi.fn<AdminApi>(async (_, options) => options?.method ? account : overview);
    const user = userEvent.setup();
    render(<EnterpriseCreditPanel adminApi={api} />);
    await screen.findByText("接近上限");
    field("搜索授信账户", "other");
    expect(screen.getByText("没有匹配的账户")).toBeVisible();
    field("搜索授信账户", "TEAM");
    await user.click(button("编辑授信"));
    await user.click(screen.getByLabelText("启用授信保护"));
    expect(screen.getByText(/已记录的占用会保留/)).toBeVisible();
    field("当前管理员密码", "dummy");
    await user.click(button("保存为未启用"));
    expect(await screen.findByText(/当前未启用拦截/)).toBeVisible();
    const write = api.mock.calls.find(([url]) => url === path + "/" + account.id);
    expect(write?.[1]?.method).toBe("PUT");
    expect(JSON.parse(String(write?.[1]?.body))).toMatchObject({ revision: 3, enabled: false, limitYuan: "5000" });
  });

  it("仅提示当前开启月结且未被启用账户覆盖的 Key，整项目范围覆盖所有编号", async () => {
    const groups = [...project.keyGroups, { customerRef: null, count: 2 }];
    const api = vi.fn<AdminApi>().mockResolvedValue({ webhook: true,
      projects: [{ ...project, keyGroups: groups }, { ...project, name: "whole", keyGroups: groups },
        { ...project, name: "off", monthly: false }],
      accounts: [account, { ...account, id: "disabled", enabled: false, scopes: [{ projectName: "demo", customerRef: null }] },
        { ...account, id: "whole", scopes: [{ projectName: "whole", customerRef: null }] }],
    });
    render(<EnterpriseCreditPanel adminApi={api} />);
    await userEvent.click(await screen.findByText("有 2 把活跃的月结 Key 未纳入授信保护"));
    expect(screen.getByText("demo · 未登记客户编号 · 2 把")).toBeVisible();
  });

  it("从风险告警直达账本，按需查看历史峰值，处理未知成本和线下回款", async () => {
    const base = path + "/" + account.id;
    const api = vi.fn<AdminApi>(async (url, options) => {
      if (url === path) return overview;
      if (url === base + "/days") return { items: [{ date: "2026-12-20", requests: 2, costYuan: "87", pendingYuan: "5", peakTenMinutesYuan: "92" }] };
      if (url.endsWith("/resolve")) {
        expect(options?.method).toBe("POST");
        return { state: JSON.parse(String(options?.body)).action === "confirm_cost" ? "unpaid" : "paid" };
      }
      if (url.includes("state=paid")) return { account, total: 0, items: [] };
      if (url.includes("offset=20")) return { account, total: 21, items: [{ ...entry, requestId: "vid_456", state: "unpaid", reason: null, canRegisterPayment: true }] };
      return { account, total: 21, items: [entry, { ...entry, requestId: "vid_789", state: "unpaid", reason: null, statementId: "st" }] };
    });
    const user = userEvent.setup();
    render(<BillingPanel projects={[]} adminApi={api} initialCreditId={account.id} />);
    await screen.findByText("月度账单待支付");
    expect(api.mock.calls.map(([url]) => url)).toEqual([path, base + "/entries?state=all&offset=0&limit=20"]);
    expect(screen.queryByText("登记线下回款")).not.toBeInTheDocument();
    await user.click(button("查看近 14 天成本和峰值"));
    expect(await screen.findByText("¥92.00")).toBeVisible();
    await user.click(button("核对成本"));
    expect(button("确认核对结果")).toBeDisabled();
    expect(button("下一页")).toBeDisabled();
    await user.selectOptions(screen.getByLabelText("核对结果"), "confirm_cost");
    field("已核实采购成本（元）", "12.5");
    field("当前管理员密码", "dummy");
    await user.click(button("确认核对结果"));
    expect(await screen.findByText(/已登记采购成本/)).toBeVisible();
    await user.click(await screen.findByLabelText("下一页"));
    await user.click(await screen.findByText("登记线下回款"));
    field("当前管理员密码", "dummy");
    await user.click(button("确认已回款"));
    expect(await screen.findByText(/已释放本笔占用/)).toBeVisible();
    await waitFor(() => expect(button("已回款")).toBeEnabled());
    await user.click(button("已回款"));
    expect(await screen.findByText("暂无匹配记录")).toBeVisible();
    const writes = api.mock.calls.filter(([url]) => url.endsWith("/resolve"));
    expect(writes.map(([url]) => url)).toEqual(["vid_123", "vid_456"].map((id) => base + "/entries/" + id + "/resolve"));
    expect(writes.map(([, options]) => JSON.parse(String(options?.body)).action)).toEqual(["confirm_cost", "external_payment"]);
  });
});
