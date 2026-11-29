import {spawn, type ChildProcess} from 'node:child_process';
import {createHash} from 'node:crypto';
import {mkdirSync, writeFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {expect, test, type Page} from '@playwright/test';

const root = resolve(process.cwd(), '..');
const python = resolve(root, '.venv', 'Scripts', 'python.exe');
const baseSha = '470c13261a0a2474cda709645381a7779165083a';
const port = 8001;
let api: ChildProcess;
let worker: ChildProcess;
let runData = '';

function childEnv(): NodeJS.ProcessEnv {
  const env = {...process.env};
  for (const name of ['GH_TOKEN', 'STAGE0_MODEL_KEY', 'STAGE0_MODEL_URL', 'STAGE0_MODEL_NAME']) {
    delete env[name];
  }
  env.AGENTFORGE_PROVIDER = 'chat_completions';
  env.AGENTFORGE_DATA_DIR = runData;
  return env;
}

function startApi(): ChildProcess {
  return spawn(python, ['-m', 'uvicorn', 'agentforge.api:create_app', '--factory', '--host', '127.0.0.1', '--port', String(port)], {
    cwd: root, env: childEnv(), stdio: 'ignore',
  });
}

async function waitApi(): Promise<void> {
  const until = Date.now() + 30_000;
  while (Date.now() < until) {
    try {
      if ((await fetch(`http://127.0.0.1:${port}/runs`)).ok) return;
    } catch { /* API is still starting. */ }
    await new Promise(resolvePromise => setTimeout(resolvePromise, 250));
  }
  throw new Error('Local API did not start');
}

async function stop(child: ChildProcess): Promise<void> {
  if (child.exitCode !== null) return;
  if (process.platform === 'win32') {
    await new Promise<void>((resolvePromise, reject) => {
      const killer = spawn('taskkill', ['/PID', String(child.pid), '/T', '/F'], {stdio: 'ignore'});
      killer.once('exit', code => code === 0 ? resolvePromise() : reject(new Error('Process tree stop failed')));
      killer.once('error', reject);
    });
  } else {
    child.kill();
  }
  await expect.poll(() => child.exitCode !== null || child.signalCode !== null, {timeout: 10_000}).toBe(true);
}

async function waitForStatus(runId: string): Promise<Record<string, unknown>> {
  const until = Date.now() + 15 * 60_000;
  while (Date.now() < until) {
    const response = await fetch(`http://127.0.0.1:${port}/runs/${runId}`);
    const run = await response.json() as Record<string, unknown>;
    if (run.status === 'awaiting_approval') return run;
    if (['failed', 'needs_attention', 'cancelled'].includes(String(run.status))) {
      throw new Error(`Real run stopped before approval: ${String(run.status)} (${String(run.error)})`);
    }
    await new Promise(resolvePromise => setTimeout(resolvePromise, 2000));
  }
  throw new Error('Real run exceeded the 15-minute stage deadline');
}

test.beforeAll(async () => {
  if (!process.env.AGENTFORGE_MODEL_URL || !process.env.AGENTFORGE_MODEL_MODEL || !process.env.AGENTFORGE_MODEL_KEY) {
    throw new Error('Live verification requires the documented model settings');
  }
  if (!process.env.AGENTFORGE_TOOL_IMAGE?.startsWith('sha256:')) {
    throw new Error('Live verification requires the immutable stage2 image ID');
  }
  runData = join(root, '.agentforge', `stage4-live-${Date.now()}`);
  mkdirSync(runData, {recursive: true});
  api = startApi();
  await waitApi();
  worker = spawn(python, ['-m', 'agentforge.worker'], {cwd: root, env: childEnv(), stdio: 'ignore'});
});

test.afterAll(async () => {
  if (worker) await stop(worker);
  if (api) await stop(api);
});

test('real Issue run is inspectable, approvable and persistent after API restart', async ({page}: {page: Page}) => {
  await page.goto('/');
  await page.getByRole('button', {name: '创建任务'}).click();
  await expect.poll(() => page.evaluate(() => localStorage.getItem('run')), {timeout: 15_000}).toBeTruthy();
  const runId = await page.evaluate(() => localStorage.getItem('run'));
  expect(runId).toBeTruthy();
  const run = await waitForStatus(runId!);
  expect(run.provider).toBe('chat_completions');

  const reviewResponse = await page.request.get(`/runs/${runId}/review`);
  expect(reviewResponse.ok()).toBeTruthy();
  const review = await reviewResponse.json();
  expect(review.artifacts).toHaveLength(4);
  const artifacts = review.artifacts as Array<{node: string; content: {base_sha: string; simulated: boolean; result: Record<string, any>}}>;
  expect(artifacts.every(item => item.content.simulated === false)).toBeTruthy();
  expect(artifacts.every(item => item.content.base_sha === baseSha)).toBeTruthy();
  const coder = artifacts.find(item => item.node === 'coder')!;
  expect(coder.content.result.base_sha).toBe(baseSha);
  expect(String(coder.content.result.diff).startsWith('diff --git ')).toBeTruthy();
  expect(String(coder.content.result.diff).length).toBeGreaterThan(50);
  const tester = artifacts.find(item => item.node === 'tester')!;
  const checks = Object.values(tester.content.result).filter(value => value && typeof value === 'object') as Array<Record<string, unknown>>;
  expect(checks.length).toBeGreaterThan(0);
  expect(checks.every(check => check.exit_code === 0)).toBeTruthy();
  expect(artifacts.find(item => item.node === 'reviewer')?.content.result.approved).toBe(true);

  const events = await (await page.request.get(`/runs/${runId}/events?limit=100`)).json() as Array<{kind: string; data: Record<string, any>}>;
  const usage = events.find(event => event.kind === 'model_usage')?.data;
  expect(usage?.calls).toBeGreaterThan(0);
  const body = await page.locator('body').innerText();
  expect(body).toContain(baseSha);
  expect(body).toContain('diff --git a/app.py');
  expect(body).toContain('"exit_code": 0');
  await page.screenshot({path: resolve(root, 'docs/stage4/evidence/live-page.png'), fullPage: true});

  await page.getByRole('button', {name: '批准当前摘要'}).click();
  await expect(page.locator('article')).toContainText('已批准，等待阶段5发布器');
  const digest = review.digest as string;
  const oldApiPid = api.pid;
  await stop(api);
  await expect.poll(async () => {
    try { await fetch(`http://127.0.0.1:${port}/runs`); return false; } catch { return true; }
  }, {timeout: 10_000}).toBe(true);
  api = startApi();
  expect(api.pid).not.toBe(oldApiPid);
  await waitApi();
  await page.reload();
  await expect(page.locator('article')).toContainText('已批准，等待阶段5发布器');
  const persisted = await (await page.request.get(`/runs/${runId}/review`)).json();
  expect(persisted.approval.digest).toBe(digest);
  expect(persisted.approval.approved).toBe(1);

  const summary = {
    status: run.status,
    provider: run.provider,
    issue: 'https://github.com/zzzy7c/test/issues/1',
    base_sha: baseSha,
    model: process.env.AGENTFORGE_MODEL_MODEL,
    calls: usage.calls,
    usage: (usage.records ?? []).map((record: Record<string, any>) => ({call: record.call, usage: record.usage, error: record.error})),
    nodes: artifacts.map(item => ({node: item.node, simulated: item.content.simulated, base_sha: item.content.base_sha})),
    diff_sha256: createHash('sha256').update(String(coder.content.result.diff)).digest('hex'),
    diff_length: String(coder.content.result.diff).length,
    checks: Object.fromEntries(Object.entries(tester.content.result).map(([name, value]) => [name, (value as Record<string, unknown>).exit_code])),
    reviewer_approved: true,
    artifacts,
    events,
    run_id: runId,
    api_pids: [oldApiPid, api.pid],
    approval_digest: digest,
    approval_persisted_after_api_restart: persisted.approval.digest === digest,
    publication_performed: false,
  };
  writeFileSync(resolve(root, 'docs/stage4/evidence/live-page.json'), JSON.stringify(summary, null, 2), {encoding: 'utf8'});
});
