/// <reference types="vitest/config" />
// Vite config: React, build-time version/API defines, CSP meta injection, chunk groups, dev/preview ports, Vitest.
import react from "@vitejs/plugin-react";
import { readFileSync } from "node:fs";
import { defineConfig, loadEnv, type Plugin } from "vite";

const pkg = JSON.parse(readFileSync(new URL("./package.json", import.meta.url), "utf8")) as { version: string };

/** Build the Content-Security-Policy for an API origin (frame-ancestors must come from a server header). */
export function contentSecurityPolicy(apiOrigin: string): string {
  return [
    "default-src 'self'",
    "script-src 'self'",
    `connect-src 'self' ${apiOrigin}`,
    // 'unsafe-inline' for styles only: React style props, sonner's injected sheet and the effects' inline styles.
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
    "font-src 'self' https://fonts.gstatic.com",
    "img-src 'self' data:",
    "object-src 'none'",
    "base-uri 'none'",
    "form-action 'self'",
  ].join("; ");
}

/** Inject the CSP meta tag into index.html at build time (dev keeps Vite's inline HMR preamble working). */
function cspPlugin(apiOrigin: string): Plugin {
  return {
    name: "risk-radar-csp",
    apply: "build",
    transformIndexHtml() {
      return [
        {
          tag: "meta",
          attrs: { "http-equiv": "Content-Security-Policy", content: contentSecurityPolicy(apiOrigin) },
          injectTo: "head-prepend",
        },
      ];
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "VITE_");
  const apiBase = env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
  const apiOrigin = new URL(apiBase).origin;
  return {
    plugins: [react(), cspPlugin(apiOrigin)],
    define: {
      __APP_VERSION__: JSON.stringify(pkg.version),
    },
    server: { port: 5173, strictPort: true, host: "127.0.0.1" },
    preview: { port: 4173, strictPort: true, host: "127.0.0.1" },
    build: {
      target: "es2023",
      sourcemap: false,
      // The lazily loaded ECharts chunk is ~800 kB; everything on the first paint stays far below this.
      chunkSizeWarningLimit: 850,
      rolldownOptions: {
        output: {
          codeSplitting: {
            groups: [
              { name: "echarts", test: /node_modules[\\/](echarts|zrender|echarts-for-react)[\\/]|src[\\/]lib[\\/]echarts/, priority: 20 },
              {
                name: "vendor",
                test: /node_modules[\\/](react|react-dom|scheduler|react-router|@tanstack|zod|sonner)[\\/]/,
                priority: 10,
              },
            ],
          },
        },
      },
    },
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test/setup.ts"],
      include: ["src/**/*.test.{ts,tsx}"],
      restoreMocks: true,
    },
  };
});
