import {defineConfig} from '@playwright/test';

export default defineConfig({
  testDir: 'e2e-live',
  workers: 1,
  timeout: 20 * 60 * 1000,
  expect: {timeout: 15 * 60 * 1000},
  reporter: [['json', {outputFile: '../docs/stage4/evidence/live-browser.json'}]],
  use: {baseURL: 'http://127.0.0.1:8001', browserName: 'chromium'},
});
