import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import ProjectAccess from "./project-access";
import { CustomerApiError, customerApi } from "./api";

vi.mock("./api", async importOriginal => ({ ...await importOriginal<typeof import("./api")>(), customerApi: vi.fn() }));
const api = vi.mocked(customerApi);
const refresh = vi.fn();
const scope = { project: "film", displayName: "项目一", company: "示例企业", refresh };
const access = { enabled: false, owner: true, status: null, expires: null, commitment: "仅供企业使用。不得转售。不得共享密钥。" };
const approved = { ...access, enabled: true, status: "approved", expires: 4102444800 };
const button = (name: string) => screen.getByRole("button", { name });
const open = async () => {
  const user = userEvent.setup();
  render(<ProjectAccess {...scope} />);
  await user.click(await screen.findByRole("button", { name: "权限升级" }));
  return user;
};
const fill = async () => {
  const user = await open();
  await user.click(button("填写申请资料"));
  for (const [label, value] of [["统一社会信用代码", "a".repeat(18)], ["负责人姓名", "李明"], ["联系电话", "123456789"],
    ["服务名称、用途及使用范围", "内部创作使用"]]) {
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  }
  return user;
};
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  api.mockReset();
  refresh.mockReset();
});

it("只有主动选择权限升级才打开责任书，核对企业项目后签署原文，不预取文档", async () => {
  api.mockResolvedValueOnce(access).mockResolvedValueOnce({ id: "req" }).mockResolvedValue({ ...access, status: "pending" });
  const user = userEvent.setup();
  render(<ProjectAccess {...scope} />);
  const trigger = await screen.findByRole("button", { name: "权限升级" });
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(screen.queryByText(/不得转售/)).toBeNull();
  expect(screen.queryByText(/视频|专项服务/)).toBeNull();
  await user.click(trigger);
  const letter = within(screen.getByRole("dialog", { name: "企业专项服务使用责任书" }));
  expect(letter.getByText("示例企业")).toBeVisible();
  expect(letter.getByText("项目一")).toBeVisible();
  expect(letter.getByText(/film/)).toBeVisible();
  expect(letter.getAllByRole("listitem").map(item => item.textContent).join("")).toBe(access.commitment);
  expect(letter.queryByRole("textbox")).toBeNull();
  await user.click(button("填写申请资料"));
  expect(screen.getByLabelText("统一社会信用代码")).toHaveAccessibleDescription(/营业执照.*18 位/);
  expect(button("签署并提交申请")).toBeDisabled();
  expect(api).toHaveBeenCalledTimes(1);
  await user.type(screen.getByLabelText("统一社会信用代码"), "a".repeat(18));
  await user.type(screen.getByLabelText("负责人姓名"), " 李明 ");
  await user.type(screen.getByLabelText("联系电话"), "123456789");
  await user.type(screen.getByLabelText("服务名称、用途及使用范围"), "内部创作使用");
  await user.click(screen.getByRole("checkbox"));
  await user.click(button("签署并提交申请"));
  expect(await screen.findByRole("heading", { name: "申请已提交" })).toBeVisible();
  expect(api).toHaveBeenCalledTimes(2);
  expect(api.mock.calls[1][1]?.method).toBe("POST");
  expect(JSON.parse(String(api.mock.calls[1][1]?.body))).toEqual({
    projectName: "film", registration: "A".repeat(18), contact: "李明", phone: "123456789",
    purpose: "内部创作使用", commitment: access.commitment,
  });
  await user.click(button("完成"));
  expect(refresh).toHaveBeenCalledOnce();
  expect(await screen.findByText("申请已提交，等待审核")).toBeVisible();
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(api.mock.calls.some(([url]) => url.includes("/guide"))).toBe(false);
});

it("返回重读保留资料并重置同意，关闭后清空草稿，不提交申请", async () => {
  api.mockResolvedValue(access);
  const user = await fill();
  await user.click(screen.getByRole("checkbox"));
  await user.click(button("上一步"));
  await user.click(button("填写申请资料"));
  expect(screen.getByRole("checkbox")).not.toBeChecked();
  expect(screen.getByLabelText("负责人姓名")).toHaveValue("李明");
  await user.click(button("关闭权限升级"));
  expect(screen.queryByRole("dialog")).toBeNull();
  await user.click(button("权限升级"));
  await user.click(button("填写申请资料"));
  expect(screen.getByLabelText("负责人姓名")).toHaveValue("");
  expect(api).toHaveBeenCalledTimes(1);
});

it("无效资料不会发出申请，提交中锁定按钮，失败后保留表单以便重试", async () => {
  let fail!: (error: Error) => void;
  api.mockResolvedValueOnce(access).mockImplementationOnce(() => new Promise((_, reject) => { fail = reject; }));
  const user = await fill();
  await user.click(screen.getByRole("checkbox"));
  for (const [label, bad, good] of [["统一社会信用代码", "123", "9".repeat(18)], ["负责人姓名", "  ", "李明"],
    ["联系电话", "１２-abc", "12345678"], ["服务名称、用途及使用范围", "  ", "内部创作使用"]]) {
    const field = screen.getByLabelText(label);
    fireEvent.change(field, { target: { value: bad } });
    await user.click(button("签署并提交申请"));
    expect(field).toHaveFocus();
    expect(field).toHaveAttribute("aria-invalid", "true");
    expect(api).toHaveBeenCalledTimes(1);
    fireEvent.change(field, { target: { value: good } });
  }
  await user.click(button("签署并提交申请"));
  expect(button("提交中…")).toBeDisabled();
  expect(button("上一步")).toBeDisabled();
  expect(button("关闭权限升级")).toBeDisabled();
  fireEvent.submit(screen.getByLabelText("负责人姓名").closest("form")!);
  expect(api).toHaveBeenCalledTimes(2);
  fail(new Error("网络暂不可用"));
  expect(await screen.findByRole("alert")).toHaveTextContent("网络暂不可用");
  expect(screen.getByLabelText("负责人姓名")).toHaveValue("李明");
  expect(button("签署并提交申请")).toBeEnabled();
});

it("当前承诺书已变化时重新核对，不能重放原申请", async () => {
  api.mockResolvedValueOnce(access).mockRejectedValueOnce(new CustomerApiError("请确认最新承诺书", 422, "application_invalid"))
    .mockResolvedValue({ ...access, commitment: "更新的责任条款。" });
  const user = await fill();
  await user.click(screen.getByRole("checkbox"));
  await user.click(button("签署并提交申请"));
  expect(await screen.findByRole("alert")).toHaveTextContent("请确认最新承诺书");
  expect(screen.queryByRole("button", { name: "签署并提交申请" })).toBeNull();
  await user.click(button("重新核对权限"));
  await user.click(await screen.findByRole("button", { name: "权限升级" }));
  expect(screen.getByText("更新的责任条款。")).toBeVisible();
  expect(api.mock.calls.filter(([, options]) => options?.method === "POST")).toHaveLength(1);
});

it("未获批的子用户看不到升级入口，也不会加载文档", async () => {
  api.mockResolvedValue({ ...access, owner: false });
  const { container } = render(<ProjectAccess {...scope} />);
  await waitFor(() => expect(api).toHaveBeenCalledOnce());
  await waitFor(() => expect(container).toBeEmptyDOMElement());
});

it.each(["revoked", "rejected", "approved"])("状态为 %s 且没有有效授权时可重新发起", async status => {
  api.mockResolvedValue({ ...access, status, expires: 1 });
  render(<ProjectAccess {...scope} />);
  expect(await screen.findByRole("button", { name: "重新申请" })).toBeVisible();
  expect(screen.queryByText(/视频/)).toBeNull();
});

it("审核未完成或已批准但无有效 Key 时仅允许刷新状态", async () => {
  api.mockResolvedValueOnce({ ...access, status: "pending" }).mockResolvedValue({ ...approved, enabled: false });
  render(<ProjectAccess {...scope} />);
  await userEvent.click(await screen.findByRole("button", { name: "刷新进度" }));
  expect(await screen.findByText(/请核对项目 Key/)).toBeVisible();
  expect(screen.queryByRole("button", { name: /申请|升级|接入文档/ })).toBeNull();
});

it("不能读取项目状态或责任书时不允许签署", async () => {
  api.mockRejectedValueOnce(new Error("核对失败")).mockResolvedValue({ ...access, commitment: " " });
  const user = userEvent.setup();
  render(<ProjectAccess {...scope} />);
  await user.click(await screen.findByRole("button", { name: "重新加载" }));
  await user.click(await screen.findByRole("button", { name: "权限升级" }));
  expect(screen.getByRole("alert")).toHaveTextContent("责任书暂不可用");
  expect(screen.queryByRole("button", { name: "填写申请资料" })).toBeNull();
});

it("已授权项目成员仅主动打开时加载接入文档，关闭后清除正文", async () => {
  const user = userEvent.setup();
  api.mockResolvedValueOnce({ ...approved, owner: false }).mockResolvedValueOnce({ guide: "受限接入说明" });
  render(<ProjectAccess {...scope} />);
  const trigger = await screen.findByRole("button", { name: "接入文档" });
  expect(api).toHaveBeenCalledOnce();
  await user.click(trigger);
  expect(await screen.findByText("受限接入说明")).toBeVisible();
  expect(screen.getByText(/授权截至.*08:00（北京时间）/)).toBeVisible();
  expect(screen.getByRole("link", { name: "进入创作空间" })).toHaveAttribute("href", "/workspace/studio/tools/?view=create");
  await user.click(button("关闭接入文档"));
  expect(screen.queryByText("受限接入说明")).toBeNull();
  expect(screen.queryByText("进入创作空间")).toBeNull();
});

it("查看文档期间收回授权，回到标签页即清理正文和创作入口", async () => {
  api.mockResolvedValueOnce(approved).mockResolvedValueOnce({ guide: "已验证的接入说明" })
    .mockResolvedValue({ ...access, status: "revoked" });
  render(<ProjectAccess {...scope} />);
  await userEvent.click(await screen.findByRole("button", { name: "接入文档" }));
  expect(await screen.findByText("已验证的接入说明")).toBeVisible();
  document.dispatchEvent(new Event("visibilitychange"));
  await waitFor(() => expect(refresh).toHaveBeenCalledOnce());
  expect(await screen.findByRole("button", { name: "重新申请" })).toBeVisible();
  expect(screen.queryByText("已验证的接入说明")).toBeNull();
  expect(screen.queryByText("进入创作空间")).toBeNull();
});

it("本地授权时间到期即关闭打开的文档", async () => {
  vi.useFakeTimers();
  const expires = Math.floor(Date.now() / 1000) + 5;
  api.mockResolvedValueOnce({ ...approved, expires }).mockResolvedValueOnce({ guide: "短期授权说明" })
    .mockResolvedValue({ ...access, status: "approved", expires });
  await act(async () => { render(<ProjectAccess {...scope} />); });
  await act(async () => { fireEvent.click(button("接入文档")); });
  expect(screen.getByText("短期授权说明")).toBeVisible();
  await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
  expect(screen.queryByText("短期授权说明")).toBeNull();
  expect(button("重新申请")).toBeVisible();
});

it("审批通过后站内提醒，按需打开对应模型章节并可查阅全文", async () => {
  const modelId = "sample-video";
  api.mockResolvedValueOnce({ ...access, status: "pending" })
    .mockResolvedValueOnce(approved).mockResolvedValueOnce(approved)
    .mockResolvedValueOnce({ guide: "# 总览\n## 示例 sample-video\n仅限本项目\n## 其他章节\n其他内容" });
  render(<ProjectAccess {...scope} noticeOnly modelId={modelId} />);
  await waitFor(() => expect(api).toHaveBeenCalledOnce());
  expect(screen.queryByRole("button")).toBeNull();
  document.dispatchEvent(new Event("visibilitychange"));
  await userEvent.click(await screen.findByRole("button", { name: "查看视频接入文档" }));
  expect(await screen.findByText(/仅限本项目/)).toBeVisible();
  expect(screen.queryByText(/其他内容/)).toBeNull();
  await userEvent.selectOptions(screen.getByRole("combobox"), "-1");
  expect(screen.getByText(/其他内容/)).toBeVisible();
  expect(api.mock.calls.filter(([url]) => url.includes("/guide?"))).toHaveLength(1);
});

it("站内提示不向未授权项目展示文档或申请入口", async () => {
  api.mockResolvedValueOnce(access);
  const { container } = render(<ProjectAccess {...scope} noticeOnly />);
  await waitFor(() => expect(api).toHaveBeenCalledOnce());
  expect(container).toBeEmptyDOMElement();
});

it("型号前缀相同时不误选其他型号的章节", async () => {
  api.mockResolvedValueOnce(approved).mockResolvedValueOnce({
    guide: "# 总览\n## sample-video-fast\n快速版说明\n## sample-video\n标准版说明",
  });
  render(<ProjectAccess {...scope} noticeOnly modelId="sample-video" />);
  await userEvent.click(await screen.findByRole("button", { name: "查看视频接入文档" }));
  expect(await screen.findByText(/标准版说明/)).toBeVisible();
  expect(screen.queryByText(/快速版说明/)).toBeNull();
});
