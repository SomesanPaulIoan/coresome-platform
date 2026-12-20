import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  root: "workspace",
  base: "/workspace-ui/",
  plugins: [react()],
  build: {
    outDir: "../workspace-dist",
    emptyOutDir: true,
    assetsInlineLimit: 0,
    sourcemap: false,
    target: "es2021"
  }
});
