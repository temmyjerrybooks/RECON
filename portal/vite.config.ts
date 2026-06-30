import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";

// Frontend deploys to Cloudflare Pages; the API base URL is injected at build
// time via VITE_API_BASE (see .env.example). In dev we proxy /api to the local
// FastAPI server so cookies/same-origin behave like production.
export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": path.resolve(__dirname, "src") } },
  build: {
    // Keep the heavy charting dependency (recharts + its d3 transitive deps) in its
    // own vendor chunk, separate from the React runtime. Combined with lazy-loading
    // the chart views (see App.tsx), recharts is fetched only when a chart view is
    // opened, and no single chunk trips the size warning.
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (!id.includes("node_modules")) return undefined;
          if (/[\\/]node_modules[\\/](recharts|d3-|victory-|internmap|decimal\.js)/.test(id))
            return "recharts";
          if (/[\\/]node_modules[\\/](react|react-dom|react-router|scheduler)/.test(id))
            return "react";
          return undefined;
        },
      },
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: process.env.VITE_DEV_API_TARGET ?? "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});
