import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, it, expect, vi } from "vitest";
import CustomerLoginPanel, { loginMethod } from "../app/customer-login-panel";

function initial() {
  const base = { configured: false, version: 0, enabled: false, hasCredentials: false };
  return {
    methods: {
      username: { ...base }, email: { ...base, provider: null, sender: "" },
      phone: { ...base, templateId: "", sign: "", variable: "code", dailyLimit: 500, account: "" },
      wechat: { ...base, siteKey: "" },
    },
    workspaceReady: false, issue: "shared_project_not_configured", callbackUrl: "https://unit.example/workspace/wechat",
  };
}

async function enterVerification(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("当前管理员密码"), "mocked");
  await user.type(screen.getByLabelText("验证器动态码"), "123456");
}

describe("工作台登录设置", () => {
  it("邮箱配置与个人专用项目分开显示，授权企业后可单独开放邮箱登录", async () => {
    const user = userEvent.setup();
    const state = initial();
    Object.assign(state.methods.email, { enabled: true, configured: true, hasCredentials: true });
    const adminApi = vi.fn().mockResolvedValueOnce(state).mockResolvedValue({ ...state, enterpriseInvited: true });
    render(<CustomerLoginPanel adminApi={adminApi} method="email" />);
    expect(await screen.findByText("待授权企业")).toBeVisible();
    expect(screen.getByText(/资源管理 → 企业客户/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "重新加载登录设置" }));
    expect(await screen.findByText("企业已开放")).toBeVisible();
    expect(screen.getByText(/已授权企业邮箱可登录/)).toBeVisible();
    expect(screen.getByText(/如需开放个人注册/)).toBeVisible();
    await user.click(screen.getByRole("switch"));
    expect(screen.getByRole("alert")).toHaveTextContent(/个人和企业用户都无法通过邮箱/);
  });

  it("按方法分区，只读配置不触发真实认证，微信凭据不回填", async () => {
    const user = userEvent.setup();
    expect(loginMethod("admin-login-wechat")).toBe("wechat");
    expect(loginMethod("admins")).toBeUndefined();
    const updated = initial();
    updated.methods.wechat = { enabled: true, hasCredentials: true, siteKey: "site_unit", configured: true, version: 1 };
    const adminApi = vi.fn().mockResolvedValueOnce(initial()).mockResolvedValue(updated);
    render(<CustomerLoginPanel adminApi={adminApi} method="wechat" />);
    expect(await screen.findByText(initial().callbackUrl)).toBeVisible();
    expect(screen.getByText(/专用项目/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "复制回调地址" }));
    expect(await navigator.clipboard.readText()).toBe(initial().callbackUrl);
    await user.click(screen.getByRole("switch", { name: "启用微信快捷登录" }));
    expect(screen.getByText("待保存")).toBeVisible();
    await user.type(screen.getByLabelText("站点标识（site_key）"), "site_unit");
    await user.type(screen.getByLabelText("站点密钥（site_secret）"), "placeholder");
    await enterVerification(user);
    await user.click(screen.getByRole("button", { name: "保存设置" }));
    expect(await screen.findByText(/设置已保存/)).toBeInTheDocument();
    expect(screen.queryByText("待保存")).not.toBeInTheDocument();
    expect(adminApi).toHaveBeenCalledTimes(2);
    const [path, init] = adminApi.mock.calls[1];
    expect(path).toBe("/api/internal/admin/customer-login");
    expect(init.method).toBe("PUT");
    expect(JSON.parse(init.body)).toMatchObject({ method: "wechat", version: 0, enabled: true, siteKey: "site_unit" });
    expect(screen.getByLabelText("站点密钥（site_secret）")).toHaveValue("");
    expect(screen.getByLabelText("当前管理员密码")).toHaveValue("");
    expect(screen.getByLabelText("验证器动态码")).toHaveValue("");
    expect(document.body.textContent).not.toContain("placeholder");
  });

  it("QQ 与 163 切换服务时清空身份和授权码", async () => {
    const user = userEvent.setup();
    const adminApi = vi.fn().mockResolvedValue(initial());
    render(<CustomerLoginPanel adminApi={adminApi} method="email" />);
    await user.click(await screen.findByRole("switch"));
    await user.type(screen.getByLabelText("发件邮箱"), "unit@qq.com");
    await user.type(screen.getByLabelText("SMTP 授权码"), "placeholder");
    expect(screen.getByText(/smtp.qq.com/)).toBeVisible();
    await user.selectOptions(screen.getByLabelText("发件服务"), "163");
    expect(screen.getByText(/smtp.163.com/)).toBeVisible();
    expect(screen.getByLabelText("发件邮箱")).toHaveValue("");
    expect(screen.getByLabelText("SMTP 授权码")).toHaveValue("");
    expect(adminApi).toHaveBeenCalledTimes(1);
  });

  it("短信不允许只改一个凭据，保存失败清除管理员验证信息", async () => {
    const user = userEvent.setup();
    const state = initial();
    state.methods.phone = { ...state.methods.phone, enabled: true, hasCredentials: true, account: "a", sign: "测试", templateId: "t" };
    const adminApi = vi.fn().mockResolvedValueOnce(state).mockRejectedValue(new Error("动态码已过期"));
    render(<CustomerLoginPanel adminApi={adminApi} method="phone" />);
    expect(await screen.findByLabelText("短信账号（消息组 ID）")).toHaveValue("a");
    expect(screen.getByRole("link", { name: /短信价格和计费规则/ })).toHaveAttribute("href", expect.stringContaining("chinese-sms-1"));
    await user.type(await screen.findByLabelText("短信 Access Key"), "placeholder");
    await enterVerification(user);
    await user.click(screen.getByText("保存设置"));
    expect(await screen.findByText(/需要同时填写/)).toBeVisible();
    expect(adminApi).toHaveBeenCalledTimes(1);
    await user.type(screen.getByLabelText("短信 Secret Key"), "test-value");
    await user.click(screen.getByText("保存设置"));
    expect(await screen.findByText("动态码已过期")).toBeVisible();
    expect(screen.getByLabelText("当前管理员密码")).toHaveValue("");
    expect(screen.getByLabelText("短信 Secret Key")).toHaveValue("");
    expect(JSON.parse(adminApi.mock.calls[1][1].body).dailyLimit).toBe(500);
  });

  it("加载失败可重试，关闭最后的方式有预警", async () => {
    const user = userEvent.setup();
    const state = initial();
    state.methods.username.enabled = true;
    const adminApi = vi.fn().mockRejectedValueOnce(new Error("无权访问")).mockResolvedValue(state);
    render(<CustomerLoginPanel adminApi={adminApi} method="username" />);
    expect(await screen.findByRole("alert")).toHaveTextContent("无权访问");
    expect(screen.queryByRole("switch")).toBeNull();
    await user.click(screen.getByText("重试"));
    await user.click(await screen.findByRole("switch"));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("关闭后将没有可用的登录方式"));
  });
});
