import {defineConfig} from '@playwright/test';

export default defineConfig({
  testDir: 'e2e',
  workers: 1,
  reporter: [['json', {outputFile: '../docs/stage4/evidence/browser.json'}]],
  use: {baseURL: 'http://127.0.0.1:8000'},
  projects: [
    {name: 'chromium', use: {browserName: 'chromium'}},
    {name: 'firefox', use: {browserName: 'firefox'}},
    {name: 'webkit', use: {browserName: 'webkit'}},
  ],
  webServer: {
    command: '..\\.venv\\Scripts\\python.exe ..\\scripts\\stage4_browser_fixture.py',
    url: 'http://127.0.0.1:8000',
    reuseExistingServer: false,
  },
});
