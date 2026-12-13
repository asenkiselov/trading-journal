import { defineConfig } from '@playwright/test';

// Tests the built screens served by the backend, the way the real copy runs.
export default defineConfig({
  testDir: 'e2e',
  use: { baseURL: process.env.E2E_BASE_URL ?? 'http://127.0.0.1:8000' },
});
