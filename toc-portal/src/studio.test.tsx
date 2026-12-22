import { afterEach, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { TocModel } from "./api";
import App from "./App";

vi.mock("./showcase.json", () => ({ default: { cases: [], videos: [] } }));
import { ModelComparison } from "./model-comparison";
import { examplesFor } from "./showcase";
import { forgetStudioSelection, rememberWechatView, studioDestination } from "./studio-navigation";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  document.cookie = "toc_csrf=; Max-Age=0; Path=/";
  sessionStorage.clear();
  document.documentElement.removeAttribute("data-local-lab");
});

const models: TocModel[] = ["a", "b", "c"].map(id => ({
  id, displayName: "视频 " + id, modality: "video", manufacturer: null,
  capabilities: { asyncTasks: true }, prices: [],
}));

it("直接进入公开创作空间，空清单不访问私有账户或创建任务", () => {
  window.history.replaceState(null, "", "/workspace/studio/");
  const network = vi.fn();
  vi.stubGlobal("fetch", network);
  render(<App />);
  expect(screen.getByRole("heading", { name: "创作空间" })).toBeVisible();
  const nav = within(screen.getByRole("navigation", { name: "创作空间功能" }));
  const targets = nav.getAllByRole("link").map(link => link.getAttribute("href"));
  expect(targets).toEqual(["/workspace/studio/", ...["create", "library", "models", "tasks"].map(v => "/workspace/studio/tools/?view=" + v)]);
  expect(screen.getByText("暂无公开示例视频")).toBeVisible();
  expect(document.querySelector("video,input")).toBeNull();
  expect(network).not.toHaveBeenCalled();
});

it("本机演示只有模拟模型测试入口", () => {
  document.documentElement.setAttribute("data-local-lab", "");
  window.history.replaceState(null, "", "/workspace/studio/");
  render(<App />);
  expect(screen.getByRole("link", { name: "本机模型测试" })).toHaveAttribute("href", "/lab/");
  expect(document.querySelector('a[href*="/studio/tools/"]')).toBeNull();
});

it("创作空间复用工作台会话，恢复标签页后重新确认登录状态", async () => {
  window.history.replaceState(null, "", "/workspace/studio/");
  document.cookie = "toc_csrf=hint; Path=/";
  const network = vi.fn().mockResolvedValueOnce(Response.json({
    authenticated: true, account: { id: "owner", username: "制片人" },
  })).mockResolvedValueOnce(Response.json({}, { status: 401 }));
  vi.stubGlobal("fetch", network);
  render(<App />);
  const nav = within(screen.getByRole("navigation", { name: "主导航" }));
  expect(nav.queryByText("登录")).toBeNull();
  expect(await nav.findByRole("link", { name: /已登录 制片人/ })).toHaveAttribute("href", "/workspace/app/");
  expect(network).toHaveBeenCalledWith("/api/customer/auth/session", expect.objectContaining({
    credentials: "same-origin", cache: "no-store", method: "GET",
  }));
  fireEvent(window, new PageTransitionEvent("pageshow", { persisted: true }));
  expect(await nav.findByRole("link", { name: "登录" })).toHaveAttribute("href", "/workspace/app/?studio=home");
  expect(network).toHaveBeenCalledTimes(2);
});

it("仅允许返回站内创作工具，退出后清除选择、待确认请求和微信回跳目标", () => {
  for (const view of ["create", "library", "models", "tasks"]) {
    const target = "/workspace/studio/tools/?view=" + view;
    expect(studioDestination("/workspace/app/", "?studio=" + view)).toBe(target);
    rememberWechatView("?studio=" + view);
    expect(studioDestination("/workspace/wechat/", "?client_state=login")).toBe(target);
  }
  expect(studioDestination("/workspace/app", "?studio=home")).toBe("/workspace/studio/");
  expect(studioDestination("/workspace/app/", "?studio=//outside.invalid/")).toBeNull();
  expect(studioDestination("/workspace/wechat/", "?client_state=bind")).toBeNull();
  sessionStorage.setItem("star-studio:selection:v1", "choice");
  sessionStorage.setItem("avatar-studio:api-key", "legacy");
  sessionStorage.setItem("star-studio:pending:v1:create", "pending-batch");
  sessionStorage.setItem("star-studio:pending:v1:image", "pending-image");
  sessionStorage.setItem("unrelated", "keep");
  forgetStudioSelection();
  expect(sessionStorage.length).toBe(1);
  expect(sessionStorage.getItem("unrelated")).toBe("keep");
});

it("题目按模型求交集，不能拼接相似标题或混入目录外模型", () => {
  const cases = ["v1", "v2"].map(caseId => ({ caseId, mode: "text", title: "同名", prompt: caseId }));
  const videos = [["a", "v1"], ["b", "v1"], ["c", "v2"], ["hidden", "v2"]].map(([modelId, caseId]) => ({
    modelId, caseId, video: "fixture.mp4", poster: "fixture.jpg", description: "示意",
    durationSeconds: 5, resolution: "720p", aspectRatio: "16:9", audio: false,
    generatedOn: "2026-12-18", processing: "原片",
  }));
  const collection = { cases, videos };
  expect(examplesFor(models, true, collection)).toEqual([]);
  expect(examplesFor([models[1], models[0]], true, collection)[0].entries.map(e => e.model.id)).toEqual(["b", "a"]);
  expect(examplesFor(models, false, collection)[1].entries).toHaveLength(1);
  expect(examplesFor([...models, { ...models[1], modality: "image" }], true, collection)).toEqual([]);
});

it("视频对比没有共同题目时可返回能力表，不要求计费字段", async () => {
  const user = userEvent.setup();
  render(<ModelComparison models={models} onSelect={vi.fn()} onNavigate={vi.fn()} modelBase="/workspace/models/" search="" />);
  await user.click(screen.getByRole("button", { name: "对比模型（3/3）" }));
  const dialog = within(screen.getByRole("dialog"));
  expect(dialog.queryByText("价格类型")).toBeNull();
  await user.click(dialog.getByRole("button", { name: "视频效果" }));
  expect(dialog.getByText(/暂无同题示例/)).toBeVisible();
  await user.click(dialog.getByRole("button", { name: "能力与限制" }));
  expect(dialog.getByRole("table")).toHaveTextContent("单次限制");
});
