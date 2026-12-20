import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const isWebBuild = process.env.VITE_BUILD_TARGET === "web";

export default defineConfig({
  plugins: [react()],
  base: isWebBuild ? "/" : "./",
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: {
      "/api": "http://127.0.0.1:8741",
    },
  },
  preview: {
    host: "127.0.0.1",
    port: 4173,
    strictPort: true,
    proxy: {
      "/api": "http://127.0.0.1:8741",
    },
  },
  test: {
    globals: true,
    environment: "jsdom",
    setupFiles: "./tests/setup.ts",
    css: true,
  },
});
