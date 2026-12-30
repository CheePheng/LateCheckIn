import vue from "@vitejs/plugin-vue";
import { defineConfig } from "vitest/config";

// Relative addresses, so that the page works at any path (GitHub Pages serves it from /LateCheckIn/).
export default defineConfig({
  base: "./",
  plugins: [vue()],
  build: { target: "es2023", assetsInlineLimit: 0 },
  worker: { format: "es" },
  test: { include: ["tests/**/*.test.ts"] },
});
