// Takes a Neo4j Browser screenshot of one query result with headless Chromium (Playwright).
// Used for docs/images/neo4j-browser-*.png. Needs a running stack (make up && make seed) and
// Playwright in the current Node project:  npm i playwright && npx playwright install chromium
//
//   node scripts/snapshots/neo4j-browser.js "<cypher>" <out.png> [wheel-zoom-steps]
//
// Options (environment):
//   CAPTIONS="Passage:id,Document:title"  caption property per label, set through the Results overview style panel
//   FIT=1                                 press "Zoom to fit" before the screenshot
//   ZX, ZY                                mouse position for the wheel zoom (CSS pixels)
// The Neo4j password is read from the repository .env and is never printed.
const path = require('path');
const fs = require('fs');
const { chromium } = require('playwright');

const envFile = path.resolve(__dirname, '..', '..', '.env');
const env = Object.fromEntries(fs.readFileSync(envFile, 'utf8')
  .split('\n').filter((l) => l.includes('=') && !l.startsWith('#'))
  .map((l) => [l.slice(0, l.indexOf('=')), l.slice(l.indexOf('=') + 1)]));
const httpPort = env.NEO4J_HTTP_PORT || '27474';
const boltPort = env.NEO4J_BOLT_PORT || '27687';
const [query, out, zoomArg] = process.argv.slice(2);
if (!query || !out) { console.error('usage: neo4j-browser.js "<cypher>" <out.png> [zoom-steps]'); process.exit(2); }

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 2 });
  await page.goto(`http://127.0.0.1:${httpPort}/browser/?dbms=neo4j://127.0.0.1:${boltPort}`, { waitUntil: 'networkidle' });
  await page.waitForTimeout(3000);
  const pwField = page.locator('input[type="password"]');
  await pwField.waitFor({ timeout: 20000 });
  const user = page.locator('input[data-testid="username"], input[name="username"]');
  if (await user.count()) await user.first().fill('neo4j');
  await pwField.fill(env.PARITY_NEO4J_PASSWORD || '');
  await page.keyboard.press('Enter');
  await page.waitForTimeout(5000);
  const dismiss = page.getByRole('button', { name: 'Dismiss' });
  if (await dismiss.count()) await dismiss.first().click();
  for (let i = 0; i < 3; i++) { // close the welcome and connect frames
    const closeBtn = page.locator('[aria-label="Close"], button[title="Close"]');
    if (await closeBtn.count()) { try { await closeBtn.first().click({ timeout: 2000 }); } catch (e) { /* already gone */ } }
    await page.waitForTimeout(300);
  }
  await page.mouse.click(418, 50); // collapse the Queries sidebar
  await page.waitForTimeout(800);
  await page.mouse.click(700, 102);
  await page.keyboard.type(query);
  await page.getByRole('button', { name: 'Run' }).first().click();
  await page.waitForTimeout(6000);
  for (const pair of (process.env.CAPTIONS || '').split(',').filter(Boolean)) {
    const [label, prop] = pair.split(':');
    const chip = page.getByText(new RegExp(`^${label} \\(\\d+\\)$`)).first();
    if (!(await chip.count())) continue;
    await chip.click();
    await page.waitForTimeout(600);
    await page.getByText(prop, { exact: true }).last().click();
    await page.waitForTimeout(600);
    await page.keyboard.press('Escape');
    await page.mouse.click(1300, 700);
    await page.waitForTimeout(400);
  }
  if (process.env.FIT) { await page.mouse.click(1117, 688); await page.waitForTimeout(1500); }
  await page.mouse.move(parseInt(process.env.ZX || '600', 10), parseInt(process.env.ZY || '520', 10));
  for (let i = 0; i < parseInt(zoomArg || '0', 10); i++) { await page.mouse.wheel(0, -120); await page.waitForTimeout(400); }
  await page.mouse.move(1590, 990);
  await page.waitForTimeout(1500);
  await page.screenshot({ path: out, clip: { x: 13, y: 128, width: 1577, height: 612 } });
  console.log('wrote', out);
  await browser.close();
})().catch((e) => { console.error('error:', e.message); process.exit(1); });
