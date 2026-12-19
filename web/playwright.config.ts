import { defineConfig } from "@playwright/test";
export default defineConfig({
  use: { channel: "chrome", baseURL: "http://127.0.0.1:8765", locale: "en-IN" },
  webServer: {
    command: "cd .. && .venv/bin/python -m backend.dashboard",
    url: "http://127.0.0.1:8765",
    reuseExistingServer: true,
  },
  projects: [320, 360, 390, 768, 1366].map((width) => ({
    name: String(width),
    use: { viewport: { width, height: 850 } },
  })),
});
