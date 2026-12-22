import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { AdminApiError, type AdminApi } from "../app/admin-api";
import { readArkEndpoints } from "../app/ark-endpoints";
import ProviderChannelsPanel from "../app/provider-channels-panel";

const mini = "doubao-seedance-2.0-mini", fast = "doubao-seedance-2.0-fast", next = "doubao-seedance-2.6";
const endpoint = "ep-20250101000001-mock1", fastEndpoint = "ep-20250101000002-mock2";
const channel = { id: "ark-1", projectName: "film", name: "方舟制作", provider: "volcengine_ark",
  status: "active", config: { projectName: "film" }, arkEndpointCount: 1 };
const config = {
  projectName: "film", version: 3, endpoints: { [fast]: fastEndpoint },
  models: [mini, fast, next].map((model) => ({
    model, displayName: model, bound: model !== next, upstreamModel: "catalog-" + model,
  })),
};
const route = "/api/internal/provider/channels/ark-1/ark-endpoints";

async function open(options: { project?: string; put?: AdminApi; get?: AdminApi } = {}) {
  const api = vi.fn<AdminApi>(async (path, init) => {
    if (path.endsWith("/projects")) return { projects: [{ name: "film", displayName: "测试客户" }] };
    if (path.endsWith("/channels")) return { channels: [channel, { ...channel, id: "other", provider: "openai" }] };
    if (path.endsWith("/catalog")) return { models: [] };
    if (path === route && init?.method === "PUT") return options.put?.(path, init) ?? { ...config, version: 4 };
    if (path === route) return options.get?.(path, init) ?? config;
    if (path.endsWith("/parse-txt")) return {
      spec: { projectName: options.project ?? "film", arkEndpoints: {
        [mini]: endpoint, [fast]: "ep-20250101000003-mock3", [next]: "ep-20250101000004-mock4",
      } },
    };
    throw new Error("unexpected path");
  });
  render(<ProviderChannelsPanel adminApi={api} />);
  const user = userEvent.setup();
  await user.click(await screen.findByRole("button", { name: /测试客户/ }));
  await user.click(screen.getByRole("button", { name: /接入点设置/ }));
  const dialog = within(screen.getByRole("dialog", { name: "Seedance 接入点" }));
  const inputs = () => ({
    miniInput: dialog.getByRole("textbox", { name: mini + " 接入点 ID" }),
    fastInput: dialog.getByRole("textbox", { name: fast + " 接入点 ID" }),
  });
  const auth = () => {
    fireEvent.change(dialog.getByLabelText("超级管理员当前密码"), { target: { value: "mock-password" } });
    fireEvent.change(dialog.getByLabelText("TOTP 动态验证码"), { target: { value: "123456" } });
  };
  const writes = () => api.mock.calls.filter(([path, init]) => path === route && init?.method === "PUT");
  const upload = async () => {
    const file = Object.assign(new File(["test-only"], "private-name.txt", { type: "text/plain" }), { text: vi.fn() });
    await user.upload(dialog.getByLabelText("选择接入点 TXT 文件"), file);
    expect(file.text).not.toHaveBeenCalled();
    expect(api).toHaveBeenCalledWith("/api/internal/onboarding/parse-txt",
      expect.objectContaining({ method: "POST", body: file }));
    expect(document.body.innerHTML).not.toContain("private-name");
  };
  return { user, dialog, inputs, upload, writes, auth };
}

describe("国内方舟渠道的 Seedance 接入点", () => {
  it("从同项目 TXT 逐行填入，保留 Fast，仅保存 Mini，跳过未绑定型号", async () => {
    const { user, dialog, inputs, upload, writes, auth } = await open();
    const { miniInput, fastInput } = inputs();
    expect(miniInput).toHaveValue("");
    expect(fastInput).toHaveValue(fastEndpoint);
    await upload();
    expect(await dialog.findByRole("status")).toHaveTextContent("匹配到 2 个");
    expect(dialog.queryByText("ep-20250101000004-mock4")).toBeNull();
    expect(dialog.getByRole("button", { name: "保存接入点" })).toBeDisabled();
    await user.click(dialog.getByRole("button", { name: "填入 " + mini }));
    expect(miniInput).toHaveValue(endpoint);
    expect(fastInput).toHaveValue(fastEndpoint);
    auth();
    await user.click(dialog.getByRole("button", { name: "保存 1 项更改" }));
    expect(await screen.findByText(/接入点已保存/)).toBeVisible();
    expect(writes()).toHaveLength(1);
    expect(JSON.parse(String(writes()[0][1]?.body))).toEqual({
      projectName: "film", version: 3, endpoints: { [mini]: endpoint, [fast]: fastEndpoint },
      currentPassword: "mock-password", totpCode: "123456",
    });
    expect(window.localStorage.length + window.sessionStorage.length).toBe(0);
  });

  it("拒绝跨项目的文件、地址和重复 ID，清空单项可恢复默认", async () => {
    const { user, dialog, inputs, upload, writes, auth } = await open({ project: "another" });
    await upload();
    expect(await dialog.findByRole("alert")).toHaveTextContent("项目名");
    expect(dialog.queryByText(endpoint)).toBeNull();
    const { miniInput, fastInput } = inputs();
    fireEvent.change(miniInput, { target: { value: "https://example.invalid" } });
    expect(dialog.getByRole("alert")).toHaveTextContent("接入点格式");
    expect(dialog.getByRole("button", { name: "保存 1 项更改" })).toBeDisabled();
    fireEvent.change(miniInput, { target: { value: fastEndpoint } });
    expect(dialog.getByRole("alert")).toHaveTextContent("独立的接入点");
    await user.clear(miniInput);
    await user.clear(fastInput);
    expect(writes()).toHaveLength(0);
    auth();
    await user.click(dialog.getByRole("button", { name: "保存 1 项更改" }));
    expect(JSON.parse(String(writes()[0][1]?.body)).endpoints).toEqual({});
  });

  it("版本冲突时保留草稿，清空验证信息，禁止自动重放", async () => {
    const { user, dialog, inputs, writes, auth } = await open({
      put: async () => { throw new AdminApiError("conflict", 409, "ark_endpoint_conflict"); },
    });
    const { miniInput } = inputs();
    fireEvent.change(miniInput, { target: { value: endpoint } });
    auth();
    const save = dialog.getByRole("button", { name: "保存 1 项更改" });
    await user.click(save);
    expect(await dialog.findByRole("alert")).toHaveTextContent("重新打开");
    expect(dialog.getByLabelText("超级管理员当前密码")).toHaveValue("");
    expect(dialog.getByLabelText("TOTP 动态验证码")).toHaveValue("");
    expect(miniInput).toHaveValue(endpoint);
    expect(save).toBeDisabled();
    expect(writes()).toHaveLength(1);
  });

  it("无权限和空目录时不允许编辑", async () => {
    const { user, dialog } = await open({
      get: async () => { throw new AdminApiError("denied", 403, "super_admin_required"); },
    });
    expect(await dialog.findByRole("alert")).toHaveTextContent("仅超级管理员");
    expect(dialog.getByRole("button", { name: "保存接入点" })).toBeDisabled();
    await user.click(dialog.getByRole("button", { name: "关闭" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  });

  it("空目录不显示密码和验证码输入框", async () => {
    const { dialog } = await open({ get: async () => ({ ...config, models: [], endpoints: {} }) });
    expect(await dialog.findByText(/暂无可配置/)).toBeVisible();
    expect(dialog.queryByLabelText("超级管理员当前密码")).toBeNull();
    expect(dialog.getByRole("button", { name: "从 TXT 匹配" })).toBeDisabled();
  });

  it("丢弃意外字段，拒绝不在预览选择中的映射", () => {
    for (const value of [null, [], { [mini]: "invalid" }, { other: endpoint }, { [fast]: endpoint },
      { [mini]: endpoint, [fast]: endpoint }]) expect(() => readArkEndpoints(value, [mini])).toThrow("核对");
    expect(readArkEndpoints(undefined)).toEqual({});
  });
});
