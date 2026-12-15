import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import ModelPriceTable, { type ModelRate } from "../app/model-price-table";

const rates = Array.from({ length: 45 }, (_, index): ModelRate => ({
  model: `model-${index + 1}`,
  displayName: index === 44 ? "最后一款" : `模型 ${index + 1}`,
  provider: "maxmodel",
  modality: index >= 42 ? "image" : "text",
  configured: index >= 22,
  sourceMonths: index >= 22 ? ["2026-09"] : [],
  rules: index >= 22 ? [{
    metric: index >= 42 ? "image" : "input_tokens", dimension: "", unitSize: 1, unitPriceYuan: "0",
  }] : [],
}));
const models = rates.map(({ model }, index) => ({ id: model, manufacturer: index >= 43 ? "alibaba" : "openai" }));

function renderPrices() {
  const adminApi = vi.fn(async (path: string) => path.endsWith("/catalog") ? { models } : { rates });
  render(<ModelPriceTable adminApi={adminApi} />);
  return { adminApi, user: userEvent.setup() };
}

const rows = () => document.querySelectorAll(".modelPriceRow");
const expandAll = () => screen.getByRole("button", { name: "展开全部", expanded: false });
const group = (name: string) => within(screen.getByRole("group", { name }));

describe("只读模型价目", () => {
  it("默认显示前 20 个，点击一次展开全部并保留顺序，收起后恢复前 20 个", async () => {
    const { adminApi, user } = renderPrices();
    await screen.findByText("model-1");
    expect(screen.getByRole("status")).toHaveTextContent("已显示 20 / 45 个模型");
    expect(adminApi).toHaveBeenCalledWith(expect.stringMatching(/billing\/rates\?month=\d{4}-\d{2}&order=recent$/));
    expect(rows()).toHaveLength(20);
    expect(rows()[0]).toHaveTextContent("model-1");
    expect(rows()[19]).toHaveTextContent("model-20");
    expect(screen.getByText("还有 25 个模型未显示")).toBeInTheDocument();
    fireEvent.scroll(window);
    expect(screen.queryByText("model-21")).not.toBeInTheDocument();
    await user.click(expandAll());
    expect(rows()).toHaveLength(45);
    expect(rows()[44]).toHaveTextContent("model-45");
    expect(screen.getByRole("status")).toHaveTextContent("已显示 45 / 45 个模型");
    expect(screen.queryByRole("button", { name: "展开全部" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "收起至前 20 个", expanded: true }));
    expect(rows()).toHaveLength(20);
    expect(expandAll()).toBeInTheDocument();
    expect(adminApi).toHaveBeenCalledTimes(2);
  });

  it("搜索未展开的别名，支持在完整结果上组合筛选，筛选变化重新显示前 20 个", async () => {
    const { user } = renderPrices();
    await screen.findByText("model-1");
    const search = screen.getByLabelText("搜索模型价格");
    await user.type(search, "最后一款");
    expect(screen.getByRole("status")).toHaveTextContent("已显示 1 / 1 个模型");
    expect(rows()[0]).toHaveTextContent("model-45");
    await user.clear(search);
    expect(rows()).toHaveLength(20);
    await user.click(expandAll());
    await user.click(group("按状态筛选").getByRole("button", { name: /已定价/ }));
    expect(screen.getByRole("status")).toHaveTextContent("已显示 20 / 23 个模型");
    expect(rows()[0]).toHaveTextContent("model-23");
    await user.click(expandAll());
    expect(rows()).toHaveLength(23);
    expect(screen.getByText("已显示全部 23 个模型")).toBeInTheDocument();
    await user.click(group("按类型筛选").getByRole("button", { name: "图片" }));
    expect(rows()).toHaveLength(3);
    await user.click(group("按厂商筛选").getByRole("button", { name: "阿里巴巴" }));
    expect(rows()).toHaveLength(2);
    await user.click(group("按状态筛选").getByRole("button", { name: /待定价/ }));
    expect(screen.getByText("没有符合当前筛选条件的模型。")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "展开全部" })).not.toBeInTheDocument();
  });

  it("下拉筛选与按钮同步，恰好 20 个结果时不显示展开栏", async () => {
    const { user } = renderPrices();
    await screen.findByText("model-1");
    await user.selectOptions(screen.getByRole("combobox", { name: "按状态筛选" }), "configured");
    await user.selectOptions(screen.getByRole("combobox", { name: "按类型筛选" }), "text");
    expect(screen.getByRole("status")).toHaveTextContent("已显示 20 / 20 个模型");
    expect(screen.queryByRole("button", { name: "展开全部" })).not.toBeInTheDocument();
    expect(group("按类型筛选").getByRole("button", { name: "文本" })).toHaveAttribute("aria-pressed", "true");
    await user.selectOptions(screen.getByRole("combobox", { name: "按厂商筛选" }), "alibaba");
    expect(rows()).toHaveLength(0);
  });

  it("账期切换时清除上一期数据，忽略迟到的响应，失败后可刷新重试", async () => {
    const { adminApi, user } = renderPrices();
    await screen.findByText("model-1");
    await user.click(expandAll());
    const month = screen.getByLabelText("模型价格账期");
    let resolveOld!: (data: { rates: ModelRate[] }) => void;
    adminApi.mockImplementationOnce(() => new Promise<{ rates: ModelRate[] }>((resolve) => { resolveOld = resolve; }));
    fireEvent.change(month, { target: { value: "2024-01" } });
    expect(rows()).toHaveLength(0);
    expect(screen.getByRole("button", { name: "刷新价格" })).toBeDisabled();
    fireEvent.change(month, { target: { value: "2024-02" } });
    await screen.findByText("model-1");
    await act(async () => resolveOld({ rates: [] }));
    expect(rows()).toHaveLength(20);
    adminApi.mockRejectedValueOnce(new Error("加载出错"));
    await user.click(screen.getByRole("button", { name: "刷新价格" }));
    expect(await screen.findByText("加载出错")).toBeInTheDocument();
    expect(rows()).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: "刷新价格" }));
    await screen.findByText("model-1");
    expect(screen.getByRole("status")).toHaveTextContent("已显示 20 / 45 个模型");
  });
});
