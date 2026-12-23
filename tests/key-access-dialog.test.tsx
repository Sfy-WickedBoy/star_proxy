import { readFileSync } from "node:fs";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import KeyAccessDialog from "../app/key-access-dialog";
import { AdminApiError, type AdminApi } from "../app/admin-api";

function setup(personal = false, stale = false) {
  const policy = { revision: 2, allowedIps: ["192.0.2.10"], boundIp: "192.0.2.10", expiresAt: null, otherRestrictions: personal,
    effectiveExpiresAt: null, canRotate: !personal, keyPrefix: "prefix…" };
  const adminApi = vi.fn<AdminApi>(async (_path, request) => {
    if (!request?.method) return policy;
    if (stale) throw new AdminApiError("请重新打开设置", 409);
    return { ...policy, ...(request.method === "POST" ? { secret: "once" } : {}) };
  });
  const onSaved = vi.fn();
  const onClose = vi.fn();
  render(<div className="consoleRoot">
    <KeyAccessDialog adminApi={adminApi} onSaved={onSaved} onClose={onClose} item={{ id: "key-test", name: "测试应用", isPersonal: personal }} />
  </div>);
  return { adminApi, onSaved, onClose, user: userEvent.setup() };
}

describe("业务密钥的访问限制", () => {
  it("仅表单滚动，标题栏的关闭按钮始终可用且不提交设置", async () => {
    render(<style>{readFileSync("app/globals.css", "utf8")}</style>);
    const { adminApi, onClose, user } = setup();
    const form = (await screen.findByLabelText("当前管理员密码")).closest("form")!;
    const dialog = screen.getByRole("dialog", { name: "访问设置" });
    const close = screen.getByRole("button", { name: "关闭访问设置" });
    const header = close.closest("header")!;
    expect(dialog).toHaveStyle({ display: "flex", flexDirection: "column", overflow: "hidden" });
    expect(header.parentElement).toBe(dialog);
    expect(header).toHaveStyle({ flexShrink: "0" });
    expect(form).toHaveStyle({ overflow: "auto" });
    expect(form).not.toContainElement(close);
    fireEvent.scroll(form, { target: { scrollTop: 400 } });
    await user.click(close);
    expect(onClose).toHaveBeenCalledOnce();
    expect(adminApi).toHaveBeenCalledOnce();
  });

  it("个人密钥仅允许调整管理员一侧的设置，并要求重新验证密码", async () => {
    const { adminApi, onSaved, user } = setup(true);
    const input = await screen.findByLabelText(/IP 白名单/);
    expect(screen.queryByLabelText(/客户编号/)).not.toBeInTheDocument();
    expect(screen.queryByText("视频出口编号（可选）")).toBeNull();
    expect(screen.queryByRole("button", { name: "轮换密钥" })).not.toBeInTheDocument();
    expect(input).toHaveValue("192.0.2.10");
    expect(screen.getByText(/修改白名单不会解除绑定/)).toHaveTextContent("192.0.2.10");
    expect(screen.getByText(/用户还设置了访问限制/)).toBeInTheDocument();
    await user.clear(input);
    await user.paste("192.0.2.0/24\n2001:db8::1");
    const save = screen.getByRole("button", { name: "保存设置" });
    expect(save).toBeDisabled();
    await user.type(screen.getByLabelText("当前管理员密码"), "test-only");
    await user.click(save);
    await waitFor(() => expect(onSaved).toHaveBeenCalledWith(undefined));
    const [path, init] = adminApi.mock.calls[1];
    expect(path).toBe("/api/internal/apikey/key-test/access");
    expect(init?.method).toBe("PUT");
    expect(JSON.parse(String(init?.body))).toEqual({
      revision: 2, currentPassword: "test-only", allowedIps: ["192.0.2.0/24", "2001:db8::1"], expiresAt: null,
    });
  });

  it("企业 Key 优先按抽卡师识别，省略 ID 时可按白名单出口绑定编号", async () => {
    const { adminApi, user } = setup();
    const input = await screen.findByLabelText(/IP 白名单/);
    await user.clear(input);
    await user.paste("192.0.2.0/24");
    expect(screen.getByText(/优先使用抽卡师的脱敏 ID/)).toHaveTextContent("省略 ID 时才按实际出口 IP 区分来源");
    await user.click(screen.getByText("视频出口编号（可选）"));
    const labels = screen.getByLabelText(/IP 与出口编号/);
    await user.click(labels);
    await user.paste("192.0.2.10 ART-01\n192.0.2.11 ART-02");
    await user.type(screen.getByLabelText("当前管理员密码"), "test-only");
    await user.click(screen.getByRole("button", { name: "保存设置" }));
    expect(JSON.parse(String(adminApi.mock.calls[1][1]?.body))).toMatchObject({
      allowedIps: ["192.0.2.0/24"],
      videoIpLabels: [{ ip: "192.0.2.10", label: "ART-01" }, { ip: "192.0.2.11", label: "ART-02" }],
    });
  });

  it("出口编号不能给整个网段贴上个人标签，不能提交密钥或号码", async () => {
    const { adminApi, user } = setup();
    await user.click(await screen.findByText("视频出口编号（可选）"));
    const labels = screen.getByLabelText(/IP 与出口编号/);
    await user.type(screen.getByLabelText("当前管理员密码"), "test-only");
    for (const value of ["192.0.2.0/24 TEAM", "192.0.2.10 13800000000", "192.0.2.10 vap_live_invalid"]) {
      await user.clear(labels);
      await user.paste(value);
      await user.click(screen.getByRole("button", { name: "保存设置" }));
      expect(screen.getByRole("alert")).toHaveTextContent("非敏感编号");
    }
    expect(adminApi).toHaveBeenCalledTimes(1);
  });

  it("业务密钥两步确认轮换，成功后只将一次性密钥交给保存窗口", async () => {
    const { adminApi, onSaved, user } = setup();
    await user.click(await screen.findByRole("button", { name: "轮换密钥" }));
    expect(screen.getByRole("alert")).toHaveTextContent("立即失效");
    expect(adminApi).toHaveBeenCalledTimes(1);
    await user.type(screen.getByLabelText("当前管理员密码"), "test-only");
    await user.click(screen.getByRole("button", { name: "确认轮换" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalledWith("once"));
    const [path, init] = adminApi.mock.calls[1];
    expect(path).toBe("/api/internal/apikey/key-test/rotate");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(String(init?.body))).toEqual({ revision: 2, currentPassword: "test-only" });
    expect(screen.getByLabelText("当前管理员密码")).toHaveValue("");
  });

  it("清空白名单后不提交隐藏的出口编号草稿", async () => {
    const { adminApi, user } = setup();
    await user.click(await screen.findByText("视频出口编号（可选）"));
    await user.type(screen.getByLabelText(/IP 与出口编号/), "未完成");
    await user.clear(screen.getByLabelText(/IP 白名单/));
    expect(screen.queryByLabelText(/IP 与出口编号/)).toBeNull();
    await user.type(screen.getByLabelText("当前管理员密码"), "test-only");
    expect(screen.getByRole("button", { name: "保存设置" })).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: /确认允许任何 IP/ }));
    await user.click(screen.getByRole("button", { name: "保存设置" }));
    const body = JSON.parse(String(adminApi.mock.calls[1][1]?.body));
    expect(body.allowedIps).toEqual([]);
    expect(body.confirmUnrestricted).toBe(true);
    expect(body).not.toHaveProperty("videoIpLabels");
  });

  it("允许给旧企业 Key 补登统一的客户编号", async () => {
    const { adminApi, onSaved, user } = setup();
    await user.type(await screen.findByLabelText(/客户编号/), "c-9001");
    await user.type(screen.getByLabelText("当前管理员密码"), "test-only");
    await user.click(screen.getByRole("button", { name: "保存设置" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalledWith(undefined));
    expect(JSON.parse(String(adminApi.mock.calls[1][1]?.body))).toMatchObject({
      customerRef: "C-9001", revision: 2, allowedIps: ["192.0.2.10"],
    });
  });

  it("并发冲突后不重复提交，允许重新读取策略", async () => {
    const { adminApi, onSaved, user } = setup(false, true);
    await user.clear(await screen.findByLabelText(/IP 白名单/));
    expect(screen.getByRole("button", { name: "轮换密钥" })).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: /确认允许任何 IP/ }));
    await user.type(screen.getByLabelText("当前管理员密码"), "test-only");
    await user.click(screen.getByRole("button", { name: "保存设置" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("请重新打开设置");
    await user.click(screen.getByRole("button", { name: "重新读取" }));
    expect(await screen.findByLabelText(/IP 白名单/)).toHaveValue("192.0.2.10");
    expect(onSaved).not.toHaveBeenCalled();
    expect(adminApi).toHaveBeenCalledTimes(3);
  });
});
