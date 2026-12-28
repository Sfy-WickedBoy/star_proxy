import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import type { AdminApi } from "../app/admin-api";
import BillingCalls from "../app/billing-calls";
import GlobalModelRatesPanel from "../app/global-model-rates-panel";
import ModelPriceTable from "../app/model-price-table";
import ModelPricing from "../user-portal/src/ModelPricing";

const model = "doubao-seedance-2.6-flash";
const rule = {
  metric: "output_tokens", dimension: "720p:no_video", unitSize: 1000000,
  unitPriceYuan: "28.000000", sourceMonth: "2026-12",
};
const rate = {
  model, displayName: "Seedance 2.6 Flash", provider: "volcengine_ark", modality: "video",
  configured: false, sourceMonths: [], rules: [], priceSource: "official", effectiveRules: [rule],
  editableRules: [{ ...rule, unitPriceYuan: null }],
  referenceRates: [{ ...rule, source: "system:volcengine:2026-12-24" }],
};

it("客户工具展示服务端返回的折前和折后价", async () => {
  const data = [{ id: model, configured: true, price_source: "official", prices: [{
    metric: rule.metric, dimension: rule.dimension, unit_size: rule.unitSize,
    list_price_yuan: rule.unitPriceYuan, effective_price_yuan: "22.400000",
  }] }];
  vi.stubGlobal("fetch", vi.fn(async () => Response.json({
    currency: "CNY", billing_enabled: true, tax_inclusive: false, month: "2026-12", data,
  })));
  try {
    render(<ModelPricing apiKey="test" modelId={model} />);
    expect(await screen.findByText("上游原价 ¥28")).toBeVisible();
    expect(screen.getByText("¥22.4")).toBeVisible();
  } finally {
    vi.unstubAllGlobals();
  }
});

it("只读价目展示上游原价，编辑表单保留空值", async () => {
  const api = vi.fn<AdminApi>(async (path) => path.includes("/catalog") ? { models: [] } : { rates: [rate] });
  const { unmount } = render(<ModelPriceTable adminApi={api} />);
  expect(await screen.findByText("上游原价 · 价格版本 2026-12")).toBeVisible();
  expect(screen.getByText("¥28.00")).toBeVisible();
  expect(screen.queryByText("等待超级管理员配置")).toBeNull();
  unmount();
  render(<GlobalModelRatesPanel adminApi={api} />);
  expect(await screen.findByText("月结按上游原价计费")).toBeVisible();
  const input = screen.getByRole("spinbutton");
  expect(input).toHaveValue(null);
  expect(input).toHaveAttribute("placeholder", "28.000000");
});

it("最近调用同时展示未定价用量、折前原价和折后金额", async () => {
  const call = {
    model, occurredAt: "2026-12-27 10:01:05", status: "succeeded", tokenUsageComplete: true,
    outputTokens: 158255, knownTokens: 158255, billingMonth: "2026-12",
  };
  const api = vi.fn<AdminApi>(async (path) => path.includes("/usage-trend") ? {
    days: [{ day: "2026-12-27", calls: 5, knownTokens: 791275, incompleteCalls: 0 }],
    models: [{ model, calls: 5, knownTokens: 791275, incompleteCalls: 0 }],
  } : { items: [
    { ...call, requestId: "first", billingStatus: "pending", pendingReason: "rate_missing:output_tokens:720p:no_video" },
    { ...call, requestId: "second", billingStatus: "rated", priceSource: "official",
      listAmountYuan: "4.431140", netAmountYuan: "3.544912", discountBps: 8000 },
  ] });
  render(<BillingCalls adminApi={api} month="2026-12" projectName="demo" refresh={1} reasons={{}} />);
  await userEvent.setup().click(await screen.findByText("2026-12 按模型汇总"));
  expect(screen.getByText("5 次成功调用 · 791,275 Token")).toBeVisible();
  const pending = (await screen.findByText("待核算 · 缺少单价")).closest("details")!;
  expect(within(pending).getByText("158,255 Token")).toBeVisible();
  expect(pending).not.toHaveTextContent("¥0");
  const summary = screen.getByText("上游原价 · 折后 ¥3.544912");
  await userEvent.setup().click(summary);
  expect(screen.getByText("上游原价 · ¥4.431140 × 80%")).toBeVisible();
  expect(screen.getByText("¥3.544912 · 2026-12")).toBeVisible();
});
