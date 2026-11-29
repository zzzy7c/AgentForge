import {defineConfig} from '@playwright/test';

export default defineConfig({
  testDir: 'e2e-harness',
  workers: 1,
  timeout: 30_000,
  reporter: [['json', {outputFile: '../docs/stage4/evidence/harness-review-fixes.json'}]],
  use: {browserName: 'chromium'},
});
