import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import type { AdminApi } from "../app/admin-api";
import KeyRiskCenter from "../app/key-risk-center";
import ApiCallLogsPanel from "../app/api-call-logs-panel";

const base = "/api/internal/key-risks";
const summary = {
  pending: 1, high: 1, lastScanAt: 1755000000, scannedKeys: 16, scannedSubjects: 9,
  intervalSeconds: 300, degraded: false, webhook: false, queued: 0,
  failedDeliveries: 0, catchingUp: false, logGaps: 0,
  checksLastDay: { scheduled: 172, manual: 5, failures: 2, lastFailureAt: 1754999500 },
  history: [{ checkedAt: 1755000000, mode: "scheduled", success: true, scannedKeys: 16, opened: 0, logGaps: 0 }],
};
const incident = {
  id: 27, rule: "network_spread", severity: "high", subject: "customer:C-1100",
  projectName: "project-x", apiKeyId: "key-x", keyName: "客户生产应用", keyPrefix: "masked…", generation: 3,
  status: "open", canSuspend: true, openedAt: 1755000000, updatedAt: 1755000400,
  delivery: "off", attempts: 0, evidence: {
    networks: 7, minNetworks: 5, calls: 24, minCalls: 12, examples: ["192.0.2.0/24", "2001:db8:1::/48"],
    windowMinutes: 10, windowStart: 1754999900, requestId: "req_example", occurredAt: "2026-09-10 10:00:04",
    route: "/v1/chat/completions", model: "glm-5.2",
  },
};

function setup(active = true, handler?: AdminApi) {
  const adminApi = vi.fn<AdminApi>(handler ?? (async (url) => {
    if (url === base + "/summary") return summary;
    if (url === base + "/scan") return { ...summary, opened: 2 };
    if (url.endsWith("/decision")) return { status: "suspended" };
    return { items: [incident], total: 1 };
  }));
  const props = { active, adminApi, refreshing: false, onOpen: vi.fn(), onLogs: vi.fn(), onAccess: vi.fn(), onCredit: vi.fn(),
    onChanged: vi.fn().mockResolvedValue(undefined) };
  const view = render(<KeyRiskCenter {...props} />);
  return { ...props, ...view, user: userEvent.setup() };
}

describe("密钥使用监测", () => {
  it("展示异常 IP 地区、成功和被拒次数，核对来源网段并筛选", async () => {
    const { user, onLogs, adminApi } = setup(true, async (url) => url.endsWith("/summary") ? {
      ...summary, geography: { version: "2026-12", normalCountries: ["CN", "SG"], total: 37, identified: 31, failures: 0 },
      similarity: { minutes: 5, minSamples: 12, minPercent: 88, failures: 0, evictions: 0 },
    } : {
      items: [{ ...incident, rule: "unexpected_country", evidence: {
        ...incident.evidence, windowMinutes: 0, examples: undefined, geoVersion: "2026-12",
        country: "US", network: "8.8.8.0/24", calls: 5, successfulCalls: 3, denials: 1, statusCode: 403,
      } }], total: 1,
    });
    expect(await screen.findByText(/美国（US） · 8.8.8.0/)).toBeVisible();
    expect(screen.getByRole("link", { name: "IP Geolocation by DB-IP" })).toHaveAttribute("href", "https://db-ip.com/");
    await user.click(screen.getByRole("button", { name: "巡检记录" }));
    expect(screen.getByText(/正常出口地区/)).toHaveTextContent("中国大陆（CN）、新加坡（SG）");
    expect(screen.getByText(/共检查 37 条请求/)).toHaveTextContent("已识别其中 31 条的出口地区");
    expect(screen.getByText(/向量仅在本机内存/)).toHaveTextContent("5 分钟内达到 12 次、相似度至少 88%");
    await user.selectOptions(screen.getByLabelText("告警类型"), "unexpected_country");
    await user.click(await screen.findByRole("button", { name: /查看告警 #27，异常 IP 地区/ }));
    expect(adminApi.mock.calls.some(([url]) => url.includes("rule=unexpected_country"))).toBe(true);
    expect(screen.getByText(/访问被拒 1 次/)).toHaveTextContent("成功 3 次，访问被拒 1 次，其他 1 次。最近一次返回 HTTP 403");
    expect(screen.getByText(/本规则仅提醒管理员/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "查看命中请求" }));
    expect(onLogs.mock.calls[0][0].incident.requestId).toBe("req_example");
  });

  it("按实际窗口展示相似请求，按贡献 Key 钻取，不把提醒当作训练结论", async () => {
    const { user, onLogs } = setup(true, async (url) => url.endsWith("/summary") ? summary : {
      items: [{ ...incident, rule: "similar_requests", evidence: {
        ...incident.evidence, windowMinutes: 3, examples: undefined, kind: "video", samples: 20, minSamples: 20,
        compared: 24, minPercent: 85, meanPercent: 93.4, keyCount: 2,
        contributors: [{ keyId: "other", prefix: "other…", generation: 1, samples: 8 }],
      } }], total: 1,
    });
    await user.selectOptions(screen.getByLabelText("告警类型"), "similar_requests");
    const row = await screen.findByRole("button", { name: /查看告警 #27，短时相似请求/ });
    expect(row).toHaveTextContent("3 分钟");
    expect(row).toHaveTextContent("20 次相似视频请求");
    expect(row).toHaveTextContent("平均相似度 93.4%");
    await user.click(row);
    expect(screen.getByText(/比对了 24 次视频请求/)).toHaveTextContent("相似度至少 85%");
    expect(screen.getByText(/不能认定客户在蒸馏/)).toBeVisible();
    expect(screen.getByText(/排除失败请求/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: /other…/ }));
    expect(onLogs.mock.calls[0][0].apiKeyId).toBe("other");
  });

  it("地区库不可用、相似度漏检或缓存不足时明确提示", async () => {
    setup(true, async (url) => url.endsWith("/summary") ? {
      ...summary, degraded: true, geography: { version: null, normalCountries: ["CN"] },
      similarity: { minutes: 10, minSamples: 20, minPercent: 85, failures: 2, evictions: 8 },
    } : { items: [], total: 0 });
    expect(await screen.findByText(/地区库不可用/)).toBeVisible();
    expect(screen.getByText(/2 次相似度检测异常/)).toBeVisible();
    expect(screen.getByText(/提前移除 8 条记录/)).toBeVisible();
  });

  it("地区库能读取但没有识别出公网出口时提示核对网关", async () => {
    setup(true, async (url) => url.endsWith("/summary") ? {
      ...summary, degraded: true,
      geography: { version: "2026-12", normalCountries: ["CN"], total: 18, identified: 0, failures: 1 },
    } : { items: [], total: 0 });
    expect(await screen.findByText(/尚未识别出公网出口地区/)).toHaveTextContent("请核对网关转发的 IP");
    expect(screen.getByText(/1 次 IP 地区查询异常/)).toBeVisible();
  });

  it("视频来源限流显示复核恢复范围", async () => {
    const { user } = setup(true, async (url) => url.endsWith("/summary") ? summary : {
      items: [{ ...incident, rule: "video_source", subject: "video:av_demo", limitedAt: 1755000400,
        evidence: { ...incident.evidence, windowMinutes: 0 } }], total: 1,
    });
    await user.click(await screen.findByRole("button", { name: /查看告警 #27，视频来源异常/ }));
    expect(screen.getByRole("alert")).toHaveTextContent("暂停该来源的视频提交");
    expect(screen.getByRole("alert")).toHaveTextContent("复核关闭全部相关限流告警后恢复");
  });

  it("企业授信告警显示金额，直接进入对应账户并保留查询入口", async () => {
    const { user, onCredit } = setup(true, async (url) => url.endsWith("/summary") ? summary : {
      items: [{ ...incident, rule: "credit_blocked", subject: "credit:短片制作", evidence: {
        ...incident.evidence, accountId: "ec_demo", amountYuan: "5010.5", thresholdYuan: "5000",
        windowMinutes: 0, reason: "limit",
      } }], total: 1,
    });
    await user.click(await screen.findByRole("button", { name: /查看告警 #27/ }));
    expect(screen.getByText(/拟占用.*授信上限/)).toHaveTextContent("¥5,010.5");
    expect(screen.getByText(/既有任务仍可查询和取消/)).toBeVisible();
    expect(screen.queryByText("req_example")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "查看授信明细" }));
    expect(onCredit).toHaveBeenCalledWith("ec_demo");
    await user.click(screen.getByRole("button", { name: "已核实处理" }));
    expect(screen.getByText(/关闭告警不会释放授信/)).toBeVisible();
    expect(screen.getByRole("option", { name: "已核对客户回款" })).toBeInTheDocument();
  });

  it("在其他业务页面仅刷新摘要，使用被动轮询并显示快捷入口", async () => {
    const { user, adminApi, onOpen } = setup(false);
    await user.click(await screen.findByRole("button", { name: "查看风险告警" }));
    expect(onOpen).toHaveBeenCalledOnce();
    expect(adminApi).toHaveBeenCalledTimes(1);
    expect(adminApi.mock.calls[0][0]).toBe(base + "/summary");
    expect(adminApi.mock.calls[0][1]?.headers).toEqual({ "X-Console-Poll": "1" });
    expect(screen.queryByText("客户生产应用")).not.toBeInTheDocument();
  });

  it("从命中依据跳到指定请求，即使 Key 已移出目录也能读取历史日志并返回", async () => {
    const { user, onLogs, onAccess, unmount } = setup();
    await user.click(await screen.findByRole("button", { name: /查看告警 #27/ }));
    expect(screen.getByText("192.0.2.0/24")).toBeVisible();
    expect(screen.getByText("客户 C-1100", { selector: "dd" })).toBeVisible();
    await user.click(screen.getByRole("button", { name: "白名单与轮换" }));
    expect(onAccess).toHaveBeenCalledWith("key-x");
    await user.click(screen.getByRole("button", { name: "查看命中请求" }));
    const scope = onLogs.mock.calls[0][0];
    expect(scope).toMatchObject({ apiKeyId: "key-x", projectName: "project-x", incident: { id: 27, requestId: "req_example" } });
    unmount();
    const api = vi.fn<AdminApi>().mockResolvedValue({ items: [], total: 0 });
    const back = vi.fn();
    render(<ApiCallLogsPanel projects={[]} apiKeys={[]} adminApi={api} initialScope={scope} onReturn={back} />);
    await screen.findByText("没有符合条件的调用日志");
    expect(api.mock.calls[0][0]).toContain("apiKeyId=key-x");
    expect(api.mock.calls[0][0]).toContain("search=req_example");
    await user.click(screen.getByRole("button", { name: "返回告警 #27" }));
    expect(back).toHaveBeenCalledOnce();
  });

  it("展开后保留正在核查的证据，手动排查可清理其他管理员已处理的告警", async () => {
    let closed = false;
    const { user, adminApi } = setup(true, async (url) => {
      if (url.endsWith("/summary")) return summary;
      if (url.endsWith("/scan")) { closed = true; return { ...summary, opened: 0 }; }
      return closed ? { items: [], total: 0 } : { items: [incident], total: 1 };
    });
    await user.click(await screen.findByRole("button", { name: /查看告警 #27/ }));
    await user.click(screen.getByRole("button", { name: "巡检记录" }));
    expect(screen.getByText(/列表暂停自动刷新/)).toBeVisible();
    expect(adminApi.mock.calls.filter(([url]) => url.startsWith(base + "?"))).toHaveLength(1);
    await user.click(screen.getByRole("button", { name: "立即排查" }));
    expect(await screen.findByText("没有待核查的告警")).toBeVisible();
    expect(screen.queryByRole("button", { name: "停用此 Key" })).not.toBeInTheDocument();
  });

  it("手动排查和停用需要明确操作，标识包含密钥版本，成功后刷新凭证", async () => {
    const { user, adminApi, onChanged } = setup();
    await user.click(await screen.findByRole("button", { name: "巡检记录" }));
    expect(screen.getByText("自动巡检 · 完成")).toBeVisible();
    expect(screen.getByText(/近 24 小时完成 172 次自动巡检、5 次手动排查，记录 2 次故障/)).toBeVisible();
    expect(screen.getByText(/最近一次故障/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "收起巡检记录" }));
    await user.click(screen.getByRole("button", { name: "立即排查" }));
    expect(await screen.findByText(/新增 2 条告警/)).toBeVisible();
    await user.click(await screen.findByRole("button", { name: /查看告警 #27/ }));
    await user.click(screen.getByRole("button", { name: "停用此 Key" }));
    const form = within(screen.getByRole("dialog", { name: "停用此 Key" }));
    const submit = form.getByRole("button", { name: "确认停用此 Key" });
    expect(submit).toBeDisabled();
    await user.selectOptions(form.getByLabelText("复核原因（可选）"), "possible_leak");
    expect(form.queryByRole("option", { name: "已授权的批量任务" })).not.toBeInTheDocument();
    await user.type(form.getByLabelText("当前管理员密码"), "temporary-test");
    await user.click(submit);
    const writes = adminApi.mock.calls.filter(([url]) => url.endsWith("/decision"));
    expect(writes).toHaveLength(1);
    expect(writes[0][0]).toBe(base + "/27/decision");
    expect(writes[0][1]?.method).toBe("POST");
    expect(JSON.parse(String(writes[0][1]?.body))).toEqual({
      apiKeyId: "key-x", generation: 3, action: "suspend", reason: "possible_leak", currentPassword: "temporary-test",
    });
    expect(onChanged).toHaveBeenCalledOnce();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(JSON.stringify(localStorage) + JSON.stringify(sessionStorage)).not.toContain("temporary-test");
  });

  it("停用冲突不重放，清空验证字段", async () => {
    const { user, adminApi, onChanged } = setup(true, async (url) => {
      if (url.endsWith("/decision")) throw new Error("此 Key 已轮换");
      return url.endsWith("/summary") ? summary : { items: [incident], total: 1 };
    });
    await user.click(await screen.findByRole("button", { name: /查看告警 #27/ }));
    await user.click(screen.getByRole("button", { name: "停用此 Key" }));
    await user.type(screen.getByLabelText("当前管理员密码"), "temp");
    await user.click(screen.getByRole("button", { name: "确认停用此 Key" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("已轮换");
    expect(screen.getByLabelText("当前管理员密码")).toHaveValue("");
    expect(adminApi.mock.calls.filter(([url]) => url.endsWith("/decision"))).toHaveLength(1);
    expect(onChanged).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "取消" }));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("通知失败、已变更的凭证和跨 Key 归属都能区分", async () => {
    const { user, onLogs } = setup(true, async (url) => url.endsWith("/summary")
      ? { ...summary, webhook: true, degraded: true, failedDeliveries: 1, logGaps: 1, lagSeconds: 187 }
      : { items: [{ ...incident, delivery: "failed", canSuspend: false, rule: "sustained_generation", evidence: {
        ...incident.evidence, windowMinutes: 1440, textCalls: 412, samples: 391, sampleTokens: 612000,
        minSamples: 300, minTokens: 300000, hours: 8, minHours: 6, keyCount: 2, unmeasured: 3, maxInput: 1024, minPercent: 80,
        contributors: [{ keyId: "other", prefix: "part…", generation: 1, samples: 222 }],
      } }], total: 1 });
    await user.click(await screen.findByRole("button", { name: /1 条通知失败/ }));
    await user.click(await screen.findByRole("button", { name: /查看告警/ }));
    expect(screen.queryByRole("button", { name: "停用此 Key" })).not.toBeInTheDocument();
    expect(screen.getByText(/有 1 条日志写入失败/)).toBeVisible();
    expect(screen.getByText(/最早的待处理日志已等待 187 秒/)).toBeVisible();
    expect(screen.getByRole("button", { name: "重试通知" })).toBeVisible();
    expect(screen.getByText(/占 94.9%/)).toBeVisible();
    expect(screen.getByText(/其中 3 次用量不完整/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: /part…/ }));
    expect(onLogs.mock.calls[0][0].apiKeyId).toBe("other");
  });

  it("处理加载失败、空列表和筛选变化", async () => {
    let offline = true;
    const { user, adminApi } = setup(true, async (url) => {
      if (offline) throw new Error("服务暂不可用");
      if (url.endsWith("/summary")) return summary;
      return { items: [], total: 0 };
    });
    expect(await screen.findByRole("alert")).toHaveTextContent("服务暂不可用");
    offline = false;
    await user.click(screen.getByRole("button", { name: "重试" }));
    await screen.findByText("没有待核查的告警");
    await user.selectOptions(screen.getByLabelText("告警类型"), "bulk_generation");
    await user.type(screen.getByLabelText("搜索告警"), "X1");
    await screen.findByText("没有符合条件的告警");
    expect(adminApi.mock.calls.at(-1)?.[0]).toContain("rule=bulk_generation&search=X1");
    await user.click(screen.getByRole("button", { name: "清除筛选" }));
    await screen.findByText("没有待核查的告警");
    await user.type(screen.getByLabelText("搜索告警"), "#27");
    await screen.findByText("没有符合条件的告警");
    expect(adminApi.mock.calls.at(-1)?.[0]).toContain("search=27");
  });
});
