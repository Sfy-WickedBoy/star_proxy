import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { TocModel } from "./api";
import { DeveloperDocsPage } from "./developer-docs-page";
import { RequestExample } from "./request-example";

const video: TocModel = {
  id: "doubao-seedance-2.5", displayName: "Seedance", modality: "video", manufacturer: null,
  capabilities: { asyncTasks: true },
  prices: [{ metric: "video_seconds", unitSize: 1, unit: "秒", dimension: "480p",
    effectivePriceYuan: "0.100000", listPriceYuan: "0.100000" }],
  requestLimits: { maxRequestBytes: 65536, maxReservationYuan: "10", minDurationSeconds: 4,
    maxDurationSeconds: 8, supportedResolutions: ["480p"] },
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

it("公开示例不包含受限任务路径，即便传入旧目录", () => {
  const { container } = render(<RequestExample model={video} />);
  expect(screen.queryByRole("button", { name: "视频任务" })).toBeNull();
  expect(container.textContent).not.toContain("contents/generations/tasks");
});

it("无需登录的开发文档不提供受限模型的调用说明", () => {
  const { container } = render(<DeveloperDocsPage />);
  expect(container.textContent).not.toMatch(/seedance|视频任务|视频生成|arkVideoSafetyRequired|contents\/generations\/tasks/i);
  expect(container.querySelector('a[href*="video"]')).toBeNull();
  expect(container.querySelector("iframe")).not.toBeNull();
});
