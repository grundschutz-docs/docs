// Renders a bot avatar SVG to a PNG (512x512), the logo of a GitHub App of the organisation (upload by hand
// under the app's Display information; badge background #18130D):
//   design/bot-avatar.svg          grundschutz-docs-sync (sync pull requests and the data export)
//   design/bot-avatar-freigabe.svg grundschutz-docs-freigabe (release pull requests in grundschutz-docs/catalog)
// Needs Playwright (see ci.yml): node design/render-bot-avatar.cjs [name] [outFile]
// name is the file name without .svg, bot-avatar by default; outFile is design/<name>.png by default.
const fs = require('fs');
const path = require('path');
const { webkit } = require(require.resolve('@playwright/test', { paths: [process.env.PW_DIR || __dirname] }));
(async () => {
  const name = process.argv[2] || 'bot-avatar';
  if (!/^[a-z0-9-]+$/.test(name)) throw new Error(`unexpected avatar name: ${name}`);
  const out = process.argv[3] || path.join(__dirname, `${name}.png`);
  const svg = fs.readFileSync(path.join(__dirname, `${name}.svg`), 'utf8');
  const browser = await webkit.launch();
  const page = await browser.newPage({ viewport: { width: 512, height: 512 }, deviceScaleFactor: 1 });
  await page.setContent(`<html><body style="margin:0">${svg}</body></html>`);
  await page.locator('svg').screenshot({ path: out });
  await browser.close();
})();
