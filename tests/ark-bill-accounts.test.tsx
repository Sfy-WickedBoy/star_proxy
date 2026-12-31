import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AdminApiError, type AdminApi } from "../app/admin-api";
import ArkBillAccounts from "../app/ark-bill-accounts";

const channels = [{ id: "c1", name: "渠道一", projectName: "P" }, { id: "c2", name: "渠道二", projectName: "Q" }];
const empty = { revision: "initial", channels, accounts: [], origin: "none", configuration: "disabled" };
const account = { ownerId: "123456", enabled: true, mappings: [{ channelId: "c1", resourceIds: ["r1", "r2"] }] };
const saved = { ...empty, revision: "rev", origin: "console", configuration: "ready", accounts: [account] };
function fill(label: string, value: string) {
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
}
function authenticate() {
  fill("超级管理员当前密码", "test-only");
  fill("TOTP 动态验证码", "012345");
}

describe("火山分账配置", () => {
  it("创建前可测试连接，独立提交映射和再认证信息，关闭时清除密钥", async () => {
    const api = vi.fn<AdminApi>().mockResolvedValueOnce(empty).mockResolvedValueOnce({ hasData: false }).mockResolvedValueOnce(saved);
    render(<ArkBillAccounts adminApi={api} />);
    expect(screen.getByText(/正在读取/)).toBeVisible();
    await screen.findByText(/尚未添加/);
    fireEvent.click(screen.getByText("添加分账账号"));
    fill("费用归属账号 ID", "123456");
    fill("只读 AK", "sample-ak");
    fill("只读 SK", "sample-sk");
    authenticate();
    fireEvent.click(screen.getByText("测试连接"));
    expect(await screen.findByText(/前天暂无分账记录/)).toBeVisible();
    const probe = JSON.parse(String(api.mock.calls[1][1]?.body));
    expect(probe.action).toBe("test");
    expect(probe.mappings).toBeUndefined();
    expect(screen.getByLabelText("超级管理员当前密码")).toHaveValue("");
    expect(screen.getByLabelText("TOTP 动态验证码")).toHaveValue("");
    fill("国内方舟渠道", "c1");
    fill("API Key 资源 ID", "r1， r1");
    authenticate();
    fireEvent.click(screen.getByText("保存配置"));
    expect(await screen.findByRole("alert")).toHaveTextContent(/不能重复/);
    expect(api).toHaveBeenCalledTimes(2);
    fill("API Key 资源 ID", "r1， r2");
    fireEvent.click(screen.getByText("保存配置"));
    await screen.findByText(/配置已生效/);
    const write = JSON.parse(String(api.mock.calls[2][1]?.body));
    expect(write).toMatchObject({ ...account, revision: "initial", action: "create" });
    expect(write.ak && write.sk && write.currentPassword && write.totpCode).toBeTruthy();
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(screen.getByText("编辑分账账号"));
    expect(screen.getByLabelText("只读 AK")).toHaveValue("");
    expect(screen.getByLabelText("只读 SK")).toHaveValue("");
    expect(screen.getByLabelText("API Key 资源 ID")).toHaveValue("r1, r2");
    expect(window.localStorage.length + window.sessionStorage.length).toBe(0);
  });

  it("直连账号允许不配置本地渠道", async () => {
    const api = vi.fn<AdminApi>().mockResolvedValueOnce({ ...empty, channels: [] }).mockResolvedValueOnce(empty);
    render(<ArkBillAccounts adminApi={api} />);
    await screen.findByText(/尚未添加/);
    fireEvent.click(screen.getByText("添加分账账号"));
    expect(screen.getByLabelText(/仅同步直连官 Key/)).toBeChecked();
    fill("费用归属账号 ID", "123456");
    fill("只读 AK", "sample-ak");
    fill("只读 SK", "sample-sk");
    authenticate();
    fireEvent.click(screen.getByText("保存配置"));
    await screen.findByText(/配置已生效/);
    expect(JSON.parse(String(api.mock.calls[1][1]?.body)).mappings).toEqual([]);
  });

  it("编辑保留凭证，冲突时禁止重放，支持移除映射", async () => {
    const api = vi.fn<AdminApi>().mockResolvedValueOnce({ ...saved, origin: "environment" })
      .mockRejectedValueOnce(new AdminApiError("请刷新", 409, "ark_bill_conflict"));
    render(<ArkBillAccounts adminApi={api} />);
    await screen.findByText(/首次保存/);
    fireEvent.click(screen.getByText("编辑分账账号"));
    fireEvent.click(screen.getByText("添加渠道"));
    expect(screen.getAllByLabelText("国内方舟渠道")).toHaveLength(2);
    fireEvent.click(screen.getByLabelText("移除渠道 2"));
    authenticate();
    fireEvent.click(screen.getByText("保存配置"));
    expect(await screen.findByRole("alert")).toHaveTextContent("请刷新");
    expect(screen.getByText("保存配置")).toBeDisabled();
    const write = JSON.parse(String(api.mock.calls[1][1]?.body));
    expect(write.ak).toBeUndefined();
    expect(write.sk).toBeUndefined();
    expect(write.action).toBe("update");
  });

  it("拒绝访问时可刷新，启停和删除需再次确认", async () => {
    const api = vi.fn<AdminApi>().mockRejectedValueOnce(new AdminApiError("forbidden", 403, "super_admin_required"))
      .mockResolvedValueOnce(saved).mockResolvedValueOnce({ ...saved, accounts: [{ ...account, enabled: false }] })
      .mockResolvedValueOnce(saved).mockResolvedValueOnce(empty);
    render(<ArkBillAccounts adminApi={api} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("只有超级管理员");
    fireEvent.click(screen.getByText("刷新"));
    for (const name of ["停用账号", "启用账号", "删除账号"]) {
      fireEvent.click(await screen.findByText(name));
      const dialog = screen.getByRole("dialog");
      authenticate();
      fireEvent.click(within(dialog).getByRole("button", { name }));
      await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    }
    expect(api.mock.calls.slice(2).map(([, init]) => JSON.parse(String(init?.body)).action)).toEqual(["disable", "enable", "delete"]);
    expect(screen.getByText(/尚未添加/)).toBeVisible();
  });
});
