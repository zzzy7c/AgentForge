import {type ChildProcess} from 'node:child_process';
import {createServer} from 'node:net';
import {expect, type Page} from '@playwright/test';

export async function assertPortAvailable(port: number): Promise<void> {
  await new Promise<void>((resolve, reject) => {
    const probe = createServer();
    probe.once('error', () => reject(new Error(`Live verification port ${port} is occupied; refusing to use another service`)));
    probe.listen({host: '127.0.0.1', port, exclusive: true}, () => {
      probe.close(error => error ? reject(error) : resolve());
    });
  });
}

export async function waitForApi(child: ChildProcess, origin: string, instance: string): Promise<void> {
  let spawnError = false;
  const onError = () => { spawnError = true; };
  child.on('error', onError);
  try {
    const until = Date.now() + 30_000;
    while (Date.now() < until) {
      if (spawnError || child.exitCode !== null || child.signalCode !== null) {
        throw new Error('Live API child failed before instance verification');
      }
      let response: Response | undefined;
      try {
        response = await fetch(`${origin}/__fixture/identity`, {signal: AbortSignal.timeout(1000)});
      } catch { /* Only connection failures are retried during startup. */ }
      if (response) {
        const identity = response.ok ? await response.json().catch(() => null) : null;
        if (!identity || identity.instance !== instance || !Number.isInteger(identity.pid)) {
          throw new Error('Live API instance mismatch; refusing to use another service');
        }
        if (spawnError || child.exitCode !== null || child.signalCode !== null) {
          throw new Error('Live API child exited during instance verification');
        }
        return;
      }
      await new Promise(resolve => setTimeout(resolve, 100));
    }
    throw new Error('Live API did not start within 30 seconds');
  } finally {
    child.off('error', onError);
  }
}

export async function waitForMaterials(page: Page, baseSha: string, calls: number): Promise<void> {
  await expect(page.locator('article h2')).toHaveText('awaiting_approval', {timeout: 15_000});
  const materials = page.locator('article');
  await expect(materials).toContainText(baseSha, {timeout: 15_000});
  await expect(materials).toContainText('diff --git a/app.py', {timeout: 15_000});
  await expect(materials).toContainText('"exit_code": 0', {timeout: 15_000});
  await expect(materials).toContainText(`"calls": ${calls}`, {timeout: 15_000});
  await expect(page.getByRole('button', {name: '批准当前摘要'})).toBeEnabled({timeout: 15_000});
  await page.evaluate(() => new Promise<void>(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
}
