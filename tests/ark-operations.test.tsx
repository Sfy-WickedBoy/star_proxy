import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AdminApiError, type AdminApi } from "../app/admin-api";
import ArkCloudPanel from "../app/ark-cloud-panel";
import ArkKeysPanel from "../app/ark-keys-panel";

const keysUrl = "/api/internal/ark-keys";
const cloudUrl = "/api/internal/ark-cloud";
const totals = { original: "2.000410", discounted: "1.500000", payable: "0.000000" };
const key = { id: "one", label: "编剧组", ownerId: "501", enterpriseId: "film", enterpriseName: "影视团队", cloudProject: "novel",
  hint: "…8139", revision: 2, status: "ready", start: "2026-06-01", review: "pending", snapshot: "a".repeat(64), expected: null,
  lines: 2, days: 1, dueDays: 1, ...totals };
const report = { month: "2026-06", latest: "2026-06-28", configuration: "ready", accounts: ["501"], jobs: [], totals,
  companies: [{ id: "film", name: "影视团队", email: "client@example.test", revision: 4, enabled: true, projects: ["project1"] }], keys: [key] };
const template = { name: "film", policy: "FilmOnly", activate: true, models: { studio: "model-demo" }, available: true };
const target = { template: "film", project: "studio1", username: "editor", ownerId: "501" };
const job = { id: "job01", batchId: "batch01", revision: 7, state: "active", operation: "create", step: "done",
  canSuspend: true, ...target, ...template };
const tasks = { configuration: "ready", accounts: ["501", "502"].map(ownerId => ({ ownerId, templates: [template] })), jobs: [job] };
const change = (label: string | RegExp, value: string) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const buttons = (label: string | RegExp) => screen.getByRole("button", { name: label });
const submit = (name: string) => fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name }));
const fill = () => {
  change("当前管理员密码", "local-test");
  return screen.getByLabelText("当前管理员密码");
};

describe("官 Key 与分账", () => {
  it("登记资源仅关联指定企业和项目，默认不披露原价、折后、应付", async () => {
    const api = vi.fn<AdminApi>().mockResolvedValueOnce({ ...report, keys: [] }).mockResolvedValueOnce({}).mockResolvedValue(report);
    render(<ArkKeysPanel adminApi={api} onCompanies={vi.fn()} />);
    await screen.findByText("尚未登记官 Key");
    fireEvent.click(buttons("登记官 Key"));
    expect(screen.getByLabelText(/关联本地项目/)).toBeDisabled();
    change("方舟资源 ID", "resource-id-8139");
    change("方舟项目名", "novel");
    change("客户可见名称", "编剧组");
    change(/授权企业/, "film");
    change(/关联本地项目/, "project1");
    change("归属起日", key.start);
    const input = fill();
    submit("登记官 Key");
    expect(input).toHaveValue("");
    expect(await screen.findByText("仅管理员")).toBeVisible();
    expect(api.mock.calls[1][0]).toBe(keysUrl);
    expect(JSON.parse(String(api.mock.calls[1][1]?.body))).toEqual({
      ownerId: "501", resourceId: "resource-id-8139", cloudProject: "novel", label: "编剧组", projectName: "project1",
      enterpriseId: "film", enterpriseRevision: 4, start: key.start, currentPassword: "local-test",
    });
  });

  it("查账授权必须显式勾选，撤销使用新版本并提示边界", async () => {
    const api = vi.fn<AdminApi>().mockResolvedValueOnce(report).mockResolvedValueOnce({})
      .mockResolvedValueOnce({ ...report, keys: [{ ...key, shared: true, revision: 3 }] }).mockResolvedValueOnce({}).mockResolvedValue(report);
    render(<ArkKeysPanel adminApi={api} onCompanies={vi.fn()} />);
    fireEvent.click(await screen.findByText("授权查账"));
    expect(screen.getByText(/client@example.test/)).toBeVisible();
    fill();
    submit("授权客户查账");
    expect(api).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByLabelText(/披露归属期内的火山原价、折后、应付金额/));
    submit("授权客户查账");
    fireEvent.click(await screen.findByText("撤回授权"));
    expect(screen.getByText(/火山调用权限不变/)).toBeVisible();
    fill();
    submit("撤回查账授权");
    await screen.findByText("仅管理员");
    expect(api.mock.calls[1][0]).toBe(keysUrl + "/one/change");
    expect(JSON.parse(String(api.mock.calls[1][1]?.body))).toMatchObject({
      operation: "share", confirmAmounts: true, enterpriseRevision: 4, revision: 2,
    });
    expect(JSON.parse(String(api.mock.calls[3][1]?.body))).toMatchObject({ operation: "hide", revision: 3 });
  });

  it("展示失败快照、零应付与整月导出，确认以最新快照为准", async () => {
    const details = { ...key, calendar: [{ day: "2026-06-01", status: "failed", error: "scope" }],
      details: [{ day: "2026-06-01", model: "DeepSeek", item: "输入", usage: null, stale: true, ...totals }] };
    const api = vi.fn<AdminApi>().mockResolvedValueOnce(report).mockResolvedValueOnce({ ...report, keys: [details] })
      .mockRejectedValueOnce(new AdminApiError("导出失败", 500))
      .mockRejectedValueOnce(new AdminApiError("账单已修订", 409));
    render(<ArkKeysPanel adminApi={api} onCompanies={vi.fn()} />);
    fireEvent.click(await screen.findByText("查看分账"));
    expect(await screen.findByText(/请核对主账号、资源/)).toBeVisible();
    expect(screen.getByText("沿用上次结果")).toBeVisible();
    expect(within(screen.getByRole("table")).getByText(totals.payable)).toBeVisible();
    fireEvent.click(buttons("导出 CSV"));
    expect(await screen.findByText("导出失败")).toBeVisible();
    expect(api.mock.calls[2][0]).toBe(keysUrl + "?month=2026-06&keyId=one&export=true");
    fireEvent.keyDown(window, { key: "Escape" });
    fireEvent.click(buttons("核对应付"));
    change("火山核对值（元）", "0.000001");
    const input = fill();
    submit("核对应付金额");
    expect(await screen.findByText("账单已修订")).toBeVisible();
    expect(input).toHaveValue("");
    expect(api.mock.calls[3][0]).toBe(keysUrl + "/one/review");
    expect(JSON.parse(String(api.mock.calls[3][1]?.body))).toMatchObject({
      expected: "0.000001", month: report.month, revision: 2, snapshot: key.snapshot,
    });
  });

  it("配置缺失时引导创建查账企业，重试后可按日期补拉", async () => {
    const api = vi.fn<AdminApi>().mockRejectedValueOnce(new AdminApiError("forbidden", 403))
      .mockResolvedValueOnce({ ...report, accounts: [], companies: [], keys: [], configuration: "disabled" })
      .mockResolvedValueOnce(report).mockResolvedValueOnce({ days: 28 })
      .mockResolvedValue({ ...report, jobs: [{ day: "2026-06-01", state: "queued" }] });
    const visit = vi.fn();
    render(<ArkKeysPanel adminApi={api} onCompanies={visit} />);
    await screen.findByText(/没有操作权限/);
    fireEvent.click(buttons("重试"));
    fireEvent.click(await screen.findByText(/前往企业客户/));
    expect(visit).toHaveBeenCalledOnce();
    expect(buttons("登记官 Key")).toBeDisabled();
    expect(buttons("补拉分账")).toBeDisabled();
    fireEvent.click(buttons("刷新官 Key"));
    await screen.findByText("查看分账");
    fireEvent.click(buttons("补拉分账"));
    fill();
    submit("补拉火山分账");
    await screen.findByText(/正在补拉 1 天/);
    expect(api.mock.calls[3][0]).toBe(keysUrl + "/sync");
    expect(JSON.parse(String(api.mock.calls[3][1]?.body))).toMatchObject({ start: "2026-06-01", end: report.latest });
  });
});

describe("火山云端开户", () => {
  it("复制配置只沿用模板，跨账号清单先预览再通过口令和动态码提交批次", async () => {
    const targets = [{ ...target, project: "film2", username: "editor2" }, { ...target, ownerId: "502", project: "film3", username: "editor3" }];
    const api = vi.fn<AdminApi>().mockResolvedValueOnce(tasks)
      .mockResolvedValueOnce({ batchId: "new-batch", plan: targets.map(t => ({ ...t, ...template })) })
      .mockResolvedValueOnce({ count: 2 }).mockResolvedValue(tasks);
    render(<ArkCloudPanel adminApi={api} />);
    fireEvent.click(await screen.findByText("复制配置"));
    expect(screen.getByLabelText(/项目名，IAM 用户名/)).toHaveValue("");
    change(/项目名，IAM 用户名/, "invalid");
    submit("预览开户清单");
    await screen.findByText(/第 1 行有误/);
    expect(api).toHaveBeenCalledTimes(1);
    change(/项目名，IAM 用户名/, "film2，editor2\nfilm3\teditor3\t502\tfilm");
    submit("预览开户清单");
    await screen.findByText(/模型开通作用于整个火山主账号/);
    expect(api.mock.calls[1][0]).toBe(cloudUrl + "/preview");
    expect(JSON.parse(String(api.mock.calls[1][1]?.body))).toEqual({ targets });
    fireEvent.click(screen.getByLabelText(/已核对全部目标/));
    const input = fill();
    change("验证器动态码", "12345");
    submit("确认批量开户（2 项）");
    expect(api).toHaveBeenCalledTimes(2);
    change("验证器动态码", "123456");
    submit("确认批量开户（2 项）");
    expect(input).toHaveValue("");
    expect(screen.getByLabelText("验证器动态码")).toHaveValue("");
    await screen.findByText(/共 2 项/);
    expect(api.mock.calls[2][0]).toBe(cloudUrl + "/submit");
    expect(JSON.parse(String(api.mock.calls[2][1]?.body))).toEqual({
      currentPassword: "local-test", totpCode: "123456", confirmCloudChanges: true, batchId: "new-batch",
    });
  });

  it("结果未知时先核实，不直接继续，批量只读核实携带版本", async () => {
    const api = vi.fn<AdminApi>().mockResolvedValueOnce({ ...tasks, jobs: [
      { ...job, state: "review", step: "activate", error: "network" }, { ...job, id: "job02", project: "studio2" },
    ] }).mockResolvedValueOnce({ count: 2 }).mockResolvedValue(tasks);
    render(<ArkCloudPanel adminApi={api} />);
    await screen.findByText(/云端连接中断/);
    expect(screen.queryByText("继续执行")).toBeNull();
    fireEvent.click(screen.getByLabelText("选择 501 studio1"));
    fireEvent.click(screen.getByLabelText("选择 501 studio2"));
    fireEvent.click(within(screen.getByText("已选 2 项").parentElement!).getByText("核实云端"));
    await screen.findByText(/只读检查项目/);
    fireEvent.click(screen.getByLabelText(/已核对全部目标/));
    fill();
    change("验证器动态码", "123456");
    submit("核实云端（2 项）");
    await waitFor(() => expect(api.mock.calls[1][0]).toBe(cloudUrl + "/manage"));
    expect(JSON.parse(String(api.mock.calls[1][1]?.body))).toMatchObject({
      action: "inspect", jobs: [{ id: "job01", revision: 7 }, { id: "job02", revision: 7 }],
    });
  });

  it("未配置时不允许提交", async () => {
    const api = vi.fn<AdminApi>().mockResolvedValue({ configuration: "disabled", accounts: [], jobs: [] });
    render(<ArkCloudPanel adminApi={api} />);
    expect(await screen.findByText("尚未配置开户身份")).toBeVisible();
    expect(buttons("批量开户")).toBeDisabled();
  });
});
