import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import type { TocModel } from "./api";
import { DeveloperDocsPage } from "./developer-docs-page";
import { requestExample } from "./model-examples";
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

it("视频接入示例默认按账号补齐，支持查看并复制按用户传入的示例，不调用 API", async () => {
  const user = userEvent.setup();
  const copy = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue(undefined);
  const fetcher = vi.fn();
  vi.stubGlobal("fetch", fetcher);
  const { container, rerender } = render(<RequestExample model={video} />);
  const sample = () => container.querySelector("pre")?.textContent;
  expect(screen.getByRole("button", { name: "自动补齐" })).toHaveAttribute("aria-pressed", "true");
  expect(sample()).not.toContain('"safety_identifier":');
  expect(sample()).toContain("请在请求体顶层补充或核对");
  expect(sample()).toContain("保留原脱敏 ID");
  await user.click(screen.getByRole("button", { name: "按用户传入" }));
  expect(sample()).toContain('"safety_identifier": "<MASKED_USER_ID>"');
  await user.click(screen.getByRole("button", { name: "cURL" }));
  expect(sample()).toContain('"safety_identifier": "<MASKED_USER_ID>"');
  await user.click(screen.getByRole("button", { name: "复制接入示例" }));
  expect(copy).toHaveBeenCalledWith(sample());
  await user.click(screen.getByRole("button", { name: "查询可用模型" }));
  expect(sample()).not.toContain("safety_identifier");
  expect(screen.queryByRole("group", { name: "示例中的视频用户标识" })).toBeNull();
  await user.click(screen.getByRole("button", { name: "视频任务" }));
  rerender(<RequestExample model={{ ...video, id: "dreamina-seedance-2.5" }} />);
  expect(sample()).not.toContain("safety_identifier");
  expect(screen.queryByRole("button", { name: "按用户传入" })).toBeNull();
  expect(fetcher).not.toHaveBeenCalled();
});

it("仅国内方舟视频示例支持标识，标识占位符与幂等键独立", () => {
  for (const version of ["2.5", "2.0", "2.0-fast", "2.0-mini", "1.0-pro", "1.0-pro-fast"]) {
    const model = { ...video, id: "doubao-seedance-" + version };
    const code = requestExample("https://example.test", model, "video", "cURL", true);
    expect(code).toContain("Idempotency-Key: <UNIQUE_REQUEST_ID>");
    expect(code).toContain('"safety_identifier": "<MASKED_USER_ID>"');
  }
  for (const id of ["dreamina-seedance-2.0", "minimax-h3", "doubao-seedance-2-0", "unknown"]) {
    expect(requestExample("https://example.test", { ...video, id }, "video", "Python", true)).not.toContain("safety_identifier");
  }
});

it("无需登录即可从现有文档查看补填说明", () => {
  const fetcher = vi.fn();
  vi.stubGlobal("fetch", fetcher);
  render(<DeveloperDocsPage />);
  expect(screen.getByRole("link", { name: "视频用户标识" })).toHaveAttribute("href", "#video-safety");
  expect(screen.getByText("arkVideoSafetyRequired: true")).toBeVisible();
  expect(screen.getByRole("link", { name: "查看视频请求示例与错误处理" }))
    .toHaveAttribute("href", "/docs/client-api.html#videos--视频用户标识");
  expect(fetcher).not.toHaveBeenCalled();
});
