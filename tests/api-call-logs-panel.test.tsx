import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";

import ApiCallLogsPanel from "../app/api-call-logs-panel";
import type { AdminApi } from "../app/admin-api";


it("查看调用详情时暂停刷新并在收起后立即更新", async () => {
  const projects = [{ name: "customer_a", displayName: "客户 A" }];
  const apiKeys = [{ id: "key-a", name: "生产 Key", keyPrefix: "vap_live_a…", projectName: "customer_a" }];
  const response = {
    items: [{
      id: 1,
      requestId: "request-log-1",
      apiKeyId: "key-a",
      apiKeyName: "生产 Key",
      apiKeyPrefix: "vap_live_a…",
      projectName: "customer_a",
      method: "GET",
      path: "/api/asset/list",
      routeTemplate: "/api/asset/list",
      action: "list_assets",
      modelAlias: null,
      requestParams: { query: { groupId: "group-1" } },
      statusCode: 200,
      success: true,
      responseSummary: { contentType: "application/json", bodyBytes: 1191 },
      durationMs: 65,
      responseBytes: 1191,
      sourceIp: "127.0.0.1",
      userAgent: "node",
      isModelCall: false,
      createdAt: "2026-09-11 08:00:00",
    }],
    total: 1,
    limit: 50,
    offset: 0,
  };
  const initialApi = vi.fn(async () => response);
  const refreshedApi = vi.fn(async () => response);
  const user = userEvent.setup();
  const { rerender } = render(
    <ApiCallLogsPanel projects={projects} apiKeys={apiKeys} adminApi={initialApi} />,
  );

  await user.selectOptions(screen.getByLabelText("客户项目"), "customer_a");
  await user.selectOptions(screen.getByLabelText("业务 Key"), "key-a");
  expect(await screen.findByText("/api/asset/list")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "展开详情" }));
  expect(screen.getByText("list_assets")).toBeInTheDocument();

  rerender(<ApiCallLogsPanel projects={projects} apiKeys={apiKeys} adminApi={refreshedApi} />);
  await new Promise((resolve) => window.setTimeout(resolve, 20));
  expect(refreshedApi).not.toHaveBeenCalled();
  expect(screen.getByRole("button", { name: "收起详情" })).toBeInTheDocument();
  expect(screen.getByText("list_assets")).toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "收起详情" }));
  await waitFor(() => expect(refreshedApi).toHaveBeenCalled());
  expect(screen.getByText("实时更新")).toBeInTheDocument();
});

it("跨项目用上游标识确认出口 IP并打开对应任务的调用日志，不把标识放入 URL", async () => {
  const taskId = "vid_" + "a".repeat(32);
  const wire = "c".repeat(64);
  const key = { id: "key-a", name: "生产", keyPrefix: "demo", projectName: "customer_a" };
  const api = vi.fn<AdminApi>(async (url) => url === "/api/internal/video-attribution"
    ? { items: [{ taskId, createdAt: 1770000000, projectName: key.projectName, keyId: key.id,
      sourceIp: "192.0.2.7", ipLabel: "ART-7", kind: "ip", fingerprint: "av_1234567890abcdef" }] }
    : { items: [{ id: 4, method: "POST", action: "create_video_task", path: "/tasks", durationMs: 9,
      responseBytes: 60, createdAt: "2026-12-16 08:00:00", requestParams: { videoTaskId: taskId,
        arkVideoSource: { kind: "ip", fingerprint: "av_1234567890abcdef" } },
      responseSummary: {} }], total: 1 });
  const user = userEvent.setup();
  render(<ApiCallLogsPanel projects={[{ name: "customer_a", displayName: "客户 A" }]} apiKeys={[key]} adminApi={api} />);
  const field = screen.getByLabelText("视频归属查询");
  await user.type(field, "vap_live_invalid");
  await user.click(screen.getByRole("button", { name: "查询归属" }));
  expect(screen.getByRole("alert")).toHaveTextContent("不要输入业务 Key");
  expect(api).not.toHaveBeenCalled();
  await user.clear(field);
  await user.type(field, wire);
  await user.click(screen.getByRole("button", { name: "查询归属" }));
  expect(await screen.findByText("提交 IP · 192.0.2.7")).toBeInTheDocument();
  expect(screen.getByText("提交时的出口编号 · ART-7")).toBeInTheDocument();
  expect(api.mock.calls[0][1]?.method).toBe("POST");
  expect(field).toHaveValue("");
  await user.click(screen.getByRole("button", { name: "查看创建日志" }));
  await user.click(await screen.findByRole("button", { name: "展开详情" }));
  expect(screen.getByText("视频来源 · 白名单出口 IP")).toBeInTheDocument();
  expect(api.mock.calls.at(-1)![0]).toContain("search=" + taskId);
  expect(api.mock.calls.every(([url]) => !url.includes(wire))).toBe(true);
});

it("业务 Key 和上游完整标识误贴进普通筛选框时不发送 GET 请求", async () => {
  const api = vi.fn<AdminApi>(async () => ({ items: [], total: 0 }));
  const key = { id: "key-a", name: "生产", keyPrefix: "demo", projectName: "customer_a" };
  const user = userEvent.setup();
  render(<ApiCallLogsPanel projects={[{ name: "customer_a", displayName: "客户 A" }]} apiKeys={[key]}
    adminApi={api} initialScope={{ projectName: "customer_a", apiKeyId: key.id }} />);
  await waitFor(() => expect(api).toHaveBeenCalled());
  await user.click(screen.getByRole("button", { name: "筛选日志" }));
  for (const value of ["vap_live_invalid", "b".repeat(64)]) {
    await user.click(screen.getByLabelText("接口路径"));
    await user.paste(value);
    expect(await screen.findByRole("alert")).toHaveTextContent("完整的上游标识");
    expect(api.mock.calls.every(([url]) => !url.includes(value))).toBe(true);
    await user.click(screen.getByRole("button", { name: "清除筛选" }));
    expect(screen.queryByRole("alert")).toBeNull();
  }
});

it("视频来源摘要可以在当前业务 Key 下直接筛选同一用户", async () => {
  const fingerprint = "av_1234567890abcdef";
  const api = vi.fn<AdminApi>(async () => ({ items: [{
    id: 12, method: "POST", routeTemplate: "/api/v3/contents/generations/tasks", statusCode: 200, success: true,
    durationMs: 9, responseBytes: 60, createdAt: "2026-12-16 08:00:00", isModelCall: true,
    requestParams: { arkVideoSource: { kind: "end_user", fingerprint } }, responseSummary: {},
  }], total: 1 }));
  const key = { id: "key-a", name: "生产", keyPrefix: "demo", projectName: "customer_a" };
  const user = userEvent.setup();
  render(<ApiCallLogsPanel projects={[{ name: "customer_a", displayName: "客户 A" }]} apiKeys={[key]}
    adminApi={api} initialScope={{ projectName: "customer_a", apiKeyId: key.id }} />);
  await user.click(await screen.findByRole("button", { name: "展开详情" }));
  expect(screen.getByText("视频来源 · 终端用户")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "筛选同一来源" }));
  expect(screen.getByLabelText("接口路径")).toHaveValue(fingerprint);
  await waitFor(() => expect(api.mock.calls.at(-1)![0]).toContain("search=" + fingerprint));
  expect(api.mock.calls.at(-1)![0]).toContain("apiKeyId=key-a");
});

it("快速切换范围时不会用旧的调用日志覆盖当前 Key", async () => {
  const projects = [{ name: "customer_a", displayName: "客户 A" }];
  const apiKeys = ["key-a", "key-b"].map((id) => ({ id, name: id, keyPrefix: id, projectName: "customer_a" }));
  let finish!: (data: Record<string, unknown>) => void;
  let signal: AbortSignal | null | undefined;
  const api = vi.fn((url: string, init?: RequestInit) => {
    if (url.includes("apiKeyId=key-a")) {
      signal = init?.signal;
      return new Promise<Record<string, unknown>>((resolve) => { finish = resolve; });
    }
    return Promise.resolve({ items: [], total: 0 });
  });
  const user = userEvent.setup();
  render(<ApiCallLogsPanel projects={projects} apiKeys={apiKeys} adminApi={api}
    initialScope={{ projectName: "customer_a", apiKeyId: "key-a" }} />);
  await waitFor(() => expect(api).toHaveBeenCalledTimes(1));
  await user.selectOptions(screen.getByLabelText("业务 Key"), "key-b");
  await waitFor(() => expect(api).toHaveBeenCalledTimes(2));
  expect(signal?.aborted).toBe(true);
  finish({ items: [], total: 499 });
  expect(await screen.findByText("该业务 Key 暂无调用日志")).toBeInTheDocument();
  expect(screen.queryByText(/499/)).not.toBeInTheDocument();
  expect(screen.getByRole("link", { name: "导出近 30 天" })).toHaveAttribute(
    "href", "/api/internal/call-logs/export.csv?apiKeyId=key-b",
  );
});

it("列表刷新发现 Key 已改绑时清除日志范围且不再展示下载入口", async () => {
  const projects = [{ name: "customer_a", displayName: "客户 A" }];
  const key = { id: "key-a", name: "A", keyPrefix: "demo", projectName: "customer_a" };
  const api = vi.fn(async () => ({ items: [], total: 0 }));
  const scope = { projectName: "customer_a", apiKeyId: "key-a" };
  const { rerender } = render(<ApiCallLogsPanel projects={projects} apiKeys={[key]} adminApi={api} initialScope={scope} />);
  await waitFor(() => expect(api).toHaveBeenCalledTimes(1));
  rerender(<ApiCallLogsPanel projects={projects} apiKeys={[{ ...key, projectName: "customer_b" }]} adminApi={api} initialScope={scope} />);
  expect(screen.getByLabelText("业务 Key")).toHaveValue("");
  expect(screen.queryByRole("link", { name: "导出近 30 天" })).not.toBeInTheDocument();
  expect(api).toHaveBeenCalledTimes(1);
});

it("日志的多条件搜索和时间范围作用于列表，清除后回到首屏，导出范围不变", async () => {
  const user = userEvent.setup();
  const projects = [{ name: "customer_a", displayName: "客户 A" }];
  const key = { id: "key-a", name: "生产", keyPrefix: "demo", projectName: "customer_a" };
  const api = vi.fn<AdminApi>(async () => ({ items: [], total: 0 }));
  const scope = { projectName: "customer_a", apiKeyId: "key-a" };
  render(<ApiCallLogsPanel projects={projects} apiKeys={[key]} adminApi={api} initialScope={scope} />);
  await screen.findByText("该业务 Key 暂无调用日志");
  await user.selectOptions(screen.getByLabelText("请求结果"), "false");
  await user.selectOptions(screen.getByLabelText("时间范围"), "24");
  await user.type(screen.getByLabelText("接口路径"), "/v1/chat");
  await user.type(screen.getByLabelText("模型 ID"), "glm");
  await screen.findByText("没有符合条件的调用日志");
  const query = new URL(api.mock.calls.at(-1)![0], "https://example.test").searchParams;
  expect(query.get("apiKeyId")).toBe("key-a");
  expect(query.get("search")).toBe("/v1/chat");
  expect(query.get("model")).toBe("glm");
  expect(query.get("success")).toBe("false");
  expect(query.get("offset")).toBe("0");
  expect(Math.abs(Date.now() - Date.parse(query.get("from")!) - 86400000)).toBeLessThan(5000);
  expect(screen.getByText(/导出包含该 Key 近 30 天/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "导出近 30 天" })).toHaveAttribute(
    "href", "/api/internal/call-logs/export.csv?apiKeyId=key-a",
  );
  await user.click(screen.getByRole("button", { name: "清除筛选" }));
  await screen.findByText("该业务 Key 暂无调用日志");
  expect(api.mock.calls.at(-1)![0]).toBe("/api/internal/call-logs?apiKeyId=key-a&limit=50&offset=0");
});
