"""DeepL API를 사용하여 영문 텍스트를 한국어로 번역합니다."""

import os
import re
import json
from pathlib import Path
from dotenv import load_dotenv
import deepl

load_dotenv(override=True)

TEXT_DIR = Path("output/text")
TRANSLATED_DIR = Path("output/translated")
CONFIG_PATH = Path("config.json")


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        print("[Translate] config.json not found.")
        raise SystemExit(1)
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def get_text_files() -> list[Path]:
    if not TEXT_DIR.exists():
        print("[Translate] No text files found. Run extract first.")
        raise SystemExit(1)
    return sorted(TEXT_DIR.glob("*.txt"))


def get_translated() -> set[str]:
    TRANSLATED_DIR.mkdir(parents=True, exist_ok=True)
    return {f.name for f in TRANSLATED_DIR.glob("*.txt")}


def split_chunks(text: str, chunk_size: int = 3000) -> list[str]:
    """텍스트를 문장 경계 기준으로 청크 분할합니다."""
    if len(text) <= chunk_size:
        return [text]

    chunks = []
    current = ""

    # 문장 단위로 분할
    sentences = re.split(r'(?<=[.!?])\s+', text)

    for sentence in sentences:
        if len(current) + len(sentence) + 1 > chunk_size and current:
            chunks.append(current.strip())
            current = sentence
        else:
            current = f"{current} {sentence}" if current else sentence

    if current.strip():
        chunks.append(current.strip())

    return chunks


def translate():
    api_key = os.getenv("DEEPL_API_KEY")
    if not api_key:
        print("[Translate] DEEPL_API_KEY not set. Check .env file.")
        raise SystemExit(1)

    config = load_config()
    chunk_size = config.get("chunk_size", 3000)

    translator = deepl.Translator(api_key)

    # 사용량 확인
    usage = translator.get_usage()
    if usage.character.valid:
        remaining = usage.character.limit - usage.character.count
        print(f"[Translate] DeepL usage: {usage.character.count:,}/{usage.character.limit:,} chars (remaining: {remaining:,})")
        if remaining < 10000:
            print("[Translate] WARNING: DeepL character limit almost reached!")

    text_files = get_text_files()
    translated = get_translated()
    to_process = [f for f in text_files if f.name not in translated]

    print(f"[Translate] Total text files: {len(text_files)}")
    print(f"[Translate] Already translated: {len(translated)}")
    print(f"[Translate] To process: {len(to_process)}")

    if not to_process:
        print("[Translate] Nothing to process.")
        return

    total_chars = 0

    for i, text_file in enumerate(to_process, 1):
        text = text_file.read_text(encoding="utf-8").strip()
        if not text:
            print(f"[Translate] {i}/{len(to_process)} — {text_file.name} (empty, skipping)")
            # Save empty file to mark as processed
            (TRANSLATED_DIR / text_file.name).write_text("", encoding="utf-8")
            continue

        chunks = split_chunks(text, chunk_size)
        translated_chunks = []

        for chunk in chunks:
            result = translator.translate_text(chunk, source_lang="EN", target_lang="KO")
            translated_chunks.append(result.text)
            total_chars += len(chunk)

        translated_text = "\n".join(translated_chunks)
        (TRANSLATED_DIR / text_file.name).write_text(translated_text, encoding="utf-8")
        print(f"[Translate] {i}/{len(to_process)} — {text_file.name} ({len(text)} chars)")

    print(f"[Translate] Done! Total characters translated: {total_chars:,}")


if __name__ == "__main__":
    try:
        translate()
    except Exception as e:
        print(f"[Translate] Error: {e}")
        raise SystemExit(1)
