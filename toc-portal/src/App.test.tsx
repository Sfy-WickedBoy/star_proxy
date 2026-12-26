import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "./App";
import { AuthPanel } from "./auth-page";
import { wechatDestination } from "./wechat-session";
import { clearCustomerSessionState } from "./api";
import type { CustomerApiKey, TocModel } from "./api";
import type { UsageStatistics } from "./usage-charts";
import doubaoIcon from "./assets/model-icons/doubao.svg?url";
import zhipuIcon from "./assets/model-icons/zhipu.svg?url";
import portalStyles from "./styles.css?inline";

const account = { id: "account-current", email: "customer@example.test" };
const csrfToken = "csrf-test-token";
const syntheticSecret = `vap_live_${"x".repeat(32)}`;

async function pasteInto(user: ReturnType<typeof userEvent.setup>, field: HTMLElement, value: string) {
  await user.click(field);
  await user.paste(value);
}

const sampleModels: TocModel[] = [
  {
    id: "text-example",
    displayName: "示例文本模型",
    manufacturer: "示例供应商",
    modality: "text",
    capabilities: { chat: true, responses: false, stream: true },
    prices: [{ metric: "input_tokens", dimension: null, unitSize: 1000, unit: "Token", listPriceYuan: "0.3", effectivePriceYuan: "0.2" }],
  },
  {
    id: "image-example",
    displayName: "示例图像模型",
    manufacturer: "示例供应商",
    modality: "image",
    capabilities: { generations: true, imageInput: true, maxInputImages: 2, maxInputImageBytes: 2097152, maxN: 3 },
    prices: [{ metric: "image", dimension: null, unitSize: 1, unit: "张", listPriceYuan: "0.8", effectivePriceYuan: "0.6" }],
  },
];

type ApiOptions = {
  sessionStatus?: number;
  registrationStatus?: number;
  modelStatus?: number;
  keyStatus?: number;
  models?: typeof sampleModels;
  wallet?: unknown;
  usage?: unknown[];
  statistics?: UsageStatistics;
  keys?: CustomerApiKey[];
  accountOnly?: boolean;
};

let apiHandler: (url: string, init?: RequestInit) => Promise<Response>;
const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => apiHandler(String(input), init));
const clipboardWrite = vi.fn().mockResolvedValue(undefined);

function jsonResponse(payload: unknown, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function configureApi(options: ApiOptions = {}) {
  const models = options.models ?? sampleModels;
  apiHandler = async (url, init) => {
    const path = new URL(url, window.location.origin).pathname;
    if (path === "/api/public/models") return jsonResponse({ month: "2026-12", data: models });
    if (path === "/api/customer/auth/methods") return jsonResponse({ email: true, phone: true });
    if (path === "/api/customer/security/events") return jsonResponse({ events: [], hasMore: false });
    if (path === "/api/customer/auth/session") {
      return jsonResponse(options.sessionStatus === 401
        ? { error: { code: "customer_session_required", message: "未登录" } }
        : { authenticated: true, account, csrfToken }, options.sessionStatus ?? 200);
    }
    if (path === "/api/customer/auth/login") {
      return jsonResponse({ authenticated: true, account, csrfToken });
    }
    if (path === "/api/customer/auth/register") {
      return options.registrationStatus === 503
        ? jsonResponse({ error: { code: "toc_workbench_unavailable", message: "ToC 工作台暂不可用" } }, 503)
        : jsonResponse({ message: "如果该邮箱可以注册，验证码将发送至该邮箱。请检查收件箱和垃圾邮件。", resendAfterSeconds: 60 }, 202);
    }
    if (path === "/api/customer/auth/resend-verification") return jsonResponse({ message: "如果该邮箱需要验证且未超过发送频率限制，新验证码将发送至该邮箱。请检查收件箱和垃圾邮件。", resendAfterSeconds: 60 }, 202);
    if (path === "/api/customer/auth/verify-email") {
      return jsonResponse({ authenticated: true, account, csrfToken });
    }
    if (path === "/api/customer/auth/verify-email-code") return jsonResponse({ authenticated: true, account, csrfToken });
    if (path === "/api/customer/auth/password-reset/request") {
      return jsonResponse({ message: "如果该邮箱对应有效账户，密码重置邮件将发送至该邮箱" }, 202);
    }
    if (path === "/api/customer/auth/password-reset/complete") {
      return jsonResponse({ message: "密码已重置，请使用新密码登录" });
    }
    if (path === "/api/customer/auth/logout") return jsonResponse({ message: "已退出工作台" });
    if (path === "/api/customer/wallet") {
      return jsonResponse(options.wallet ?? {
        wallet: { availableMicros: "0", availableYuan: "0.00", reservedMicros: "0", reservedYuan: "0.00" },
        ledger: [],
        reservations: [],
      });
    }
    if (path === "/api/customer/models") {
      return jsonResponse(options.modelStatus && options.modelStatus !== 200
        ? { error: { code: "catalog_unavailable", message: "模型目录暂不可用" } }
        : { month: "2026-12", currency: "CNY", data: models, accountOnly: options.accountOnly }, options.modelStatus ?? 200);
    }
    if (path === "/api/customer/keys" && init?.method === "POST") {
      return jsonResponse({
        apiKey: { id: "key-new", name: "测试 Key", keyPrefix: "vap_live_example…", status: "active", createdAt: "2026-12-01T00:00:00Z", lastUsedAt: null },
        secret: syntheticSecret,
      }, 201);
    }
    if (path.startsWith("/api/customer/keys/") && init?.method === "PUT") {
      return jsonResponse({ disabled: true });
    }
    if (path === "/api/customer/keys") {
      return jsonResponse({ apiKeys: options.keys ?? [] }, options.keyStatus ?? 200);
    }
    if (path === "/api/customer/usage") return jsonResponse({ usage: options.usage ?? [], limit: 100, statistics: options.statistics ?? null });
    return jsonResponse({ error: { code: "not_found", message: "未配置的测试接口" } }, 404);
  };
}

async function openWorkspace(options?: ApiOptions) {
  window.history.replaceState({}, "", "/workspace/app/");
  configureApi(options);
  render(<App />);
  await screen.findByRole("heading", { name: "模型广场" });
}

beforeEach(() => {
  clearCustomerSessionState();
  window.history.replaceState({}, "", "/workspace/app/");
  window.localStorage.clear();
  window.sessionStorage.clear();
  fetchMock.mockClear();
  clipboardWrite.mockClear();
  Object.defineProperty(navigator, "clipboard", {
    configurable: true,
    value: { writeText: clipboardWrite },
  });
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.useRealTimers();
  cleanup();
  vi.unstubAllGlobals();
});

describe("ToC 工作台", () => {
  it("从 MCP 授权链接登录后仍显示原申请，登录动作本身不授予权限", async () => {
    const user = userEvent.setup();
    const id = "ab".repeat(16);
    const path = "/workspace/app/?view=mcp&request=" + id;
    window.history.replaceState({}, "", path);
    configureApi({ sessionStatus: 401 });
    const normal = apiHandler;
    apiHandler = async (url, init) => {
      if (url.endsWith("/mcp/connections")) return jsonResponse({
        keys: [{ id: "personal", name: "联调", bill: true }], connections: [], oauth: true,
      });
      if (url.endsWith("/mcp/consents/" + id)) return jsonResponse({
        client: "示例应用", redirect: "https://client.example.test/return", scopes: ["catalog"],
      });
      return normal(url, init);
    };
    render(<App />);
    await screen.findByRole("heading", { name: "登录工作台" });
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes("/mcp/"))).toBe(false);
    await pasteInto(user, await screen.findByLabelText("邮箱地址"), account.email);
    await pasteInto(user, screen.getByLabelText("密码"), crypto.randomUUID());
    await user.click(screen.getByRole("button", { name: "登录工作台" }));
    expect(await screen.findByText("client.example.test")).toBeVisible();
    expect(window.location.pathname + window.location.search).toBe(path);
    expect(screen.getByRole("heading", { name: "确认应用授权" })).toBeVisible();
    expect(screen.getByRole("button", { name: "同意并返回应用" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "拒绝" })).toBeEnabled();
    const requests = fetchMock.mock.calls.filter(([url]) => String(url).includes("/mcp/"));
    expect(requests).toHaveLength(2);
    expect(requests.every(([, init]) => init?.method === "GET")).toBe(true);
  });

  it("仅账户模式的详情使用公开价并保留工作台返回路径", async () => {
    const user = userEvent.setup();
    configureApi({ accountOnly: true });
    render(<App />);
    await user.click(await screen.findByRole("link", { name: "示例文本模型 模型详情" }));
    expect(await screen.findByRole("heading", { name: "公开标价" })).toBeInTheDocument();
    expect(screen.getByText(/当前仅开放目录浏览/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "管理 API Key" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "查看用量" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: "返回模型目录" }));
    expect(window.location.pathname).toBe("/workspace/app/");
  });

  it("个人账号可以浏览公开目录，未开放模型调用时不显示创建表单", async () => {
    const user = userEvent.setup();
    configureApi({ accountOnly: true });
    render(<App />);
    expect(await screen.findByText(/个人 API Key 创建与模型调用暂未开放/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "API Keys" }));
    expect(await screen.findByText(/个人 API Key 暂未开放创建/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /新建 API Key/ })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: /查看 API 文档/ })).toHaveAttribute("href", "/workspace/docs/");
  });

  it("公开首页和文档可直接打开且不请求账户会话，模型详情深链仍要求工作台会话", async () => {
    const user = userEvent.setup();
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText: clipboardWrite },
    });
    configureApi();
    window.history.replaceState({}, "", "/");
    const home = render(<App />);
    expect(await screen.findByRole("heading", { level: 1, name: "星辰模型开放平台" })).toBeInTheDocument();
    expect(screen.getByText(/用一套 API 接入文本、图片和音频模型/)).toBeInTheDocument();
    const wordmarks = screen.getAllByRole("link", { name: "星辰模型开放平台 Star Proxy 首页" });
    expect(wordmarks).toHaveLength(2);
    for (const wordmark of wordmarks) {
      expect(wordmark).toHaveAttribute("href", "/");
      expect(wordmark).toHaveTextContent("星辰模型开放平台 Star Proxy");
    }
    const homeBrand = home.container.querySelector(".publicNav .platformBrand");
    expect(homeBrand).toHaveTextContent(/星辰模型开放平台\s*Star Proxy/);
    expect(homeBrand?.querySelector("svg")).toHaveAttribute("fill", "#155eef");
    const nav = within(screen.getByRole("navigation", { name: "主导航" }));
    expect(nav.getByRole("link", { name: "登录" })).toHaveAttribute("href", "/workspace/app/");
    expect(nav.getByRole("link", { name: "模型广场" })).toHaveAttribute("href", "/workspace/models/");
    expect(nav.getAllByRole("link").map(link => link.textContent)).toEqual(["模型广场", "创作空间", "接入文档", "登录"]);
    expect(screen.getByRole("link", { name: "使用创作工具" })).toHaveAttribute("href", "/workspace/studio/");
    await user.click(screen.getByText("如何进入创作空间？"));
    expect(screen.getByRole("link", { name: "进入创作空间" })).toHaveAttribute("href", "/workspace/studio/");
    expect(screen.getByRole("link", { name: /创建 API Key/ })).toHaveAttribute("href", "/workspace/app/?view=keys");
    expect(screen.getByRole("link", { name: /核对用量/ })).toHaveAttribute("href", "/workspace/app/?view=usage");
    expect(screen.getByRole("link", { name: "阅读 API 文档" })).toHaveAttribute("href", "/workspace/docs/");
    expect(fetchMock).not.toHaveBeenCalled();
    home.unmount();

    window.history.replaceState({}, "", "/workspace/docs/");
    const docs = render(<App />);
    expect(await screen.findByRole("heading", { name: "用业务 Key 调用开放模型" })).toBeInTheDocument();
    expect(screen.getByTitle("完整 API 接口文档")).toHaveAttribute("src", "/docs/client-api.html");
    expect(screen.getByRole("link", { name: "企业接入指南" })).toHaveAttribute("href", "/workspace/guide/");
    expect(screen.queryByRole("heading", { name: "企业接入与操作手册" })).toBeNull();
    expect(screen.getByRole("link", { name: "素材管理" })).toHaveAttribute("href", "/docs/client-api.html#assets");
    expect(screen.queryByRole("link", { name: "视频生成" })).toBeNull();
    expect(docs.container.querySelector(".publicNav .platformBrand")).toEqual(homeBrand);
    expect(screen.getAllByText(/YOUR_API_KEY/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/MODEL_ID/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/api\.richbest\.cn|api\.weelinking\.com/)).not.toBeInTheDocument();
    await user.click(screen.getAllByRole("button", { name: "复制示例" })[0]);
    await waitFor(() => expect(clipboardWrite).toHaveBeenCalledWith(expect.stringContaining("<YOUR_API_KEY>")));
    expect(clipboardWrite).not.toHaveBeenCalledWith(expect.stringMatching(/vap_live_[A-Za-z0-9]{20,}/));
    expect(fetchMock).not.toHaveBeenCalled();
    docs.unmount();

    window.history.replaceState({}, "", "/workspace/app/");
    const workspace = render(<App />);
    expect(await screen.findByRole("heading", { name: "模型广场" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "API 文档" })).toHaveAttribute("href", "/workspace/docs/");
    expect(workspace.container.querySelector(".workspaceIdentity .platformBrand")).toEqual(homeBrand);
    workspace.unmount();

    window.history.replaceState({}, "", "/workspace/app/models/text-example");
    const detail = render(<App />);
    expect(await screen.findByRole("heading", { name: "示例文本模型" })).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([input]) => String(input).includes("/api/customer/auth/session"))).toBe(true);
    detail.unmount();

    window.history.replaceState({}, "", "/workspace/app/models/no-longer-open");
    render(<App />);
    expect(await screen.findByRole("heading", { name: "模型暂不可用" })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "返回模型目录" })[0]).toHaveAttribute("href", "/workspace/app/");
  });

  it.each([
    ["/workspace/", "查询可用模型的代码示例"],
    ["/workspace/docs/", "接入文档"],
    ["/workspace/app/models/text-example", "模型详情"],
    ["/workspace/app/?view=quickstart", "快速接入"],
  ])("%s 的%s使用文档深色代码框", async (path) => {
    configureApi();
    window.history.replaceState({}, "", path);
    const { container } = render(<><style>{portalStyles}</style><App /></>);
    await waitFor(() => expect(container.querySelector("pre code")).toBeInTheDocument());
    for (const code of container.querySelectorAll("pre code")) {
      const panel = code.closest(".codeSample");
      expect(panel).toHaveStyle("background-color: #14223a; color: #f1f6ff");
      expect(panel?.firstElementChild).toHaveStyle("background-color: #20314c");
      expect(panel?.querySelector(".codeCopy")).toBeEnabled();
    }
  });

  it("模型详情提示和动画箭头不拦截卡片链接，对比和复制仍可独立点击", async () => {
    const user = userEvent.setup();
    configureApi();
    render(<><style>{portalStyles}</style><App /></>);
    const link = await screen.findByRole("link", { name: "示例文本模型 模型详情" });
    const card = within(link.closest("article")!);
    const hint = card.getByText("模型详情");
    expect(getComputedStyle(hint).pointerEvents).toBe("none");
    expect(getComputedStyle(hint.querySelector("svg")!).pointerEvents).toBe("none");

    const compare = card.getByRole("checkbox");
    await user.click(compare);
    expect(compare).toBeChecked();
    await user.click(card.getByRole("button", { name: "复制模型 ID text-example" }));
    expect(await card.findByText("已复制")).toBeVisible();
    await user.click(link);
    expect(window.location.pathname).toBe("/workspace/app/models/text-example");
  });

  it("模型详情直接打开并保留目录搜索和类型筛选的返回路径", async () => {
    configureApi();
    window.history.replaceState({}, "", "/workspace/app/?q=示例&modality=text");
    const catalog = render(<App />);
    const modelLink = await screen.findByRole("link", { name: "示例文本模型 模型详情" });
    expect(modelLink).toHaveAttribute("href", "/workspace/app/models/text-example?q=%E7%A4%BA%E4%BE%8B&modality=text");
    catalog.unmount();

    window.history.replaceState({}, "", "/workspace/app/models/text-example?q=%E7%A4%BA%E4%BE%8B&modality=text");
    const textDetail = render(<App />);
    expect(await screen.findByRole("heading", { name: "示例文本模型" })).toBeInTheDocument();
    expect(screen.getByText("¥0.2")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "返回模型目录" })).toHaveAttribute("href", "/workspace/app/?q=%E7%A4%BA%E4%BE%8B&modality=text");
    textDetail.unmount();

    window.history.replaceState({}, "", "/workspace/app/models/image-example");
    render(<App />);
    expect(await screen.findByRole("heading", { name: "示例图像模型" })).toBeInTheDocument();
    expect(screen.getAllByText(/单次最多生成 3 张/).length).toBeGreaterThan(0);
  });

  it("从筛选结果打开模型详情再返回会保留条件，且不会重新请求目录和会话", async () => {
    const user = userEvent.setup();
    await openWorkspace();
    await user.click(await screen.findByRole("button", { name: "图像" }));
    await user.type(screen.getByRole("textbox", { name: "搜索模型" }), "image");
    await user.click(screen.getByRole("link", { name: "示例图像模型 模型详情" }));
    expect(window.location.pathname).toBe("/workspace/app/models/image-example");
    expect(screen.getByText("¥0.6")).toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: "返回模型目录" }));
    expect(await screen.findByRole("textbox", { name: "搜索模型" })).toHaveValue("image");
    expect(screen.getByRole("button", { name: "图像" })).toHaveAttribute("aria-pressed", "true");
    expect(window.location.pathname).toBe("/workspace/app/");
    expect(window.location.search).toBe("?q=image&modality=image");
    for (const path of ["/api/customer/auth/session", "/api/customer/models"]) {
      expect(fetchMock.mock.calls.filter(([input]) => input === path)).toHaveLength(1);
    }
  });

  it("移动菜单支持 Escape 收起和切换后聚焦内容", async () => {
    const user = userEvent.setup();
    await openWorkspace();
    expect(screen.getByRole("link", { name: "创作空间" })).toHaveAttribute("href", "/workspace/studio/");
    const toggle = screen.getByRole("button", { name: "打开导航" });
    await user.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    await user.keyboard("{Escape}");
    expect(toggle).toHaveFocus();
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    await user.click(toggle);
    await user.click(screen.getByRole("button", { name: "快速接入" }));
    expect(toggle).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByRole("main")).toHaveFocus();
  });

  it("默认进入模型广场，按当前目录搜索和筛选并展示实时价目", async () => {
    const user = userEvent.setup();
    await openWorkspace();

    expect(await screen.findByText("全部 2")).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { name: "示例文本模型" }).length).toBeGreaterThan(0);
    expect(screen.getByRole("link", { name: "示例文本模型 模型详情" })).toHaveAttribute("href", "/workspace/app/models/text-example");

    await user.click(screen.getByRole("button", { name: "图像" }));
    expect(screen.getByRole("link", { name: "示例图像模型 模型详情" })).toHaveAttribute("href", "/workspace/app/models/image-example?modality=image");
    expect(screen.queryByRole("heading", { name: "示例文本模型" })).not.toBeInTheDocument();
    expect(screen.getAllByRole("heading", { name: "示例图像模型" }).length).toBeGreaterThan(0);
    await user.clear(screen.getByRole("textbox", { name: "搜索模型" }));
    await user.type(screen.getByRole("textbox", { name: "搜索模型" }), "不存在");
    expect(screen.getByText("没有符合条件的模型")).toBeInTheDocument();
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);
  });

  it("字节跳动和智谱的图标在模型广场和详情页保留原色", async () => {
    const user = userEvent.setup();
    configureApi({ models: [
      { ...sampleModels[0], id: "glm-5.2", displayName: "GLM 5.2", manufacturer: "zhipu" },
      { ...sampleModels[1], id: "doubao-seedream-4.0", displayName: "Seedream 4.0", manufacturer: "bytedance" },
    ] });
    const { container } = render(<><style>{portalStyles}</style><App /></>);
    function checkIcon(selector: string, asset: string) {
      const icon = container.querySelector(selector);
      expect(icon).toHaveAttribute("src", asset);
      for (let node = icon; node; node = node.parentElement) {
        expect(getComputedStyle(node).filter).not.toContain("grayscale");
      }
    }
    const detail = await screen.findByRole("link", { name: "GLM 5.2 模型详情" });
    checkIcon('[data-model="doubao-seedream-4.0"] .providerLogo', doubaoIcon);
    checkIcon('[data-model="glm-5.2"] .providerLogo', zhipuIcon);
    await user.click(detail);
    await screen.findByRole("heading", { name: "项目销售价" });
    checkIcon(".detailProviderLogo", zhipuIcon);
  });

  it("展示目录空状态和服务端错误状态", async () => {
    configureApi({ models: [] });
    const emptyWorkspace = render(<App />);
    await screen.findByRole("heading", { name: "模型广场" });
    expect(await screen.findByText("平台目录暂未收录模型")).toBeInTheDocument();
    emptyWorkspace.unmount();

    configureApi({ modelStatus: 503 });
    render(<App />);
    expect(await screen.findByRole("alert")).toHaveTextContent("模型目录暂不可用");
  });

  it("没有发布价格的模型仍会出现在平台目录", async () => {
    const unpricedModel = {
      ...sampleModels[0],
      id: "unpriced-model",
      displayName: "暂未定价模型",
      prices: [],
    };
    await openWorkspace({ models: [unpricedModel] });

    expect(await screen.findByText("价格暂未公布")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "暂未定价模型 模型详情" })).toHaveTextContent("目录");
  });

  it("游客可比较官方参考价，旧版目录的受限模型不会出现在筛选结果中", async () => {
    const user = userEvent.setup();
    const video: TocModel = {
      id: "video-preview", displayName: "样片模型", manufacturer: null, modality: "video",
      capabilities: { asyncTasks: true }, prices: [],
      specifications: { durationMin: 4, durationMax: 30, resolutions: ["480p", "1080p"],
        inputTypes: ["text", "image", "video"], draftToFinal: true, outputFormats: ["mp4", "mov"] },
      referencePrices: ["480p:no_video", "1080p:video"].map((dimension, index) => ({
        metric: "output_tokens", dimension, unit: "Token", unitSize: 1000000,
        unitPriceYuan: index ? "32.500000" : "40.000000", sourceMonth: "2026-09",
      })),
    };
    const image = { ...sampleModels[1], id: "test-image", displayName: "参考图像模型", prices: [],
      referencePrices: video.referencePrices };
    configureApi({ sessionStatus: 401, models: [video, image, sampleModels[0], { ...sampleModels[1], prices: [] }] });
    window.history.replaceState({}, "", "/workspace/models/?priced=1");
    render(<App />);
    expect(await screen.findByText("官方参考价 · 2026-09")).toBeVisible();
    expect(screen.getByText("¥32.5–40")).toBeVisible();
    expect(screen.queryByText("示例图像模型")).not.toBeInTheDocument();
    expect(screen.queryByText("样片模型")).toBeNull();
    await user.click(screen.getByLabelText("对比 参考图像模型"));
    await user.click(screen.getByLabelText("对比 示例文本模型"));
    await user.click(screen.getByRole("button", { name: /对比模型（2/ }));
    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByRole("table")).toHaveTextContent("官方参考价 · 2026-09");
    expect(dialog.getByRole("table")).toHaveTextContent("销售价");
    await user.click(dialog.getByRole("button", { name: "关闭对比" }));
    await user.click(screen.getByRole("link", { name: "参考图像模型 模型详情" }));
    expect(screen.queryByText(/contents\/generations\/tasks/)).toBeNull();
    await user.click(screen.getByRole("button", { name: "查看价格" }));
    expect(screen.getByRole("region", { name: "当前计价" })).toHaveFocus();
    expect(screen.getByRole("table")).toHaveTextContent("480p · 无视频输入");
    expect(screen.getByRole("table")).toHaveTextContent("1080p · 含视频输入");
    expect(screen.getByText(/仅供比较，不参与结算/)).toBeVisible();
    expect(screen.getByRole("button", { name: "查询可用模型" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "视频任务" })).not.toBeInTheDocument();
  });

  it("可查阅的销售价优先于参考价，零元如实显示且不能开启调用示例", async () => {
    const user = userEvent.setup();
    const item = sampleModels[0];
    await openWorkspace({ models: [{
      ...item, prices: [], catalogSalesPrices: [{ ...item.prices[0], effectivePriceYuan: "0.000000" }],
      referencePrices: [{ metric: "input_tokens", dimension: null, unit: "Token", unitSize: 1000,
        unitPriceYuan: "12", sourceMonth: "2026-10" }],
    }] });
    expect(await screen.findByText("销售价 · 仅供查阅")).toBeVisible();
    await user.click(screen.getByRole("link", { name: "示例文本模型 模型详情" }));
    expect(screen.getByRole("table")).toHaveTextContent("¥0");
    expect(screen.getByRole("table")).toHaveTextContent("标价 ¥0.3");
    expect(screen.queryByText("¥12")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Chat" })).not.toBeInTheDocument();
  });

  it("注册发送验证码，验证成功后自动登录，验证码重发有冷却反馈", async () => {
    const user = userEvent.setup();
    configureApi({ sessionStatus: 401 });
    render(<App />);
    await screen.findByRole("heading", { name: "登录工作台" });
    expect(screen.queryByRole("button", { name: "重发验证邮件" })).not.toBeInTheDocument();
    await user.click(await screen.findByRole("button", { name: "立即注册" }));
    await pasteInto(user, screen.getByLabelText("邮箱地址"), account.email);
    const password = screen.getByLabelText("密码");
    await pasteInto(user, password, account.email);
    expect(screen.getByRole("button", { name: "发送验证码" })).toBeDisabled();
    await user.clear(password);
    await pasteInto(user, password, "a-secure-test-password");
    await pasteInto(user, screen.getByLabelText("确认密码"), "a-secure-test-password");
    await user.click(screen.getByRole("button", { name: "发送验证码" }));
    expect(await screen.findByRole("heading", { name: "验证邮箱" })).toBeInTheDocument();
    expect(screen.getByText("60 秒后可重新发送")).toBeDisabled();
    expect(screen.getByText("如果该邮箱可以注册，验证码将发送至该邮箱。请检查收件箱和垃圾邮件。")).toBeInTheDocument();
    await user.type(screen.getByRole("textbox", { name: "邮箱验证码" }), "123456");
    await user.click(screen.getByRole("button", { name: "验证并登录" }));
    expect(await screen.findByRole("heading", { name: "模型广场" })).toBeInTheDocument();
    const verifyRequest = fetchMock.mock.calls.find(([input]) => String(input).includes("/api/customer/auth/verify-email-code"));
    expect(JSON.parse(String(verifyRequest?.[1]?.body))).toEqual({ email: account.email, code: "123456", password: "a-secure-test-password" });
    expect(fetchMock.mock.calls.some(([input, init]) => String(input).includes("/api/customer/auth/login") && init?.method === "POST")).toBe(false);
  });

  it("验证码冷却结束后重发会调用后端并展示结果", async () => {
    const user = userEvent.setup();
    configureApi();
    render(<AuthPanel
      view="verify"
      setView={vi.fn()}
      resetToken=""
      notice=""
      initialEmail={account.email}
      onNotice={vi.fn()}
      onResetComplete={vi.fn()}
      onLogin={vi.fn()}
    />);
    await user.click(screen.getByRole("button", { name: "重新发送验证码" }));
    expect(await screen.findByText("如果该邮箱需要验证且未超过发送频率限制，新验证码将发送至该邮箱。请检查收件箱和垃圾邮件。")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "60 秒后可重新发送" })).toBeDisabled();
    const resendRequest = fetchMock.mock.calls.find(([input]) => String(input).includes("/api/customer/auth/resend-verification"));
    expect(JSON.parse(String(resendRequest?.[1]?.body))).toEqual({ email: account.email });
    vi.useRealTimers();
  });

  it("注册要求确认密码并展示实际密码规则，服务未就绪时提示联系管理员", async () => {
    const user = userEvent.setup();
    configureApi({ sessionStatus: 401, registrationStatus: 503 });
    render(<App />);
    await screen.findByRole("heading", { name: "登录工作台" });
    await user.click(await screen.findByRole("button", { name: "立即注册" }));
    await pasteInto(user, screen.getByLabelText("邮箱地址"), account.email);
    await pasteInto(user, screen.getByLabelText("密码"), "a-secure-test-password");

    expect(screen.getByText("长度为 14 至 128 个字符")).toBeInTheDocument();
    expect(screen.getByText("不能与邮箱地址相同")).toBeInTheDocument();
    const submit = screen.getByRole("button", { name: "发送验证码" });
    expect(submit).toBeDisabled();
    await pasteInto(user, screen.getByLabelText("确认密码"), "a-different-test-password");
    expect(submit).toBeDisabled();
    expect(fetchMock.mock.calls.some(([input]) => String(input).includes("/api/customer/auth/register"))).toBe(false);

    const confirmation = screen.getByLabelText("确认密码");
    await user.clear(confirmation);
    await pasteInto(user, confirmation, "a-secure-test-password");
    expect(submit).toBeEnabled();
    await user.click(submit);
    expect(await screen.findByRole("alert")).toHaveTextContent("账户服务暂未就绪，请联系平台管理员完成工作台配置。");

    const registrationCall = fetchMock.mock.calls.find(([input]) => String(input).includes("/api/customer/auth/register"));
    expect(registrationCall).toBeDefined();
    expect(JSON.parse(String(registrationCall?.[1]?.body))).toEqual({ email: account.email, password: "a-secure-test-password" });
  });

  it("企业申请的重置链接失效后可重新申请邮件，不再提交旧令牌", async () => {
    const user = userEvent.setup();
    configureApi();
    const normal = apiHandler;
    apiHandler = async (url, init) => url.endsWith("/password-reset/complete?application=enterprise")
      ? jsonResponse({ error: { code: "invalid_password_reset_token", message: "重置链接无效或已过期" } }, 400)
      : normal(url, init);
    window.history.replaceState({}, "", "/workspace/reset-password?token=expired&application=enterprise");
    render(<App />);
    await pasteInto(user, await screen.findByLabelText("新密码"), "example-password-only");
    await pasteInto(user, screen.getByLabelText("确认新密码"), "example-password-only");
    await user.click(screen.getByRole("button", { name: "保存新密码" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("重置链接无效或已过期");
    expect(screen.queryByLabelText("新密码")).not.toBeInTheDocument();
    await pasteInto(user, screen.getByLabelText("邮箱地址"), account.email);
    await user.click(screen.getByRole("button", { name: "发送重置邮件" }));
    expect(await screen.findByText(/如果该邮箱对应有效账户/)).toBeVisible();
    const resend = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/password-reset/request?application=enterprise"));
    expect(JSON.parse(String(resend?.[1]?.body))).toEqual({ email: account.email });
  });

  it("重置链接缺少令牌时直接提示重新申请邮件", async () => {
    const user = userEvent.setup();
    configureApi();
    window.history.replaceState({}, "", "/workspace/reset-password");
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "重发密码重置邮件" }));
    expect(screen.getByLabelText("邮箱地址")).toBeVisible();
    expect(screen.queryByLabelText("新密码")).not.toBeInTheDocument();
  });

  it("验证邮件和重置密码后从 URL 移除单次令牌", async () => {
    configureApi();
    window.history.replaceState({}, "", "/workspace/verify-email?token=mail-one-time-token");
    const { unmount } = render(<App />);
    expect(await screen.findByRole("heading", { name: "模型广场" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/workspace/app/");
    expect(window.location.search).toBe("");
    unmount();

    window.history.replaceState({}, "", "/workspace/reset-password?token=reset-one-time-token");
    const user = userEvent.setup();
    render(<App />);
    await pasteInto(user, screen.getByLabelText("新密码"), "a-new-secure-test-password");
    const reset = screen.getByRole("button", { name: "保存新密码" });
    expect(reset).toBeDisabled();
    await pasteInto(user, screen.getByLabelText("确认新密码"), "a-different-secure-test-password");
    expect(reset).toBeDisabled();
    await user.clear(screen.getByLabelText("确认新密码"));
    await pasteInto(user, screen.getByLabelText("确认新密码"), "a-new-secure-test-password");
    expect(reset).toBeEnabled();
    await user.click(reset);
    expect(await screen.findByText("密码已重置，请使用新密码登录")).toBeInTheDocument();
    expect(window.location.pathname).toBe("/workspace/reset-password");
    expect(window.location.search).toBe("");
  });

  it("创建多个 Key 时只在弹窗中展示完整密钥，并在关闭后清除", async () => {
    const user = userEvent.setup();
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText: clipboardWrite },
    });
    await openWorkspace();
    await user.click(screen.getByRole("button", { name: "API Keys" }));
    await screen.findByRole("heading", { name: "API Keys" });
    expect(screen.getByRole("button", { name: "API Keys" })).toHaveAttribute("aria-current", "page");
    const createButton = screen.getByRole("button", { name: "新建 API Key" });
    expect(createButton).toBeDisabled();
    const keyName = screen.getByLabelText("Key 名称");
    await user.type(keyName, "测试 Key");
    expect(createButton).toBeEnabled();
    const form = keyName.closest("form");
    expect(form).not.toBeNull();
    await user.click(within(form!).getByRole("button", { name: "新建 API Key" }));

    expect(await screen.findByRole("dialog", { name: "保存 API Key" })).toBeInTheDocument();
    expect(screen.getByText(syntheticSecret)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "复制完整 API Key" }));
    await waitFor(() => expect(clipboardWrite).toHaveBeenCalledWith(syntheticSecret));
    const createCall = fetchMock.mock.calls.find(([input, init]) => String(input).includes("/api/customer/keys") && init?.method === "POST");
    expect(new Headers(createCall?.[1]?.headers).get("x-csrf-token")).toBe(csrfToken);
    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);

    await user.click(screen.getByRole("button", { name: "关闭密钥提示" }));
    expect(screen.queryByText(syntheticSecret)).not.toBeInTheDocument();
  });

  it("显示账户余额、保留停用 Key 的未知用量，并按条件查询历史", async () => {
    const user = userEvent.setup();
    const key: CustomerApiKey = {
      id: "key-history-current",
      name: "旧环境",
      keyPrefix: "vap_live_old…",
      status: "disabled",
      createdAt: "2026-11-01T00:00:00Z",
      lastUsedAt: null,
    };
    const usage = {
      id: "usage-unknown",
      requestId: "request-unknown",
      taskId: null,
      apiKeyId: key.id,
      apiKeyName: key.name,
      model: "image-example",
      modality: "image",
      status: "succeeded",
      usageStatus: "unknown",
      usageUnit: "images",
      usage: { generatedImages: null },
      reservationStatus: "pending_review",
      reservedYuan: "0.60",
      billedYuan: null,
      createdAt: "2026-12-01T00:00:00Z",
    };
    const wallet = {
      wallet: { availableMicros: "1250000", availableYuan: "1.25", reservedMicros: "600000", reservedYuan: "0.60" },
      ledger: [{ id: "ledger-current", entryType: "grant", amountYuan: "2.00", availableDeltaYuan: "2.00", reservedDeltaYuan: "0.00", reason: "管理员发放", createdAt: "2026-12-01T00:00:00Z" }],
      reservations: [{ id: "reservation-current", apiKeyId: key.id, apiKeyName: key.name, model: "image-example", operation: "image", reservedYuan: "0.60", actualYuan: null, status: "pending_review", createdAt: "2026-12-01T00:00:00Z", updatedAt: "2026-12-01T00:00:00Z", settledAt: null }],
    };
    const empty = { requests: 0, calls: 0, failed: 0, tokens: null, images: null, videoSeconds: null, audioSeconds: null, characters: null };
    const point = { ...empty, requests: 1, calls: 1 };
    await openWorkspace({ keys: [key], wallet, usage: [usage], statistics: {
      startDate: "2026-12-01", endDate: "2026-12-01", intervalHours: 1,
      series: [point, ...Array(23).fill(empty)], models: [{ model: usage.model, ...point }],
    } });
    await user.click(screen.getByRole("button", { name: "额度与用量" }));

    expect((await screen.findAllByText(/管理员发放/)).length).toBeGreaterThan(0);
    expect(screen.getAllByText("¥1.25").length).toBeGreaterThan(0);
    const usageRow = screen.getByText("已停用 Key").closest(".usageEntry");
    expect(usageRow).not.toBeNull();
    expect(usageRow).toHaveTextContent("已停用 Key");
    expect(usageRow).toHaveTextContent("真实用量未知");
    expect(usageRow).toHaveTextContent("待核对");
    expect(screen.getByRole("region", { name: "用量趋势" })).toHaveTextContent("1 次");
    expect(screen.getByRole("region", { name: "按模型汇总" })).not.toHaveTextContent("0 张图");
    expect(screen.queryByRole("button", { name: "图片" })).toBeNull();

    await user.type(screen.getByLabelText("开始日期"), "2026-12-01");
    await user.selectOptions(screen.getByLabelText("API Key"), key.id);
    await user.selectOptions(screen.getByLabelText("模型"), "image-example");
    await waitFor(() => expect(fetchMock.mock.calls.some(([input]) => {
      const url = new URL(String(input), window.location.origin);
      return url.pathname === "/api/customer/usage"
        && url.searchParams.get("startDate") === "2026-12-01"
        && url.searchParams.get("keyId") === key.id
        && url.searchParams.get("model") === "image-example";
    })).toBe(true));
    expect(fetchMock.mock.calls.every(([input]) => String(input).startsWith("/api/customer/"))).toBe(true);
  });

  it("快速接入页说明 API 地址、服务端 Key 边界和 Chat 示例范围", async () => {
    const user = userEvent.setup();
    await openWorkspace();
    await user.click(screen.getByRole("button", { name: "快速接入" }));
    expect(await screen.findByRole("heading", { name: "快速接入" })).toBeInTheDocument();
    expect(screen.getByText(`${window.location.origin}/v1`)).toBeInTheDocument();
    expect(screen.getByText(/api_key="<YOUR_API_KEY>"/)).toBeInTheDocument();
    expect(screen.getByText(/工作台登录态不能替代/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /阅读 API 文档/ })).toHaveAttribute("href", "/workspace/docs/");
    expect(screen.queryByRole("link", { name: "企业接入指南" })).toBeNull();
  });

  it("确认停用后立即更新当前账户 Key 状态", async () => {
    const user = userEvent.setup();
    const key: CustomerApiKey = {
      id: "key-to-disable",
      name: "测试环境",
      keyPrefix: "vap_live_test…",
      status: "active",
      createdAt: "2026-11-01T00:00:00Z",
      lastUsedAt: null,
    };
    await openWorkspace({ keys: [key] });
    await user.click(screen.getByRole("button", { name: "API Keys" }));
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
    await user.click(await screen.findByRole("button", { name: "停用" }));
    expect(confirmSpy).toHaveBeenCalled();
    await waitFor(() => expect(screen.getByText("测试环境").closest(".keyRow")).toHaveTextContent("已停用"));
  });

  it("客户接口会话失效时回到登录页", async () => {
    const user = userEvent.setup();
    await openWorkspace({ keyStatus: 401 });
    await user.click(screen.getByRole("button", { name: "API Keys" }));
    expect(await screen.findByRole("heading", { name: "登录工作台" })).toBeInTheDocument();
    expect(screen.getByText("登录已过期，请重新登录。")).toBeInTheDocument();
  });
});

describe("工作台模型发现与用量联动", () => {
  const key: CustomerApiKey = {
    id: "key-usage-scope", name: "灰度环境", keyPrefix: "vap_live_demo…", status: "disabled",
    createdAt: "2026-12-12T00:00:00Z", lastUsedAt: null,
  };

  it("组合筛选、切换列表和复制模型 ID 不会误开详情，返回时保留选择", async () => {
    const user = userEvent.setup();
    await openWorkspace();
    expect(await screen.findByText("¥0.2")).toBeInTheDocument();
    expect(screen.getByText("¥0.6")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "列表" }));
    await user.selectOptions(screen.getByLabelText("模型厂商"), "示例供应商");
    await user.selectOptions(screen.getByLabelText("模型能力"), "流式");
    await user.type(screen.getByLabelText("搜索模型"), "示例 chat");
    await user.click(screen.getByLabelText("仅看有价格（含参考价）"));
    expect(screen.getByText("找到 1 个模型")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "复制模型 ID text-example" }));
    expect(await navigator.clipboard.readText()).toBe("text-example");
    expect(window.location.pathname).toBe("/workspace/app/");
    await user.click(screen.getByRole("link", { name: "示例文本模型 模型详情" }));
    expect(screen.getByRole("link", { name: "返回模型目录" })).toHaveAttribute("href", expect.stringContaining("priced=1&layout=list"));
    await user.click(screen.getByRole("link", { name: "返回模型目录" }));
    expect(await screen.findByLabelText("模型能力")).toHaveValue("流式");
    expect(screen.getByRole("button", { name: "列表" })).toHaveAttribute("aria-pressed", "true");
    await user.click(screen.getByRole("button", { name: "清除筛选" }));
    expect(screen.getByText("共 2 个模型")).toBeInTheDocument();
    expect(window.location.search).toBe("?layout=list");
  });

  it("对比跨筛选保留，最多三个模型，可清空；未公布价格不会显示为零元", async () => {
    const user = userEvent.setup();
    await openWorkspace({ models: [
      ...sampleModels, { ...sampleModels[0], id: "other", displayName: "未定价文本", prices: [] },
      { ...sampleModels[1], id: "extra", displayName: "其他图像" },
    ] });
    await user.click(await screen.findByLabelText("对比 示例文本模型"));
    await user.click(screen.getByRole("button", { name: "图像" }));
    await user.click(screen.getByLabelText("对比 示例图像模型"));
    await user.click(screen.getByRole("button", { name: "全部 4" }));
    await user.click(screen.getByLabelText("对比 未定价文本"));
    expect(screen.getByLabelText("对比 其他图像")).toBeDisabled();
    await user.click(screen.getByRole("button", { name: /对比模型（3/ }));
    const dialog = within(screen.getByRole("dialog", { name: "模型对比" }));
    expect(dialog.getByRole("table")).toHaveTextContent("每 1,000 Token");
    expect(dialog.getByRole("table")).toHaveTextContent("每 1 张");
    expect(dialog.getByRole("table")).toHaveTextContent("价格暂未公布");
    expect(dialog.queryByText("¥0")).not.toBeInTheDocument();
    await user.click(dialog.getByLabelText("关闭对比"));
    await user.click(screen.getByLabelText("移除 示例文本模型"));
    expect(screen.getByLabelText("对比 其他图像")).toBeEnabled();
    await user.click(screen.getByRole("button", { name: "清空" }));
    expect(screen.queryByLabelText("已选对比模型")).not.toBeInTheDocument();
  });

  it("在快速接入切换模型、接口和语言时复制匹配的请求，且不发起推理请求", async () => {
    const user = userEvent.setup();
    await openWorkspace({ models: [{ ...sampleModels[0], capabilities: { chat: true, responses: true } }, sampleModels[1]] });
    await user.click(screen.getByRole("button", { name: "快速接入" }));
    await user.click(await screen.findByRole("button", { name: "Responses" }));
    await user.click(screen.getByRole("button", { name: "cURL" }));
    await user.click(screen.getByRole("button", { name: "复制接入示例" }));
    expect(await navigator.clipboard.readText()).toContain("/v1/responses");
    await user.selectOptions(screen.getByLabelText("选择接入模型"), "image-example");
    expect(screen.queryByRole("button", { name: "Responses" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "复制接入示例" }));
    const image = await navigator.clipboard.readText();
    expect(image).toContain("/v1/images/generations");
    expect(image).toContain('"model": "image-example"');
    expect(image).toContain("Idempotency-Key");
    await user.click(screen.getByRole("button", { name: "查询可用模型" }));
    expect(screen.getByText("GET /v1/models")).toBeInTheDocument();
    expect(fetchMock.mock.calls.every(([url]) => String(url).startsWith("/api/customer/"))).toBe(true);
  });

  it("从停用 Key 打开用量，快捷日期仅更新请求列表，ID 查询在本地完成", async () => {
    const user = userEvent.setup();
    await openWorkspace({ keys: [key], usage: [{
      id: "item1", requestId: "req-sample", taskId: "task-sample", apiKeyName: key.name, apiKeyId: key.id,
      model: "text-example", modality: "text", status: "succeeded", usageStatus: "partial",
      usage: { inputTokens: 15, outputTokens: null }, usageUnit: "tokens", createdAt: key.createdAt,
    }] });
    await user.click(screen.getByRole("button", { name: "API Keys" }));
    await user.click(await screen.findByRole("button", { name: "查看 灰度环境 用量" }));
    await screen.findByText("部分用量未知");
    expect(screen.getByLabelText("API Key")).toHaveValue(key.id);
    expect(window.location.href).not.toContain(key.id);
    expect(window.location.href).not.toContain(key.keyPrefix);
    const before = fetchMock.mock.calls.length;
    await user.click(screen.getByText("近 7 天"));
    await user.click(await screen.findByText("请求详情"));
    await user.click(screen.getByRole("button", { name: "复制请求 ID req-sample" }));
    expect(await navigator.clipboard.readText()).toBe("req-sample");
    expect(screen.getByText("15")).toBeInTheDocument();
    expect(screen.getByText("task-sample")).toBeInTheDocument();
    await user.type(screen.getByLabelText("在当前记录中搜索"), "不存在");
    expect(screen.getByText("没有符合条件的记录")).toBeInTheDocument();
    const calls = fetchMock.mock.calls.slice(before);
    expect(calls).toHaveLength(1);
    const { pathname, searchParams } = new URL(String(calls[0][0]), window.location.origin);
    expect(pathname).toBe("/api/customer/usage");
    expect(searchParams.get("keyId")).toBe(key.id);
    expect(Date.parse(searchParams.get("endDate")!) - Date.parse(searchParams.get("startDate")!)).toBe(6 * 86400000);
    await user.click(screen.getByRole("button", { name: "清除筛选" }));
    expect(screen.getByLabelText("API Key")).toHaveValue("");
    expect(await screen.findByText("部分用量未知")).toBeInTheDocument();
  });

  it("从详情按模型查询，切换条件时放弃旧请求，日期反向时不再发请求", async () => {
    const user = userEvent.setup();
    await openWorkspace();
    const previous = apiHandler;
    let pendingSignal: AbortSignal | undefined;
    let complete!: (response: Response) => void;
    apiHandler = (url, init) => {
      if (url === "/api/customer/usage?model=text-example") {
        pendingSignal = init?.signal ?? undefined;
        return new Promise((resolve) => { complete = resolve; });
      }
      return previous(url, init);
    };
    await user.click(await screen.findByRole("link", { name: "示例文本模型 模型详情" }));
    await user.click(screen.getByRole("button", { name: "查看用量" }));
    expect(screen.getByLabelText("模型")).toHaveValue("text-example");
    expect(pendingSignal?.aborted).toBe(false);
    await user.selectOptions(screen.getByLabelText("模型"), "image-example");
    expect(pendingSignal?.aborted).toBe(true);
    complete(jsonResponse({ error: { message: "过期请求" } }, 503));
    expect(await screen.findByText("没有符合条件的记录")).toBeInTheDocument();
    expect(screen.queryByText("过期请求")).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("开始日期"), "2026-12-10");
    const before = fetchMock.mock.calls.length;
    await user.type(screen.getByLabelText("结束日期"), "2026-12-01");
    expect(screen.getByRole("alert")).toHaveTextContent("开始日期不能晚于结束日期");
    expect(fetchMock.mock.calls).toHaveLength(before);
    expect(fetchMock.mock.calls.filter(([url]) => url === "/api/customer/models")).toHaveLength(1);
  });
});

describe("工作台异常恢复", () => {
  it("注销后登录另一账户重新读取目录，不保留对比和筛选", async () => {
    const user = userEvent.setup();
    await openWorkspace();
    await user.click(await screen.findByLabelText("对比 示例文本模型"));
    await user.click(screen.getByRole("button", { name: "文本" }));
    await user.click(screen.getByRole("button", { name: "账号安全" }));
    await user.click(screen.getByRole("button", { name: "退出登录" }));
    await screen.findByRole("heading", { name: "登录工作台" });
    expect(window.location.search).toBe("");
    const next = { id: "other-account", email: "other@example.test" };
    configureApi({ models: [sampleModels[1]] });
    const previous = apiHandler;
    apiHandler = (url, init) => url.endsWith("/auth/login")
      ? Promise.resolve(jsonResponse({ account: next, csrfToken: "test-next" })) : previous(url, init);
    await pasteInto(user, await screen.findByLabelText("邮箱地址"), next.email);
    await pasteInto(user, screen.getByLabelText("密码"), "a-secure-example-password");
    await user.click(screen.getByRole("button", { name: "登录工作台" }));
    expect(await screen.findByText("全部 1")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "示例图像模型" })).toBeInTheDocument();
    expect(screen.queryByLabelText("已选对比模型")).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.filter(([url]) => url === "/api/customer/models")).toHaveLength(2);
  });

  it("复制失败时提供手动复制提示，目录加载失败可原地重试", async () => {
    const user = userEvent.setup();
    Object.defineProperty(navigator, "clipboard", {
      configurable: true, value: { writeText: vi.fn().mockRejectedValue(new Error("denied")) },
    });
    await openWorkspace({ modelStatus: 503 });
    expect(await screen.findByRole("alert")).toHaveTextContent("模型目录暂不可用");
    configureApi();
    await user.click(screen.getByRole("button", { name: "重新加载" }));
    await user.click(await screen.findByRole("button", { name: "复制模型 ID text-example" }));
    expect(await screen.findByRole("status")).toHaveTextContent("复制失败，请手动复制");
    expect(screen.getByText("text-example")).toBeVisible();
    expect(fetchMock.mock.calls.filter(([url]) => url === "/api/customer/auth/session")).toHaveLength(1);
  });

  it("用量接口错误不会清空余额和当前筛选，重试不会重载其他数据", async () => {
    const user = userEvent.setup();
    await openWorkspace();
    const previous = apiHandler;
    apiHandler = (url, init) => url.startsWith("/api/customer/usage?")
      ? Promise.resolve(jsonResponse({ error: { message: "用量暂时无法读取" } }, 503)) : previous(url, init);
    await user.click(await screen.findByRole("link", { name: "示例图像模型 模型详情" }));
    await user.click(screen.getByRole("button", { name: "查看用量" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("用量暂时无法读取");
    expect(screen.getByLabelText("模型")).toHaveValue("image-example");
    expect(screen.getByLabelText("账户额度")).toHaveTextContent("¥0.00");
    expect(screen.queryByText("没有符合条件的记录")).not.toBeInTheDocument();
    apiHandler = previous;
    const before = fetchMock.mock.calls.length;
    await user.click(screen.getByRole("button", { name: "重新加载" }));
    expect(await screen.findByText("没有符合条件的记录")).toBeInTheDocument();
    expect(fetchMock.mock.calls.slice(before).map(([url]) => url)).toEqual(["/api/customer/usage?model=image-example"]);
  });
});


describe("个人工作台登录与注册", () => {
  const recoveryCode = Array(8).fill("AB12").join("-");
  function mockLogin(options: { session?: boolean; methods?: Record<string, boolean> } = {}) {
    configureApi({ sessionStatus: options.session ? 200 : 401 });
    const normal = apiHandler;
    apiHandler = async (url, init) => {
      if (url.endsWith("/auth/methods")) return jsonResponse(options.methods ?? { username: true, email: true, phone: true, wechat: true });
      if (url.endsWith("/username/register") || url.endsWith("/username/login")) return jsonResponse({
        authenticated: true, account: { id: "unit", email: "", username: "unit_name" }, csrfToken,
        ...(url.endsWith("/register") ? { recoveryCode } : {}),
      });
      if (url.endsWith("/wechat/complete")) return jsonResponse({ authenticated: true, account: { id: "wx", email: "", wechatBound: true }, csrfToken });
      if (url.endsWith("/wechat/bind/complete")) return jsonResponse({ wechatBound: true });
      if (url.endsWith("/wechat/start")) return jsonResponse({ error: { message: "微信授权服务暂不可用" } }, 503);
      if (url.endsWith("/phone/request")) return jsonResponse({ resendAfterSeconds: 60 }, 202);
      if (url.endsWith("/phone/login")) return jsonResponse({ authenticated: true, account: { id: "unit", email: "", phoneMasked: "138****0000" }, csrfToken });
      return normal(url, init);
    };
  }

  it.each(["register", "login"])("账号密码 %s 无需依赖邮箱或短信，切换方式清除凭据", async (view) => {
    const user = userEvent.setup();
    mockLogin();
    render(<App />);
    const first = await screen.findByLabelText("用户名");
    await pasteInto(user, first, "unit_name");
    await pasteInto(user, screen.getByLabelText("密码"), "temporary");
    await user.click(screen.getByRole("button", { name: "邮箱密码" }));
    expect(screen.getByLabelText("密码")).toHaveValue("");
    await user.click(screen.getByRole("button", { name: "账号密码" }));
    if (view === "register") {
      await user.click(screen.getByText("立即注册"));
      expect(screen.getByRole("button", { name: "注册并登录" })).toBeDisabled();
      await pasteInto(user, screen.getByLabelText("确认密码"), "example-password-only");
    }
    await pasteInto(user, screen.getByLabelText("密码"), "example-password-only");
    await user.click(screen.getByRole("button", { name: view === "register" ? "注册并登录" : "登录工作台" }));
    if (view === "register") {
      const dialog = await screen.findByRole("dialog", { name: "保存一次性恢复码" });
      expect(within(dialog).getByText(recoveryCode)).toBeVisible();
      await user.click(within(dialog).getByRole("button", { name: "复制恢复码" }));
      expect(await navigator.clipboard.readText()).toBe(recoveryCode);
      await user.click(within(dialog).getByRole("button", { name: "已安全保存" }));
    }
    expect(await screen.findByLabelText("账户 unit_name")).toBeVisible();
    expect(document.body.textContent).not.toContain(recoveryCode);
    expect(JSON.stringify([localStorage, sessionStorage])).not.toContain(recoveryCode);
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/auth/username/" + view))).toBe(true);
    expect(JSON.stringify([localStorage, sessionStorage])).not.toContain("example-password-only");
  });

  it("只启用用户名时可用恢复码重置密码，校验确认输入并清理敏感字段", async () => {
    const user = userEvent.setup();
    mockLogin({ methods: { username: true } });
    const normal = apiHandler;
    const path = "/api/customer/auth/username/password-reset";
    const newPassword = "example-new-password";
    let attempts = 0;
    apiHandler = async (url, init) => {
      if (url !== path) return normal(url, init);
      expect(JSON.parse(String(init?.body))).toEqual({ username: "unit_name", newPassword, recoveryCode });
      return ++attempts === 1 ? jsonResponse({ error: { message: "用户名或恢复码无效" } }, 400)
        : jsonResponse({ message: "密码已重置，请使用新密码登录" });
    };
    render(<App />);
    await pasteInto(user, await screen.findByLabelText("用户名"), "unit_name");
    await pasteInto(user, screen.getByLabelText("密码"), "forgotten");
    await user.click(screen.getByRole("button", { name: "忘记密码？" }));
    expect(screen.queryByLabelText("邮箱地址")).not.toBeInTheDocument();
    expect(screen.getByLabelText("用户名")).toHaveValue("unit_name");
    await pasteInto(user, screen.getByLabelText("一次性恢复码"), recoveryCode);
    await pasteInto(user, screen.getByLabelText("新密码"), newPassword);
    const save = screen.getByRole("button", { name: "保存新密码" });
    expect(save).toBeDisabled();
    await pasteInto(user, screen.getByLabelText("确认新密码"), newPassword);
    await user.click(save);
    expect(await screen.findByRole("alert")).toHaveTextContent("用户名或恢复码无效");
    await user.click(save);
    expect(await screen.findByText("密码已重置，请使用新密码登录")).toBeVisible();
    expect(screen.getByLabelText("密码")).toHaveValue("");
    expect(screen.getByLabelText("用户名")).toHaveValue("unit_name");
    await user.click(screen.getByRole("button", { name: "忘记密码？" }));
    expect(screen.getByLabelText("一次性恢复码")).toHaveValue("");
    expect(screen.getByLabelText("新密码")).toHaveValue("");
    expect(JSON.stringify([localStorage, sessionStorage, window.location.href])).not.toContain(recoveryCode);
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes("/password-reset/request"))).toBe(false);
  });

  it("账号安全生成恢复码需要密码和 CSRF，关闭弹窗后不保留原文", async () => {
    const user = userEvent.setup();
    mockLogin();
    const normal = apiHandler;
    const path = "/api/customer/auth/username/recovery-code";
    apiHandler = async (url, init) => {
      if (url !== path) return normal(url, init);
      expect(new Headers(init?.headers).get("x-csrf-token")).toBe(csrfToken);
      return JSON.parse(String(init?.body)).currentPassword === "example-password-only"
        ? jsonResponse({ recoveryCode }) : jsonResponse({ error: { message: "当前密码验证失败" } }, 403);
    };
    render(<App />);
    await pasteInto(user, await screen.findByLabelText("用户名"), "unit_name");
    await pasteInto(user, screen.getByLabelText("密码"), "example-password-only");
    await user.click(screen.getByRole("button", { name: "登录工作台" }));
    await user.click(await screen.findByRole("button", { name: "账号安全" }));
    await user.click(await screen.findByRole("button", { name: "生成恢复码" }));
    const submit = screen.getByRole("button", { name: "确认生成" });
    expect(submit).toBeDisabled();
    await pasteInto(user, screen.getByLabelText("当前账号密码"), "wrong");
    await user.click(submit);
    expect(await screen.findByRole("alert")).toHaveTextContent("当前密码验证失败");
    expect(screen.getByLabelText("当前账号密码")).toHaveValue("");
    await pasteInto(user, screen.getByLabelText("当前账号密码"), "example-password-only");
    await user.click(submit);
    expect(await screen.findByText(recoveryCode)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "关闭恢复码提示" }));
    expect(document.body.textContent).not.toContain(recoveryCode);
    expect(JSON.stringify([localStorage, sessionStorage])).not.toContain(recoveryCode);
  });

  it("用户名登录也能转到邮箱找回，手机验证码登录不显示密码重置", async () => {
    const user = userEvent.setup();
    mockLogin();
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "忘记密码？" }));
    await user.click(screen.getByRole("button", { name: "找回邮箱账号密码" }));
    await pasteInto(user, screen.getByLabelText("邮箱地址"), account.email);
    await user.click(screen.getByRole("button", { name: "发送重置邮件" }));
    expect(await screen.findByText(/如果该邮箱对应有效账户/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "返回登录" }));
    expect(screen.getByLabelText("邮箱地址")).toHaveValue(account.email);
    await user.click(screen.getByRole("button", { name: "手机验证码" }));
    expect(screen.queryByRole("button", { name: "忘记密码？" })).not.toBeInTheDocument();
  });

  it("注册页可切换短信，微信按钮位于主操作之后，服务失败后可以重试", async () => {
    const user = userEvent.setup();
    mockLogin();
    render(<App />);
    const wechat = await screen.findByRole("button", { name: "微信快捷登录" });
    expect(wechat.querySelector("img")).toHaveAttribute("alt", "");
    expect(screen.getByRole("button", { name: "登录工作台" }).compareDocumentPosition(wechat) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    await user.click(wechat);
    expect(await screen.findByText("微信授权服务暂不可用")).toBeVisible();
    expect(wechat).toBeEnabled();
    await user.click(screen.getByText("立即注册"));
    await user.click(screen.getByText("短信注册"));
    expect(screen.getByRole("button", { name: "微信快捷注册" })).toBeVisible();
    await pasteInto(user, screen.getByLabelText("中国大陆手机号"), "13800000000");
    await user.click(screen.getByText("获取验证码"));
    await pasteInto(user, screen.getByLabelText("短信验证码"), "010023");
    await user.click(screen.getByText("短信注册并登录"));
    expect(await screen.findByLabelText("账户 138****0000")).toBeVisible();
  });

  it("只开启微信时可以快捷登录，拒绝非授权服务的跳转", async () => {
    mockLogin({ methods: { wechat: true } });
    render(<App />);
    expect(await screen.findByText("微信快捷登录")).toBeVisible();
    expect(screen.queryByLabelText("密码")).toBeNull();
    expect(screen.queryByText("个人工作台暂未开放。")).toBeNull();
    const url = "https://auth.aikelaidev.cn/oauth/authorize?site_key=unit";
    expect(wechatDestination(url)).toBe(url);
    for (const wrong of [url.replace("https:", "http:"), url.replace(".cn", ".cn.example"), url.replace("/oauth", "/other")]) {
      expect(() => wechatDestination(wrong)).toThrow();
    }
  });

  it.each([false, true])("微信回调去除查询参数并区分登录与绑定 %s", async (binding) => {
    mockLogin({ session: binding });
    const clientState = (binding ? "b" : "l") + "d".repeat(48);
    window.history.replaceState({}, "", "/workspace/wechat?client_state=" + clientState + "&ticket=mock-ticket&state=external");
    render(<App />);
    expect(await screen.findByRole("heading", { name: binding ? "账号安全" : "模型广场" })).toBeVisible();
    if (binding) expect(screen.getByText("已绑定微信")).toBeVisible();
    else expect(screen.getByLabelText("账户 微信用户")).toBeVisible();
    expect(window.location.href).not.toContain("mock-ticket");
    expect(JSON.stringify([sessionStorage, localStorage])).not.toContain("mock-ticket");
    const calls = fetchMock.mock.calls.filter(([url]) => String(url).endsWith("/complete"));
    expect(calls).toHaveLength(1);
    expect(calls[0][0]).toBe("/api/customer/auth/wechat/" + (binding ? "bind/complete" : "complete"));
    expect(new Headers(calls[0][1]?.headers).get("x-csrf-token")).toBe(binding ? csrfToken : null);
    expect(JSON.parse(String(calls[0][1]?.body))).toEqual({ ticket: "mock-ticket", clientState });
  });

  it("已有用户取消微信绑定后保留原会话，停留在账号安全页", async () => {
    mockLogin({ session: true });
    window.history.replaceState({}, "", "/workspace/wechat?error=cancelled&client_state=b" + "e".repeat(48));
    render(<App />);
    expect(await screen.findByRole("heading", { name: "账号安全" })).toBeVisible();
    expect(screen.getByText(/微信绑定已取消/)).toBeVisible();
    expect(screen.queryByText("已绑定微信")).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([path]) => String(path).endsWith("/complete"))).toBe(false);
    expect(window.location.href).not.toContain("client_state");
  });

  it("取消授权不会创建账号，用户可切换登录方式", async () => {
    mockLogin();
    window.history.replaceState({}, "", "/workspace/wechat?error=cancelled&client_state=invalid");
    render(<App />);
    expect(await screen.findByText(/微信授权已取消/)).toBeVisible();
    expect(await screen.findByLabelText("用户名")).toBeVisible();
    expect(fetchMock.mock.calls.some(([path]) => String(path).endsWith("/complete"))).toBe(false);
  });
});

describe("公开浏览、短信验证和密钥管理", () => {
  it("工作台关闭时仍可浏览公开目录，恢复短信后不再展示邮箱输入", async () => {
    const user = userEvent.setup();
    configureApi({ sessionStatus: 401 });
    const normal = apiHandler;
    let phone = false;
    apiHandler = async (url, init) => url === "/api/customer/auth/methods" ? jsonResponse({ email: false, phone }) : normal(url, init);
    render(<App />);
    await screen.findByText("个人工作台暂未开放。", {}, { timeout: 5000 });
    expect(screen.queryByLabelText("邮箱地址")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "前往模型广场" })).toHaveAttribute("href", "/workspace/models/");
    phone = true;
    await user.click(screen.getByRole("button", { name: "重新检查登录方式" }));
    expect(await screen.findByRole("button", { name: "获取验证码" })).toBeVisible();
    expect(screen.queryByLabelText("邮箱地址")).not.toBeInTheDocument();
  });

  it("游客浏览模型及详情只请求公开目录，不携带认证信息", async () => {
    const user = userEvent.setup();
    configureApi({ sessionStatus: 401 });
    window.history.replaceState({}, "", "/workspace/models/");
    render(<App />);
    const link = await screen.findByRole("link", { name: "示例文本模型 模型详情" });
    expect(link).toHaveAttribute("href", "/workspace/models/text-example");
    await user.click(link);
    expect(await screen.findByRole("heading", { name: "示例文本模型" })).toBeVisible();
    expect(screen.queryByRole("button", { name: "API Keys" })).not.toBeInTheDocument();
    expect(fetchMock.mock.calls.length).toBeGreaterThan(0);
    for (const [path, init] of fetchMock.mock.calls) {
      expect(path).toBe("/api/public/models");
      expect(init?.credentials).toBe("omit");
      expect(new Headers(init?.headers).has("x-csrf-token")).toBe(false);
    }
  });

  it("登录前不能提交无效号码，短信登录只显示脱敏号码且不写浏览器存储", async () => {
    const user = userEvent.setup();
    configureApi({ sessionStatus: 401 });
    const normal = apiHandler;
    const number = "13800000000";
    const code = "010234";
    apiHandler = async (url, init) => {
      if (url === "/api/customer/auth/phone/request") {
        expect(JSON.parse(String(init?.body))).toEqual({ phone: number });
        return jsonResponse({ resendAfterSeconds: 60 }, 202);
      }
      if (url === "/api/customer/auth/phone/login") {
        expect(JSON.parse(String(init?.body))).toEqual({ phone: number, code });
        return jsonResponse({ authenticated: true, account: { ...account, email: "", phoneMasked: "138****0000" }, csrfToken });
      }
      return normal(url, init);
    };
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "手机验证码" }, { timeout: 5000 }));
    const send = screen.getByRole("button", { name: "获取验证码" });
    expect(send).toBeDisabled();
    await pasteInto(user, screen.getByLabelText("中国大陆手机号"), "+86 " + number);
    await user.click(send);
    expect(await screen.findByRole("button", { name: /秒后重发/ })).toBeDisabled();
    await pasteInto(user, screen.getByLabelText("短信验证码"), code);
    await user.click(screen.getByRole("button", { name: "验证并登录" }));
    expect(await screen.findByRole("button", { name: "账户 138****0000" })).toBeVisible();
    expect(document.body.innerHTML).not.toContain(number);
    expect(JSON.stringify([localStorage, sessionStorage])).not.toContain(number);
    expect(JSON.stringify([localStorage, sessionStorage])).not.toContain(code);
  });

  it("个人白名单保存、二次确认轮换、一次展示与历史记录相互独立", async () => {
    const user = userEvent.setup();
    const key = { id: "personal-key", name: "开发环境", keyPrefix: "prefix…", status: "active" as const,
      createdAt: "2026-01-01T00:00:00Z", lastUsedAt: null };
    await openWorkspace({ keys: [key] });
    const normal = apiHandler;
    let policy = { revision: 0, allowedIps: [] as string[], boundIp: "203.0.113.5", hasIpLimits: false, keyPrefix: key.keyPrefix,
      expiresAt: null, effectiveExpiresAt: null, otherRestrictions: true, canRotate: true };
    apiHandler = async (url, init) => {
      if (url === "/api/customer/keys/personal-key/access") {
        if (init?.method === "PUT") {
          expect(new Headers(init?.headers).get("x-csrf-token")).toBe(csrfToken);
          expect(JSON.parse(String(init.body))).toEqual({ revision: 0, allowedIps: ["203.0.113.5", "2001:db8::/48"], expiresAt: null });
          policy = { ...policy, allowedIps: ["203.0.113.5", "2001:db8::/48"], hasIpLimits: true, revision: 1 };
        }
        return jsonResponse(policy);
      }
      if (url === "/api/customer/keys/personal-key/rotate") {
        expect(JSON.parse(String(init?.body))).toEqual({ revision: 1 });
        return jsonResponse({ ...policy, boundIp: null, secret: syntheticSecret, keyPrefix: "replacement…" });
      }
      if (url.startsWith("/api/customer/security/events")) {
        const older = url.endsWith("?before=25");
        return jsonResponse({ events: [{ id: older ? 18 : 25, keyName: key.name, action: older ? "key.access" : "key.rotated",
          sourceIp: "203.0.113.5", createdAt: "2026-12-01T00:00:00Z" }], hasMore: !older });
      }
      return normal(url, init);
    };
    await user.click(screen.getByRole("button", { name: "API Keys" }));
    const settings = await screen.findByRole("button", { name: "开发环境 访问设置" });
    await user.click(settings);
    await pasteInto(user, await screen.findByLabelText("IP 白名单"), "203.0.113.5\n2001:db8::/48");
    expect(screen.getByText(/修改白名单不会解除绑定/)).toHaveTextContent("203.0.113.5");
    expect(screen.getByRole("button", { name: "轮换密钥" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "保存设置" }));
    expect(await screen.findByText("已设置 IP 白名单")).toBeVisible();
    await user.click(settings);
    await user.click(await screen.findByRole("button", { name: "轮换密钥" }));
    expect(screen.getByRole("alert")).toHaveTextContent("立即停用旧密钥");
    expect(screen.getByRole("alert")).toHaveTextContent("重新绑定出口 IP");
    expect(fetchMock.mock.calls.some(([url]) => String(url).endsWith("/rotate"))).toBe(false);
    await user.click(screen.getByRole("button", { name: "确认轮换" }));
    expect(await screen.findByText(syntheticSecret)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "关闭密钥提示" }));
    expect(document.body.textContent).not.toContain(syntheticSecret);
    expect(screen.getByText("replacement…")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "账号安全" }));
    expect(await screen.findByText("轮换 API Key")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "下一页" }));
    expect(await screen.findByText("调整访问设置")).toBeVisible();
    expect(screen.queryByText("轮换 API Key")).not.toBeInTheDocument();
    expect(JSON.stringify([localStorage, sessionStorage])).not.toContain(syntheticSecret);
  });
});
