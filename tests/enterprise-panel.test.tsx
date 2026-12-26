import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import EnterprisePanel from "../app/enterprise-panel";
import { operatorNavGroups, superAdminNavGroups } from "../app/admin-sections";

const key = (name: string, customerRef: string | null, owner?: string) =>
  ({ id: name, name, customerRef, owner, keyPrefix: "masked…", status: "active" });
const data = {
  emailConfigured: true, enterprises: [],
  projects: [
    { name: "studio", displayName: "工作室", keys: [key("视频服务", "C-01")] },
    { name: "shared", displayName: "共用项目", keys: [key("广告服务", "C-02"), key("搜索服务", "C-03"), key("未登记服务", null), key("其他", "C-02", "other")] },
  ],
};

it("普通管理员在一份授权里选择多个项目，支持跨客户编号授权，保留企业隔离", async () => {
  expect(operatorNavGroups.flatMap((g) => g.items).some((i) => i.id === "enterprises")).toBe(true);
  expect(superAdminNavGroups.flatMap((g) => g.items).some((i) => i.id === "enterprises")).toBe(false);
  const api = vi.fn().mockResolvedValueOnce(data).mockResolvedValueOnce({ id: "saved" }).mockResolvedValue(data);
  const user = userEvent.setup();
  render(<EnterprisePanel adminApi={api} />);
  expect(await screen.findByText("暂无企业客户")).toBeVisible();
  await user.click(screen.getByText("新增企业"));
  const save = screen.getByText("保存授权");
  expect(save).toBeDisabled();
  await user.type(screen.getByLabelText("企业名称"), "示例影视");
  await user.type(screen.getByLabelText("负责人登录邮箱"), "film@example.test");
  await user.click(screen.getByRole("checkbox", { name: /视频服务/ }));
  const billing = screen.getByRole("checkbox", { name: /确认该项目/ });
  expect(billing).not.toBeChecked();
  await user.click(billing);
  await user.click(screen.getByRole("checkbox", { name: /广告服务/ }));
  await user.click(screen.getByRole("checkbox", { name: /搜索服务/ }));
  await user.click(screen.getByRole("checkbox", { name: /未登记服务/ }));
  expect(screen.getByRole("checkbox", { name: /整项目授权需/ })).toBeDisabled();
  expect(screen.getByRole("checkbox", { name: /已授权给 未知企业/ })).toBeDisabled();
  await user.type(screen.getByLabelText("当前管理员密码"), "mock");
  await user.click(save);
  expect(await screen.findByText(/已保存授权/)).toBeVisible();
  expect(api.mock.calls[1][0]).toBe("/api/internal/enterprises");
  expect(api.mock.calls[1][1].method).toBe("POST");
  expect(JSON.parse(api.mock.calls[1][1].body)).toMatchObject({
    email: "film@example.test", enabled: true, revision: 0,
    projects: [{ projectName: "studio", keyIds: ["视频服务"], fullProject: true },
      { projectName: "shared", keyIds: ["广告服务", "搜索服务", "未登记服务"], fullProject: false }],
  });
});

it("标明已保存的授权企业并禁止重复授权", async () => {
  const company = { id: "other", name: "星河影视", email: "other@example.test", enabled: true,
    revision: 1, projects: [{ projectName: "shared", keyIds: ["其他"], fullProject: false }] };
  const user = userEvent.setup();
  render(<EnterprisePanel adminApi={vi.fn().mockResolvedValue({ ...data, enterprises: [company] })} />);
  await user.click(await screen.findByText("新增企业"));
  expect(screen.getByRole("checkbox", { name: /已授权给 星河影视/ })).toBeDisabled();
  expect(screen.getByRole("checkbox", { name: /视频服务.*未授权/ })).toBeEnabled();
});

it("授权变更冲突保留选择、清空再认证字段，加载失败可以重试", async () => {
  const saved = { ...data, emailConfigured: false, enterprises: [{
    id: "existing", name: "客户", email: "company@example.test", revision: 4, enabled: true,
    projects: [{ projectName: "studio", keyIds: ["视频服务"], fullProject: true, billingAvailable: false }],
  }] };
  const api = vi.fn().mockRejectedValueOnce(new Error("无权访问")).mockResolvedValueOnce(saved)
    .mockRejectedValueOnce(new Error("企业已更新，请刷新"));
  const user = userEvent.setup();
  render(<EnterprisePanel adminApi={api} />);
  expect(await screen.findByRole("alert")).toHaveTextContent("无权访问");
  await user.click(screen.getByLabelText("刷新企业客户"));
  expect(await screen.findByText(/整项目账单已隐藏/)).toBeVisible();
  expect(screen.getByText(/尚未启用邮箱登录/)).toBeVisible();
  await user.click(screen.getByText("编辑授权"));
  expect(screen.getByRole("checkbox", { name: /确认该项目/ })).not.toBeChecked();
  await user.click(screen.getByLabelText("启用企业工作台"));
  await user.type(screen.getByLabelText("当前管理员密码"), "mock");
  await user.click(screen.getByText("保存并暂停访问"));
  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("企业已更新"));
  expect(screen.getByLabelText("当前管理员密码")).toHaveValue("");
  expect(api.mock.calls[2][0]).toBe("/api/internal/enterprises/existing");
  expect(api.mock.calls[2][1].method).toBe("PUT");
  expect(JSON.parse(api.mock.calls[2][1].body)).toMatchObject({ revision: 4, enabled: false });
  expect(screen.getByRole("checkbox", { name: /视频服务/ })).toBeChecked();
});


it("普通管理员展开审批记录后核验许可并提交审批", async () => {
  const api = vi.fn().mockResolvedValueOnce(data).mockResolvedValueOnce({ items: [{
    id: "req", company: "测试公司", project_name: "studio", status: "pending", purpose: "企业内部使用",
    contact: "负责人", signed_at: "2030-01-01", commitment: "同意承诺",
  }] }).mockResolvedValueOnce({ status: "approved" }).mockResolvedValue({ items: [] });
  const user = userEvent.setup();
  render(<EnterprisePanel adminApi={api} />);
  await user.click(await screen.findByText("企业视频授权"));
  await user.click(await screen.findByText(/测试公司 · studio/));
  await user.type(screen.getByLabelText("上游许可编号"), "ref-1");
  await user.click(screen.getByLabelText("已核验上游许可及适用范围"));
  await user.selectOptions(screen.getByLabelText("审批决定"), "approved");
  const input = screen.getByLabelText("授权截止（本地时间）") as HTMLInputElement;
  input.value = "2099-05-01T10:00";
  await user.type(screen.getByPlaceholderText("当前管理员密码"), "mock");
  await user.click(screen.getByText("确认操作"));
  expect(await screen.findByText("暂无申请")).toBeVisible();
  expect(api.mock.calls[2][0]).toBe("/api/internal/enterprises/access/req");
  expect(JSON.parse(api.mock.calls[2][1].body)).toMatchObject({
    decision: "approved", confirmed: true, permission: "ref-1", expires: Date.parse("2099-05-01T10:00") / 1000,
  });
});

it("已批准记录收起撤销操作时清空密码，确认后只提交撤销决定和密码", async () => {
  const api = vi.fn().mockResolvedValueOnce(data).mockResolvedValueOnce({ items: [{
    id: "active", company: "测试公司", project_name: "studio", status: "approved",
    expires: 4102444800, commitment: "同意承诺",
  }] }).mockResolvedValueOnce({ status: "revoked" }).mockResolvedValue({ items: [] });
  const user = userEvent.setup();
  render(<EnterprisePanel adminApi={api} />);
  await user.click(await screen.findByText("企业视频授权"));
  await user.click(await screen.findByText(/测试公司 · studio/));
  expect(screen.queryByLabelText("当前管理员密码")).toBeNull();
  await user.click(screen.getByText("撤销授权"));
  await user.type(screen.getByLabelText("当前管理员密码"), "mock");
  await user.click(screen.getByText("取消"));
  await user.click(screen.getByText("撤销授权"));
  const password = screen.getByLabelText("当前管理员密码");
  expect(password).toHaveValue("");
  await user.type(password, "mock");
  await user.click(screen.getByText("确认撤销"));
  expect(await screen.findByText("暂无申请")).toBeVisible();
  expect(api.mock.calls[2][0]).toBe("/api/internal/enterprises/access/active");
  expect(JSON.parse(api.mock.calls[2][1].body)).toEqual({ decision: "revoked", currentPassword: "mock" });
});

it("只查方舟分账时显式开通企业，不默认授予任何平台 Key", async () => {
  const api = vi.fn().mockResolvedValueOnce(data).mockResolvedValueOnce({ id: "direct" }).mockResolvedValue(data);
  const user = userEvent.setup();
  render(<EnterprisePanel adminApi={api} />);
  await user.click(await screen.findByText("新增企业"));
  expect(screen.getByText("保存授权")).toBeDisabled();
  await user.type(screen.getByLabelText("企业名称"), "直连企业");
  await user.type(screen.getByLabelText("负责人登录邮箱"), "company@example.test");
  await user.click(screen.getByLabelText("仅开通官 Key 独立查账"));
  expect(screen.queryByLabelText("搜索项目或 Key")).toBeNull();
  expect(screen.getByText(/单独授权三列金额/)).toBeVisible();
  await user.type(screen.getByLabelText("当前管理员密码"), "local-only");
  await user.click(screen.getByText("保存授权"));
  expect(await screen.findByText(/已保存授权/)).toBeVisible();
  expect(JSON.parse(api.mock.calls[1][1].body)).toMatchObject({
    email: "company@example.test", billsOnly: true, projects: [], revision: 0,
  });
});
