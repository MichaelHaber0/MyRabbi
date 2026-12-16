// Regenerates docs/screenshots/reviewer_app/*.png from a running DEMO server (synthetic data only).
//   uv run python scripts/reviewer_app.py --demo --workspace /tmp/myrabbi-demo --port 8765 &
//   NODE_PATH=/opt/node-tools/node_modules node scripts/reviewer_app_screenshots.js
const { chromium } = require('playwright');
const path = require('path');
const BASE = process.env.BASE || 'http://127.0.0.1:8765';
const OUT = path.join(__dirname, '..', 'docs', 'screenshots', 'reviewer_app');
const REVIEWER = 'human/DEMO-reviewer-1';
const PASS = 'demo-only-synthetic-passphrase';

(async () => {
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.CHROMIUM || undefined,
    args: ['--no-sandbox'],
  });
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  const shot = (name, full = true) => page.screenshot({ path: path.join(OUT, name), fullPage: full });

  await page.goto(BASE + '/login');
  await shot('01_login.png', false);
  await page.fill('#f-reviewer_id', REVIEWER);
  await page.fill('#f-passphrase', PASS);
  await Promise.all([page.waitForNavigation(), page.click('button[type=submit]')]);
  await shot('02_package_list_en.png');

  await page.goto(BASE + '/packages/demo-widget-weekday');
  await shot('03_package_detail_en.png');

  await page.goto(BASE + '/packages/demo-hebrew-question?lang=he');
  await shot('04_package_detail_he_rtl.png');
  await page.goto(BASE + '/packages/demo-hebrew-question?lang=en'); // restore UI language

  // Approval: edit the draft into the reviewer's own words, cite the source, sign with the passphrase.
  await page.goto(BASE + '/packages/demo-widget-weekday#approve');
  await page.fill('#f-answer_text', 'DEMO wording written by the demo reviewer: permitted on weekdays only.');
  await page.check('#f-use_0');
  await page.check('#f-own_words');
  await page.fill('#f-passphrase', PASS);
  await Promise.all([page.waitForNavigation(), page.click('button:has-text("Sign and approve")')]);
  await shot('05_approval_confirmation.png');

  await page.goto(BASE + '/answers/demo-already-approved');
  await shot('06_revocation_view.png');

  const mobile = await browser.newContext({
    viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true,
  });
  const m = await mobile.newPage();
  await m.goto(BASE + '/login');
  await m.fill('#f-reviewer_id', REVIEWER);
  await m.fill('#f-passphrase', PASS);
  await Promise.all([m.waitForNavigation(), m.click('button[type=submit]')]);
  await m.screenshot({ path: path.join(OUT, '07_package_list_mobile.png'), fullPage: true });
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
