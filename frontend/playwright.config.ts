import { defineConfig } from '@playwright/test';
import path from 'node:path';
import { randomUUID } from 'node:crypto';

process.env.TRUSTREFUND_E2E_RUN_ID ??= randomUUID();
export default defineConfig({
  testDir: './tests',
  fullyParallel: false,
  workers: 1,
  timeout: 90_000,
  expect: { timeout: 15_000 },
  outputDir: 'test-results',
  use: { baseURL: 'http://127.0.0.1:5174', channel: 'chrome', trace: 'off' },
  globalSetup: path.resolve('tests/global-setup.ts'),
  globalTeardown: path.resolve('tests/global-teardown.ts'),
});
