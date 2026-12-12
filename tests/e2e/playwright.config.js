import { defineConfig } from "@playwright/test";

export default defineConfig({
  testMatch: "**/*.spec.js",
  use: { browserName: "chromium", headless: true },
});
