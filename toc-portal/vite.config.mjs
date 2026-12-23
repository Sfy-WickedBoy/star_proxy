import { URL } from "node:url";
import { readFile } from "node:fs/promises";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => ({
  base: mode === "production" ? "/workspace/" : "/",
  // One shared, cacheable asset per provider, even on a long pre-rendered model list.
  build: { manifest: true, assetsInlineLimit: 0 },
  plugins: [react(), {
    name: "local-client-docs",
    configureServer(server) {
      // Match the standalone guide route served by the workspace Nginx container.
      server.middlewares.use((request, response, next) => {
        const url = new URL(request.url || "/", "http://localhost");
        if (url.pathname === "/workspace/guide") {
          response.writeHead(308, { Location: "/workspace/guide/" + url.search });
          return response.end();
        }
        if (url.pathname.startsWith("/workspace/guide/")) {
          const file = url.pathname.slice("/workspace/guide/".length) || "index.html";
          request.url = "/guide/" + file + url.search;
        }
        next();
      });
      // Production serves this same file through the console at the site root.
      server.middlewares.use("/docs/client-api.html", async (_request, response, next) => {
        try {
          const html = await readFile(new URL("../public/docs/client-api.html", import.meta.url));
          response.setHeader("Content-Type", "text/html; charset=utf-8");
          response.end(html);
        } catch (error) {
          next(error);
        }
      });
    },
  }],
  server: {
    proxy: {
      "/api/public/": "http://127.0.0.1:8000",
      "/api/customer": "http://127.0.0.1:8000",
      "/v1": "http://127.0.0.1:8000",
    },
  },
}));
