import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { CallBill } from "./call-bill";

afterEach(() => { cleanup(); vi.useRealTimers(); vi.unstubAllGlobals(); });

it("翻页后导出保留项目、账期与筛选条件，覆盖全部匹配项", async () => {
  const user = userEvent.setup();
  const requests: URL[] = [];
  vi.stubGlobal("fetch", async (path: string) => {
    const url = new URL(path, location.href);
    requests.push(url);
    if (url.searchParams.has("format")) return new Response("csv", { headers: { "content-type": "text/csv" } });
    return Response.json({ count: 26, pageSize: 25, totalYuan: "0.000001", pending: 1, state: "已确认",
      keys: { k: "生产" }, models: ["demo"], items: [{ id: "one", status: "rated", amountYuan: "0.000001",
        requestId: "request-" + url.searchParams.get("page") }] });
  });
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  vi.stubGlobal("URL", class extends URL {
    static createObjectURL() { return "blob:test"; }
    static revokeObjectURL() {}
  });
  render(<CallBill project="studio" month="2026-11" />);
  await user.click(screen.getByText("查看逐笔账单与导出"));
  expect(await screen.findByText("筛选合计 ¥0.000001")).toBeVisible();
  await user.selectOptions(screen.getByLabelText("模型"), "demo");
  await user.click(await screen.findByText("下一页"));
  expect(await screen.findByText("request-2")).toBeVisible();
  await user.click(screen.getByText("按筛选导出 CSV"));
  await waitFor(() => expect(click).toHaveBeenCalled());
  expect(Object.fromEntries(requests.at(-1)!.searchParams)).toEqual({
    projectName: "studio", month: "2026-11", model: "demo", format: "csv",
  });
});

it("北京时间月初的昨日账单自动跨月，并保留未核定金额", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-31T16:05:00Z"));
  const user = userEvent.setup();
  const fetchBill = vi.fn(async () => Response.json({
    count: 1, pageSize: 25, pending: 1, totalYuan: null, state: "预估", keys: {}, models: [],
    items: [{ id: "pending", status: "pending", amountYuan: null }],
  }));
  vi.stubGlobal("fetch", fetchBill);
  render(<CallBill project="studio" month="2027-01" />);
  await user.click(screen.getByText("查看逐笔账单与导出"));
  await user.click(await screen.findByText("昨日账单 · 2026-12-31"));
  expect(await screen.findByText("筛选合计 —")).toBeVisible();
  const [path] = vi.mocked(fetch).mock.calls.at(-1)!;
  expect(Object.fromEntries(new URL(String(path), location.href).searchParams)).toEqual({
    month: "2026-12", projectName: "studio", startDate: "2026-12-31", endDate: "2026-12-31", page: "1",
  });
});
