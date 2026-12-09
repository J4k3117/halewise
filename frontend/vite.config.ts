// SPDX-License-Identifier: AGPL-3.0-only

import { fileURLToPath } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import type { ProxyOptions } from "vite";
import { configDefaults, defineConfig } from "vitest/config";

/** Repository root (the API types are generated from `../contracts/`). */
const repoRoot = fileURLToPath(new URL("..", import.meta.url));

/** Backend that `/api` is proxied to in `npm run dev` and `npm run preview`. */
const backendUrl = process.env.HALEWISE_BACKEND_URL ?? "http://127.0.0.1:8000";

const proxy: Record<string, ProxyOptions> = {
  // SSE (coach turns, /api/system/events) streams through the proxy unbuffered.
  "/api": { target: backendUrl, changeOrigin: true },
};

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy,
    fs: { allow: [repoRoot] },
  },
  preview: {
    port: 4173,
    proxy,
  },
  build: {
    target: "es2023",
    sourcemap: true,
  },
  test: {
    // Features and translations register through `import.meta.glob`; the persistent module cache
    // does not notice new files behind a glob (a new feature's translations went missing), so it stays off.
    fsModuleCache: false,
    projects: [
      {
        extends: true,
        test: {
          name: "dom",
          environment: "jsdom",
          include: ["src/**/*.test.{ts,tsx}"],
          setupFiles: ["./src/test/setup.ts"],
          // CSS is stubbed in tests, except the theme presets (the theme test reads them `?raw`).
          css: { include: [/src\/lib\/theme\/themes\.css/] },
          exclude: [...configDefaults.exclude],
        },
      },
      {
        extends: true,
        test: {
          name: "node",
          environment: "node",
          include: ["tests/**/*.test.ts"],
        },
      },
    ],
  },
});
