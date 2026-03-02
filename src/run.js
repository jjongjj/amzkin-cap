import { execSync } from 'child_process';
import fs from 'fs';
import path from 'path';
import 'dotenv/config';

const CONFIG_PATH = path.resolve('config.json');

function validateSetup() {
  // Check config.json
  if (!fs.existsSync(CONFIG_PATH)) {
    console.error('[Pipeline] config.json not found.');
    process.exit(1);
  }

  // Check .env
  if (!process.env.OPENAI_API_KEY) {
    console.error('[Pipeline] OPENAI_API_KEY not set in .env');
    process.exit(1);
  }
  if (!process.env.DEEPL_API_KEY) {
    console.error('[Pipeline] DEEPL_API_KEY not set in .env');
    process.exit(1);
  }

  console.log('[Pipeline] Setup validated.');
}

function runStep(name, command) {
  console.log(`\n${'='.repeat(50)}`);
  console.log(`[Pipeline] Starting: ${name}`);
  console.log(`${'='.repeat(50)}\n`);

  try {
    execSync(command, { stdio: 'inherit', cwd: process.cwd() });
    console.log(`\n[Pipeline] Completed: ${name}`);
  } catch (err) {
    console.error(`\n[Pipeline] Failed: ${name}`);
    console.error(`[Pipeline] Command: ${command}`);
    process.exit(1);
  }
}

function pipeline() {
  const startTime = Date.now();
  console.log('[Pipeline] Kindle Translation Pipeline');
  console.log(`[Pipeline] Started at ${new Date().toLocaleString('ko-KR')}`);

  validateSetup();

  // Step 1: Capture (interactive — requires user input)
  runStep('Step 1: Page Capture', 'node src/capture.js');

  // Step 2: Text Extraction
  runStep('Step 2: Text Extraction (GPT Vision)', 'node src/extract.js');

  // Step 3: Translation
  runStep('Step 3: Translation (DeepL)', 'python src/translate.py');

  // Step 4: Export
  runStep('Step 4: Export (HTML + PDF)', 'python src/export.py');

  const elapsed = ((Date.now() - startTime) / 1000 / 60).toFixed(1);
  console.log(`\n${'='.repeat(50)}`);
  console.log(`[Pipeline] All steps completed! (${elapsed} minutes)`);
  console.log(`${'='.repeat(50)}`);
}

pipeline();
