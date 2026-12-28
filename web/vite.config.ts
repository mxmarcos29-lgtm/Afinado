import { svelte } from "@sveltejs/vite-plugin-svelte";
import { defineConfig } from "vitest/config";

const nas = process.env.NAS ?? "http://127.0.0.1:8420";
export default defineConfig({
  plugins: [svelte()],
  build: { target: "es2022", assetsInlineLimit: 0 },
  server: { proxy: { "/api": nas, "/midia": nas, "/ws": { target: nas, ws: true } } },
});
