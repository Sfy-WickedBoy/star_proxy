import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { clearCustomerSessionState } from "./api";
import { ArkBills } from "./ark-bills";

const month = "2026-12";
const base = "/api/customer/enterprise/ark-bills?month=" + month;
const detail = base + "&keyId=one";
const totals = { original: "2.000000", discounted: "1.300000", payable: "0.000000" };
const key = { id: "one", label: "编剧组", cloudProject: "novel", dueDays: 3, days: 2, status: "partial", review: "stale",
  lines: 3, start: "2026-12-01", syncedAt: 1798000000, ...totals };
const report = { month, latest: "2026-12-21", totals, keys: [key] };
const calendar = ["ready", "failed", "missing"].map((status, i) => ({ day: "2026-12-0" + (i + 1), status }));
const usage = { lines: 1, usage: "9", unit: "tokens", item: "输入", model: "DeepSeek", day: calendar[0].day };
const details = [
  { ...usage, original: "1.000000", discounted: "0.900001", payable: "0.000001" },
  { ...usage, day: calendar[1].day, original: "-0.100000", discounted: "-0.000002", payable: "-0.000001", stale: true },
  { ...usage, item: "视频", model: "Seedance", original: "1.100000", discounted: "0.400001", payable: "0.000000", usage: null },
];
const expanded = { ...report, keys: [{ ...key, calendar, details }] };
const json = (value: unknown, status = 200) => new Response(JSON.stringify(value), { status });
const button = (name: string) => screen.getByRole("button", { name });
const change = (name: string, value: string) => fireEvent.change(screen.getByLabelText(name), { target: { value } });

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  clearCustomerSessionState();
  vi.unstubAllGlobals();
});

it("在方舟账单按配置和日期筛选，保留负数、微元、缺失值和失败提示", async () => {
  const api = vi.fn().mockResolvedValueOnce(json(report)).mockResolvedValueOnce(json(expanded)).mockResolvedValueOnce(json(report));
  vi.stubGlobal("fetch", api);
  render(<ArkBills month={month} />);
  expect(screen.getByRole("status")).toHaveTextContent("正在读取方舟分账");
  await screen.findByText("编剧组");
  expect(screen.getByText(/不计入平台待支付/)).toBeVisible();
  expect(screen.getByText("待复核")).toBeVisible();
  expect(screen.getAllByText("¥0.000000")).toHaveLength(2);
  change("查找官 Key", "unknown");
  expect(screen.getByText("没有匹配的官 Key")).toBeVisible();
  change("查找官 Key", "NOVEL");
  fireEvent.click(button("查看 编剧组 分账"));
  const table = await screen.findByRole("table");
  expect(within(table).getByText("—")).toBeVisible();
  expect(within(table).getByText("上次结果")).toBeVisible();
  expect(screen.getByText(/同步失败的日期/)).toBeVisible();
  change("筛选配置名称", "DeepSeek");
  expect(screen.getByText("火山折后 ¥0.899999")).toBeVisible();
  expect(screen.getByText("火山应付 ¥0.000000")).toBeVisible();
  expect(within(table).queryByText("Seedance")).toBeNull();
  change("筛选费用日期", "2026-12-02");
  expect(screen.getByText("火山应付 ¥-0.000001")).toBeVisible();
  change("筛选费用日期", "2026-12-03");
  expect(screen.getByText(/待同步。缺失金额/)).toBeVisible();
  expect(screen.queryByRole("table")).toBeNull();
  fireEvent.click(button("← 全部官 Key"));
  await screen.findByText("已授权的官 Key");
  expect(api.mock.calls.map(([url]) => url)).toEqual([base, detail, base]);
});

it("按当前 Key 请求整月 CSV，不将 JSON 错误当文件，不缓存旧月授权", async () => {
  const api = vi.fn().mockResolvedValueOnce(json(report)).mockResolvedValueOnce(json(expanded))
    .mockResolvedValueOnce(json({ detail: "授权已撤销" }, 404))
    .mockResolvedValueOnce(json({ ...report, keys: [] }));
  vi.stubGlobal("fetch", api);
  const { rerender } = render(<ArkBills month={month} />);
  await screen.findByText("编剧组");
  fireEvent.click(button("查看 编剧组 分账"));
  await screen.findByRole("table");
  const download = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  change("筛选配置名称", "DeepSeek");
  fireEvent.click(button("导出该 Key 整月 CSV"));
  expect(await screen.findByRole("alert")).toHaveTextContent("授权已撤销");
  expect(api.mock.calls[2][0]).toBe(detail + "&export=true");
  expect(download).not.toHaveBeenCalled();
  rerender(<ArkBills month="2026-11" />);
  expect(screen.queryByText("编剧组")).toBeNull();
  expect(await screen.findByText(/暂无获授权/)).toBeVisible();
});

it("导出只对同源有效 CSV 启动下载，401 时清理会话", async () => {
  const api = vi.fn().mockResolvedValueOnce(json(report))
    .mockResolvedValueOnce({ ok: true, headers: new Headers({ "content-type": "text/csv; charset=utf-8" }),
      blob: async () => new Blob(["test"], { type: "text/csv" }) })
    .mockResolvedValueOnce(json({ detail: "会话已过期" }, 401));
  vi.stubGlobal("fetch", api);
  const download = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  vi.stubGlobal("URL", class extends URL {
    static createObjectURL() { return "blob:test"; }
    static revokeObjectURL() {}
  });
  const expired = vi.fn();
  window.addEventListener("customer-session-expired", expired, { once: true });
  render(<ArkBills month={month} />);
  await screen.findByText("编剧组");
  fireEvent.click(button("导出全部官 Key CSV"));
  await waitFor(() => expect(download).toHaveBeenCalledOnce());
  expect(api.mock.calls[1][0]).toBe(base + "&export=true");
  expect(api.mock.calls[1][1]).toMatchObject({ cache: "no-store", credentials: "same-origin", method: "GET" });
  fireEvent.click(button("导出全部官 Key CSV"));
  await screen.findByText("会话已过期");
  expect(expired).toHaveBeenCalledOnce();
  expect(download).toHaveBeenCalledOnce();
});

it("读取失败时能重试并正确区分未知和零", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValueOnce(new Error("网络异常"))
    .mockResolvedValueOnce(json({ ...report, totals: { ...totals, payable: null } })));
  render(<ArkBills month={month} />);
  await screen.findByText(/网络异常/);
  fireEvent.click(button("重试"));
  expect(await screen.findByText("—")).toBeVisible();
  expect(screen.getByText("¥0.000000")).toBeVisible();
});

it("按配置、计费项和单位分别累计真实用量，保留高精度更正和未知值", async () => {
  const readings = [
    { ...details[0], usage: "999999999999.999999999999" },
    { ...details[1], usage: "-0.000000000009" },
    { ...details[0], usage: "1.5", unit: "千 tokens" },
    { ...details[0], usage: "22", item: "输出" },
    { ...details[0], usage: null, item: "输出", day: calendar[1].day },
    { ...details[0], usage: "4", model: "Seedance" },
  ];
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(json(report))
    .mockResolvedValueOnce(json({ ...report, keys: [{ ...key, calendar, details: readings }] })));
  render(<ArkBills month={month} />);
  fireEvent.click(await screen.findByRole("button", { name: "查看 编剧组 分账" }));
  const table = within(await screen.findByRole("table"));
  change("统计方式", "model");
  expect(table.getAllByRole("row")).toHaveLength(5);
  const corrected = within(table.getByText("999999999999.999999999990 tokens").closest("tr")!);
  expect(corrected.getByText("含上次结果")).toBeVisible();
  expect(corrected.getByText("0.899999")).toBeVisible();
  expect(corrected.getByText("0.000000")).toBeVisible();
  expect(table.getByText("1.5 千 tokens")).toBeVisible();
  expect(table.getByText("4 tokens")).toBeVisible();
  expect(within(table.getByText("输出").closest("tr")!).getByText("—")).toBeVisible();
  change("筛选费用日期", "2026-12-01");
  expect(table.getByText("22 tokens")).toBeVisible();
  expect(table.queryByText("含上次结果")).toBeNull();
  change("统计方式", "day");
  expect(table.getAllByText("2026-12-01")).toHaveLength(4);
});
