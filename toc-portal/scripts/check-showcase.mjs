import { createHash } from "node:crypto";
import { readdir, readFile } from "node:fs/promises";
import assert from "node:assert/strict";
import manifest from "../src/showcase.json" with { type: "json" };

const folder = new URL("../public/assets/showcase/", import.meta.url);
function fields(row, keys) {
  assert.deepEqual(Object.keys(row).sort(), keys.split(" ").sort(), "示例字段不符合公开清单");
  for (const value of Object.values(row)) {
    if (typeof value === "string") assert.ok(value.trim() && !/https?:|vap_live_|bearer\s|sk-[a-z0-9]{10}|[?&]signature=/i.test(value), "示例字段不允许外链或凭据");
  }
}

export async function checkShowcase(source = manifest, directory = folder) {
  fields(source, "cases videos");
  const topics = new Set(), pairs = new Set(), files = new Set();
  const id = /^[a-zA-Z0-9][a-zA-Z0-9._-]{0,159}$/;
  for (const row of source.cases) {
    fields(row, "caseId title prompt mode");
    assert.ok(Object.values(row).every(v => typeof v === "string") && row.mode === "text" &&
      id.test(row.caseId) && !topics.has(row.caseId), "示例题目无效或重复");
    topics.add(row.caseId);
  }
  for (const row of source.videos) {
    fields(row, "caseId modelId video poster description durationSeconds resolution aspectRatio audio generatedOn processing");
    const pair = row.caseId + "/" + row.modelId;
    assert.ok(topics.has(row.caseId) && id.test(row.modelId) && !pairs.has(pair), "示例模型和题目不匹配或重复");
    pairs.add(pair);
    assert.ok(typeof row.audio === "boolean" && Number.isFinite(row.durationSeconds) && row.durationSeconds > 0 &&
      Object.entries(row).every(([k,v]) => ["audio","durationSeconds"].includes(k) || typeof v === "string") &&
      /^\d{4}-\d\d-\d\d$/.test(row.generatedOn), "示例参数无效");
    for (const key of ["poster", "video"]) {
      const name = row[key];
      const pattern = key === "poster" ? /^[a-f0-9]{64}\.(jpg|webp|png)$/ : /^[a-f0-9]{64}\.mp4$/;
      assert.ok(pattern.test(name), "示例文件名应使用 SHA-256 摘要和规定的扩展名");
      files.add(name);
    }
  }
  const actual = await readdir(directory, { withFileTypes: true }).catch(error => {
    if (error.code === "ENOENT" && !files.size) return [];
    throw error;
  });
  assert.deepEqual(new Set(actual.map(f => f.name)), files, "示例文件缺失或未登记");
  for (const file of actual) {
    assert.ok(file.isFile(), "只允许普通媒体文件");
    const data = await readFile(new URL(file.name, directory));
    assert.ok(data.length && createHash("sha256").update(data).digest("hex") === file.name.split(".")[0], "示例校验失败");
  }
}
