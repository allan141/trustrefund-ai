import { defineConfig } from '@playwright/test';
import path from 'node:path';

const python = process.platform === 'win32' ? '.venv\\Scripts\\python.exe' : '.venv/bin/python';
export default defineConfig({
  testDir: './tests',
  fullyParallel: false,
  workers: 1,
  timeout: 90_000,
  expect: { timeout: 15_000 },
  outputDir: 'test-results',
  use: { baseURL: 'http://127.0.0.1:5174', channel: 'chrome', trace: 'off' },
  webServer: [
    { command: `${python} frontend/tests/backend.py`, cwd: path.resolve('..'), port: 8002, timeout: 90_000 },
    { command: 'npm run dev -- --port 5174 --bypass-lock', env: { TRUSTREFUND_API_ORIGIN: 'http://127.0.0.1:8002' },
      port: 5174, timeout: 40_000 },
  ],
});
