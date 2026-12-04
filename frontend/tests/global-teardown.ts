import { execFileSync } from 'node:child_process';
import { readFile, rm } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

export default async function globalTeardown() {
  const runId = process.env.TRUSTREFUND_E2E_RUN_ID;
  if (!runId || !/^[0-9a-f-]{36}$/i.test(runId)) return;
  const statePath = path.join(os.tmpdir(), `trustrefund-e2e-${runId}.json`);
  try {
    const state = JSON.parse(await readFile(statePath, 'utf8')) as { pids: number[]; temporaryDirectory: string };
    for (const pid of state.pids) {
      try {
        if (process.platform === 'win32') execFileSync('taskkill', ['/PID', String(pid), '/T', '/F'], { stdio: 'ignore' });
        else process.kill(pid, 'SIGTERM');
      } catch { /* The test service already exited. */ }
    }
    await rm(state.temporaryDirectory, { recursive: true, force: true });
  } catch { /* Setup may fail before it writes the state file. */ }
  await rm(statePath, { force: true });
  await rm(path.resolve('../frontend-local/e2e-credentials.json'), { force: true });
}
