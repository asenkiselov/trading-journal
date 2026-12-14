import { defineConfig } from '@playwright/test';

// Tests the built screens served by the backend, the way the real copy runs.
export default defineConfig({
  testDir: 'e2e',
  // all tests share one account, and limits are the account's
  workers: 1,
  use: { baseURL: process.env.E2E_BASE_URL ?? 'http://127.0.0.1:8000' },
});
