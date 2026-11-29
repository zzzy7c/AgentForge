import {spawn, type ChildProcess} from 'node:child_process';
import {once} from 'node:events';
import {createServer, type Server} from 'node:http';
import {expect, test} from '@playwright/test';
import {assertPortAvailable, waitForApi, waitForMaterials} from '../test-support/live-harness';

async function listen(server: Server): Promise<number> {
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  return (server.address() as {port: number}).port;
}

async function close(server: Server): Promise<void> {
  server.closeAllConnections();
  await new Promise<void>(resolve => server.close(() => resolve()));
}

async function idle(): Promise<ChildProcess> {
  const child = spawn(process.execPath, ['-e', 'setInterval(()=>{},1000)'], {stdio: 'ignore'});
  await once(child, 'spawn');
  return child;
}

async function stop(child: ChildProcess): Promise<void> {
  const exited = once(child, 'exit');
  child.kill();
  await exited;
}

test('occupied port fails without any requests or mutations to the existing service', async () => {
  let requests = 0;
  const server = createServer((_, response) => { requests++; response.end('existing service'); });
  const port = await listen(server);
  try {
    await expect(assertPortAvailable(port)).rejects.toThrow('occupied');
    expect(requests).toBe(0);
  } finally { await close(server); }
  await assertPortAvailable(port);
});

test('foreign response after preflight is rejected before mutations', async () => {
  const methods: string[] = [];
  const server = createServer((request, response) => {
    methods.push(request.method!);
    response.setHeader('Content-Type', 'application/json');
    response.end(JSON.stringify({instance: 'foreign', pid: 123}));
  });
  const port = await listen(server);
  const child = await idle();
  try {
    await expect(waitForApi(child, `http://127.0.0.1:${port}`, 'expected')).rejects.toThrow('instance mismatch');
    expect(methods).toEqual(['GET']);
  } finally { await stop(child); await close(server); }
});

test('exited API child is rejected even when another server responds successfully', async () => {
  const server = createServer((_, response) => {
    response.setHeader('Content-Type', 'application/json');
    response.end(JSON.stringify({instance: 'expected', pid: 123}));
  });
  const port = await listen(server);
  const child = spawn(process.execPath, ['-e', 'process.exit(1)'], {stdio: 'ignore'});
  await once(child, 'exit');
  try {
    await expect(waitForApi(child, `http://127.0.0.1:${port}`, 'expected')).rejects.toThrow('child failed');
  } finally { await close(server); }
});

test('only matching instance identity with a live child is accepted', async () => {
  const server = createServer((_, response) => {
    response.setHeader('Content-Type', 'application/json');
    response.end(JSON.stringify({instance: 'expected', pid: 123}));
  });
  const port = await listen(server);
  const child = await idle();
  try { await waitForApi(child, `http://127.0.0.1:${port}`, 'expected'); }
  finally { await stop(child); await close(server); }
});

test('materials wait tolerates staggered rendering after the backend is already complete', async ({page}) => {
  await page.setContent('<article><h2>running</h2></article>');
  await page.evaluate(() => {
    setTimeout(() => { document.querySelector('article h2')!.textContent = 'awaiting_approval'; }, 150);
    setTimeout(() => {
      const pre = document.createElement('pre');
      pre.textContent = 'base-verified diff --git a/app.py "exit_code": 0';
      document.querySelector('article')!.append(pre);
    }, 300);
    setTimeout(() => {
      const pre = document.createElement('pre'); pre.textContent = '"calls": 5';
      const button = document.createElement('button'); button.textContent = '批准当前摘要';
      document.querySelector('article')!.append(pre, button);
    }, 500);
  });
  await waitForMaterials(page, 'base-verified', 5);
  await expect(page.getByRole('button', {name: '批准当前摘要'})).toBeEnabled();
});
