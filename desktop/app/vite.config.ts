import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import { devBridge } from "./bridge/vite-bridge";

// Tauri expects a fixed port; the window loads http://127.0.0.1:1420 in dev.
// The dev bridge (POST /rpc) starts the real Python service for the browser.
export default defineConfig({
  plugins: [react(), devBridge()],
  clearScreen: false,
  server: {
    port: 1420,
    strictPort: true,
    host: "127.0.0.1",
    watch: { ignored: ["**/src-tauri/**"] },
  },
  build: {
    target: "chrome110",
    sourcemap: false,
    chunkSizeWarningLimit: 1400,
  },
});
