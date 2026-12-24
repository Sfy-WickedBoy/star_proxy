import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import App from "../user-portal/src/App";
import type { AssetPromptValue } from "../user-portal/src/AssetPromptEditor";

vi.mock("../user-portal/src/AssetPromptEditor", () => ({
  default: ({ initialText, onChange }: { initialText?: string; onChange: (value: AssetPromptValue) => void }) => (
    <textarea aria-label="视频提示词" defaultValue={initialText}
      onChange={(event) => onChange({ text: event.target.value, serialized: "", mentionedAssetIds: [] })} />
  ),
}));

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
  window.localStorage.clear();
  window.sessionStorage.clear();
});

const field = () => screen.getByLabelText("抽卡师脱敏 ID");
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const set = (input: HTMLElement, value: string) => fireEvent.change(input, { target: { value } });
const accepted = (id: string) => Response.json({ id, status: "succeeded", video_url: "https://example.invalid/result" });
const rejected = (code: string, status = 422) => Response.json({ error: { code } }, { status });

async function openPortal(required: boolean, ...results: Response[]) {
  const sends: Array<Record<string, unknown>> = [];
  const keys: Array<string | null> = [];
  const user = userEvent.setup();
  vi.stubGlobal("scrollTo", vi.fn());
  vi.stubGlobal("fetch", vi.fn(async (input: string, init: RequestInit) => {
    const path = new URL(input, window.location.origin).pathname;
    if (path === "/api/auth/me")
      return Response.json({ authenticated: true, apiKeyId: "test", videoAccess: true, arkVideoSafetyRequired: required });
    if (path === "/v1/models")
      return Response.json({ data: ["2.5", "2.6", "2.0", "2.5-flash", "2.6-flash"].map(version => ({
        id: "doubao-seedance-" + version, display_name: "Doubao-Seedance-" + version, modality: "video",
        capabilities: { supportsUserIdentifier: true, durationMax: version === "2.0" ? 15 : 30, resolutions: version === "2.6"
          ? ["720p", "1080p", "4k"] : version === "2.5-flash" ? ["480p", "720p"] : ["480p", "720p", "1080p"] },
      })) });
    if (path === "/v1/pricing")
      return Response.json({ currency: "CNY", tax_inclusive: false, billing_enabled: false, data: [] });
    if (path === "/api/v3/contents/generations/tasks" && init.method === "POST") {
      sends.push(JSON.parse(String(init.body)));
      keys.push(new Headers(init.headers).get("Idempotency-Key"));
      const result = results.shift();
      if (result) return result;
    }
    throw new Error(`Unexpected request to ${path}`);
  }));
  render(<App />);
  set(screen.getByPlaceholderText("vap_live_..."), "vap_live_offline_test");
  await user.click(button("登录"));
  const prompt = await screen.findByLabelText("视频提示词");
  set(prompt, "纸船沿着河面漂流");
  if (!required) set(field(), "artist_initial");
  return { user, sends, prompt, keys };
}

it("旧会话也必须填写用户标识", async () => {
  const { user, sends } = await openPortal(false, accepted("vid_ip"));
  expect(field()).toBeRequired();
  await user.click(button("生成视频"));
  await waitFor(() => expect(sends).toHaveLength(1));
  expect(sends[0]).toHaveProperty("safety_identifier", "artist_initial");
});

it("登录后项目改为必填，聚焦补填位置，保留提示词并等待用户手动提交", async () => {
  const { user, sends, prompt } = await openPortal(false, rejected("safety_identifier_required"), accepted("vid_1"));
  expect(field()).toBeRequired();
  await user.click(button("生成视频"));
  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("补填当前抽卡师");
  expect(alert).toHaveTextContent("点击“生成视频”");
  expect(alert).not.toHaveTextContent("safety_identifier_required");
  expect(field()).toHaveAccessibleDescription(/联系平台管理员/);
  await waitFor(() => expect(field()).toHaveFocus());
  expect(prompt).toHaveValue("纸船沿着河面漂流");
  set(field(), "artist_test_a");
  expect(screen.queryByRole("alert")).toBeNull();
  expect(sends).toHaveLength(1);
  expect(sends[0]).toHaveProperty("safety_identifier", "artist_initial");
  await user.click(button("生成视频"));
  await screen.findByText(/1 个视频任务已加入当前对话/);
  expect(sends).toHaveLength(2);
  expect(sends[1]).toEqual({ ...sends[0], safety_identifier: "artist_test_a" });
  for (const storage of [window.localStorage, window.sessionStorage]) {
    for (let i = 0; i < storage.length; i++)
      expect(storage.getItem(storage.key(i)!)).not.toContain("artist_test_a");
  }
});

it("必填项目在客户端引导补填，具体说明格式问题并阻止无效提交", async () => {
  const { user, sends } = await openPortal(true, rejected("safety_identifier_invalid"));
  await user.click(button("补填脱敏 ID"));
  expect(field()).toHaveFocus();
  expect(screen.getByRole("alert")).toHaveTextContent("补填当前抽卡师");
  for (const [value, hint] of [
    ["a".repeat(65), "不要自行截短"], ["a@example.invalid", "邮箱"], ["13800000000", "手机号"],
    ["sk-invalid", "密钥"], ["user id", "空格"], ["--", "至少包含一个字母或数字"],
  ]) {
    set(field(), value);
    expect(field()).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("alert")).toHaveTextContent(hint);
    expect(screen.getByRole("alert")).not.toHaveTextContent(value);
  }
  await user.click(button("核对脱敏 ID"));
  expect(field()).toHaveFocus();
  expect(sends).toHaveLength(0);
  set(field(), "artist_test_b");
  await user.click(button("生成视频"));
  expect(await screen.findByRole("alert")).toHaveTextContent("未通过校验");
  expect(field()).toHaveFocus();
  await user.click(button("核对脱敏 ID"));
  expect(sends).toHaveLength(1);
  set(field(), "artist_test_c");
  expect(button("生成视频")).toBeEnabled();
  expect(field()).toHaveAttribute("aria-invalid", "false");
});

it("模型测试提示如何补填，限流时保留原 ID 并提示暂停", async () => {
  const { user, sends, keys } = await openPortal(false, rejected("safety_identifier_required"),
    rejected("safety_identifier_rate_limited", 429), accepted("vid_1"));
  await user.click(button("模型测试"));
  const prompt = await screen.findByLabelText("测试提示词");
  set(prompt, "一朵云飘过山峰");
  await user.click(button("发送真实测试"));
  expect(await screen.findByRole("alert")).toHaveTextContent("点击“发送真实测试”");
  expect(field()).toHaveFocus();
  expect(prompt).toHaveValue("一朵云飘过山峰");
  set(field(), "artist_test_d");
  expect(sends).toHaveLength(1);
  await user.click(button("发送真实测试"));
  expect(await screen.findByRole("alert")).toHaveTextContent("保留原脱敏 ID，暂停提交");
  expect(field()).toHaveValue("artist_test_d");
  expect(field()).toHaveAttribute("aria-invalid", "false");
  expect(sends).toHaveLength(2);
  expect(sends[1]).toEqual({ ...sends[0], safety_identifier: "artist_test_d" });
  await user.click(button("发送真实测试"));
  expect(sends).toHaveLength(3);
  expect(sends[2]).toEqual(sends[1]);
  expect(keys[1]).toBeTruthy();
  expect(keys[2]).toBeTruthy();
  expect(keys[2]).not.toBe(keys[1]);
});

it("网关状态和标识错误码矛盾时先核对任务，不引导换 ID 或换幂等键", async () => {
  const { user, sends, keys } = await openPortal(true, rejected("safety_identifier_rate_limited", 502), accepted("vid_1"));
  await user.click(button("模型测试"));
  set(await screen.findByLabelText("测试提示词"), "树林和河流");
  set(field(), "artist_test_g");
  await user.click(button("发送真实测试"));
  expect(await screen.findByRole("alert")).toHaveTextContent("先核对任务记录");
  expect(sends).toHaveLength(1);
  await user.click(button("发送真实测试"));
  expect(sends).toHaveLength(2);
  expect(sends[1]).toEqual(sends[0]);
  expect(keys[0]).toBeTruthy();
  expect(keys[1]).toBe(keys[0]);
});

it("视频创建遇到网关错误时复用幂等键，改提示词后使用新键", async () => {
  const { user, keys, prompt } = await openPortal(false, rejected("gateway", 502), rejected("gateway", 502), accepted("vid_new"));
  await user.click(button("生成视频"));
  await user.click(button("生成视频"));
  set(prompt, "另一只纸船");
  await user.click(button("生成视频"));
  expect(keys).toHaveLength(3);
  expect(keys[0]).toBeTruthy();
  expect(keys[1]).toBe(keys[0]);
  expect(keys[2]).not.toBe(keys[0]);
});

it.each([
  ["doubao-seedance-2.5-flash", "480p"],
  ["doubao-seedance-2.6-flash", "1080p"],
])("切换到 %s 后按模型能力选择分辨率和时长", async (model, resolution) => {
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
  try {
    const { user, sends } = await openPortal(true, accepted("vid_flash"));
    const select = screen.getByLabelText("选择视频模型");
    set(field(), "artist_test_f");
    await user.selectOptions(select, "doubao-seedance-2.6");
    await user.click(button(/720P.*1条/));
    expect(screen.queryByRole("button", { name: "480P" })).toBeNull();
    await user.click(button("4K"));
    await user.click(button("30s"));
    await user.click(button("完成"));
    expect(button(/4K.*30秒/)).toBeVisible();
    await user.selectOptions(select, "doubao-seedance-2.0");
    expect(button(/720P.*15秒/)).toBeVisible();
    await user.selectOptions(select, model);
    await user.click(button(/720P.*15秒/));
    if (model === "doubao-seedance-2.5-flash") expect(screen.queryByRole("button", { name: "1080P" })).toBeNull();
    expect(button("480P")).toBeVisible();
    expect(screen.queryByRole("button", { name: "4K" })).toBeNull();
    await user.click(button(resolution.toUpperCase()));
    await user.click(button("30s"));
    await user.click(button("完成"));
    expect(sends).toEqual([]);
    await user.click(button("生成视频"));
    await screen.findByText(/1 个视频任务已加入当前对话/);
    expect(sends).toHaveLength(1);
    expect(sends[0]).toMatchObject({ model, duration: 30, resolution, safety_identifier: "artist_test_f" });
  } finally {
    Reflect.deleteProperty(HTMLDialogElement.prototype, "showModal");
    Reflect.deleteProperty(HTMLDialogElement.prototype, "close");
  }
});

it("批量创建中途需要补填时只保留剩余数量，核对后不重复创建已成功的视频", async () => {
  // jsdom does not implement the native dialog lifecycle.
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
  try {
    const { user, sends, keys } = await openPortal(false, accepted("vid_1"),
      rejected("safety_identifier_required"), accepted("vid_2"), accepted("vid_3"));
    await user.click(button(/720P.*1条/));
    await user.click(button("3"));
    await user.click(button("9:16"));
    await user.click(button("完成"));
    await user.click(button("生成视频"));
    expect(await screen.findByRole("alert")).toHaveTextContent("补填当前抽卡师");
    expect(screen.getByText(/已成功创建 1 个任务/)).toBeVisible();
    expect(button(/720P.*2条/)).toBeVisible();
    expect(sends).toHaveLength(2);
    set(field(), "artist_test_e");
    await user.click(button("生成视频"));
    await screen.findByText(/2 个视频任务已加入当前对话/);
    expect(sends).toHaveLength(4);
    expect(new Set(keys).size).toBe(4);
    for (const body of sends.slice(2)) {
      expect(body).toEqual({ ...sends[0], safety_identifier: "artist_test_e" });
      expect(body.ratio).toBe("9:16");
    }
  } finally {
    Reflect.deleteProperty(HTMLDialogElement.prototype, "showModal");
    Reflect.deleteProperty(HTMLDialogElement.prototype, "close");
  }
});

it("批量中途遇到网关错误时，原按钮只重发未确认项并复用它的键", async () => {
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
  try {
    const { user, sends, keys } = await openPortal(false, accepted("vid_first"),
      rejected("gateway", 502), accepted("vid_second"), accepted("vid_third"));
    await user.click(button(/720P.*1条/));
    await user.click(button("3"));
    await user.click(button("完成"));
    await user.click(button("生成视频"));
    await screen.findByRole("alert");
    expect(button(/720P.*2条/)).toBeVisible();
    expect(sends).toHaveLength(2);
    await user.click(button("生成视频"));
    await screen.findByText(/2 个视频任务已加入当前对话/);
    expect(sends).toHaveLength(4);
    expect(sends[2]).toEqual(sends[1]);
    expect(keys[1]).toBeTruthy();
    expect(keys[2]).toBe(keys[1]);
    expect(new Set(keys).size).toBe(3);
  } finally {
    Reflect.deleteProperty(HTMLDialogElement.prototype, "showModal");
    Reflect.deleteProperty(HTMLDialogElement.prototype, "close");
  }
});

it("历史视频重新生成被拒绝时回到原视频的编辑界面，补填后手动提交", async () => {
  const { user, sends, prompt } = await openPortal(false, accepted("vid_1"),
    rejected("safety_identifier_required"), accepted("vid_2"));
  await user.click(button("生成视频"));
  await screen.findByText(/1 个视频任务已加入当前对话/);
  set(prompt, "后续另一条视频的描述");
  await user.click(button("打开视频详情"));
  await user.click(button("重新生成"));
  expect(await screen.findByRole("alert")).toHaveTextContent("补填当前抽卡师");
  expect(field()).toHaveFocus();
  expect(screen.getByLabelText("视频提示词")).toHaveValue("纸船沿着河面漂流");
  expect(sends).toHaveLength(2);
  set(field(), "artist_test_f");
  await user.click(button("生成视频"));
  await screen.findByText(/1 个视频任务已加入当前对话/);
  expect(sends).toHaveLength(3);
  expect(sends[2]).toEqual({ ...sends[0], safety_identifier: "artist_test_f" });
});


it("未授权 Key 即便直接进入任务链接也不展示创作或任务记录", async () => {
  window.history.replaceState(null, "", "/?view=tasks");
  const user = userEvent.setup();
  vi.stubGlobal("scrollTo", vi.fn());
  const paths: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: string) => {
    const path = new URL(input, window.location.origin).pathname;
    paths.push(path);
    if (path === "/api/auth/me") return Response.json({ authenticated: true, apiKeyId: "ordinary" });
    return Response.json({ data: [] });
  }));
  render(<App />);
  expect(screen.queryByText("任务记录")).toBeNull();
  set(screen.getByPlaceholderText("vap_live_..."), "vap_live_offline_test");
  await user.click(button("登录"));
  await screen.findByRole("button", { name: "退出创作空间" });
  expect(screen.queryByText("视频生成")).toBeNull();
  expect(screen.queryByText("任务记录")).toBeNull();
  expect(paths.some(path => path.includes("contents/generations"))).toBe(false);
});
