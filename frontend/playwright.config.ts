import { defineConfig } from "@playwright/test";
export default defineConfig({
  use: { baseURL: "http://127.0.0.1:3012", channel: "chrome" },
  webServer: {
    command: "npm run start -- --hostname 127.0.0.1 --port 3012",
    url: "http://127.0.0.1:3012",
    reuseExistingServer: false,
  },
  testDir: "tests",
  timeout: 75000,
  expect: { timeout: 12000 },
});
