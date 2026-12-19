import assert from "node:assert/strict";
import { test } from "node:test";
import { checkShowcase } from "./check-showcase.mjs";

test("空清单可用，未知字段、外链和不合规的文件均拒绝", async () => {
  const empty = { cases: [], videos: [] };
  await checkShowcase(empty, new URL("./fixtures-do-not-exist/", import.meta.url));
  await assert.rejects(checkShowcase({ ...empty, upstream: "private" }));
  const topic = { caseId: "v1", mode: "text", title: "测试", prompt: "测试" };
  const clip = {
    caseId: "v1", modelId: "demo", video: "a".repeat(64) + ".mp4", poster: "b".repeat(64) + ".jpg",
    description: "测试", durationSeconds: 4, resolution: "720p", aspectRatio: "16:9",
    audio: false, generatedOn: "2026-12-18", processing: "原片",
  };
  for (const invalid of [{ video: "../file.mp4" }, { poster: "https://example.com/demo.jpg" },
    { channel: "private" }, { caseId: "missing" }, { durationSeconds: 0 }]) {
    await assert.rejects(checkShowcase({ cases: [topic], videos: [{ ...clip, ...invalid }] }),
      error => !error.message.includes("文件缺失"));
  }
  await assert.rejects(checkShowcase({ cases: [topic], videos: [clip, clip] }), /重复/);
  await assert.rejects(checkShowcase({ cases: [topic], videos: [clip] }), /ENOENT|文件缺失/);
  await assert.rejects(checkShowcase(empty, new URL("./", import.meta.url)), /未登记/);
});
