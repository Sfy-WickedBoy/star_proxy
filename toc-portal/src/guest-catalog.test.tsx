import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import publicCatalog from "../catalog.public.json";
import type { TocModel } from "./api";
import { GuestCatalog } from "./guest-catalog";
import { catalogPath } from "./public-model-seo";

const model: TocModel = {
  id: "sample-v1.0", displayName: "公开模型", manufacturer: null, modality: "text", capabilities: { chat: true },
  prices: [], referencePrices: [{ metric: "input_tokens", dimension: null, unitSize: 1000, unit: "Token", sourceMonth: "2026-10", unitPriceYuan: "0.300000" }],
};
const snapshot = { month: "2026-12", data: [model] };
const response = (data: TocModel[]) => new Response(JSON.stringify({ ...snapshot, data }));
const get = vi.fn<typeof fetch>();
const flash = "deepseek-v4.1-flash";
const flashModels = publicCatalog.data.filter((item) => item.id.startsWith(flash));

beforeEach(() => {
  window.history.replaceState({}, "", catalogPath);
  get.mockReset();
  vi.stubGlobal("fetch", get);
  document.head.innerHTML = '<title>目录</title><link rel="canonical"><meta name="robots"><meta property="og:url"><script type="application/ld+json"></script>';
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  document.getElementById("public-models")?.remove();
  document.head.innerHTML = "";
  window.history.replaceState({}, "", "/");
});

it("Flash 标准版可按日期搜索、比较、打开独立详情并复制各自的 ID", async () => {
  const user = userEvent.setup();
  get.mockResolvedValueOnce(Response.json({ ...publicCatalog, data: [...flashModels, model] }));
  render(<GuestCatalog />);
  const search = await screen.findByLabelText("搜索模型");
  fireEvent.change(search, { target: { value: "deepseekv4.1flash" } });
  const versions = [["1017", "2026-10-17"], ["1214", "2026-12-14"]];
  expect(await screen.findAllByRole("link", { name: /模型详情/ })).toHaveLength(2);
  for (const [version, date] of versions) {
    const id = flash + "-" + version;
    const link = screen.getByRole("link", { name: `DeepSeek V4.1 Flash ${version} 模型详情` });
    expect(link).toHaveTextContent("标准版 · " + date);
    expect(link.getAttribute("href")?.split("?")[0]).toBe(catalogPath + id);
    await user.click(screen.getByRole("button", { name: "复制模型 ID " + id }));
    expect(await navigator.clipboard.readText()).toBe(id);
  }
  await user.click(screen.getByRole("button", { name: "列表" }));
  for (const [version] of versions) await user.click(screen.getByLabelText("对比 DeepSeek V4.1 Flash " + version));
  await user.click(screen.getByRole("button", { name: "对比模型（2/3）" }));
  const dialog = within(screen.getByRole("dialog"));
  expect(dialog.getByText("版本日期")).toBeVisible();
  for (const [version, date] of versions) {
    expect(dialog.getByRole("cell", { name: date })).toHaveAttribute("data-model", "DeepSeek V4.1 Flash " + version);
  }
  await user.click(dialog.getByRole("button", { name: "关闭对比" }));
  fireEvent.change(search, { target: { value: "Flash 2026-12-14" } });
  expect(screen.queryByRole("link", { name: /1017 模型详情/ })).toBeNull();
  await user.click(screen.getByRole("link", { name: /1214 模型详情/ }));
  expect(window.location.pathname).toBe(catalogPath + flash + "-1214");
  expect(screen.getByRole("heading", { name: "DeepSeek V4.1 Flash 1214" })).toBeVisible();
  expect(screen.getByText("版本日期").parentElement).toHaveTextContent("2026-12-14");
});

it("原 Flash 详情链接保留兼容 ID 提示，不假定是某个固定版", async () => {
  window.history.replaceState({}, "", catalogPath + flash);
  get.mockResolvedValueOnce(Response.json({ ...publicCatalog, data: flashModels }));
  render(<GuestCatalog />);
  expect(await screen.findByText("兼容 ID，版本随项目配置而定")).toBeVisible();
  expect(screen.queryByText("版本日期")).toBeNull();
  expect(screen.getByRole("button", { name: "复制模型 ID " + flash })).toBeEnabled();
});

it("读取首屏数据，刷新失败保留可读目录，重试后用最新公开资料替换", async () => {
  const user = userEvent.setup();
  const json = document.createElement("script");
  json.id = "public-models";
  json.type = "application/json";
  json.textContent = JSON.stringify(snapshot);
  document.body.append(json);
  get.mockRejectedValueOnce(new Error("offline")).mockResolvedValueOnce(response([{ ...model, displayName: "更新后的模型" }]));
  render(<GuestCatalog />);
  expect(screen.getByText("公开模型")).toBeVisible();
  expect(await screen.findByRole("alert")).toHaveTextContent("发布时的公开资料");
  await user.click(screen.getByRole("button", { name: "重新加载" }));
  expect(await screen.findByText("更新后的模型")).toBeVisible();
  expect(screen.queryByText("公开模型")).toBeNull();
  for (const [url, init] of get.mock.calls) {
    expect(url).toBe("/api/public/models");
    expect(init?.credentials).toBe("omit");
  }
});

it("进入详情和返回目录时同步标题、规范网址、结构化数据和收录规则", async () => {
  const user = userEvent.setup();
  const unpriced = { ...model, id: "preview", displayName: "无价目模型", referencePrices: [] };
  get.mockResolvedValue(response([model, unpriced]));
  render(<GuestCatalog />);
  const canonical = () => document.querySelector('link[rel="canonical"]')?.getAttribute("href");
  const robots = () => document.querySelector('meta[name="robots"]')?.getAttribute("content");
  const schema = () => JSON.parse(document.querySelector('script[type="application/ld+json"]')!.textContent!);
  const root = window.location.origin + catalogPath;
  await user.click(await screen.findByRole("link", { name: "公开模型 模型详情" }));
  expect(canonical()).toBe(root + model.id);
  expect(document.title).toContain("官方参考价");
  expect(schema().url).toBe(root + model.id);
  expect(robots()).toBe("index, follow");
  expect(document.querySelector('meta[property="og:url"]')?.getAttribute("content")).toBe(canonical());
  await user.click(screen.getByRole("link", { name: /返回模型目录/ }));
  await waitFor(() => expect(canonical()).toBe(root));
  expect(schema().mainEntity.itemListElement).toHaveLength(1);
  await user.click(screen.getByRole("link", { name: "无价目模型 模型详情" }));
  expect(robots()).toBe("noindex, follow");
  expect(canonical()).toBe(root + "preview");
  expect(document.title).not.toContain("标价");
});

it("实时接口明确移除的模型不回退到旧快照", async () => {
  window.history.replaceState({}, "", catalogPath + model.id);
  get.mockResolvedValue(response([]));
  render(<GuestCatalog initialCatalog={snapshot} />);
  expect(screen.getByRole("heading", { name: model.displayName })).toBeVisible();
  expect(await screen.findByRole("heading", { name: "模型暂不可用" })).toBeVisible();
  expect(document.querySelector('meta[name="robots"]')?.getAttribute("content")).toContain("noindex");
  expect(document.querySelector('link[rel="canonical"]')?.hasAttribute("href")).toBe(false);
  expect(document.querySelector('script[type="application/ld+json"]')?.textContent).toBe("");
});
