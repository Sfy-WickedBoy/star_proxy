import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import ProjectAccess from "./project-access";
import { customerApi } from "./api";

vi.mock("./api", () => ({ customerApi: vi.fn() }));
const api = vi.mocked(customerApi);
afterEach(() => {
  cleanup();
  api.mockReset();
});

it("企业负责人须勾选承诺才可申请，未批准时不请求文档", async () => {
  const refresh = vi.fn();
  const user = userEvent.setup();
  api.mockResolvedValueOnce({ enabled: false, owner: true, commitment: "不得转售" })
    .mockResolvedValueOnce({ id: "req" }).mockResolvedValue({ enabled: false, owner: true, status: "pending" });
  render(<ProjectAccess project="film" refresh={refresh} />);
  await user.click(await screen.findByText(/专项服务申请/));
  expect(screen.queryByText(/视频/)).toBeNull();
  await user.type(screen.getByLabelText("统一社会信用代码"), "9".repeat(18));
  await user.type(screen.getByLabelText("负责人"), "李明");
  await user.type(screen.getByLabelText("联系电话"), "123456789");
  await user.type(screen.getByLabelText("服务名称、用途及使用范围"), "内部创作使用");
  await user.click(screen.getByText("签署并提交申请"));
  expect(api).toHaveBeenCalledTimes(1);
  await user.click(screen.getByRole("checkbox"));
  await user.click(screen.getByText("签署并提交申请"));
  await waitFor(() => expect(refresh).toHaveBeenCalledOnce());
  expect(JSON.parse(String(api.mock.calls[1][1]?.body))).toMatchObject({ projectName: "film", commitment: "不得转售" });
  expect(api.mock.calls.some(([url]) => url.includes("/guide"))).toBe(false);
});

it("已批准项目仅展开时加载文档，关闭后清除正文", async () => {
  const user = userEvent.setup();
  api.mockResolvedValueOnce({ enabled: true, owner: false, expires: 4102444800 })
    .mockResolvedValueOnce({ guide: "受限接入说明" });
  render(<ProjectAccess project="film" refresh={vi.fn()} />);
  const summary = await screen.findByText(/视频生成与接入文档/);
  expect(api).toHaveBeenCalledTimes(1);
  await user.click(summary);
  expect(await screen.findByText("受限接入说明")).toBeVisible();
  await user.click(summary);
  await waitFor(() => expect(screen.queryByText("受限接入说明")).toBeNull());
});

it("查看专属文档期间收回授权，回到标签页即清理正文和创作入口", async () => {
  const user = userEvent.setup();
  const refresh = vi.fn();
  api.mockResolvedValueOnce({ enabled: true, owner: true, expires: 4102444800 })
    .mockResolvedValueOnce({ guide: "已验证的接入说明" })
    .mockResolvedValue({ enabled: false, owner: true, status: "revoked" });
  render(<ProjectAccess project="film" refresh={refresh} />);
  await user.click(await screen.findByText(/视频生成与接入文档/));
  expect(await screen.findByText("已验证的接入说明")).toBeVisible();
  document.dispatchEvent(new Event("visibilitychange"));
  await waitFor(() => expect(refresh).toHaveBeenCalledOnce());
  expect(await screen.findByText(/专项服务申请/)).toBeVisible();
  expect(screen.queryByText("已验证的接入说明")).toBeNull();
  expect(screen.queryByText("进入创作空间")).toBeNull();
});
