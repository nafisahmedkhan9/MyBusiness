import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // The legal pages are plain HTML, so they can be read without running the app.
  build: { rolldownOptions: { input: ["index.html", "privacy.html", "data-deletion.html"] } },
  server: {
    port: 5173,
    strictPort: true,
    // Same origin for the browser, so the session cookie needs no CORS setup.
    proxy: { "/api": process.env.API_URL ?? "http://127.0.0.1:8000" },
  },
});
