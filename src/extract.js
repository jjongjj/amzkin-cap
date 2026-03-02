import OpenAI from 'openai';
import fs from 'fs';
import path from 'path';
import pMap from 'p-map';
import 'dotenv/config';

const SCREENSHOTS_DIR = path.resolve('output/screenshots');
const TEXT_DIR = path.resolve('output/text');

const SYSTEM_PROMPT = `You are a precise text extractor. Extract ALL book text from this Kindle book page exactly as it appears.
Preserve paragraph breaks. Do not add any formatting, headers, or commentary.
Output only the raw book text content of the page.
IGNORE all Kindle UI elements: top toolbar (Kindle Library, book title, icons), left/right navigation arrows, bottom progress bar, page numbers (e.g. "Page 324 of 458"), percentage indicators, and "Back to" links.
If the page contains no readable book text (e.g. cover image, blank page, decorative page), output exactly: [NO_TEXT]`;

const MAX_RETRIES = 5;
const CONCURRENCY = 2;
const DELAY_BETWEEN_REQUESTS_MS = 500;

const openai = new OpenAI({ apiKey: process.env.OPENAI_API_KEY });

function getScreenshots() {
  if (!fs.existsSync(SCREENSHOTS_DIR)) {
    console.error('No screenshots found. Run capture first.');
    process.exit(1);
  }
  return fs.readdirSync(SCREENSHOTS_DIR)
    .filter(f => f.endsWith('.png'))
    .sort();
}

function getExtracted() {
  if (!fs.existsSync(TEXT_DIR)) {
    fs.mkdirSync(TEXT_DIR, { recursive: true });
    return new Set();
  }
  // Only count non-empty files as successfully extracted
  return new Set(
    fs.readdirSync(TEXT_DIR)
      .filter(f => {
        if (!f.endsWith('.txt')) return false;
        const size = fs.statSync(path.join(TEXT_DIR, f)).size;
        return size > 0;
      })
      .map(f => f.replace('.txt', '.png'))
  );
}

function sleep(ms) {
  return new Promise(r => setTimeout(r, ms));
}

async function extractText(filename, retries = 0) {
  const filepath = path.join(SCREENSHOTS_DIR, filename);
  const imageBuffer = fs.readFileSync(filepath);
  const base64 = imageBuffer.toString('base64');
  const dataUrl = `data:image/png;base64,${base64}`;

  const temperature = retries < 3 ? 0 : 0.5;

  try {
    const response = await openai.chat.completions.create({
      model: 'gpt-4o-mini',
      temperature,
      max_tokens: 2000,
      messages: [
        { role: 'system', content: SYSTEM_PROMPT },
        {
          role: 'user',
          content: [
            { type: 'image_url', image_url: { url: dataUrl } }
          ],
        },
      ],
    });

    const text = response.choices[0]?.message?.content?.trim() || '';

    // Page explicitly has no text (cover, blank, etc.)
    if (text === '[NO_TEXT]') {
      return '[NO_TEXT]';
    }

    // Detect refusal
    if (/i'm sorry|i cannot|unable to|i can't/i.test(text)) {
      if (retries < MAX_RETRIES) {
        const delay = 1000 * (retries + 1); // Exponential backoff
        console.log(`[Extract] Refusal detected, retry ${retries + 1}/${MAX_RETRIES} for ${filename} (waiting ${delay}ms)`);
        await sleep(delay);
        return extractText(filename, retries + 1);
      }
      console.warn(`[Extract] FAILED after ${MAX_RETRIES} retries (refusal): ${filename}`);
      return '';
    }

    // Suspiciously short response — might be partial or error
    if (text.length < 20) {
      if (retries < MAX_RETRIES) {
        const delay = 1000 * (retries + 1);
        console.log(`[Extract] Short response (${text.length} chars), retry ${retries + 1}/${MAX_RETRIES} for ${filename}`);
        await sleep(delay);
        return extractText(filename, retries + 1);
      }
      // After all retries, accept whatever we got
      console.warn(`[Extract] Short result after retries: ${filename} (${text.length} chars)`);
      return text;
    }

    return text;
  } catch (err) {
    // Handle API errors (rate limit, server error, etc.)
    if (retries < MAX_RETRIES) {
      const delay = 2000 * (retries + 1); // Longer backoff for API errors
      console.log(`[Extract] API error: ${err.message}, retry ${retries + 1}/${MAX_RETRIES} for ${filename} (waiting ${delay}ms)`);
      await sleep(delay);
      return extractText(filename, retries + 1);
    }
    console.error(`[Extract] FAILED after ${MAX_RETRIES} retries (API error): ${filename} — ${err.message}`);
    return '';
  }
}

async function extract() {
  if (!process.env.OPENAI_API_KEY) {
    console.error('OPENAI_API_KEY not set. Check .env file.');
    process.exit(1);
  }

  const screenshots = getScreenshots();
  const extracted = getExtracted();
  const toProcess = screenshots.filter(f => !extracted.has(f));

  console.log(`[Extract] Total screenshots: ${screenshots.length}`);
  console.log(`[Extract] Already extracted: ${extracted.size}`);
  console.log(`[Extract] To process: ${toProcess.length}`);
  console.log(`[Extract] Concurrency: ${CONCURRENCY}, Max retries: ${MAX_RETRIES}`);

  if (toProcess.length === 0) {
    console.log('[Extract] Nothing to process.');
    return;
  }

  let processed = 0;
  let success = 0;
  let failed = 0;
  let noText = 0;

  await pMap(toProcess, async (filename) => {
    // Delay between requests to avoid rate limiting
    await sleep(DELAY_BETWEEN_REQUESTS_MS);

    const text = await extractText(filename);
    const outFile = path.join(TEXT_DIR, filename.replace('.png', '.txt'));

    if (text === '[NO_TEXT]') {
      fs.writeFileSync(outFile, '', 'utf-8');
      noText++;
    } else if (text) {
      fs.writeFileSync(outFile, text, 'utf-8');
      success++;
    } else {
      failed++;
      console.warn(`[Extract] ⚠ Empty result for ${filename} — will retry on next run`);
    }

    processed++;
    console.log(`[Extract] ${processed}/${toProcess.length} — ${filename} (${text ? text.length + ' chars' : 'EMPTY'})`);
  }, { concurrency: CONCURRENCY });

  console.log(`\n[Extract] Done!`);
  console.log(`[Extract] Success: ${success}, No text: ${noText}, Failed: ${failed}`);
  if (failed > 0) {
    console.log(`[Extract] Run again to retry ${failed} failed pages.`);
  }
}

extract().catch(err => {
  console.error('[Extract] Error:', err.message);
  process.exit(1);
});
