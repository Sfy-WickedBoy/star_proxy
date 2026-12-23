import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { AdminApi } from "../app/admin-api";
import ModelRateLimitsPanel from "../app/model-rate-limits-panel";

const projects = [{ name: "customer_a", displayName: "客户 A" }];
const apiKeys = [{ id: "key-a", name: "生产 Key", keyPrefix: "vap_live_a…", projectName: "customer_a", status: "active" as const }];
const settings = {
  enabled: true,
  volumeLimits: { "key-a": 15000 },
  minuteLimits: [{ projectName: "customer_a", keyId: null, model: "glm-5.2", rpm: 100, tpm: 20000 }],
  overrides: [],
  models: [{ model: "glm-5.2", displayName: "GLM 5.2", modality: "text", limits: {
    inference: { defaultQps: 5, maxQps: 200 }, query: { defaultQps: 5, maxQps: 20 }, cancel: { defaultQps: 2, maxQps: 20 },
  } }],
};

function createAdminApi(overrides: { monitor?: Record<string, unknown>; monitorError?: string } = {}) {
  return vi.fn(async (path: string, init?: RequestInit) => {
    if (path === "/api/internal/model-rate/settings" && !init?.method) return settings;
    if (path === "/api/internal/project/customer_a/models") return { models: [{ model: "glm-5.2", enabled: true }] };
    if (path === "/api/internal/model-rate/runtime") return { active: 17, qps: 14.2, rxBytesPerSecond: 1200000, txBytesPerSecond: 35000, dbMeanMs: 2 };
    if (path.startsWith("/api/internal/model-rate/monitor")) {
      if (overrides.monitorError) throw new Error(overrides.monitorError);
      return overrides.monitor ?? { points: [], complete: true, lastFlush: "2026-12-03T10:00:00Z" };
    }
    if (path === "/api/internal/model-rate/settings" && init?.method === "PUT") return { enabled: JSON.parse(String(init.body)).enabled };
    if (path === "/api/internal/model-rate/override") return { keyId: "key-a", model: "glm-5.2", operation: "inference", qps: 8 };
    return {};
  }) as unknown as AdminApi;
}

describe("ModelRateLimitsPanel", () => {
  it("validates and saves model RPM and TPM independently of QPS", async () => {
    const adminApi = createAdminApi();
    render(<ModelRateLimitsPanel projects={projects} apiKeys={apiKeys} adminApi={adminApi} />);
    fireEvent.click(await screen.findByRole("button", { name: "调整GLM 5.2限流" }));
    fireEvent.click(screen.getByRole("button", { name: "分钟限额" }));
    const rpm = screen.getByLabelText("推理请求数（RPM）");
    const tpm = screen.getByLabelText("Token 数（TPM）");
    fireEvent.change(rpm, { target: { value: "101" } });
    expect(screen.getByRole("button", { name: "保存分钟限额" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("生效范围"), { target: { value: "project" } });
    expect(rpm).toHaveValue("100");
    expect(tpm).toHaveValue("20000");
    fireEvent.change(screen.getByLabelText("生效范围"), { target: { value: "key" } });
    fireEvent.change(tpm, { target: { value: "12000" } });
    fireEvent.click(screen.getByRole("button", { name: "保存分钟限额" }));
    expect(await screen.findByText("分钟限额已保存")).toBeInTheDocument();
    expect(adminApi).toHaveBeenCalledWith("/api/internal/model-rate/minutes", {
      method: "PUT", body: JSON.stringify({ projectName: "customer_a", keyId: "key-a", model: "glm-5.2", rpm: null, tpm: 12000 }),
    });
  });

  it("shows model defaults, allows a bounded per-Key override, and toggles the global switch", async () => {
    const adminApi = createAdminApi();
    render(<ModelRateLimitsPanel projects={projects} apiKeys={apiKeys} adminApi={adminApi} />);

    expect(await screen.findByText("最近 24 小时暂无模型请求数据。")).toBeInTheDocument();
    expect(await screen.findByText(/达到 15,000 次会触发风控预警/)).toBeInTheDocument();
    expect(await screen.findByText(/当前并发 17 · 近 5 秒 14.2 QPS/)).toBeInTheDocument();
    expect(adminApi).toHaveBeenCalledWith("/api/internal/model-rate/runtime", expect.objectContaining({ headers: { "X-Console-Poll": "1" } }));
    fireEvent.click(await screen.findByRole("button", { name: "调整GLM 5.2限流" }));
    expect(screen.getByText("系统默认 5 QPS / 只影响当前 Key")).toBeInTheDocument();

    const qps = screen.getByRole("spinbutton", { name: "允许请求数（QPS）" });
    fireEvent.change(qps, { target: { value: "201" } });
    expect(screen.getByRole("button", { name: "保存调整" })).toBeDisabled();
    fireEvent.change(qps, { target: { value: "8" } });
    fireEvent.click(screen.getByRole("button", { name: "保存调整" }));
    await waitFor(() => expect(adminApi).toHaveBeenCalledWith("/api/internal/model-rate/override", expect.objectContaining({
      method: "PUT",
      body: JSON.stringify({ keyId: "key-a", model: "glm-5.2", operation: "inference", qps: 8 }),
    })));

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    fireEvent.click(screen.getByRole("switch", { name: "模型限流总开关", checked: true }));
    await waitFor(() => expect(adminApi).toHaveBeenCalledWith("/api/internal/model-rate/settings", expect.objectContaining({
      method: "PUT", body: JSON.stringify({ enabled: false }),
    })));
  });

  it("shows a monitoring gap and handles an empty Key list", async () => {
    const adminApi = createAdminApi({ monitor: { points: [], complete: false, lastFlush: null } });
    const { rerender } = render(<ModelRateLimitsPanel projects={projects} apiKeys={apiKeys} adminApi={adminApi} />);

    expect(await screen.findByText("监控存在采集缺口；缺失期间的统计无法恢复。")).toBeInTheDocument();
    rerender(<ModelRateLimitsPanel projects={projects} apiKeys={[]} adminApi={adminApi} />);
    expect(screen.getByText("此项目暂无 API Key。")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "调整GLM 5.2限流" })).not.toBeInTheDocument();
  });

  it("reports monitoring errors without hiding the limit controls", async () => {
    const adminApi = createAdminApi({ monitorError: "监控服务暂不可用" });
    render(<ModelRateLimitsPanel projects={projects} apiKeys={apiKeys} adminApi={adminApi} />);

    expect(await screen.findByRole("alert")).toHaveTextContent("监控服务暂不可用");
    expect(screen.getByRole("switch", { name: "模型限流总开关", checked: true })).toBeInTheDocument();
  });

  it("renders monitor timestamps with UTC offsets", async () => {
    const adminApi = createAdminApi({ monitor: { complete: true, lastFlush: "2026-12-03T10:01:00+00:00", points: [{ minute: "2026-12-03T10:00:00+00:00", projectName: "customer_a", keyId: "key-a", model: "glm-5.2", operation: "inference", allowed: 5, localRejected: 1, upstreamRejected: 0 }] } });
    render(<ModelRateLimitsPanel projects={projects} apiKeys={apiKeys} adminApi={adminApi} />);
    expect(await screen.findByTitle("0 小时前：放行 5，本地拒绝 1，上游429 0")).toBeInTheDocument();
  });
});
