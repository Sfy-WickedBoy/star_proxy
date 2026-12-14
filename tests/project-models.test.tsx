import { readFileSync } from "node:fs";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";

import ModelRelayPanel from "../app/model-relay-panel";
import { CLIENT_DOCS_URL } from "../app/client-docs-manifest";
import { channelLimits, modelAvailability, type ApiKey, type Channel, type ProjectModel } from "../app/project-models";

const project = { name: "project_a", displayName: "客户甲" };
const other = { name: "project_b", displayName: "客户乙" };
const base = "/api/internal/project/project_a/models";
const model: ProjectModel = {
  model: "text-embedding-v3", displayName: "Text Embedding V3", manufacturer: "alibaba",
  provider: "maxmodel", providers: ["maxmodel", "aliyun_bailian"], modality: "embedding",
  channelCapabilities: { maxmodel: { embeddings: true }, aliyun_bailian: { embeddings: true } },
  channelRegions: { aliyun_bailian: ["cn-beijing", "ap-southeast-1"] },
  enabled: false, version: 0, channels: [],
};
const channel: Channel = {
  id: "max", name: "图像与向量", projectName: project.name, provider: "maxmodel",
  status: "active", credentialId: "version-1",
};
const bailian = { ...channel, id: "ali", name: "百炼北京", provider: "aliyun_bailian" };
const group = [{ channelId: channel.id, name: channel.name, provider: channel.provider, status: "active", weight: 3 }];
const key = { projectName: project.name, id: "key-A", name: "生产", keyPrefix: "demo", status: "active" };
const visible = { id: model.model, display_name: model.displayName, manufacturer: "alibaba", modality: "embedding", capabilities: { embeddings: true } };

function setup({ models = [model], channels = [channel], apiKeys = [key], projects = [project],
  respond = () => undefined,
}: {
  models?: ProjectModel[]; channels?: Channel[]; apiKeys?: ApiKey[]; projects?: typeof project[];
  respond?: (path: string, init?: RequestInit) => Record<string, unknown> | Promise<Record<string, unknown>> | undefined;
} = {}) {
  const api = vi.fn(async (path: string, init?: RequestInit): Promise<Record<string, unknown>> => {
    const custom = respond(path, init);
    if (custom) return custom;
    if (path === "/api/internal/model/catalog") return { models: models.map((item) => ({ ...item, id: item.model })) };
    if (path.includes("/provider/channels?")) return { channels };
    if (path.endsWith("/models")) return { models };
    if (path.includes("/models/preview")) return { projectName: project.name, models: [visible] };
    if (path.startsWith("/api/internal/billing/rates")) return { month: "2026-11", rates: [
      { model: model.model, modality: "embedding", rules: [{ metric: "input_tokens", dimension: "", unitPriceYuan: "0", unitSize: 1000000 }] },
    ] };
    if (init?.method === "PUT") {
      const body = JSON.parse(String(init.body));
      return { model: { ...model, ...body, version: body.version + 1 } };
    }
    return { usage: [], tasks: [], stats: [] };
  });
  const user = userEvent.setup();
  render(<ModelRelayPanel projects={projects} apiKeys={apiKeys} adminApi={api} />);
  return { user, api, writes: () => api.mock.calls.filter(([, init]) => init?.method === "PUT") };
}

afterEach(() => vi.unstubAllGlobals());

it("按媒体类型展示生成数量，区分视频时长与图片数量", () => {
  expect(channelLimits({ maxN: 1, durationMin: 2, durationMax: 12 }, "video")).toEqual(["时长 2–12 秒", "最多生成 1 条视频"]);
  expect(channelLimits({ maxN: 4 }, "image")).toEqual(["最多生成 4 张图片"]);
});

it("首次点击启用预选唯一可用渠道，确认后只提交一次带版本的启用操作", async () => {
  const { user, writes } = setup();
  const toggle = await screen.findByLabelText("启用Text Embedding V3");
  await user.click(toggle);
  const dialog = within(screen.getByRole("dialog"));
  expect(dialog.getByLabelText("添加图像与向量")).toBeChecked();
  expect(toggle).not.toBeChecked();
  expect(writes()).toHaveLength(0);
  await user.click(dialog.getByLabelText("自动权重"));
  await user.click(dialog.getByRole("button", { name: "保存并启用" }));
  await waitFor(() => expect(toggle).toBeChecked());
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(writes()).toHaveLength(1);
  expect(writes()[0][0]).toBe(base + "/text-embedding-v3/channels");
  expect(JSON.parse(String(writes()[0][1]?.body))).toEqual({
    version: 0, enabled: true, routingMode: "automatic", channels: [{ channelId: "max", weight: 1 }],
  });
});

it("多个候选要求主动选择，取消、仅保存与复用已有渠道启用各自独立", async () => {
  const { user, writes } = setup({ channels: [channel, bailian] });
  const toggle = await screen.findByLabelText("启用Text Embedding V3");
  await user.click(toggle);
  expect(screen.getByRole("button", { name: "保存并启用" })).toBeDisabled();
  await user.click(screen.getByLabelText("添加百炼北京"));
  await user.keyboard("{Escape}");
  expect(writes()).toHaveLength(0);
  await user.click(screen.getByRole("button", { name: "配置Text Embedding V3渠道" }));
  expect(screen.getByLabelText("添加百炼北京")).not.toBeChecked();
  await user.click(screen.getByLabelText("添加图像与向量"));
  await user.click(screen.getByRole("button", { name: "仅保存配置" }));
  expect(toggle).not.toBeChecked();
  expect(JSON.parse(String(writes()[0][1]?.body)).enabled).toBe(false);
  await user.click(toggle);
  expect(toggle).toBeChecked();
  expect(JSON.parse(String(writes()[1][1]?.body))).toMatchObject({ version: 1, enabled: true });
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("启用请求完成前锁定重复提交和其他配置入口，失败后仍可查看详情", async () => {
  let rejectSave!: (error: Error) => void;
  const pending = new Promise<Record<string, unknown>>((_resolve, reject) => { rejectSave = reject; });
  const { user, writes } = setup({
    models: [{ ...model, channels: group, version: 1 }], projects: [project, other],
    respond(_path, init) { return init?.method === "PUT" ? pending : undefined; },
  });
  const toggle = await screen.findByLabelText("启用Text Embedding V3");
  const details = screen.getByRole("button", { name: "查看 text-embedding-v3 模型详情" });
  await user.click(toggle);
  expect(toggle).toBeDisabled();
  expect(screen.getByLabelText("当前客户项目")).toBeDisabled();
  expect(details).toBeDisabled();
  expect(screen.getByRole("button", { name: "客户视角预览" })).toBeDisabled();
  await user.click(toggle);
  expect(writes()).toHaveLength(1);
  await act(async () => rejectSave(new Error("配置已更新，请刷新后重试")));
  expect(await screen.findByRole("alert")).toHaveTextContent("配置已更新，请刷新后重试");
  expect(toggle).not.toBeChecked();
  expect(details).toBeEnabled();
});

it("缺少同项目渠道时列出支持的接入类型和超级管理员入口，不发送空绑定", async () => {
  const { user, writes } = setup({ channels: [{ ...channel, projectName: other.name }] });
  await user.click(await screen.findByLabelText("启用Text Embedding V3"));
  const dialog = within(screen.getByRole("dialog"));
  expect(dialog.getByRole("note")).toHaveTextContent(/超级管理员.*供应商渠道.*project_a.*MaxModel、阿里百炼/);
  expect(dialog.queryByLabelText("添加图像与向量")).toBeNull();
  expect(dialog.getByRole("button", { name: "保存并启用" })).toBeDisabled();
  await user.click(dialog.getByRole("button", { name: "刷新渠道" }));
  expect(writes()).toHaveLength(0);
});

it("已绑定渠道失效时必须重新选择可用渠道，保存冲突不误报启用", async () => {
  const { user, writes } = setup({
    models: [{ ...model, channels: group }],
    channels: [{ ...channel, status: "disabled" }, bailian],
    respond(_path, init) {
      if (init?.method === "PUT") throw new Error("渠道已停用，请刷新后重新选择");
      return undefined;
    },
  });
  const toggle = await screen.findByLabelText("启用Text Embedding V3");
  await user.click(toggle);
  const save = screen.getByRole("button", { name: "保存并启用" });
  expect(save).toBeDisabled();
  await user.click(screen.getByLabelText("添加百炼北京"));
  await user.click(save);
  expect(await within(screen.getByRole("dialog")).findByRole("alert")).toHaveTextContent("请刷新后重新选择");
  expect(toggle).not.toBeChecked();
  expect(writes()).toHaveLength(1);
});

it("缺少凭证、历史渠道、地域不匹配和停用渠道不算可启用", () => {
  const result = modelAvailability(model, [
    { ...channel, legacyRetired: true }, { ...channel, credentialId: null },
    { ...bailian, config: { region: "eu-central-1" } }, { ...channel, status: "disabled" },
  ]);
  expect(result.canEnable).toBe(false);
  expect(result.reason).toContain("缺少有效凭证");
  expect(result.reason).toContain("当前地域不支持");
  expect(result.reason).toContain("历史渠道已停用");
  expect(result.missing).toBe(true);
});

it("状态与厂商、类型、搜索组合筛选，已启用但缺少渠道的模型仍可停用", async () => {
  const { user } = setup({ models: [
    model, { ...model, model: "text-embedding-v4", displayName: "V4", enabled: true, channels: group },
    { ...model, model: "other", displayName: "Other", manufacturer: "openai", providers: ["openai"], modality: "text" },
  ], channels: [bailian] });
  await screen.findByText("text-embedding-v3");
  const statuses = within(screen.getByRole("group", { name: "按状态筛选" }));
  await user.click(statuses.getByRole("button", { name: /可启用/ }));
  expect(screen.getByText("text-embedding-v3")).toBeVisible();
  expect(screen.queryByText("text-embedding-v4")).toBeNull();
  await user.click(statuses.getByRole("button", { name: /缺少渠道/ }));
  expect(screen.getByLabelText("启用V4")).toBeEnabled();
  await user.click(screen.getByRole("button", { name: "阿里巴巴" }));
  await user.click(screen.getByRole("button", { name: "向量" }));
  expect(screen.queryByLabelText("启用Other")).toBeNull();
  await user.type(screen.getByLabelText("搜索项目模型"), "V3");
  expect(screen.getByText("没有符合当前筛选条件的模型。")).toBeVisible();
  await user.click(screen.getByRole("button", { name: "清除筛选" }));
  await user.click(statuses.getByRole("button", { name: /未启用/ }));
  expect(screen.queryByLabelText("启用V4")).toBeNull();
  await user.click(statuses.getByRole("button", { name: /^已启用/ }));
  expect(screen.getByLabelText("启用V4")).toBeChecked();
});

it("预览只使用普通管理接口返回的可见模型，可按同项目业务 Key 切换并刷新", async () => {
  const { user, api, writes } = setup({
    apiKeys: [key, { ...key, id: "k2", name: "禁用", status: "disabled" }, { ...key, id: "k3", name: "其他项目", projectName: other.name },
      { ...key, id: "k4", name: "已过期", effectiveExpiresAt: "2001-01-01T00:00:00Z" }],
    respond(path) { if (path.includes("preview?")) return { projectName: project.name, models: [] }; },
  });
  await screen.findByText("text-embedding-v3");
  await user.click(screen.getByRole("button", { name: "客户视角预览" }));
  const dialog = within(screen.getByRole("dialog"));
  expect(await dialog.findByText("text-embedding-v3")).toBeVisible();
  expect(dialog.getByText("阿里巴巴 · 向量")).toBeVisible();
  expect(dialog.getByText("model")).toBeVisible();
  expect(dialog.getByText(/系统按请求能力和渠道权重选择渠道/)).toBeVisible();
  expect(dialog.queryByText("图像与向量")).toBeNull();
  expect(dialog.getAllByRole("option")).toHaveLength(2);
  await user.type(dialog.getByRole("searchbox"), "xyz");
  expect(dialog.getByText(/没有符合搜索条件/)).toBeVisible();
  await user.selectOptions(dialog.getByRole("combobox"), key.id);
  expect(await dialog.findByText("当前范围暂无可用模型")).toBeVisible();
  await user.click(dialog.getByRole("button", { name: "刷新预览" }));
  expect(api.mock.calls.filter(([path]) => path === base + "/preview?keyId=key-A")).toHaveLength(2);
  expect(api.mock.calls.every(([path]) => path.startsWith("/api/internal/"))).toBe(true);
  expect(writes()).toHaveLength(0);
});

it("没有有效业务 Key 时仍可按默认项目渠道预览，不请求任何过期 Key", async () => {
  const { user, api } = setup({ apiKeys: [{ ...key, effectiveExpiresAt: "2001-01-01T00:00:00Z" }] });
  await screen.findByText("text-embedding-v3");
  await user.click(screen.getByRole("button", { name: "客户视角预览" }));
  const dialog = within(screen.getByRole("dialog"));
  expect(dialog.getByRole("combobox")).toBeDisabled();
  expect(dialog.getByText(/当前按项目默认渠道预览/)).toBeVisible();
  expect(await dialog.findByText("text-embedding-v3")).toBeVisible();
  expect(api.mock.calls.filter(([path]) => path.includes("/preview"))).toEqual([[base + "/preview"]]);
});

it("切换业务 Key 时丢弃迟到的列表，拒绝后可重试", async () => {
  let resolveDefault!: (value: Record<string, unknown>) => void;
  const pending = new Promise<Record<string, unknown>>((resolve) => { resolveDefault = resolve; });
  let attempts = 0;
  const { user } = setup({ respond(path) {
    if (path.endsWith("/preview")) return pending;
    if (path.includes("preview?") && !attempts++) throw new Error("当前项目没有此可用业务 Key");
  } });
  await screen.findByText("text-embedding-v3");
  await user.click(screen.getByRole("button", { name: "客户视角预览" }));
  const dialog = within(screen.getByRole("dialog"));
  expect(dialog.getByText(/正在读取客户可见模型/)).toBeVisible();
  await user.selectOptions(dialog.getByRole("combobox"), key.id);
  expect(await dialog.findByRole("alert")).toHaveTextContent("当前项目没有此可用业务 Key");
  await act(async () => resolveDefault({ projectName: project.name, models: [{ ...visible, id: "late-default" }] }));
  expect(dialog.queryByText("late-default")).toBeNull();
  await user.click(dialog.getByRole("button", { name: "刷新预览" }));
  expect(await dialog.findByText("text-embedding-v3")).toBeVisible();
});

it("切换项目时旧请求不能覆盖新的配置", async () => {
  let resolveOld!: (value: Record<string, unknown>) => void;
  const pending = new Promise<Record<string, unknown>>((resolve) => { resolveOld = resolve; });
  const { user, api } = setup({ projects: [project, other], respond(path) {
    if (path === base) return pending;
    if (path.endsWith("project_b/models")) return { models: [{ ...model, model: "second-only" }] };
  } });
  await waitFor(() => expect(api).toHaveBeenCalledWith(base));
  await user.selectOptions(screen.getByLabelText("当前客户项目"), other.name);
  expect(await screen.findByText("second-only")).toBeVisible();
  await act(async () => resolveOld({ models: [model] }));
  expect(screen.queryByText("text-embedding-v3")).toBeNull();
  expect(screen.getByText("second-only")).toBeVisible();
});

it("无项目时仍可读详情，价格或文档失败可重试且不影响模型目录", async () => {
  const fetchDoc = vi.fn().mockRejectedValueOnce(new Error("断开"));
  vi.stubGlobal("fetch", fetchDoc);
  let prices = 0;
  const { user, writes } = setup({ projects: [], respond(path) {
    if (path.includes("/billing/rates") && !prices++) throw new Error("无权读取价格");
    return undefined;
  } });
  const open = await screen.findByRole("button", { name: "查看 text-embedding-v3 模型详情" });
  expect(screen.getByRole("button", { name: "客户视角预览" })).toBeDisabled();
  await user.click(open);
  const dialog = within(screen.getByRole("dialog"));
  expect(dialog.getByRole("button", { name: "配置渠道" })).toBeDisabled();
  expect(await dialog.findByRole("alert")).toHaveTextContent("无权读取价格");
  await user.click(dialog.getByRole("button", { name: "重试价格" }));
  expect(await dialog.findByText("¥0.00")).toBeVisible();
  await user.click(dialog.getByRole("button", { name: "调用示例" }));
  expect(await dialog.findByRole("alert")).toHaveTextContent("接入文档加载失败");
  await user.keyboard("{Escape}");
  expect(open).toHaveFocus();
  expect(writes()).toHaveLength(0);
});

it("从随控制台发布的接口文档读取渠道说明、参数和示例，详情可直接进入配置", async () => {
  const docs = readFileSync("public/docs/client-api.html", "utf8");
  const pages = [...docs.matchAll(/<article [^>]*data-label="text-embedding-v3"[^>]*>[\s\S]*?<\/article>/g)];
  expect(pages.length).toBeGreaterThanOrEqual(2);
  const fetchDoc = vi.fn().mockResolvedValue(new Response(pages.map(([page]) => page).join("")));
  vi.stubGlobal("fetch", fetchDoc);
  const { user, writes } = setup();
  await user.click(await screen.findByRole("button", { name: "查看 text-embedding-v3 模型详情" }));
  const dialog = within(screen.getByRole("dialog", { name: /模型详情/ }));
  expect(await dialog.findByText("文本向量化")).toBeVisible();
  expect(dialog.getByText("每百万 Token")).toBeVisible();
  expect(dialog.getByText("¥0.00")).toBeVisible();
  await user.click(dialog.getByRole("button", { name: /阿里百炼/ }));
  expect(dialog.getByText(/北京、新加坡/)).toBeVisible();
  expect(dialog.getByRole("link", { name: "完整接口文档" })).toHaveAttribute("href",
    CLIENT_DOCS_URL + "#model-text-embedding-v3-aliyun_bailian");
  await user.click(dialog.getByRole("button", { name: "参数限制" }));
  expect(dialog.getByText("dimensions")).toBeVisible();
  expect(dialog.getByText("POST /v1/embeddings")).toBeVisible();
  await user.click(dialog.getByRole("button", { name: "调用示例" }));
  await user.click(dialog.getByRole("button", { name: "复制调用示例" }));
  const sample = await navigator.clipboard.readText();
  expect(sample).toContain('"model": "text-embedding-v3"');
  expect(sample).toContain("$BASE_URL/v1/embeddings");
  expect(sample).toContain("$API_KEY");
  expect(fetchDoc).toHaveBeenCalledTimes(1);
  expect(fetchDoc).toHaveBeenCalledWith(CLIENT_DOCS_URL, expect.objectContaining({ credentials: "omit" }));
  await user.click(dialog.getByRole("button", { name: "配置渠道" }));
  expect(screen.getByRole("dialog", { name: /配置模型渠道/ })).toBeInTheDocument();
  expect(writes()).toHaveLength(0);
});
