import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => ({
  base: mode === "production" ? "/workspace/" : "/",
  // One shared, cacheable asset per provider, even on a long pre-rendered model list.
  build: { manifest: true, assetsInlineLimit: 0 },
  plugins: [react()],
  server: {
    proxy: {
      "/api/public/": "http://127.0.0.1:8000",
      "/api/customer": "http://127.0.0.1:8000",
      "/v1": "http://127.0.0.1:8000",
    },
  },
}));
