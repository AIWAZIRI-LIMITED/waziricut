import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The built files are committed, so users of the editor do not need Node.
export default defineConfig({
  plugins: [react()],
  build: { outDir: "../waziricut/web", emptyOutDir: true },
  server: { proxy: { "/api": "http://127.0.0.1:8765" } },
});
