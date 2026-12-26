import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const root = resolve(import.meta.dirname, "..");
const nginxTemplate = readFileSync(
  resolve(root, "deploy/volcengine/api-nginx.conf.template"),
  "utf8",
);
const compose = readFileSync(resolve(root, "deploy/volcengine/compose.yaml"), "utf8");
const edgeNginx = readFileSync(resolve(root, "deploy/volcengine/nginx.conf"), "utf8");

function callbackLocation(): string {
  const start = nginxTemplate.indexOf(
    "location = /minidrama/payments/callbacks/wechat {",
  );
  const end = nginxTemplate.indexOf("\n    location = /health", start);
  expect(start).toBeGreaterThanOrEqual(0);
  expect(end).toBeGreaterThan(start);
  return nginxTemplate.slice(start, end);
}

describe("LocalMiniDrama WeChat callback gateway", () => {
  it("exposes only the exact callback path and rejects non-POST methods", () => {
    const location = callbackLocation();
    expect(location).toContain("if ($request_method != POST)");
    expect(location).toContain("return 405;");
  });

  it("forwards the original body and required WeChat Pay headers", () => {
    const location = callbackLocation();
    expect(location).toContain(
      "proxy_pass http://${PAYMENT_ORIGIN}/api/v1/payments/callbacks/wechat;",
    );
    expect(location).toContain("proxy_pass_request_headers on;");
    expect(location).toContain("proxy_pass_request_body on;");
    expect(location).not.toMatch(/\bproxy_set_body\b|\bsub_filter\b/);

    for (const header of [
      "Wechatpay-Timestamp",
      "Wechatpay-Nonce",
      "Wechatpay-Signature",
      "Wechatpay-Serial",
    ]) {
      expect(location).toContain(`proxy_set_header ${header} $http_${header.toLowerCase().replace("-", "_")};`);
    }
    expect(location).toContain("proxy_set_header Content-Type $content_type;");
  });

  it("uses the handoff timeouts and never retries the payment POST", () => {
    const location = callbackLocation();
    expect(location).toContain("proxy_connect_timeout 5s;");
    expect(location).toContain("proxy_send_timeout 30s;");
    expect(location).toContain("proxy_read_timeout 30s;");
    expect(location).toContain("proxy_next_upstream off;");
    expect(location).toContain("proxy_intercept_errors off;");
  });

  it("uses a safe callback log that excludes body and signature values", () => {
    expect(nginxTemplate).toContain("log_format minidrama_callback_safe");
    const logFormat = nginxTemplate.slice(0, nginxTemplate.indexOf("server {"));
    expect(logFormat).not.toMatch(/request_body|http_wechatpay_signature/i);
  });

  it("keeps the gateway isolated and resolves only the two deployment variables", () => {
    expect(compose).toContain(
      'PAYMENT_ORIGIN: "${PAYMENT_ORIGIN:-host.docker.internal:10588}"',
    );
    expect(compose).toContain(
      'PAYMENT_ORIGIN_HOST: "${PAYMENT_ORIGIN_HOST:-drama.richbest.cn}"',
    );
    expect(compose).toContain(
      'NGINX_ENVSUBST_FILTER: "^(PAYMENT_ORIGIN|PAYMENT_ORIGIN_HOST)$"',
    );
    expect(compose).toContain('"host.docker.internal:host-gateway"');
    expect(compose).not.toMatch(/lens-rhyme_default|minidrama.*network/i);
  });
});

describe("remote MCP and OAuth", () => {
  it("keeps credentials on the intended route and disables retries and caching", () => {
    const start = nginxTemplate.indexOf("location = /mcp {");
    const end = nginxTemplate.indexOf("# Public Baidu", start);
    expect(start).toBeGreaterThan(0);
    expect(end).toBeGreaterThan(start);
    const routes = nginxTemplate.slice(start, end);
    for (const directive of [
      'proxy_set_header Cookie "";', "proxy_next_upstream off;", "proxy_buffering off;",
      "proxy_pass http://api:8000;", 'add_header Cache-Control "no-store" always;',
      "proxy_set_header X-Real-IP $remote_addr;", "limit_req_status 429;",
    ]) expect(routes.split(directive)).toHaveLength(3);
    expect(routes).toContain("client_max_body_size 256k;");
    expect(routes).toContain("oauth/(?:register|authorize|token|revoke)");
    expect(routes).toContain("protected-resource(?:/mcp)?");
    expect(routes).not.toMatch(/proxy_set_header Authorization|access_log|proxy_pass_request_headers off/);
    const privatePages = readFileSync(resolve(root, "deploy/volcengine/toc-workspace-nginx.conf"), "utf8");
    expect(privatePages).toContain("frame-ancestors 'none'");
  });
});

describe("short-lived model media proxy gateway", () => {
  it("streams media without persisting capability tokens in access logs", () => {
    const start = nginxTemplate.indexOf("location ^~ /v1/media/ {");
    const end = nginxTemplate.indexOf("\n    # OpenAI-compatible public model relay", start);
    expect(start).toBeGreaterThanOrEqual(0);
    expect(end).toBeGreaterThan(start);
    const location = nginxTemplate.slice(start, end);
    expect(location).toContain("access_log off;");
    expect(location).toContain("proxy_buffering off;");
    expect(location).toContain("proxy_next_upstream off;");
    expect(location).toContain("proxy_read_timeout 300s;");
    expect(start).toBeLessThan(nginxTemplate.indexOf("location ^~ /v1/ {"));
  });
});

describe("入口隔离与搜索收录", () => {
  it("只向受控的入口分配信任地址，后端不暴露端口或自动采纳代理头", () => {
    const backend = readFileSync(resolve(root, "backend/Dockerfile"), "utf8");
    const api = compose.slice(compose.indexOf("  api:"), compose.indexOf("  console:"));
    expect(api).not.toContain("ports:");
    expect(api).toContain('TRUSTED_PROXY_CIDRS: "${PROXY_NET_PREFIX:-172.29.226}.2,${PROXY_NET_PREFIX:-172.29.226}.3"');
    for (const suffix of [2, 3]) expect(compose).toContain('ipv4_address: "${PROXY_NET_PREFIX:-172.29.226}.' + suffix + '"');
    expect(compose).toContain('${EDGE_BIND_ADDRESS:-127.0.0.1}:8088:8080');
    expect(backend).toContain('"--no-proxy-headers"');
    for (const config of [nginxTemplate, edgeNginx]) {
      expect(config).toContain("proxy_set_header X-Real-IP $remote_addr;");
      expect(config).not.toContain("proxy_set_header X-Real-IP $http_");
    }
  });

  it("搜索入口和静态公开页面独立于工作台登录态，私有页面不允许缓存", () => {
    const workspace = readFileSync(resolve(root, "deploy/volcengine/toc-workspace-nginx.conf"), "utf8");
    expect(nginxTemplate).toMatch(/location = \/ \{\s*proxy_pass http:\/\/toc-workspace:8080\/workspace\/;\s*\}/);
    for (const path of ["/robots.txt", "/sitemap.xml"]) {
      expect(nginxTemplate).toContain("location = " + path + " {");
      expect(workspace).toContain("location = " + path + " {");
    }
    for (const path of ["/workspace/", "/workspace/docs/", "/workspace/models/"]) {
      expect(workspace).toContain("location = " + path + " {");
    }
    const fallback = workspace.slice(workspace.indexOf("location ^~ /workspace/ {"));
    expect(fallback).toContain("try_files /app/index.html =404;");
    expect(fallback).toContain('Cache-Control "no-store"');
    expect(fallback).toContain('X-Robots-Tag "noindex, nofollow"');
    expect(fallback).toContain('Referrer-Policy "no-referrer"');
  });
});

describe("model request body limits", () => {
  it("does not let the user edge impose a lower Base64 limit than the HTTPS gateway", () => {
    expect(nginxTemplate).toContain("client_max_body_size 210m;");
    expect(edgeNginx).toContain("client_max_body_size 210m;");
  });

  it("keeps video model aliases and upstream ids out of public build arguments", () => {
    expect(compose).not.toContain("VITE_VIDEO_MODELS");
    expect(compose).not.toContain("doubao-seedance-2.0|Doubao-Seedance-2.0");
    expect(compose).not.toContain("doubao-seedance-2-0-260128");
  });
});

describe("long-running model relay", () => {
  function location(config: string, route: string) {
    const start = config.indexOf(`location ${route} {`);
    expect(start).toBeGreaterThanOrEqual(0);
    const end = config.indexOf("\n    }", start);
    return config.slice(start, end);
  }

  it("keeps both proxy layers above the maximum model read window without replay", () => {
    for (const config of [nginxTemplate, edgeNginx]) {
      for (const route of ["= /v1/images/generations", "= /api/v3/contents/generations/tasks"]) {
        const block = location(config, route);
        expect(block).toContain("proxy_read_timeout 3660s;");
        expect(block).toContain("proxy_connect_timeout 10s;");
        expect(block).toContain("proxy_next_upstream off;");
      }
      expect(location(config, "= /v1/images/generations")).toContain("proxy_ignore_client_abort on;");
      expect(location(config, "= /v1/images/generations")).toContain("proxy_buffering off;");
    }
    // Payment isolation and its short timeout remain unchanged.
    expect(callbackLocation()).toContain("proxy_read_timeout 30s;");
  });
});
