// Renders design/bot-avatar.svg to design/bot-avatar.png (512x512), the logo of the GitHub App
// grundschutz-docs-sync (upload by hand under the app's Display information; badge background #18130D).
// Needs Playwright (see ci.yml): node design/render-bot-avatar.cjs [outFile]
const fs = require('fs');
const path = require('path');
const { webkit } = require(require.resolve('@playwright/test', { paths: [process.env.PW_DIR || __dirname] }));
(async () => {
  const out = process.argv[2] || path.join(__dirname, 'bot-avatar.png');
  const svg = fs.readFileSync(path.join(__dirname, 'bot-avatar.svg'), 'utf8');
  const browser = await webkit.launch();
  const page = await browser.newPage({ viewport: { width: 512, height: 512 }, deviceScaleFactor: 1 });
  await page.setContent(`<html><body style="margin:0">${svg}</body></html>`);
  await page.locator('svg').screenshot({ path: out });
  await browser.close();
})();
