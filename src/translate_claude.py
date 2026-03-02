"""Claude API를 사용하여 챕터별 영문 텍스트를 한국어로 번역합니다.

용어집과 챕터별 컨텍스트(화자, 파트 정보)를 활용하여
일관되고 문학적인 번역을 생성합니다.
"""

import json
import os
import random
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(override=True)

CHAPTERS_DIR = Path("output/chapters")
TRANSLATED_DIR = Path("output/translated")
GLOSSARY_PATH = Path("prince-lestat-glossary.json")

# Claude API 설정
MODEL = "claude-sonnet-4-6"
MAX_TOKENS = 16384

# 재시도 설정
MAX_RETRIES = 5
INITIAL_BACKOFF = 5  # 초
MAX_BACKOFF = 120  # 최대 대기 시간 (초)


def load_glossary() -> dict:
    if not GLOSSARY_PATH.exists():
        print("[Translate] prince-lestat-glossary.json not found.")
        sys.exit(1)
    return json.loads(GLOSSARY_PATH.read_text(encoding="utf-8"))


def load_chapter_map() -> list[dict]:
    map_file = CHAPTERS_DIR / "chapter_map.json"
    if not map_file.exists():
        print("[Translate] chapter_map.json not found. Run build_chapters.py first.")
        sys.exit(1)
    return json.loads(map_file.read_text(encoding="utf-8"))


def build_glossary_text(glossary: dict) -> str:
    """용어집을 시스템 프롬프트용 텍스트로 변환"""
    lines = []

    lines.append("## 인물 이름")
    for en, ko in glossary.get("characters", {}).items():
        lines.append(f"- {en} → {ko}")

    lines.append("\n## 장소")
    for en, ko in glossary.get("places", {}).items():
        lines.append(f"- {en} → {ko}")

    lines.append("\n## 뱀파이어 용어")
    for en, ko in glossary.get("vampire_terms", {}).items():
        lines.append(f"- {en} → {ko}")

    lines.append("\n## 조직")
    for en, ko in glossary.get("organizations", {}).items():
        lines.append(f"- {en} → {ko}")

    return "\n".join(lines)


def build_character_notes(glossary: dict) -> str:
    """캐릭터별 말투/성격 노트"""
    notes = glossary.get("character_notes", {})
    if not notes:
        return ""
    lines = ["## 캐릭터 말투 가이드"]
    for name, desc in notes.items():
        ko_name = glossary.get("characters", {}).get(name, name)
        lines.append(f"- **{name}({ko_name})**: {desc}")
    return "\n".join(lines)


def build_system_prompt(glossary: dict) -> str:
    """번역용 시스템 프롬프트 생성"""
    glossary_text = build_glossary_text(glossary)
    character_notes = build_character_notes(glossary)

    return f"""당신은 Anne Rice의 "뱀파이어 연대기(The Vampire Chronicles)" 시리즈 전문 한국어 문학 번역가입니다.
현재 "Prince Lestat" 소설을 번역하고 있습니다.

## 번역 규칙

1. **용어 일관성**: 아래 용어집의 고유명사 번역을 반드시 따르세요. 용어집에 없는 고유명사는 한국어 음차 표기하되, 이후 동일하게 유지하세요.

2. **화자별 말투 조절**: 각 챕터의 화자에 맞는 문체를 사용하세요.

3. **문체 구분**:
   - 나레이션/서술: 문학적 문어체 ("~했다", "~이었다")
   - 대화문: 자연스러운 한국어 구어체
   - 내면 독백: 화자의 성격이 드러나는 문체

4. **직역 금지**: 영어 문장 구조를 그대로 옮기지 마세요. 한국어 독자가 자연스럽게 읽을 수 있도록 의미와 뉘앙스를 살려 번역하세요.

5. **문단 구조 유지**: 원문의 문단 나눔을 그대로 유지하세요.

6. **뱀파이어 세계관**: "the Blood", "the Dark Gift" 등 뱀파이어 고유 용어는 용어집에 따라 일관되게 번역하세요.

7. **출력 형식**: 번역된 한국어 텍스트만 출력하세요. 설명, 주석, 메타 정보는 포함하지 마세요.

{glossary_text}

{character_notes}"""


def build_user_prompt(
    chapter: dict,
    chapter_text: str,
    prev_context: str | None = None,
) -> str:
    """챕터별 번역 요청 프롬프트"""
    parts = []

    # 챕터 정보
    parts.append(
        f"현재 번역 위치: {chapter['part']}, "
        f"챕터 \"{chapter['title']}\""
    )
    if chapter.get("narrator"):
        parts.append(f"화자: {chapter['narrator']}")

    # 이전 맥락 (연속성 유지)
    if prev_context:
        parts.append(f"\n<이전_맥락 - 번역하지 마세요, 문맥 참고용입니다>\n{prev_context}\n</이전_맥락>")

    # 번역 대상
    parts.append(f"\n<번역_대상>\n{chapter_text}\n</번역_대상>")

    parts.append("\n위 <번역_대상> 안의 영문 텍스트를 한국어로 번역해주세요.")

    return "\n".join(parts)


def get_last_paragraphs(text: str, n: int = 3) -> str:
    """텍스트에서 마지막 n개 문단 추출"""
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    return "\n\n".join(paragraphs[-n:])


def api_call_with_retry(client, system_prompt: str, user_prompt: str, context: str = "") -> str:
    """스트리밍 API 호출 + 지수 백오프 재시도. idle timeout 우회."""
    import anthropic

    for attempt in range(MAX_RETRIES):
        try:
            # 스트리밍 모드: 네트워크 idle timeout(60s) 우회
            result_text = ""
            with client.messages.stream(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            ) as stream:
                for text in stream.text_stream:
                    result_text += text
            return result_text

        except anthropic.APIConnectionError as e:
            wait = min(INITIAL_BACKOFF * (2 ** attempt) + random.uniform(0, 2), MAX_BACKOFF)
            print(f"  ⚠ 연결 오류 (시도 {attempt + 1}/{MAX_RETRIES}): {e}")
            print(f"    {wait:.0f}초 후 재시도...")
            time.sleep(wait)

        except anthropic.RateLimitError as e:
            wait = min(INITIAL_BACKOFF * (2 ** attempt) + random.uniform(0, 2), MAX_BACKOFF)
            print(f"  ⚠ 레이트 리밋 (시도 {attempt + 1}/{MAX_RETRIES}): {e}")
            print(f"    {wait:.0f}초 후 재시도...")
            time.sleep(wait)

        except anthropic.APITimeoutError as e:
            wait = min(INITIAL_BACKOFF * (2 ** attempt) + random.uniform(0, 2), MAX_BACKOFF)
            print(f"  ⚠ 타임아웃 (시도 {attempt + 1}/{MAX_RETRIES}): {e}")
            print(f"    {wait:.0f}초 후 재시도...")
            time.sleep(wait)

        except anthropic.InternalServerError as e:
            wait = min(INITIAL_BACKOFF * (2 ** attempt) + random.uniform(0, 2), MAX_BACKOFF)
            print(f"  ⚠ 서버 오류 (시도 {attempt + 1}/{MAX_RETRIES}): {e}")
            print(f"    {wait:.0f}초 후 재시도...")
            time.sleep(wait)

        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
            # 인증/권한 오류는 재시도 불가
            raise

        except anthropic.BadRequestError as e:
            # 잘못된 요청은 재시도 불가
            raise

    raise RuntimeError(f"API 호출 {MAX_RETRIES}회 실패 {context}")


def translate_chapter(
    client,
    system_prompt: str,
    chapter: dict,
    chapter_text: str,
    prev_context: str | None = None,
) -> str:
    """단일 챕터 번역"""
    user_prompt = build_user_prompt(chapter, chapter_text, prev_context)

    # 토큰 수 추정 (대략 4자 = 1토큰)
    estimated_input_tokens = (len(system_prompt) + len(user_prompt)) // 4
    print(f"  입력 추정: ~{estimated_input_tokens:,} tokens")

    # 긴 챕터는 분할 필요 여부 체크
    if len(chapter_text) > 20000:
        print(f"  ⚠ 긴 챕터 ({len(chapter_text):,} chars) — 분할 번역")
        return translate_long_chapter(
            client, system_prompt, chapter, chapter_text, prev_context
        )

    return api_call_with_retry(
        client, system_prompt, user_prompt,
        context=f"[{chapter['id']}]"
    )


def translate_long_chapter(
    client,
    system_prompt: str,
    chapter: dict,
    chapter_text: str,
    prev_context: str | None = None,
) -> str:
    """긴 챕터를 문단 단위로 분할하여 번역 (청크별 중간 저장)"""
    ch_id = chapter["id"]
    partial_dir = TRANSLATED_DIR / "partial"
    partial_dir.mkdir(parents=True, exist_ok=True)

    # 문단 기준 분할 (~15000자씩)
    paragraphs = chapter_text.split("\n\n")
    chunks: list[str] = []
    current_chunk = ""

    for para in paragraphs:
        if len(current_chunk) + len(para) > 10000 and current_chunk:
            chunks.append(current_chunk.strip())
            current_chunk = para
        else:
            current_chunk = f"{current_chunk}\n\n{para}" if current_chunk else para

    if current_chunk.strip():
        chunks.append(current_chunk.strip())

    print(f"  {len(chunks)}개 청크로 분할")

    # 이미 번역된 청크 로드 (중간 저장 복구)
    translated_parts: list[str] = []
    start_chunk = 0
    for ci in range(len(chunks)):
        partial_file = partial_dir / f"{ch_id}_chunk{ci}.txt"
        if partial_file.exists() and partial_file.stat().st_size > 0:
            translated_parts.append(partial_file.read_text(encoding="utf-8"))
            start_chunk = ci + 1
            print(f"  청크 {ci + 1}/{len(chunks)} — 중간 저장에서 복구")
        else:
            break

    for i in range(start_chunk, len(chunks)):
        chunk = chunks[i]
        print(f"  청크 {i + 1}/{len(chunks)} ({len(chunk):,} chars)")

        # 첫 청크는 이전 챕터 컨텍스트, 이후 청크는 이전 청크 끝부분
        if i == 0:
            ctx = prev_context
        else:
            ctx = get_last_paragraphs(chunks[i - 1], n=2)

        user_prompt = build_user_prompt(chapter, chunk, ctx)
        translated = api_call_with_retry(
            client, system_prompt, user_prompt,
            context=f"[{ch_id} 청크 {i + 1}/{len(chunks)}]"
        )
        translated_parts.append(translated)

        # 청크별 중간 저장
        partial_file = partial_dir / f"{ch_id}_chunk{i}.txt"
        partial_file.write_text(translated, encoding="utf-8")

        # 레이트 리밋 방지
        if i < len(chunks) - 1:
            time.sleep(2)

    # 완료 후 중간 파일 정리
    for ci in range(len(chunks)):
        partial_file = partial_dir / f"{ch_id}_chunk{ci}.txt"
        if partial_file.exists():
            partial_file.unlink()

    return "\n\n".join(translated_parts)


def translate():
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        print("[Translate] ANTHROPIC_API_KEY not set. Check .env file.")
        sys.exit(1)

    try:
        import anthropic
    except ImportError:
        print("[Translate] anthropic 패키지가 없습니다. pip install anthropic")
        sys.exit(1)

    client = anthropic.Anthropic(
        api_key=api_key,
        timeout=300.0,  # 5분 타임아웃 (긴 챕터용)
        max_retries=0,  # SDK 자체 재시도 비활성화 — 우리 로직 사용
    )

    glossary = load_glossary()
    chapter_map = load_chapter_map()
    system_prompt = build_system_prompt(glossary)

    TRANSLATED_DIR.mkdir(parents=True, exist_ok=True)

    # 이미 번역된 챕터 확인
    translated = {f.stem for f in TRANSLATED_DIR.glob("*.txt") if f.stat().st_size > 0}

    to_process = [
        ch for ch in chapter_map
        if ch["id"] not in translated and ch.get("part") != "_skip"
    ]

    print(f"[Translate] 총 챕터: {len(chapter_map)}")
    print(f"[Translate] 번역 완료: {len(translated)}")
    print(f"[Translate] 번역 대상: {len(to_process)}")
    print(f"[Translate] 모델: {MODEL}")
    print(f"[Translate] 재시도: 최대 {MAX_RETRIES}회 (지수 백오프)")

    if not to_process:
        print("[Translate] 번역할 챕터가 없습니다.")
        return

    total_input_chars = 0
    total_output_chars = 0
    failed_chapters: list[str] = []
    prev_context = None

    for i, chapter in enumerate(to_process):
        ch_id = chapter["id"]
        ch_file = CHAPTERS_DIR / f"{ch_id}.txt"

        if not ch_file.exists():
            print(f"[Translate] ⚠ {ch_file} not found, skipping.")
            continue

        chapter_text = ch_file.read_text(encoding="utf-8").strip()
        if not chapter_text:
            print(f"[Translate] {i + 1}/{len(to_process)} — {ch_id} (empty, skipping)")
            (TRANSLATED_DIR / f"{ch_id}.txt").write_text("", encoding="utf-8")
            continue

        print(
            f"\n[Translate] {i + 1}/{len(to_process)} — {ch_id}: "
            f"\"{chapter['title']}\" ({len(chapter_text):,} chars)"
        )

        try:
            translated_text = translate_chapter(
                client, system_prompt, chapter, chapter_text, prev_context
            )

            (TRANSLATED_DIR / f"{ch_id}.txt").write_text(
                translated_text, encoding="utf-8"
            )

            total_input_chars += len(chapter_text)
            total_output_chars += len(translated_text)

            # 다음 챕터를 위한 컨텍스트 저장
            prev_context = get_last_paragraphs(chapter_text, n=3)

            print(f"  ✅ 완료 ({len(translated_text):,} chars)")

            # 레이트 리밋 방지
            time.sleep(2)

        except KeyboardInterrupt:
            raise
        except Exception as e:
            print(f"  ❌ 실패 (재시도 소진): {e}")
            failed_chapters.append(ch_id)
            continue

    print(f"\n[Translate] 완료!")
    print(f"[Translate] 입력: {total_input_chars:,} chars")
    print(f"[Translate] 출력: {total_output_chars:,} chars")
    print(
        f"[Translate] 추정 비용: ~${(total_input_chars / 4 * 3 + total_output_chars / 4 * 15) / 1_000_000:.2f}"
    )
    if failed_chapters:
        print(f"[Translate] ⚠ 실패한 챕터 ({len(failed_chapters)}개): {', '.join(failed_chapters)}")
        print("[Translate] 다시 실행하면 실패한 챕터를 이어서 번역합니다.")


if __name__ == "__main__":
    try:
        translate()
    except KeyboardInterrupt:
        print("\n[Translate] 중단됨. 다시 실행하면 이어서 번역합니다.")
    except Exception as e:
        print(f"[Translate] Error: {e}")
        raise SystemExit(1)
