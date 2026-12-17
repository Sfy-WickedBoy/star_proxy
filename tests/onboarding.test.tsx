import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import OnboardingPanel from "../app/onboarding-panel";
import { endpoint, parseImport, template, type Order, type Workspace } from "../app/onboarding";

const base: Workspace = {
  orders: [], rateEnabled: true, references: [{ ref: "example-account", projectName: "example-film" }],
  models: [{ model: "glm-5.2", displayName: "GLM 5.2", modality: "text", defaultQps: 5, maxQps: 50 }],
};
function order(stage: Order["stage"]): Order {
  return { id: "form-1", spec: template, stage, keyId: null, channelId: null, createdAt: "", updatedAt: "" };
}
function setup(supervisor = true) {
  const adminApi = vi.fn();
  const changed = vi.fn();
  const show = () => render(<OnboardingPanel supervisor={supervisor} adminApi={adminApi} onChanged={changed} />);
  return { adminApi, changed, show, user: userEvent.setup() };
}
function upload(data: unknown) {
  const file = new File([JSON.stringify(data)], "order.json", { type: "application/json" });
  return Object.assign(file, { text: async () => JSON.stringify(data) });
}

describe("客户开通中心", () => {
  it("模板和表单共用预览，未确认前不提交，上传禁止的字段不会发送请求", async () => {
    const { adminApi, show, user } = setup();
    adminApi.mockResolvedValueOnce(base).mockImplementation(async (path, init) => {
      const spec = JSON.parse(init.body);
      return path === endpoint + "/preview" ? { spec } : { order: { ...order("project"), spec } };
    });
    show();
    expect(await screen.findByText("暂无开通单")).toBeVisible();
    const fileInput = screen.getByLabelText("选择开通单文件");
    await user.upload(fileInput, upload({ ...template, password: "forbidden" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("请移除密码");
    expect(document.body.textContent).not.toContain("forbidden");
    expect(adminApi).toHaveBeenCalledTimes(1);
    await user.upload(fileInput, upload(template));
    expect(await screen.findByLabelText("客户名称")).toHaveValue(template.customerName);
    expect(screen.getByLabelText("火山项目名")).toHaveValue("example-film");
    expect(screen.getByLabelText("各模型推理 QPS")).toHaveValue(3);
    expect(screen.getByLabelText("查询 QPM")).toHaveValue("60");
    await user.selectOptions(screen.getByLabelText("来源 IP 策略"), "allowlist");
    await user.type(screen.getByLabelText("客户服务器公网出口 IP"), "203.0.113.9{Enter}2001:db8::/48");
    await user.click(screen.getByRole("button", { name: /校验并预览/ }));
    expect(await screen.findByText("核对开通单")).toBeVisible();
    expect(adminApi).toHaveBeenCalledTimes(2);
    expect(adminApi.mock.calls[1][0]).toBe(endpoint + "/preview");
    expect(JSON.parse(adminApi.mock.calls[1][1].body)).toMatchObject({
      ...template, access: { mode: "allowlist", allowedIps: ["203.0.113.9", "2001:db8::/48"] },
    });
    await user.click(screen.getByRole("button", { name: "返回修改" }));
    expect(screen.getByLabelText("客户名称")).toHaveValue(template.customerName);
    await user.click(screen.getByRole("button", { name: /校验并预览/ }));
    await user.click(await screen.findByRole("button", { name: "提交开通单" }));
    expect(await screen.findByText("等待普通管理员确认项目。")).toBeVisible();
    expect(adminApi.mock.calls[3][0]).toBe(endpoint);
    expect(screen.queryByRole("button", { name: "确认创建项目" })).toBeNull();
  });

  it("手工新建按引用选择项目，保留校验失败的输入", async () => {
    const { adminApi, show, user } = setup();
    adminApi.mockResolvedValueOnce(base).mockRejectedValueOnce(new Error("项目不存在"));
    show();
    await user.click(await screen.findByRole("button", { name: "新建开通单" }));
    expect(screen.getByRole("button", { name: "校验并预览" })).toBeDisabled();
    await user.type(screen.getByLabelText("客户名称"), "测试客户");
    await user.type(screen.getByLabelText("客户编号"), "C-20");
    await user.type(screen.getByLabelText("业务 Key 名称"), "应用");
    await user.selectOptions(screen.getByLabelText("火山凭证引用"), "example-account");
    await user.click(screen.getByRole("checkbox", { name: /GLM 5.2/ }));
    await user.click(screen.getByRole("button", { name: "校验并预览" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("项目不存在");
    expect(screen.getByLabelText("客户名称")).toHaveValue("测试客户");
    expect(JSON.parse(adminApi.mock.calls[1][1].body).access).toEqual({ mode: "pending", allowedIps: [] });
  });

  it("普通管理员可确认项目，不能创建上游渠道", async () => {
    const { adminApi, show, user, changed } = setup(false);
    adminApi.mockResolvedValueOnce({ ...base, orders: [order("project")] }).mockResolvedValueOnce({ order: order("channel") });
    show();
    await user.click(await screen.findByRole("button", { name: "确认创建项目" }));
    expect(adminApi.mock.calls[1][0]).toBe(endpoint + "/form-1/project");
    expect(changed).toHaveBeenCalledTimes(1);
    expect(screen.getByText("等待超级管理员授权渠道。")).toBeVisible();
    expect(screen.queryByText("导入 JSON")).toBeNull();
    expect(screen.queryByLabelText("当前管理员密码")).toBeNull();
  });

  it("渠道授权必须重新验证，提交后清除密码和动态码，支持撤销确认", async () => {
    const { adminApi, show, user } = setup();
    adminApi.mockResolvedValueOnce({ ...base, orders: [order("channel")] }).mockRejectedValueOnce(new Error("动态验证码错误"))
      .mockResolvedValueOnce({ order: order("cancelled") });
    show();
    await user.type(await screen.findByLabelText("当前管理员密码"), "mocked");
    await user.type(screen.getByLabelText("验证器动态码"), "123456");
    await user.click(screen.getByRole("button", { name: "授权并创建渠道" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("动态验证码错误");
    expect(screen.getByLabelText("当前管理员密码")).toHaveValue("");
    expect(screen.getByLabelText("验证器动态码")).toHaveValue("");
    await user.click(screen.getByRole("button", { name: "撤销开通单" }));
    await user.type(screen.getByLabelText("当前管理员密码"), "mocked");
    await user.type(screen.getByLabelText("验证器动态码"), "123456");
    await user.click(screen.getByRole("button", { name: "确认撤销" }));
    expect(adminApi.mock.calls[2][0]).toBe(endpoint + "/form-1/cancel");
    expect(JSON.parse(adminApi.mock.calls[2][1].body).stage).toBe("channel");
    expect(await screen.findByText(/开通单已撤销/)).toBeVisible();
  });

  it("等待 IP 禁止签发，明确放行需再次确认，客户交付只显示一次", async () => {
    const { adminApi, show, user } = setup(false);
    const result = order("complete");
    result.spec = { ...template, access: { mode: "unrestricted", allowedIps: [] } };
    const secret = "one-time-demo-value";
    adminApi.mockResolvedValueOnce({ ...base, orders: [order("issue")] }).mockResolvedValueOnce({ order: result, secret });
    show();
    const submit = await screen.findByRole("button", { name: "确认开通并签发 Key" });
    expect(submit).toBeDisabled();
    await user.selectOptions(screen.getByLabelText("来源 IP 策略"), "unrestricted");
    await user.type(screen.getByLabelText("当前管理员密码"), "mocked");
    await user.click(submit);
    expect(adminApi).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("checkbox", { name: /确认允许任何 IP/ }));
    await user.click(submit);
    expect(await screen.findByText(secret)).toBeVisible();
    expect(JSON.parse(adminApi.mock.calls[1][1].body)).toEqual({
      access: result.spec.access, currentPassword: "mocked", confirmUnrestricted: true,
    });
    await user.click(screen.getByRole("button", { name: "复制客户交付信息" }));
    const bundle = await navigator.clipboard.readText();
    expect(bundle).toContain(secret);
    expect(bundle).toContain("glm-5.2");
    expect(bundle).not.toContain("example-account");
    expect(bundle).not.toContain("example-user");
    await user.click(screen.getByRole("button", { name: /我已保存/ }));
    expect(screen.queryByText(secret)).toBeNull();
    expect(screen.getByText(/以上为签发时的记录/)).toBeVisible();
    expect(window.localStorage.length + window.sessionStorage.length).toBe(0);
  });

  it("等候期间过期需补填到期时间，已确认的白名单保持不变", async () => {
    const { adminApi, show, user } = setup(false);
    const current = order("issue");
    current.spec = { ...template, expiresAt: "2000-01-01T00:00:00Z", access: { mode: "allowlist", allowedIps: ["::1"] } };
    adminApi.mockResolvedValueOnce({ ...base, orders: [current] })
      .mockResolvedValueOnce({ order: { ...current, stage: "complete", keyId: "key-001" } });
    show();
    const deadline = await screen.findByLabelText("原到期时间已过，请重新指定");
    expect(screen.queryByLabelText("来源 IP 策略")).toBeNull();
    await user.type(screen.getByLabelText("当前管理员密码"), "mocked");
    const submit = screen.getByRole("button", { name: "确认开通并签发 Key" });
    await user.click(submit);
    expect(adminApi).toHaveBeenCalledTimes(1);
    fireEvent.change(deadline, { target: { value: "2099-01-01T15:30" } });
    await user.click(submit);
    expect(JSON.parse(adminApi.mock.calls[1][1].body)).toEqual({
      currentPassword: "mocked", expiresAt: new Date("2099-01-01T15:30").toISOString(),
    });
    expect(await screen.findByText("key-001")).toBeVisible();
  });

  it("加载失败可重试，按待办筛选", async () => {
    const { adminApi, show, user } = setup(false);
    adminApi.mockRejectedValueOnce(new Error("当前网络无权访问管理服务"))
      .mockResolvedValueOnce({ ...base, orders: [order("project"), { ...order("channel"), id: "form-2" }] });
    show();
    expect(await screen.findByRole("alert")).toHaveTextContent("当前网络无权访问");
    await user.click(screen.getByLabelText("刷新开通单"));
    await user.click(await screen.findByRole("button", { name: "待我处理" }));
    expect(within(screen.getByLabelText("客户开通单")).queryByText("待授权渠道")).toBeNull();
    await user.type(screen.getByLabelText("搜索开通单"), "zzz");
    await waitFor(() => expect(screen.getByText("没有匹配的开通单")).toBeVisible());
  });

  it("拒绝额外字段、未知引用、非法模型和含糊的 IP 策略", () => {
    for (const fields of [{ access: { mode: "allowlist" } }, { access: { mode: "unrestricted", allowedIps: ["::1"] } },
      { models: ["unknown"] }, { qps: 0 }, { credentialRef: "absent" }, { expiresAt: "2026-09-01" },
      { expiresAt: "2099-02-30T10:00:00Z" }, { access: { mode: { toString: 5 } } },
      { quotas: { key: "sensitive" } }, { access: { mode: "pending", ak: "sensitive" } }]) {
      expect(() => parseImport(JSON.stringify({ ...template, ...fields }), base)).toThrow();
    }
  });
});
