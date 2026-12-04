import { spawn, type ChildProcess } from 'node:child_process';
import { mkdtemp, writeFile } from 'node:fs/promises';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';

const root = path.resolve('..');
const runId = process.env.TRUSTREFUND_E2E_RUN_ID;
if (!runId || !/^[0-9a-f-]{36}$/i.test(runId)) throw new Error('Playwright run ID is missing.');
const statePath = path.join(os.tmpdir(), `trustrefund-e2e-${runId}.json`);
const temporaryDirectory = await mkdtemp(path.join(os.tmpdir(), 'trustrefund-e2e-'));
const children: ChildProcess[] = [];
const output = new Map<ChildProcess, string>();

async function assertPortAvailable(port: number) {
  await new Promise<void>((resolve, reject) => {
    const server = net.createServer();
    server.once('error', () => reject(new Error(`Port ${port} is already in use; refusing to reuse an unrelated service.`)));
    server.listen(port, '127.0.0.1', () => server.close(error => error ? reject(error) : resolve()));
  });
}

function start(command: string, args: string[], cwd: string, env: NodeJS.ProcessEnv) {
  const child = spawn(command, args, { cwd, env, windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'] });
  children.push(child);
  output.set(child, '');
  for (const stream of [child.stdout, child.stderr]) {
    stream?.on('data', (chunk: Buffer) => {
      const current = output.get(child) ?? '';
      output.set(child, `${current}${chunk.toString()}`.slice(-4000));
    });
  }
  child.on('error', error => output.set(child, `${output.get(child)}\n${error.message}`.slice(-4000)));
  return child;
}

async function ready(url: string, child: ChildProcess, timeoutMs: number) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) throw new Error(`Test service exited early:\n${output.get(child)}`);
    try {
      const response = await fetch(url, { signal: AbortSignal.timeout(1000) });
      if (response.ok) return;
    } catch { /* The local process is still starting. */ }
    await new Promise(resolve => setTimeout(resolve, 250));
  }
  throw new Error(`Timed out waiting for a local test service:\n${output.get(child)}`);
}

async function stop(child: ChildProcess) {
  if (child.exitCode !== null || child.killed) return;
  if (process.platform === 'win32' && child.pid) {
    await new Promise<void>(resolve => {
      const taskkill = spawn('taskkill', ['/PID', String(child.pid), '/T', '/F'], { windowsHide: true, stdio: 'ignore' });
      taskkill.once('exit', () => resolve());
      taskkill.once('error', () => resolve());
    });
  } else {
    child.kill('SIGTERM');
    await Promise.race([
      new Promise<void>(resolve => child.once('exit', () => resolve())),
      new Promise<void>(resolve => setTimeout(resolve, 5000)),
    ]);
    if (child.exitCode === null && child.pid) process.kill(child.pid, 'SIGKILL');
  }
}

try {
  await assertPortAvailable(8002);
  await assertPortAvailable(5174);
  const python = process.platform === 'win32'
    ? path.join(root, '.venv', 'Scripts', 'python.exe')
    : path.join(root, '.venv', 'bin', 'python');
  const backend = start(python, ['frontend/tests/backend.py'], root, process.env);
  const frontend = start(process.execPath, ['./node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--port', '5174', '--bypass-lock'],
    path.resolve('.'), { ...process.env, TRUSTREFUND_API_ORIGIN: 'http://127.0.0.1:8002' });
  await ready('http://127.0.0.1:8002/health/live', backend, 90_000);
  await ready('http://127.0.0.1:5174/', frontend, 40_000);
  await writeFile(statePath, JSON.stringify({ pids: children.map(child => child.pid).filter(Boolean), temporaryDirectory }));
} catch (error) {
  await Promise.all(children.map(stop));
  throw error;
}

export default async function globalSetup() {}
