import { defineConfig } from "vite";
import { tanstackStart } from "@tanstack/react-start/plugin/vite";
import viteReact from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import tsConfigPaths from "vite-tsconfig-paths";

const devPort = Number(process.env["STUDYLAB_WEB_DEV_PORT"] ?? 18515);

// StudyLab is client-rendered: all learning data lives in the browser. SPA mode prerenders one
// HTML shell so the release is a static directory that any web server can host.
export default defineConfig({
  server: { host: "127.0.0.1", port: devPort, strictPort: true },
  preview: { host: "127.0.0.1", port: devPort, strictPort: true },
  css: { transformer: "lightningcss" },
  resolve: {
    dedupe: [
      "react",
      "react-dom",
      "react/jsx-runtime",
      "react/jsx-dev-runtime",
      "@tanstack/react-query",
      "@tanstack/query-core",
    ],
  },
  plugins: [
    tailwindcss(),
    tsConfigPaths({ projects: ["./tsconfig.json"] }),
    tanstackStart({
      server: { entry: "server" },
      importProtection: {
        behavior: "error",
        client: { files: ["**/server/**"], specifiers: ["server-only"] },
      },
      spa: { enabled: true, prerender: { outputPath: "/_shell.html", crawlLinks: false } },
    }),
    viteReact(),
  ],
});
