/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

declare const process: { env: Record<string, string | undefined> };

export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": process.env.API_PROXY ?? "http://localhost:8000" } },
  test: { environment: "jsdom" },
});
