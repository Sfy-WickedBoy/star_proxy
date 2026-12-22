import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { MonthlyModels, RequestCharts, type UsageStatistics } from "./usage-charts";

afterEach(cleanup);

const empty = {
  requests: 0, calls: 0, failed: 0, tokens: null, images: null, videoSeconds: null, audioSeconds: null, characters: null,
};
const daily: UsageStatistics = {
  startDate: "2026-12-30", endDate: "2027-01-02", intervalHours: 24,
  series: [
    { ...empty, requests: 7, calls: 4, failed: 2, tokens: 1650 },
    empty,
    { ...empty, requests: 1, calls: 1, tokens: 0 },
    { ...empty, requests: 10, calls: 10, images: 2, videoSeconds: 0.125, audioSeconds: 3.25, characters: 12 },
  ],
  models: [
    { ...empty, model: "text", requests: 8, calls: 5, failed: 2, tokens: 1650 },
    { ...empty, model: "media", requests: 10, calls: 10, images: 2, videoSeconds: 0.125, audioSeconds: 3.25, characters: 12 },
  ],
};

it("请求图按 UTC 跨年，支持键盘、点击锁定和区分失败及其他状态", async () => {
  const user = userEvent.setup();
  render(<RequestCharts stats={daily} loading={false} model="" onModel={vi.fn()} />);
  const trend = within(screen.getByRole("region", { name: "用量趋势" }));
  expect(trend.getByText("18 次")).toBeVisible();
  expect(trend.getByText("成功 15")).toBeVisible();
  expect(trend.getByText("失败 2")).toBeVisible();
  expect(trend.getByText("其他 1")).toBeVisible();
  const ranking = within(screen.getByRole("region", { name: "按模型汇总" }));
  expect(ranking.getByRole("button", { name: /^text/ })).toHaveTextContent("成功 5 · 失败 2 · 其他 1");
  const columns = within(trend.getByRole("group", { name: "请求数时间柱状图" })).getAllByRole("button");
  expect(columns).toHaveLength(4);
  expect(columns[0]).toHaveAccessibleName(/2026-12-30 UTC.*7 次.*成功 4.*失败 2.*其他 1/);
  expect(columns[1]).toHaveAccessibleName(/2026-12-31 UTC.*无请求/);
  await user.click(columns[0]);
  await user.unhover(columns[0]);
  expect(columns[0]).toHaveAttribute("aria-pressed", "true");
  expect(screen.getByRole("tooltip")).toHaveTextContent("成功 4 · 失败 2 · 其他 1");
  await user.keyboard("{ArrowRight}{ArrowRight}");
  expect(columns[2]).toHaveFocus();
  expect(screen.getByRole("tooltip")).toHaveTextContent("2027-01-01 UTC");
  await user.keyboard("{ArrowLeft}{Escape}");
  expect(columns[1]).toHaveFocus();
  expect(screen.queryByRole("tooltip")).toBeNull();
  await user.keyboard("{End}");
  expect(columns[3]).toHaveFocus();
  await user.keyboard("{Home}");
  expect(columns[0]).toHaveFocus();
});

it("切换单位同步重排模型，保留真实零、空时段和未返回三种状态", async () => {
  const user = userEvent.setup();
  const onModel = vi.fn();
  const { rerender } = render(<RequestCharts stats={daily} loading={false} model="" onModel={onModel} />);
  const ranking = within(screen.getByRole("region", { name: "按模型汇总" }));
  expect(ranking.getAllByRole("button")[0]).toHaveTextContent("media");
  await user.click(screen.getByRole("button", { name: "Token" }));
  const plot = within(screen.getByRole("group", { name: "Token时间柱状图" }));
  expect(plot.getByRole("button", { name: /2026-12-31.*无请求/ })).toBeVisible();
  expect(plot.getByRole("button", { name: /2027-01-01.*0 Token/ })).toBeVisible();
  expect(plot.getByRole("button", { name: /2027-01-02.*未返回/ })).toHaveTextContent("—");
  const [text, media] = ranking.getAllByRole("button");
  expect(text).toHaveTextContent("text1,650 Token");
  expect(media).toHaveTextContent("media—");
  await user.click(text);
  expect(onModel).toHaveBeenCalledWith("text");
  rerender(<RequestCharts loading model="text" onModel={onModel} />);
  expect(screen.getByRole("status")).toHaveTextContent("正在汇总用量");
  expect(screen.queryByText("media")).toBeNull();
  rerender(<RequestCharts stats={daily} loading={false} model="text" onModel={onModel} />);
  expect(screen.getByRole("button", { name: "Token" })).toHaveAttribute("aria-pressed", "true");
  await user.click(screen.getByRole("button", { name: /^text/ }));
  expect(onModel).toHaveBeenLastCalledWith("");
  for (const [name, amount] of [["图片", "2 张图"], ["视频", "0.125 秒视频"], ["音频", "3.25 秒音频"], ["字符", "12 字符"]]) {
    await user.click(screen.getByRole("button", { name }));
    expect(within(screen.getByRole("region", { name: "用量趋势" })).getByText(amount)).toBeVisible();
  }
  rerender(<RequestCharts stats={null} loading={false} model="" onModel={onModel} />);
  expect(screen.queryByRole("region", { name: "用量趋势" })).toBeNull();
});

it("单日展示 24 小时，长区间最后一柱止于结束日，只有未知用量时不显示虚假合计", () => {
  const series = Array.from({ length: 24 }, (_, i) => i === 23 ? { ...empty, requests: 1, calls: 1 } : empty);
  const stats = { ...daily, startDate: daily.endDate, intervalHours: 1, series, models: [{ model: "unmetered", ...series[23] }] };
  const { rerender } = render(<RequestCharts stats={stats} loading={false} model="" onModel={vi.fn()} />);
  expect(screen.getByRole("button", { name: /2027-01-02 23:00 UTC.*成功 1/ })).toBeVisible();
  expect(screen.queryByRole("button", { name: "Token" })).toBeNull();
  const grouped = { ...stats, startDate: "2026-12-01", endDate: "2027-01-03", intervalHours: 72, series: series.slice(12) };
  rerender(<RequestCharts stats={grouped} loading={false} model="" onModel={vi.fn()} />);
  expect(screen.getByText("每 3 天统计")).toBeVisible();
  expect(screen.getByRole("button", { name: /2026-12-01 至 2026-12-03/ })).toBeVisible();
  expect(screen.getByRole("button", { name: /2027-01-03 UTC.*成功 1/ })).toBeVisible();
});

it("成功请求的零用量仍可选择，切到只有失败记录的模型后恢复请求图", async () => {
  const user = userEvent.setup();
  const zero = { ...empty, requests: 1, calls: 1, tokens: 0 };
  const failed = { ...empty, requests: 4, failed: 4 };
  const selection = (model: string, totals: typeof zero | typeof failed) => (
    <RequestCharts stats={{ ...daily, series: [totals, empty, empty, empty], models: [{ model, ...totals }] }}
      loading={false} model={model} onModel={vi.fn()} />
  );
  const view = render(selection("text", zero));
  await user.click(screen.getByRole("button", { name: "Token" }));
  const trend = within(screen.getByRole("region", { name: "用量趋势" }));
  expect(trend.getByText("0 Token")).toBeVisible();
  expect(trend.getByRole("button", { name: "2026-12-30 UTC，0 Token" })).toBeVisible();
  view.rerender(selection("media", failed));
  expect(screen.queryByRole("button", { name: "Token" })).toBeNull();
  expect(trend.getByRole("button", { name: /2026-12-30 UTC.*请求数 4 次.*成功 0.*失败 4/ })).toBeVisible();
  expect(screen.queryByText("text")).toBeNull();
});

it("企业月度按北京时间覆盖闰年 2 月，只比较成功用量，空月不残留图表", async () => {
  const user = userEvent.setup();
  const blank = { calls: 0, tokens: null, images: null, videoSeconds: null, audioSeconds: null, characters: null };
  const days = [{ ...blank, calls: 5, tokens: 1650 }, ...Array(27).fill(blank),
    { ...blank, calls: 10, images: 2, videoSeconds: 0.125, audioSeconds: 3.25, characters: 12 }];
  const view = render(<MonthlyModels models={daily.models} days={days} month="2024-02" />);
  expect(screen.getByRole("group", { name: "成功调用模型对比" })).toHaveTextContent("media10 次");
  const plot = within(screen.getByRole("group", { name: "成功调用时间柱状图" }));
  expect(plot.getAllByRole("button")).toHaveLength(29);
  expect(plot.getByRole("button", { name: /2024-02-01 北京时间.*成功调用 5 次/ })).toBeVisible();
  await user.click(screen.getByRole("button", { name: "Token" }));
  expect(screen.getByRole("group", { name: "Token模型对比" })).toHaveTextContent("text1,650 Token");
  expect(screen.getByRole("button", { name: /2024-02-02 北京时间.*无成功调用/ })).toBeVisible();
  await user.hover(screen.getByRole("button", { name: /2024-02-29 北京时间.*未返回/ }));
  expect(screen.getByRole("tooltip")).toHaveTextContent("2024-02-29 北京时间");
  expect(screen.queryByText("请求数")).toBeNull();
  view.rerender(<MonthlyModels models={[]} days={[]} month="2024-03" />);
  expect(screen.getByText("所选月份暂无成功调用")).toBeVisible();
  expect(screen.queryByRole("group", { name: "Token时间柱状图" })).toBeNull();
  expect(screen.queryByText("text")).toBeNull();
});
