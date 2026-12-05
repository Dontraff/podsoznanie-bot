import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

// duocode — боевой мини-апп на duocode.ru/podsoznanie.bot
const OUT_DIR: Record<string, string> = { duocode: "dist-duocode" };

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "");
  const outDir = OUT_DIR[mode];
  return {
    plugins: [react()],
    base: outDir ? "/podsoznanie.bot/" : env.VITE_BASE || "/",
    build: { outDir: outDir ?? "dist" },
    server: {
      port: 5173,
      proxy: { "/api": "http://127.0.0.1:8000" },
    },
  };
});
