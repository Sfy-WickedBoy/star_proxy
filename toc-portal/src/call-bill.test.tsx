import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { CallBill } from "./call-bill";
import { billPath, filterError, readSettings, type Bill, type Column } from "./bill-options";
import { customerApi } from "./api";

afterEach(() => { cleanup(); localStorage.clear(); vi.useRealTimers(); vi.unstubAllGlobals(); });

const projects = [{ name: "studio", displayName: "工作室" }, { name: "ads", displayName: "广告" }];
const headers: Record<string, string> = {
  month: "账务账期", status: "计费状态", occurred: "北京时间", projectName: "项目", keyName: "Key 名称", keyId: "Key ID",
  model: "模型", requestId: "请求 ID", taskId: "任务 ID", usage: "用量摘要", input_tokens: "输入 Token",
  output_tokens: "输出 Token", amountYuan: "金额（元）", currency: "币种",
};
const groupLabels: Record<string, string> = {
  input_tokens: "用量信息", output_tokens: "用量信息", usage: "用量信息", projectName: "项目信息", keyName: "项目信息",
  keyId: "项目信息", model: "模型与调用", requestId: "模型与调用", taskId: "模型与调用", amountYuan: "金额信息",
  currency: "金额信息",
};

function bill(params: URLSearchParams): Bill {
  const day = params.get("groupBy") === "day";
  const labels = day ? { day: "消费日期", records: "记录数", amountYuan: "金额（元）" } : headers;
  const columns: Column[] = Object.entries(labels).map(([id, label]) => ({
    id, label, group: groupLabels[id] ?? "账单信息", numeric: id === "amountYuan", sortable: id === "amountYuan",
  }));
  return {
    count: 26, rowCount: day ? 2 : 26, pageSize: 25, totalYuan: "0.000001", pending: 1, state: "已确认",
    keys: { k: "生产", q: "测试" }, models: ["demo", "video"], columns, metrics: { image: "图片数" }, dimensions: ["720p"],
    items: [{ id: "one", occurred: "2026-11-01 10:13:00", status: "rated", amountYuan: "0.000001", currency: "CNY",
      day: "2026-11-01", records: 10, model: "demo", keyId: "k", keyName: "生产", taskId: "sample-task",
      requestId: "request-" + params.get("page") }],
  };
}
function mock(fn?: (params: URLSearchParams) => Response | undefined) {
  const requests: URLSearchParams[] = [];
  vi.stubGlobal("fetch", async (path: string, init: RequestInit) => {
    const params = new URL(path, location.href).searchParams;
    if (init.body) for (const [key, values] of Object.entries(JSON.parse(String(init.body)))) {
      for (const value of Array.isArray(values) ? values : [values]) params.append(key, String(value));
    }
    requests.push(params);
    const response = fn?.(params);
    if (response) return response;
    const format = params.get("format");
    if (format === "zip" || format === "csv") {
      const type = format === "zip" ? "application/zip" : "text/csv; charset=utf-8";
      const response = new Response("file", { headers: { "content-type": type } });
      // Node fetch and jsdom have different Blob constructors. Return the response bytes in the page's realm.
      response.blob = async () => new Blob([await response.arrayBuffer()], { type });
      return response;
    }
    return Response.json(bill(params));
  });
  const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  vi.stubGlobal("URL", class extends URL {
    static createObjectURL() { return "blob:test"; }
    static revokeObjectURL() {}
  });
  return { requests, click };
}
const button = (name: string | RegExp) => screen.getByRole("button", { name });
const dialog = () => within(screen.getByRole("dialog"));
const userSetup = () => userEvent.setup({ delay: null });
async function open(props: Parameters<typeof CallBill>[0] = { project: "studio", month: "2026-11" }) {
  const user = userSetup();
  render(<CallBill {...props} />);
  await user.click(button(props.projects ? "跨项目对账与导出" : "查看逐笔账单与导出"));
  await screen.findByRole("table");
  return user;
}

it("翻页后完整对账包含全部匹配项，多选项目和模型不因换页丢失", async () => {
  const { requests, click } = mock();
  const user = await open({ projects, month: "2026-11" });
  expect(screen.getByText("¥0.000001")).toBeVisible();
  await user.click(button("模型"));
  await user.click(screen.getByRole("checkbox", { name: "demo" }));
  await user.click(screen.getByRole("checkbox", { name: "video" }));
  await user.click(button("完成"));
  await user.click(await screen.findByText("下一页"));
  expect(await screen.findByText("request-2")).toBeVisible();
  await user.click(button("导出账单"));
  expect(dialog().getByRole("button", { name: /完整对账包/ })).toHaveAttribute("aria-pressed", "true");
  await user.click(button("导出 ZIP"));
  await waitFor(() => expect(click).toHaveBeenCalledOnce());
  const last = requests.at(-1)!;
  expect(last.getAll("projectName")).toEqual(["studio", "ads"]);
  expect(last.getAll("model")).toEqual(["demo", "video"]);
  expect(last.get("month")).toBe("2026-11");
  expect(last.get("format")).toBe("zip");
  for (const key of ["page", "pageSize", "column"]) expect(last.has(key)).toBe(false);
});

it("北京时间月初的昨日账单自动跨月，并保留未核定金额", async () => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date("2026-12-31T16:05:00Z"));
  const { requests } = mock(params => Response.json({ ...bill(params), totalYuan: null,
    items: [{ id: "pending", status: "pending", amountYuan: null }] }));
  const user = await open({ project: "studio", month: "2027-01" });
  await user.click(button("昨日账单 · 2026-12-31"));
  expect(await screen.findByText("待核对")).toBeVisible();
  expect(screen.queryByText("¥0.000000")).toBeNull();
  expect(Object.fromEntries(requests.at(-1)!)).toEqual({
    month: "2026-12", projectName: "studio", startDate: "2026-12-31", endDate: "2026-12-31", page: "1", pageSize: "25",
  });
  await user.click(button("整月明细"));
  await screen.findByRole("table");
  expect(requests.at(-1)!.get("month")).toBe("2027-01");
  expect(requests.at(-1)!.has("startDate")).toBe(false);
});

it("表格设置支持搜索、批量勾选、调整列序、冻结换行、取消与恢复默认，存储不含账单值", async () => {
  const { requests } = mock();
  const user = await open();
  await user.click(button("表格设置"));
  expect(dialog().getByLabelText("金额（元）")).toBeDisabled();
  await user.click(dialog().getByLabelText("模型"));
  await user.click(button("取消"));
  expect(screen.getByText("demo")).toBeVisible();
  await user.click(button("表格设置"));
  await user.click(button(/未选列/));
  await user.type(dialog().getByLabelText("搜索列"), "Token");
  await user.click(button("添加匹配列"));
  await user.clear(dialog().getByLabelText("搜索列"));
  await user.click(button(/已选列/));
  await user.click(button("上移Key 名称"));
  await user.click(dialog().getByRole("switch", { name: "自动换行" }));
  await user.click(dialog().getByRole("switch", { name: "首列" }));
  await user.click(button("确定"));
  const table = screen.getByRole("region", { name: "账单表格" });
  expect(table).toHaveAttribute("data-wrap", "true");
  expect(table).toHaveAttribute("data-first", "false");
  expect(screen.getAllByRole("columnheader")[0]).toHaveTextContent("Key 名称");
  expect(screen.getByText("输入 Token")).toBeVisible();
  expect(screen.getByText("输出 Token")).toBeVisible();
  expect(localStorage.length).toBe(1);
  const stored = localStorage.getItem(localStorage.key(0)!)!;
  expect(stored).not.toMatch(/request-1|studio|生产|0\.000001/);
  await user.click(button("收起逐笔账单"));
  await user.click(button("查看逐笔账单与导出"));
  await screen.findByText("输入 Token");
  await user.click(button("导出账单"));
  await user.click(button(/单张表格/));
  await user.click(dialog().getByRole("radio", { name: "当前可见列" }));
  await user.click(button("导出 CSV"));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(requests.at(-1)!.getAll("column")).toEqual(JSON.parse(stored).visible);
  await user.click(button("表格设置"));
  await user.click(button("恢复默认"));
  await user.click(button("确定"));
  expect(screen.queryByText("输入 Token")).toBeNull();
  expect(screen.getByRole("region")).toHaveAttribute("data-wrap", "false");
});

it("自选导出列允许任意顺序和更换统计方式，导出设置不会更改页面", async () => {
  const { requests, click } = mock();
  const user = await open();
  await user.click(button("导出账单"));
  await user.click(button(/单张表格/));
  await user.click(dialog().getByLabelText("自选列"));
  await user.click(button("移除全部"));
  expect(button("导出 CSV")).toBeDisabled();
  await user.click(button(/未选列/));
  await user.click(dialog().getByLabelText("金额（元）"));
  await user.click(dialog().getByLabelText("任务 ID"));
  await user.click(button("导出 CSV"));
  await waitFor(() => expect(click).toHaveBeenCalledOnce());
  expect(requests.at(-1)!.getAll("column")).toEqual(["amountYuan", "taskId"]);
  expect(screen.queryByText("任务 ID")).toBeNull();
  await user.click(button("导出账单"));
  await user.click(button(/单张表格/));
  await user.selectOptions(dialog().getByLabelText("统计方式"), "day");
  expect(dialog().getByLabelText("当前可见列")).toBeDisabled();
  await waitFor(() => expect(button("导出 CSV")).toBeEnabled());
  await user.click(button("导出 CSV"));
  await waitFor(() => expect(click).toHaveBeenCalledTimes(2));
  expect(requests.at(-1)!.getAll("column")).toEqual(["day", "records", "amountYuan"]);
  expect(requests.at(-1)!.get("groupBy")).toBe("day");
  expect(button("逐笔明细")).toHaveAttribute("aria-pressed", "true");
});

it("导出继承页面条件，可单独筛选、预览和清空整期，提交前校验金额与用量", async () => {
  const { requests } = mock();
  const user = await open();
  await user.click(button("模型"));
  await user.click(screen.getByRole("checkbox", { name: "demo" }));
  await user.click(button("完成"));
  await user.click(button("导出账单"));
  await user.click(button("调整筛选条件"));
  await user.type(dialog().getByLabelText("最低金额（元）"), "0.0000001");
  expect(dialog().getByRole("alert")).toHaveTextContent("6 位小数");
  expect(button("导出 ZIP")).toBeDisabled();
  await user.clear(dialog().getByLabelText("最低金额（元）"));
  await user.selectOptions(dialog().getByLabelText("用量指标"), "input_tokens");
  await user.type(dialog().getByLabelText("最低用量"), "4");
  await user.selectOptions(dialog().getByLabelText("编号类型"), "id");
  fireEvent.change(dialog().getByLabelText("明细 ID"), { target: { value: "a，b a\nc" } });
  await waitFor(() => expect(button("导出 ZIP")).toBeEnabled());
  const preview = requests.at(-1)!;
  expect(preview.getAll("reference")).toEqual(["a", "b", "c"]);
  expect(preview.get("referenceType")).toBe("id");
  expect(preview.get("format")).toBe("preview");
  expect(preview.get("minUsage")).toBe("4");
  expect(preview.get("model")).toBe("demo");
  await user.click(button("整期全部记录"));
  await waitFor(() => expect(button("导出 ZIP")).toBeEnabled());
  await user.click(button("导出 ZIP"));
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(Object.fromEntries(requests.at(-1)!)).toEqual({ month: "2026-11", projectName: "studio", format: "zip" });
  expect(button("移除模型")).toBeVisible();
});

it("批量请求使用受保护的 POST，并保持重复键和 CSV 列次序", async () => {
  const send = vi.fn(async () => new Response("file", { headers: { "content-type": "text/csv" } }));
  vi.stubGlobal("fetch", send);
  const path = billPath({ month: "2026-11", projects }, { reference: "r1,r2\nr1", discounted: "false", model: ["m"] },
    "detail", undefined, { format: "csv", column: ["model", "amountYuan"] });
  await customerApi(path);
  const [url, init] = vi.mocked(fetch).mock.calls[0];
  expect(url).toBe("/api/customer/bill-details");
  expect(init).toMatchObject({ credentials: "same-origin", method: "POST", cache: "no-store" });
  expect(JSON.parse(String(init!.body))).toMatchObject({
    reference: ["r1", "r2"], discounted: "false", projectName: ["studio", "ads"], column: ["model", "amountYuan"], model: ["m"],
  });
});

it("跨项目筛选至少选择一项，清空后不能读取个人钱包", async () => {
  const { requests } = mock();
  const user = await open({ projects, month: "2026-11" });
  await user.click(button("更多筛选"));
  await user.click(button("项目"));
  await user.click(button("清空"));
  expect(button("应用筛选")).toBeDisabled();
  expect(dialog().getByRole("alert")).toHaveTextContent("授权项目");
  await user.click(dialog().getByRole("checkbox", { name: /工作室/ }));
  await user.click(button("完成"));
  await waitFor(() => expect(button("应用筛选")).toBeEnabled());
  await user.click(button("应用筛选"));
  await screen.findByRole("table");
  expect(requests.at(-1)!.getAll("projectName")).toEqual(["studio"]);
  await user.click(button(/昨日账单/));
  await screen.findByRole("table");
  expect(requests.at(-1)!.getAll("projectName")).toEqual(["studio"]);
  await user.click(button("整月明细"));
  await screen.findByRole("table");
  expect(requests.at(-1)!.getAll("projectName")).toEqual(["studio"]);
  expect(requests.every(q => q.has("projectName"))).toBe(true);
});

it("个人账单不显示企业筛选，支持排序、全屏明细、空状态与权限拒绝", async () => {
  let denied = true;
  const { requests } = mock(params => {
    if (denied) return Response.json({ error: { message: "未授权整张账单" } }, { status: 403 });
    if (params.has("status")) return Response.json({ ...bill(params), count: 0, rowCount: 0, items: [] });
  });
  const user = userSetup();
  render(<CallBill />);
  await user.click(button("查看逐笔账单与导出"));
  expect(await screen.findByRole("alert")).toHaveTextContent("未授权整张账单");
  expect(button("导出账单")).toBeDisabled();
  denied = false;
  await user.click(button("重试"));
  await screen.findByRole("table");
  expect(screen.queryByText("按项目")).toBeNull();
  await user.click(button("更多筛选"));
  expect(dialog().queryByText("享受折扣")).toBeNull();
  expect(dialog().queryByText("账单编号")).toBeNull();
  await user.click(button("取消"));
  await user.click(button("按金额（元）排序"));
  await screen.findByRole("table");
  expect(requests.at(-1)!.get("sortBy")).toBe("amountYuan");
  expect(requests.at(-1)!.has("projectName")).toBe(false);
  await user.click(button("全屏查看"));
  await user.click(button("查看第 1 行明细"));
  expect(screen.getByRole("dialog", { name: "账单明细" })).toHaveTextContent("sample-task");
  await user.click(button("关闭"));
  await user.click(button("关闭分账明细"));
  await user.click(button("计费状态"));
  await user.click(screen.getByRole("checkbox", { name: "未扣费" }));
  await user.click(button("完成"));
  expect(await screen.findByText("没有符合条件的账单记录")).toBeVisible();
  await user.click(button("清空筛选"));
  await screen.findByRole("table");
});

it("下载失败保留筛选条件，防止把错误页面当作账单文件", async () => {
  const { click } = mock(params => params.get("format") === "zip" ? Response.json({}) : undefined);
  const user = await open();
  await user.click(button("导出账单"));
  await user.click(button("导出 ZIP"));
  expect(await screen.findByRole("alert")).toHaveTextContent("未收到有效的账单文件");
  expect(button("导出 ZIP")).toBeEnabled();
  expect(click).not.toHaveBeenCalled();
});

it("拒绝无效范围、过多编号和无效的本地列配置", () => {
  expect(filterError({ startDate: "2026-10-31", endDate: "2026-10-30" })).toMatch(/开始日期/);
  expect(filterError({ minAmount: "0.000002", maxAmount: "0.000001" })).toMatch(/最低金额/);
  expect(filterError({ minUsage: "0.04", maxUsage: "0.002" })).toMatch(/最低用量/);
  expect(filterError({ minUsage: "-1" })).toMatch(/非负数/);
  expect(filterError({ minAmount: "999999999999.000002", maxAmount: "999999999999.000001" })).toMatch(/最低金额/);
  expect(filterError({ minAmount: "-0.000002", maxAmount: "-0.000001" })).toBe("");
  expect(filterError({ reference: Array.from({ length: 101 }, (_, i) => String(i)).join("\n") })).toMatch(/100/);
  localStorage.setItem("bad", "{");
  expect(readSettings("bad", "key", false).visible).toContain("amountYuan");
});
