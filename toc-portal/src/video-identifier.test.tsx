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

it("国内视频示例默认展示企业用户标识，支持切换自动补齐和复制，不调用 API", async () => {
  const user = userEvent.setup();
  const copy = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue(undefined);
  const fetcher = vi.fn();
  vi.stubGlobal("fetch", fetcher);
  const { container, rerender } = render(<RequestExample model={video} />);
  const sample = () => container.querySelector("pre")?.textContent;
  expect(screen.getByRole("button", { name: "按用户传入" })).toHaveAttribute("aria-pressed", "true");
  expect(sample()).toContain('"safety_identifier": "<MASKED_USER_ID>"');
  expect(sample()).toContain("请在请求体顶层补充或核对");
  expect(sample()).toContain("保留原脱敏 ID");
  await user.click(screen.getByRole("button", { name: "自动补齐" }));
  expect(sample()).not.toContain('"safety_identifier":');
  expect(screen.getByText(/按出口 IP 区分来源/)).toBeVisible();
  await user.click(screen.getByRole("button", { name: "按用户传入" }));
  expect(sample()).toContain('"safety_identifier": "<MASKED_USER_ID>"');
  await user.click(screen.getByRole("button", { name: "cURL" }));
  expect(sample()).toContain('"safety_identifier": "<MASKED_USER_ID>"');
  await user.click(screen.getByRole("button", { name: "PowerShell" }));
  expect(sample()).toContain('"safety_identifier": "<MASKED_USER_ID>"');
  expect(sample()).toContain("Invoke-RestMethod");
  expect(screen.getByText(/在原窗口只执行最后一行/)).toBeVisible();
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
  for (const version of ["2.6", "2.5-flash", "2.5", "2.0", "2.0-fast", "2.0-mini", "1.0-pro", "1.0-pro-fast"]) {
    const model = { ...video, id: "doubao-seedance-" + version };
    const code = requestExample("https://example.test", model, "video", "cURL", true);
    expect(code).toContain("REQUEST_ID=$(openssl rand -hex 16)");
    expect(code).toContain('Idempotency-Key: ${REQUEST_ID:?}');
    expect(code).toContain('"safety_identifier": "<MASKED_USER_ID>"');
  }
  for (const id of ["dreamina-seedance-2.0", "minimax-h3", "doubao-seedance-2-0", "unknown"]) {
    expect(requestExample("https://example.test", { ...video, id }, "video", "Python", true)).not.toContain("safety_identifier");
  }
});

it("公开目录缺少价格或调用限制时只给出标识指引，保留可用模型查询", () => {
  const { rerender, container } = render(<RequestExample model={{ ...video, prices: [], requestLimits: undefined }} />);
  for (const model of [{ ...video, prices: [], requestLimits: undefined }, { ...video, requestLimits: undefined }]) {
    rerender(<RequestExample model={model} />);
    expect(screen.getByRole("link", { name: "查看视频标识示例与补填方法" })).toHaveAttribute("href", "/workspace/docs/#video-safety");
    expect(screen.queryByRole("button", { name: "视频任务" })).toBeNull();
    expect(container.querySelector("pre")?.textContent).toContain("client.models.list()");
    expect(container.querySelector("pre")?.textContent).not.toContain("safety_identifier");
  }
  rerender(<RequestExample model={{ ...video, id: "doubao-seedance-2-0", prices: [] }} />);
  expect(screen.queryByRole("link", { name: "查看视频标识示例与补填方法" })).toBeNull();
});

it("无需登录即可从现有文档切换补填说明并复制字段，不发起请求", async () => {
  const user = userEvent.setup();
  const copy = vi.spyOn(navigator.clipboard, "writeText").mockResolvedValue(undefined);
  const fetcher = vi.fn();
  vi.stubGlobal("fetch", fetcher);
  render(<DeveloperDocsPage />);
  expect(screen.getByRole("link", { name: "视频用户标识" })).toHaveAttribute("href", "#video-safety");
  expect(screen.getByText("arkVideoSafetyRequired: true")).toBeVisible();
  expect(screen.getByText(/个人 Key 始终按所属账号识别/)).toHaveTextContent("企业 Key 传入有效脱敏 ID 时优先按用户识别");
  expect(screen.getByText(/新建企业项目默认必填，个人工作台默认自动补齐/)).toHaveTextContent("已有项目沿用原设置");
  expect(screen.getByRole("link", { name: "查看视频请求示例与错误处理" }))
    .toHaveAttribute("href", "/docs/client-api.html#videos--视频用户标识");
  const fragment = screen.getByRole("region", { name: "视频请求体字段示例" });
  expect(screen.getByRole("button", { name: "按用户传入" })).toHaveAttribute("aria-pressed", "true");
  const expected = JSON.stringify({ safety_identifier: "<MASKED_USER_ID>" }, null, 2);
  expect(fragment.querySelector("pre")?.textContent).toBe(expected);
  await user.click(screen.getByRole("button", { name: "复制字段示例" }));
  expect(copy).toHaveBeenCalledWith(expected);
  await user.click(screen.getByRole("button", { name: "自动补齐" }));
  expect(fragment).toHaveTextContent("不要传空字符串或 null");
  expect(fragment).toHaveTextContent("省略标识且管理员配置了 IP 白名单时");
  expect(fragment.querySelector("pre")).toBeNull();
  expect(screen.queryByRole("button", { name: "复制字段示例" })).toBeNull();
  await user.click(screen.getByRole("button", { name: "按用户传入" }));
  expect(fragment.querySelector("pre")?.textContent).toBe(expected);
  expect(fetcher).not.toHaveBeenCalled();
});
