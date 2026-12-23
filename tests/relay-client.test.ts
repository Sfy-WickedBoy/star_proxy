import { afterEach, describe, expect, it, vi } from "vitest";
import {
  connectTool, VideoSubmissions, generateVideo, requiresVideoIdentifier, testRelayImage, testRelayTextStream, testRelayVideo,
  videoIdentifierError, VideoIdentifierInputError, videoTaskErrorMessage,
} from "../user-portal/src/api";

afterEach(() => vi.unstubAllGlobals());

it("下游收到告警且成功响应正文保持可读", async () => {
  const access = connectTool("mock", vi.fn());
  access.onRisk = vi.fn();
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("ok", { headers: { "X-Account-Risk": "warning" } })));
  const response = await access.send("/v1/chat/completions", {});
  expect(access.onRisk).toHaveBeenCalledWith(expect.stringContaining("异常调用"));
  expect(await response.text()).toBe("ok");
  access.close();
});

it("旧部署的环境变量不能向客户注入未授权视频型号", async () => {
  vi.stubEnv("VITE_VIDEO_MODELS", [
    "doubao-seedance-1.0-pro|Pro", "seedance-1.0-pro-fast|Fast",
    "doubao-seedance-1-0-pro-fast-251015|Legacy", "custom-video|Custom",
  ].join(","));
  try {
    vi.resetModules();
    const api = await import("../user-portal/src/api");
    expect(api).not.toHaveProperty("VIDEO_MODELS");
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
    const videos = [model, "doubao-seedance-2.6", "doubao-seedance-2.5-flash"].map(id => ({
      id, label: id, resolutions: [], durationMax: 30, supportsUserIdentifier: true, mediaReferences: true,
    }));
    expect(requiresVideoIdentifier(model, true, videos)).toBe(true);
    expect(requiresVideoIdentifier("doubao-seedance-2.6", true, videos)).toBe(true);
    expect(requiresVideoIdentifier("doubao-seedance-2.5-flash", true, videos)).toBe(true);
    expect(requiresVideoIdentifier(model, false, videos)).toBe(false);
    for (const other of ["dreamina-seedance-2.5", "doubao-seedance-2-0", "minimax-h3", "unknown"])
      expect(requiresVideoIdentifier(other, true, videos)).toBe(false);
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
  const video = {
    model: "doubao-seedance-2.5", content: [{ type: "text", text: "waves" }],
    generateAudio: true, returnLastFrame: false,
  };

  it("resumes the interrupted video only and uses fresh keys for a new batch", async () => {
    const calls: RequestInit[] = [];
    vi.stubGlobal("fetch", vi.fn(async (_url: string, init: RequestInit) => {
      calls.push(init);
      if (calls.length === 2) throw new TypeError("connection lost");
      return Response.json({ id: `vid_${calls.length}` });
    }));
    const submissions = new VideoSubmissions();
    const created: string[] = [];
    const submit = (count = 2) => submissions.submit(video, "test-key", count, "create", task => created.push(task.id));
    await expect(submit()).rejects.toThrow();
    expect(created).toEqual(["vid_1"]);
    expect(calls).toHaveLength(2);
    await expect(submit(1)).resolves.toBe(true);
    expect(created).toEqual(["vid_1", "vid_3"]);
    await submit();
    const keys = calls.map(call => new Headers(call.headers).get("Idempotency-Key"));
    expect(keys).toHaveLength(5);
    expect(keys.every(key => key && key.length <= 128)).toBe(true);
    expect(keys[1]).toEqual(keys[2]);
    expect(new Set(keys).size).toBe(4);
    expect(calls[1].body).toEqual(calls[2].body);
    expect(JSON.parse(String(calls[2].body))).toMatchObject({ generate_audio: true, return_last_frame: false });
  });

  it("scopes an unacknowledged creation to the original tool selection and action", async () => {
    const keys: (string | null)[] = [];
    vi.stubGlobal("fetch", vi.fn(async (_url: string, init: RequestInit) => {
      keys.push(new Headers(init.headers).get("Idempotency-Key"));
      return Response.json({});
    }));
    const submissions = new VideoSubmissions();
    const onCreated = vi.fn();
    for (const [key, action] of [["one", "create"], ["one", "regenerate:vid_1"], ["two", "regenerate:vid_1"]]) {
      await expect(submissions.submit(video, key, 1, action, onCreated)).rejects.toThrow("未返回任务 ID");
    }
    expect(onCreated).not.toHaveBeenCalled();
    expect(new Set(keys).size).toBe(3);
  });

  it("rejects double clicks and ignores a late response after leaving a conversation", async () => {
    let complete!: (response: Response) => void;
    const fetcher = vi.fn(() => new Promise<Response>(resolve => { complete = resolve; }));
    vi.stubGlobal("fetch", fetcher);
    const submissions = new VideoSubmissions();
    const created = vi.fn();
    const submit = () => submissions.submit(video, "test-key", 2, "create", created);
    const first = submit();
    await expect(submit()).rejects.toThrow("正在提交");
    submissions.clear();
    complete(Response.json({ id: "vid_old" }));
    await expect(first).resolves.toBe(false);
    expect(created).not.toHaveBeenCalled();
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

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
