import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AdminApiError, type AdminApi } from "../app/admin-api";
import ArkReconciliation from "../app/ark-reconciliation";

const report = {
  day: "2026-12-22", latest: "2026-12-22", configuration: "ready", state: "done", syncedAt: 1798000000,
  history: [{ day: "2026-12-21", state: "failed", issues: 1 }], unmappedLines: 2,
  rows: [
    { project: "A", channelId: "id1", status: "different", delta: "-0.100000", sales: "0.000000" },
    { project: "B", channelId: "id2", status: "equal" },
    { project: "C", channelId: "id3", status: "awaiting" },
  ],
};
const url = "/api/internal/billing/ark-reconciliation";

describe("火山对账", () => {
  it("按日期查看历史、区分未知金额和零，失败保留快照", async () => {
    const api = vi.fn<AdminApi>().mockResolvedValueOnce(report).mockResolvedValueOnce({
      ...report, day: "2026-12-21", state: "failed", error: "network",
    });
    render(<ArkReconciliation adminApi={api} />);
    expect(await screen.findByText("-0.100000")).toBeVisible();
    expect(screen.getByText("0.000000")).toBeVisible();
    expect(screen.getByText("待出账")).toBeVisible();
    expect(screen.getByText(/另有 2 条/)).toBeVisible();
    expect(screen.getByLabelText("费用日期")).toHaveAttribute("max", report.latest);
    fireEvent.click(screen.getByLabelText("仅看待核查"));
    expect(screen.queryByText("原价一致")).toBeNull();
    fireEvent.change(screen.getByLabelText(/同步历史/), { target: { value: "2026-12-21" } });
    expect(await screen.findByText(/下表保留上次成功结果/)).toBeVisible();
    expect(screen.getByText("-0.100000")).toBeVisible();
    expect(api).toHaveBeenLastCalledWith(url + "?day=2026-12-21", undefined);
  });

  it("手动操作只提交一次，排队时禁用重复操作", async () => {
    const api = vi.fn<AdminApi>().mockResolvedValueOnce(report).mockResolvedValueOnce({ state: "queued" })
      .mockResolvedValue({ ...report, state: "queued" });
    render(<ArkReconciliation adminApi={api} />);
    fireEvent.click(await screen.findByText("手动同步所选日期"));
    const password = screen.getByLabelText("当前管理员密码");
    fireEvent.change(password, { target: { value: "test-password" } });
    fireEvent.click(screen.getByText("确认同步"));
    expect(password).toHaveValue("");
    await waitFor(() => expect(screen.getByText(/排队中/)).toBeVisible());
    expect(api).toHaveBeenNthCalledWith(2, url + "?day=" + report.day,
      { method: "POST", body: JSON.stringify({ currentPassword: "test-password" }) });
    expect(screen.queryByText("确认同步")).toBeNull();
    expect(api.mock.calls.filter(([, init]) => init?.method === "POST")).toHaveLength(1);
  });

  it("权限不足、重试、未配置和空结果", async () => {
    const api = vi.fn<AdminApi>().mockRejectedValueOnce(new AdminApiError("denied", 403))
      .mockResolvedValue({ ...report, configuration: "disabled", syncedAt: null, state: "none", history: [], rows: [] });
    render(<ArkReconciliation adminApi={api} />);
    expect(await screen.findByText(/无权操作/)).toBeVisible();
    fireEvent.click(screen.getByText("刷新"));
    expect(await screen.findByText(/尚未启用/)).toBeVisible();
    expect(screen.getByText(/暂无成功同步/)).toBeVisible();
    expect(screen.queryByText("手动同步所选日期")).toBeNull();
  });
});
