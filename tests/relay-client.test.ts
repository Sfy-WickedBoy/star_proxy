import { afterEach, describe, expect, it, vi } from "vitest";
import {
  generateVideo, requiresVideoIdentifier, testRelayImage, testRelayTextStream, testRelayVideo,
  videoIdentifierError, VideoIdentifierInputError, videoTaskErrorMessage,
} from "../user-portal/src/api";

afterEach(() => vi.unstubAllGlobals());

it("旧部署的视频选项不会重新显示已下线的 Seedance 1.0，其他自定义选项仍可用", async () => {
  vi.stubEnv("VITE_VIDEO_MODELS", [
    "doubao-seedance-1.0-pro|Pro", "seedance-1.0-pro-fast|Fast",
    "doubao-seedance-1-0-pro-fast-251015|Legacy", "custom-video|Custom",
  ].join(","));
  try {
    vi.resetModules();
    const { VIDEO_MODELS } = await import("../user-portal/src/api");
    expect(VIDEO_MODELS.map(({ id }) => id)).toEqual([
      "doubao-seedance-2.5", "doubao-seedance-2.0", "doubao-seedance-2.0-fast",
      "doubao-seedance-2.0-mini", "custom-video",
    ]);
  } finally {
    vi.unstubAllEnvs();
    vi.resetModules();
  }
});

describe("客户工具的视频用户标识", () => {
  const model = "doubao-seedance-2.5";
  const content = [{ type: "text", text: "a paper boat" }];
  const generation = { model, content, generateAudio: false, returnLastFrame: false };

  it("只有项目启用的国内方舟视频要求脱敏 ID，校验时不截断或改写", () => {
    expect(requiresVideoIdentifier(model, true)).toBe(true);
    expect(requiresVideoIdentifier(model, false)).toBe(false);
    for (const other of ["dreamina-seedance-2.5", "doubao-seedance-2-0", "minimax-h3", "unknown"])
      expect(requiresVideoIdentifier(other, true)).toBe(false);
    for (const invalid of ["", "--", "a ", "z".repeat(65), "中", "86-138-0000-0000", "a@b.c", "sk-test"])
      expect(videoIdentifierError(invalid)).toBeTruthy();
    for (const valid of ["A", "artist_42-a", "b".repeat(64)]) expect(videoIdentifierError(valid)).toBe("");
  });

  it("视频创作和模型测试在顶层传入相同的标识，自动补齐项目可以省略", async () => {
    const requests: RequestInit[] = [];
    vi.stubGlobal("fetch", vi.fn(async (_url: string, init: RequestInit) => {
      requests.push(init);
      return Response.json({ id: "vid_sample" });
    }));
    const identifier = "artist_42-a";
    await generateVideo({ ...generation, safety_identifier: identifier }, "test-key");
    await testRelayVideo("test-key", { model, prompt: content[0].text, safety_identifier: identifier }, "attempt");
    await generateVideo(generation, "test-key");
    await testRelayVideo("test-key", { model, prompt: content[0].text }, "other");
    const bodies = requests.map((request) => JSON.parse(String(request.body)));
    expect(bodies.map((body) => body.safety_identifier)).toEqual([identifier, identifier, undefined, undefined]);
    expect(bodies.every((body) => !("metadata" in body))).toBe(true);
    expect(new Headers(requests[1].headers).get("Idempotency-Key")).toBe("attempt");
  });

  it("登录后改为必填时两个入口均提示用户，不自动重发任务", async () => {
    const fetcher = vi.fn(async () => Response.json({
      error: { code: "safety_identifier_required", message: "请补填标识" },
    }, { status: 422 }));
    vi.stubGlobal("fetch", fetcher);
    await expect(generateVideo(generation, "test-key")).rejects.toBeInstanceOf(VideoIdentifierInputError);
    await expect(testRelayVideo("test-key", { model, prompt: "boat" }, "key")).rejects.toBeInstanceOf(VideoIdentifierInputError);
    expect(fetcher).toHaveBeenCalledTimes(2);
  });

  it("任务详情遇到只有错误码的响应也能指导操作，保留其他任务的错误说明", () => {
    expect(videoTaskErrorMessage({ code: "safety_identifier_required" })).toContain("补填");
    expect(videoTaskErrorMessage({ code: "safety_identifier_invalid" })).toContain("核对");
    expect(videoTaskErrorMessage({ code: "safety_identifier_rate_limited" })).toContain("保留原脱敏 ID");
    expect(videoTaskErrorMessage({ code: "other", message: "素材不可用" })).toBe("素材不可用");
  });
});

describe("customer generation resilience", () => {
  it("does not abort or automatically replay a slow image request", async () => {
    let finish!: (response: Response) => void;
    const fetcher = vi.fn(() => new Promise<Response>((resolve) => { finish = resolve; }));
    vi.stubGlobal("fetch", fetcher);
    const pending = testRelayImage("test-key", "gpt-image-2", "circle", "same-request");
    expect(fetcher).toHaveBeenCalledTimes(1);
    const init = fetcher.mock.calls[0] as unknown as [string, RequestInit];
    expect(init[1].signal).toBeUndefined();
    expect(new Headers(init[1].headers).get("Idempotency-Key")).toBe("same-request");
    finish(new Response(JSON.stringify({ data: [{ url: "https://example.com/a.png" }] })));
    await expect(pending).resolves.toMatchObject({ status: 200 });
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it("explains ambiguous network failures without retrying", async () => {
    const fetcher = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetcher);
    await expect(testRelayImage("test-key", "gpt-image-2", "circle", "one")).rejects.toThrow("上游可能仍在执行");
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it("shows gateway ambiguity and preserves diagnostic request ids", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<h1>504</h1>", {
      status: 504, headers: { "x-request-id": "req-timeout" },
    })));
    await expect(testRelayImage("test-key", "gpt-image-2", "circle", "one")).rejects.toThrow("req-timeout");
  });

  it("surfaces SSE errors and does not call a truncated stream successful", async () => {
    for (const body of [
      'data: {"error":{"code":"provider_response_timeout","message":"等待供应商响应超时"}}\n\n',
      'data: {"choices":[{"delta":{"content":"partial"}}]}\n\n',
    ]) {
      vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(body)));
      await expect(testRelayTextStream("test-key", "glm-5.2", "hi")).rejects.toThrow(/超时|提前结束/);
    }
  });

  it("accepts a normally terminated stream", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(
      'data: {"choices":[{"delta":{"content":"OK"}}]}\n\ndata: [DONE]\n\n',
    )));
    const result = await testRelayTextStream("test-key", "glm-5.2", "hi");
    expect(JSON.stringify(result.body)).toContain("OK");
  });

  it("explains a network failure during streamed output", async () => {
    const body = new ReadableStream({ start(controller) { controller.error(new TypeError("network lost")); } });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(body)));
    await expect(testRelayTextStream("test-key", "glm-5.2", "hi")).rejects.toThrow("流式连接中断");
    expect(body.locked).toBe(false);
  });
});
