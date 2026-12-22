import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { requestAdminApi } from "../app/admin-api";
import OnboardingPanel from "../app/onboarding-panel";
import { endpoint, parseImport, template, type Order, type Workspace } from "../app/onboarding";

const base: Workspace = {
  orders: [], rateEnabled: true, references: [{ ref: "example-account", projectName: "example-film" }],
  models: [{ model: "glm-5.2", displayName: "GLM 5.2", modality: "text", defaultQps: 5, maxQps: 50 }],
};
const flash = "deepseek-v4.1-flash";
const releases = [flash + "-1017", flash + "-1214"];
const text = { modality: "text", defaultQps: 10, maxQps: 50 };
const flashCatalog: Workspace = { ...base, models: [
  ...base.models,
  { ...text, model: flash, displayName: "DeepSeek V4.1 Flash（兼容 ID）", compatibilityOnly: true },
  { ...text, model: releases[0], displayName: "DeepSeek V4.1 Flash 1017", releaseDate: "2026-10-17" },
  { ...text, model: releases[1], displayName: "DeepSeek V4.1 Flash 1214", releaseDate: "2026-12-14" },
] };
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

const parsedTxt = {
  spec: { ...template, credentialRef: undefined, qps: null, quotas: {} }, missing: [], warnings: [],
};
function txtFile() {
  return Object.assign(new File(["private-fixture"], "private-name.txt", { type: "text/plain" }), {
    text: vi.fn(), arrayBuffer: vi.fn(),
  });
}

describe("TXT 开通单", () => {
  it("预选已识别的 Seedance 接入点，取消模型后从提交的配置中一并移除", async () => {
    const mini = "doubao-seedance-2.0-mini", fast = "doubao-seedance-2.0-fast";
    const ep1 = "ep-20250101000001-mock1", ep2 = "ep-20250101000002-mock2";
    const models = [mini, fast].map((model) => ({ ...text, model, displayName: model, modality: "video" }));
    const { adminApi, user, show } = setup();
    adminApi.mockResolvedValueOnce({ ...base, models }).mockResolvedValueOnce({
      ...parsedTxt, spec: { ...parsedTxt.spec, models: [mini, fast], arkEndpoints: { [mini]: ep1, [fast]: ep2 } },
    }).mockRejectedValueOnce(new Error("未提交"));
    show();
    await user.upload(await screen.findByLabelText("选择开通单 TXT 文件"), txtFile());
    expect(await screen.findByText(ep1)).toBeVisible();
    expect(screen.getByRole("checkbox", { name: /2.0-mini/ })).toBeChecked();
    await user.click(screen.getByRole("checkbox", { name: /2.0-fast/ }));
    expect(screen.getByText(/已选 1 个自定义接入点/)).toBeVisible();
    await user.type(screen.getByLabelText("当前超级管理员密码"), "mocked");
    await user.click(screen.getByRole("button", { name: "校验并提交开通单" }));
    const spec = JSON.parse(adminApi.mock.calls[2][1].body.get("spec"));
    expect(spec.models).toEqual([mini]);
    expect(spec.arkEndpoints).toEqual({ [mini]: ep1 });
    expect(JSON.stringify(spec)).not.toContain(ep2);
  });

  it("无需凭证引用，按原始文件解析，仅在密码复核后提交，使用同源 Session、CSRF 和固定文件名", async () => {
    const user = userEvent.setup();
    const fetch = vi.spyOn(globalThis, "fetch")
      .mockResolvedValueOnce(Response.json({ ...base, references: [] }))
      .mockResolvedValueOnce(Response.json(parsedTxt))
      .mockResolvedValueOnce(Response.json({ order: { ...order("project"), spec: parsedTxt.spec, txtArchived: true } }));
    try {
      render(<OnboardingPanel supervisor adminApi={(path, init) => requestAdminApi(path, init, "mock-csrf")} onChanged={vi.fn()} />);
      expect(await screen.findByRole("button", { name: "导入 TXT" })).toBeEnabled();
      const download = screen.getByRole("link", { name: "下载 TXT 模板" });
      expect(download).toHaveAttribute("download", "customer-onboarding.txt");
      const lines = decodeURIComponent((download.getAttribute("href") ?? "").split(",")[1]).trim().split("\r\n");
      expect(lines).toEqual(["项目名：", "api-key：", "用户名：", "ak：", "sk：", "模型："]);
      expect(screen.getByText(/本机文件不变/)).toBeVisible();
      expect(screen.getByText(/登录地址和密码/)).toHaveTextContent("音频接入点不会自动授权");
      const upload = txtFile();
      await user.upload(screen.getByLabelText("选择开通单 TXT 文件"), upload);
      const project = await screen.findByLabelText("火山项目名");
      expect(project).toHaveValue(template.projectName);
      expect(project).toHaveAttribute("readonly");
      expect(screen.getByLabelText("火山用户名（选填）")).toHaveValue(template.volcengineUsername);
      expect(screen.getByRole("checkbox", { name: /GLM 5.2/ })).toBeChecked();
      expect(screen.queryByLabelText("火山凭证引用")).toBeNull();
      expect(document.querySelectorAll('input[type="password"]')).toHaveLength(1);
      const [parsePath, parse] = fetch.mock.calls[1];
      expect(parsePath).toBe(endpoint + "/parse-txt");
      expect(parse?.body).toBe(upload);
      expect(new Headers(parse?.headers).get("content-type")).toBe("application/octet-stream");
      const submit = screen.getByRole("button", { name: "校验并提交开通单" });
      await user.click(submit);
      expect(fetch).toHaveBeenCalledTimes(2);
      await user.type(screen.getByLabelText("当前超级管理员密码"), "mocked");
      await user.click(submit);
      expect(await screen.findByText("TXT 原件已加密留存")).toBeVisible();
      const [submitPath, create] = fetch.mock.calls[2];
      expect(submitPath).toBe(endpoint + "/import-txt");
      for (const init of [parse, create]) {
        expect(init?.method).toBe("POST");
        expect(init?.credentials).toBe("same-origin");
        expect(new Headers(init?.headers).get("x-csrf-token")).toBe("mock-csrf");
      }
      expect(new Headers(create?.headers).has("content-type")).toBe(false);
      const form = create?.body as FormData;
      expect([...form.keys()].sort()).toEqual(["currentPassword", "file", "spec"]);
      expect(form.get("file")).toMatchObject({ name: "onboarding.txt", size: upload.size });
      expect(form.get("currentPassword")).toBe("mocked");
      const spec = JSON.parse(String(form.get("spec")));
      expect(spec).not.toHaveProperty("credentialRef");
      expect(spec).not.toHaveProperty("currentPassword");
      expect(upload.text).not.toHaveBeenCalled();
      expect(upload.arrayBuffer).not.toHaveBeenCalled();
      expect(document.body.innerHTML).not.toContain("private-");
      expect(window.localStorage.length + window.sessionStorage.length).toBe(0);
    } finally { fetch.mockRestore(); }
  });

  it("缺少项目时可补填，仅传缺失凭证，手选授权模型，提交失败清除密码并保留普通表单", async () => {
    const { user, show, adminApi } = setup();
    adminApi.mockResolvedValueOnce({ ...base, references: [] }).mockResolvedValueOnce({
      spec: { ...parsedTxt.spec, projectName: "", customerName: "", keyName: "", models: [] },
      missing: ["sk", "apiKey"], warnings: ["已忽略未识别的行。"],
    }).mockRejectedValueOnce(new Error("项目不存在"));
    show();
    await user.upload(await screen.findByLabelText("选择开通单 TXT 文件"), txtFile());
    expect(await screen.findByText("已忽略未识别的行。")).toBeVisible();
    expect(screen.queryByLabelText("火山 AK")).toBeNull();
    await user.type(screen.getByLabelText("火山项目名"), "custom-project");
    expect(screen.getByLabelText("客户名称")).toHaveValue("custom-project");
    expect(screen.getByLabelText("业务 Key 名称")).toHaveValue("custom-project");
    await user.type(screen.getByLabelText("客户名称"), "的客户");
    const submit = screen.getByRole("button", { name: "校验并提交开通单" });
    expect(submit).toBeDisabled();
    await user.click(screen.getByRole("checkbox", { name: /GLM 5.2/ }));
    await user.type(screen.getByLabelText("各模型推理 QPS"), "5");
    await user.click(screen.getByText(/项目额度 ·/));
    await user.selectOptions(screen.getByLabelText("查询 QPM"), "60");
    await user.selectOptions(screen.getByLabelText("来源 IP 策略"), "allowlist");
    await user.type(screen.getByLabelText("客户服务器公网出口 IP"), "192.0.2.3");
    const labels = ["当前超级管理员密码", "火山 SK", "方舟 API Key"];
    for (const label of labels) {
      const input = screen.getByLabelText(label);
      expect(input).toHaveAttribute("type", "password");
      expect(input).toBeRequired();
      await user.type(input, "demo-only");
    }
    await user.click(submit);
    expect(await screen.findByRole("alert")).toHaveTextContent("项目不存在");
    for (const label of labels) expect(screen.getByLabelText(label)).toHaveValue("");
    expect(screen.getByLabelText("客户名称")).toHaveValue("custom-project的客户");
    expect(adminApi).toHaveBeenCalledTimes(3);
    const body: FormData = adminApi.mock.calls[2][1].body;
    expect([...body.keys()].sort()).toEqual(["apiKey", "currentPassword", "file", "sk", "spec"]);
    expect(body.get("sk")).toBe("demo-only");
    expect(body.get("apiKey")).toBe("demo-only");
    expect(body.get("spec")).not.toContain("demo-only");
    expect(JSON.parse(String(body.get("spec")))).toMatchObject({
      projectName: "custom-project", customerName: "custom-project的客户", keyName: "custom-project", qps: 5,
      models: ["glm-5.2"], quotas: { readQpm: 60 }, access: { mode: "allowlist", allowedIps: ["192.0.2.3"] },
    });
  });

  it("拒绝空文件和超限文件，可取消上传及重新选择同一文件，忽略迟到的解析结果", async () => {
    const { user, show, adminApi } = setup();
    let finish!: (result: unknown) => void;
    adminApi.mockResolvedValueOnce(base).mockReturnValueOnce(new Promise((resolve) => { finish = resolve; }))
      .mockRejectedValueOnce(new Error("无法解析 TXT"))
      .mockResolvedValueOnce(parsedTxt)
      .mockResolvedValueOnce({ ...parsedTxt, spec: { ...parsedTxt.spec, customerName: "新客户" }, missing: ["ak"] });
    show();
    const input = await screen.findByLabelText("选择开通单 TXT 文件");
    for (const length of [0, 64 * 1024 + 1]) {
      await user.upload(input, new File([new Uint8Array(length)], "size.txt"));
      expect(await screen.findByRole("alert")).toHaveTextContent("64 KiB");
    }
    expect(adminApi).toHaveBeenCalledTimes(1);
    await user.upload(input, new File([new Uint8Array(64 * 1024)], "size.txt"));
    expect(screen.getByRole("button", { name: "新建开通单" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "取消上传" }));
    expect(adminApi.mock.calls[1][1].signal.aborted).toBe(true);
    const upload = txtFile();
    await user.upload(input, upload);
    expect(await screen.findByRole("alert")).toHaveTextContent("无法解析 TXT");
    await user.upload(input, upload);
    await user.type(await screen.findByLabelText("当前超级管理员密码"), "mocked");
    await user.upload(input, upload);
    expect(await screen.findByLabelText("火山 AK")).toHaveValue("");
    expect(screen.getByLabelText("当前超级管理员密码")).toHaveValue("");
    await act(async () => finish(parsedTxt));
    expect(screen.getByLabelText("客户名称")).toHaveValue("新客户");
    await user.click(screen.getByRole("button", { name: "取消" }));
    expect(screen.queryByLabelText("当前超级管理员密码")).toBeNull();
    expect(screen.getByRole("button", { name: "导入 TXT" })).toBeEnabled();
  });

  it("提交期间禁用重选与重复提交，不将非凭证字段当作补录项", async () => {
    const { user, show, adminApi } = setup();
    let finish!: (result: unknown) => void;
    adminApi.mockResolvedValueOnce(base)
      .mockResolvedValueOnce({ ...parsedTxt, missing: ["loginUrl"] })
      .mockResolvedValueOnce(parsedTxt)
      .mockReturnValueOnce(new Promise((resolve) => { finish = resolve; }));
    show();
    const input = await screen.findByLabelText("选择开通单 TXT 文件");
    await user.upload(input, txtFile());
    expect(await screen.findByRole("alert")).toHaveTextContent("无法识别 TXT 解析结果");
    expect(screen.queryByLabelText("当前超级管理员密码")).toBeNull();
    await user.upload(input, txtFile());
    await user.type(await screen.findByLabelText("当前超级管理员密码"), "mocked");
    const submit = screen.getByRole("button", { name: "校验并提交开通单" });
    await user.dblClick(submit);
    expect(submit).toBeDisabled();
    expect(screen.getByRole("button", { name: "重新选择 TXT" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "取消" })).toBeDisabled();
    expect(screen.getByLabelText("当前超级管理员密码")).toHaveValue("");
    expect(adminApi).toHaveBeenCalledTimes(4);
    await act(async () => finish({ order: { ...order("project"), txtArchived: true } }));
    expect(screen.getByText("TXT 原件已加密留存")).toBeVisible();
  });
});

describe("客户开通中心", () => {
  it("按日期独立勾选 Flash 两版，预览和提交的模型 ID 与日期一致", async () => {
    const { adminApi, show, user } = setup();
    adminApi.mockResolvedValueOnce(flashCatalog).mockImplementation(async (path, init) => {
      const spec = JSON.parse(init.body);
      return path === endpoint + "/preview" ? { spec } : { order: { ...order("project"), spec } };
    });
    show();
    await user.upload(await screen.findByLabelText("选择开通单文件"), upload({ ...template, models: [releases[0]] }));
    const search = await screen.findByLabelText("搜索方舟模型");
    fireEvent.change(search, { target: { value: "deepseekv4.1flash" } });
    expect(screen.getAllByRole("checkbox", { name: /Flash/ })).toHaveLength(2);
    expect(screen.getByRole("checkbox", { name: /Flash 1017.*2026-10-17/ })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: /Flash 1214.*2026-12-14/ })).not.toBeChecked();
    fireEvent.change(search, { target: { value: "Flash 2026-12-14" } });
    expect(screen.queryByRole("checkbox", { name: /1017/ })).toBeNull();
    await user.click(screen.getByRole("checkbox", { name: /1214/ }));
    await user.click(screen.getByRole("button", { name: /校验并预览/ }));
    const preview = within((await screen.findByText("核对开通单")).parentElement!);
    expect(preview.getByText(releases[0]).parentElement).toHaveTextContent("2026-10-17");
    expect(preview.getByText(releases[1]).parentElement).toHaveTextContent("2026-12-14");
    await user.click(preview.getByRole("button", { name: "提交开通单" }));
    const details = within(await screen.findByLabelText("开通单详情"));
    expect(details.getByText(releases[1]).parentElement).toHaveTextContent("2026-12-14");
    expect(JSON.parse(adminApi.mock.calls[2][1].body).models).toEqual(releases);
  });

  it("旧 TXT 明确指定兼容 ID 时提示并保留原选择，不自动改为任一固定版", async () => {
    const { adminApi, show, user } = setup();
    adminApi.mockResolvedValueOnce(flashCatalog).mockResolvedValueOnce({
      ...parsedTxt, spec: { ...parsedTxt.spec, models: [flash] },
    });
    show();
    await user.upload(await screen.findByLabelText("选择开通单 TXT 文件"), txtFile());
    expect(await screen.findByText(/导入文件包含不带日期的兼容 ID/)).toBeVisible();
    const compat = screen.getByRole("checkbox", { name: /兼容 ID/ });
    expect(compat).toBeChecked();
    for (const name of [/1017/, /1214/]) expect(screen.getByRole("checkbox", { name })).not.toBeChecked();
    await user.click(compat);
    expect(screen.queryByText(/导入文件包含不带日期的兼容 ID/)).toBeNull();
    expect(screen.getByRole("button", { name: "校验并提交开通单" })).toBeDisabled();
  });

  it("按简写、公开标识或视频类型找到 Seedance 新型号，切换搜索不丢失选择", async () => {
    const { adminApi, show, user } = setup();
    const video = { modality: "video", defaultQps: 1, maxQps: 10 };
    adminApi.mockResolvedValueOnce({ ...base, models: [...base.models,
      { ...video, model: "doubao-seedance-2.6", displayName: "Doubao Seedance 2.6" },
      { ...video, model: "doubao-seedance-2.5-flash", displayName: "Doubao Seedance 2.5 Flash" },
    ] });
    show();
    await user.click(await screen.findByRole("button", { name: "新建开通单" }));
    expect(screen.getByText("国内方舟 · 共 3 项")).toBeVisible();
    const search = screen.getByLabelText("搜索方舟模型");
    await user.type(search, "seedance2.6");
    await user.click(screen.getByRole("checkbox", { name: /Seedance 2\.6/ }));
    expect(screen.queryByRole("checkbox", { name: /Flash/ })).toBeNull();
    await user.clear(search);
    await user.type(search, "2.5-flash");
    await user.click(screen.getByRole("checkbox", { name: /2\.5 Flash/ }));
    await user.clear(search);
    await user.type(search, "视频");
    expect(screen.getByRole("checkbox", { name: /2\.6/ })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: /Flash/ })).toBeChecked();
    expect(screen.queryByRole("checkbox", { name: /GLM/ })).toBeNull();
    expect(screen.getByLabelText("各模型推理 QPS")).toHaveAttribute("max", "10");
    expect(adminApi).toHaveBeenCalledTimes(1);
  });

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
    adminApi.mockResolvedValueOnce({ ...base, orders: [{ ...order("project"), txtArchived: true }] }).mockResolvedValueOnce({ order: order("channel") });
    show();
    const confirm = await screen.findByRole("button", { name: "确认创建项目" });
    expect(screen.queryByText("TXT 原件已加密留存")).toBeNull();
    expect(screen.queryByText("导入 TXT")).toBeNull();
    expect(screen.queryByText("下载 TXT 模板")).toBeNull();
    expect(document.querySelector('input[type="file"]')).toBeNull();
    await user.click(confirm);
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
    const spec = { ...template, models: [...template.models, ...releases] };
    result.spec = { ...spec, access: { mode: "unrestricted", allowedIps: [] } };
    const secret = "one-time-demo-value";
    adminApi.mockResolvedValueOnce({ ...flashCatalog, orders: [{ ...order("issue"), spec }] }).mockResolvedValueOnce({ order: result, secret });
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
    expect(bundle).toContain("模型版本 deepseek-v4.1-flash-1017 · 2026-10-17");
    expect(bundle).toContain("模型版本 deepseek-v4.1-flash-1214 · 2026-12-14");
    expect(bundle).not.toContain("deepseek-v4-1-flash-26");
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
