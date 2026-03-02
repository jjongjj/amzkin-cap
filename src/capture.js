import { chromium } from 'playwright';
import fs from 'fs';
import path from 'path';
import crypto from 'crypto';
import 'dotenv/config';

const CONFIG_PATH = path.resolve('config.json');
const OUTPUT_DIR = path.resolve('output/screenshots');
const USER_DATA_DIR = path.resolve('.chrome-data');

async function loadConfig() {
  if (!fs.existsSync(CONFIG_PATH)) {
    console.error('config.json not found. Please create it first.');
    process.exit(1);
  }
  return JSON.parse(fs.readFileSync(CONFIG_PATH, 'utf-8'));
}

function getExistingPages() {
  if (!fs.existsSync(OUTPUT_DIR)) {
    fs.mkdirSync(OUTPUT_DIR, { recursive: true });
    return new Set();
  }
  const files = fs.readdirSync(OUTPUT_DIR).filter(f => f.endsWith('.png'));
  return new Set(files.map(f => parseInt(f.match(/page_(\d+)/)?.[1], 10)).filter(Boolean));
}

function imageHash(buffer) {
  return crypto.createHash('md5').update(buffer).digest('hex');
}

async function capture() {
  const config = await loadConfig();
  const existingPages = getExistingPages();
  const { start_page, screenshot_delay_ms, kindle_url } = config;

  console.log(`[Capture] Starting from page ${start_page} (captures until end of book)`);
  console.log(`[Capture] Already captured: ${existingPages.size} pages`);

  // Launch browser with persistent context (keeps login session)
  const context = await chromium.launchPersistentContext(USER_DATA_DIR, {
    headless: false,
    channel: 'chrome',
    args: [
      '--hide-crash-restore-bubble',
      '--disable-blink-features=AutomationControlled',
    ],
    bypassCSP: true,
    viewport: { width: 800, height: 1270 },
  });

  const page = context.pages()[0] || await context.newPage();

  // Navigate to Kindle Cloud Reader
  console.log(`[Capture] Navigating to ${kindle_url}`);
  await page.goto(kindle_url, { timeout: 60_000, waitUntil: 'networkidle' });

  // Wait for user to log in if needed
  console.log('[Capture] Please log in to Amazon if prompted.');
  console.log('[Capture] Once you see the book library, open the book you want to capture.');
  console.log('[Capture] Press Enter in this terminal when the book is open and ready...');

  // Wait for user input
  await new Promise(resolve => {
    process.stdin.once('data', resolve);
  });

  console.log('[Capture] Starting page capture...');

  let prevHash = null;
  let duplicateCount = 0;

  for (let pageNum = start_page; ; pageNum++) {
    // Skip already captured pages
    if (existingPages.has(pageNum)) {
      console.log(`[Capture] Page ${pageNum} already exists, skipping.`);
      // Still need to navigate forward
      await page.keyboard.press('ArrowRight');
      await page.waitForTimeout(screenshot_delay_ms);
      continue;
    }

    // Wait for page to stabilize
    await page.waitForTimeout(screenshot_delay_ms);

    // Take screenshot of the full viewport
    const screenshotBuffer = await page.screenshot({ type: 'png' });
    const currentHash = imageHash(screenshotBuffer);

    // Detect duplicate (last page reached)
    if (currentHash === prevHash) {
      duplicateCount++;
      if (duplicateCount >= 3) {
        console.log(`[Capture] Detected end of book at page ${pageNum}. Stopping.`);
        break;
      }
    } else {
      duplicateCount = 0;
    }
    prevHash = currentHash;

    // Save screenshot
    const filename = `page_${String(pageNum).padStart(4, '0')}.png`;
    const filepath = path.join(OUTPUT_DIR, filename);
    fs.writeFileSync(filepath, screenshotBuffer);
    console.log(`[Capture] Saved ${filename}`);

    // Navigate to next page
    await page.keyboard.press('ArrowRight');
  }

  console.log('[Capture] Done!');
  await context.close();
}

capture().catch(err => {
  console.error('[Capture] Error:', err.message);
  process.exit(1);
});
