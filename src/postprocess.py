"""번역 후처리: 오타 교정, 용어 일관성 검사, 영문 잔류 감지.

번역(Step 4) 완료 후, 출력(Step 5) 전에 실행합니다.

사용법:
    python src/postprocess.py                  # 전체 검사 + 자동 교정
    python src/postprocess.py --dry-run        # 변경 없이 리포트만
    python src/postprocess.py --chapter ch01   # 특정 챕터만
"""

import argparse
import json
import re
import sys
from pathlib import Path

TRANSLATED_DIR = Path("output/translated")
CHAPTERS_DIR = Path("output/chapters")
GLOSSARY_PATH = Path("prince-lestat-glossary.json")

# 확실한 오타 → 교정 매핑 (문맥 무관하게 항상 틀린 것만)
KNOWN_FIXES: dict[str, str] = {
    "뱰파이어": "뱀파이어",
    "뱜파이어": "뱀파이어",
    "벰파이어": "뱀파이어",
    "밸파이어": "뱀파이어",
}


def load_glossary() -> dict:
    if not GLOSSARY_PATH.exists():
        print("[PostProcess] glossary not found.")
        sys.exit(1)
    return json.loads(GLOSSARY_PATH.read_text(encoding="utf-8"))


def get_korean_terms(glossary: dict) -> dict[str, str]:
    """glossary에서 영문→한국어 매핑 전체 추출"""
    terms: dict[str, str] = {}
    for section in ("characters", "places", "vampire_terms", "organizations"):
        for en, ko in glossary.get(section, {}).items():
            terms[en] = ko
    return terms


def fix_known_typos(text: str) -> tuple[str, list[str]]:
    """알려진 오타 교정. (교정된 텍스트, 변경 로그) 반환"""
    changes: list[str] = []
    for wrong, correct in KNOWN_FIXES.items():
        count = text.count(wrong)
        if count > 0:
            text = text.replace(wrong, correct)
            changes.append(f"  '{wrong}' → '{correct}' ({count}건)")
    return text, changes


def check_english_residue(text: str) -> list[str]:
    """번역 안 된 영문 문장 감지 (3단어 이상 연속 영문)"""
    warnings: list[str] = []
    # 3개 이상 연속 영단어 (대문자 시작 고유명사 제외를 위해 소문자 포함 필수)
    pattern = re.compile(r'(?<![A-Za-z])([A-Za-z]+(?:\s+[A-Za-z]+){2,})(?![A-Za-z])')
    for match in pattern.finditer(text):
        phrase = match.group(1)
        # 고유명사만으로 된 짧은 구는 제외 (예: "Lestat de Lioncourt")
        words = phrase.split()
        lowercase_count = sum(1 for w in words if w[0].islower())
        if lowercase_count >= 2 and len(words) >= 3:
            # 주변 문맥 표시
            start = max(0, match.start() - 20)
            end = min(len(text), match.end() + 20)
            context = text[start:end].replace("\n", " ")
            warnings.append(f"  영문 잔류: \"...{context}...\"")
    return warnings


def check_glossary_consistency(text: str, glossary: dict) -> list[str]:
    """용어집 한국어 값이 번역에서 사용되는지 검사"""
    warnings: list[str] = []
    terms = get_korean_terms(glossary)

    # 인물 이름 일관성: 용어집의 한국어 이름이 텍스트에 있는지
    characters = glossary.get("characters", {})
    for en_name, ko_name in characters.items():
        # 영문 이름이 텍스트에 남아있으면 경고
        if en_name in text and len(en_name) > 3:
            warnings.append(f"  영문 잔류 고유명사: '{en_name}' (→ '{ko_name}')")

    return warnings


def strip_trailing_part_header(text: str) -> tuple[str, list[str]]:
    """파일 말미의 파트 헤더 제거.

    원본 책의 파트 타이틀 페이지(Part II, III, IV)가 OCR 과정에서
    직전 챕터 끝에 포함됨. 번역 후에도 '---\\n\\n제N부\\n...' 형태로 잔류.

    export.py가 chapter_map.json에서 파트 구조를 올바르게 처리하므로
    이 중복 내용을 제거.

    대상 패턴: [챕터 본문] \\n\\n---\\n\\n제N부\\n[부제 라인들] <EOF>
    """
    changes: list[str] = []
    # 파일 끝에서 "---\n\n제N부" + 이후 모든 내용을 탐지
    pattern = re.compile(r'\n\n---\n\n제\d+부[\s\S]*$')
    match = pattern.search(text)
    if match:
        removed = match.group(0).strip()
        # 제거된 내용 첫 줄(제N부) 보고용
        header_line = [ln for ln in removed.split('\n') if ln.strip()]
        summary = " / ".join(header_line[:3])
        changes.append(f"  말미 파트 헤더 제거: '{summary}'")
        text = text[:match.start()].rstrip()
    return text, changes


def check_truncation(ch_id: str, translated_text: str) -> list[str]:
    """원문 대비 번역 잘림(truncation) 감지.

    - 원문 대비 번역 문단 비율 < 75% → 경고
    - 번역 글자 수가 원문의 40% 미만 → 잘림 경고
    """
    warnings: list[str] = []
    original_file = CHAPTERS_DIR / f"{ch_id}.txt"
    if not original_file.exists():
        return warnings

    original_text = original_file.read_text(encoding="utf-8")
    if not original_text.strip():
        return warnings

    # 문단 수 비교
    orig_paras = [p.strip() for p in original_text.split("\n\n") if p.strip()]
    trans_paras = [p.strip() for p in translated_text.split("\n\n") if p.strip()]

    if orig_paras:
        ratio = len(trans_paras) / len(orig_paras)
        if ratio < 0.75:
            warnings.append(
                f"  ⚠ 문단 수 부족: 원문 {len(orig_paras)}개 → 번역 {len(trans_paras)}개 "
                f"({ratio:.0%}) — 잘림 가능성"
            )

    # 글자 수 비교 (한국어는 영어보다 짧으므로 40% 미만이면 의심)
    orig_len = len(original_text)
    trans_len = len(translated_text)
    if orig_len > 0:
        char_ratio = trans_len / orig_len
        if char_ratio < 0.40:
            warnings.append(
                f"  ⚠ 글자 수 부족: 원문 {orig_len:,}자 → 번역 {trans_len:,}자 "
                f"({char_ratio:.0%}) — 잘림 가능성"
            )

    return warnings


def process_chapter(file_path: Path, glossary: dict, dry_run: bool) -> dict:
    """단일 챕터 후처리. 결과 딕셔너리 반환."""
    text = file_path.read_text(encoding="utf-8")
    result = {
        "file": file_path.name,
        "fixes": [],
        "warnings": [],
        "changed": False,
    }

    # 1. 오타 교정
    fixed_text, fix_log = fix_known_typos(text)
    result["fixes"].extend(fix_log)

    # 2. 말미 파트 헤더 제거 (제N부 중복 제거)
    fixed_text, strip_log = strip_trailing_part_header(fixed_text)
    result["fixes"].extend(strip_log)

    # 3. 영문 잔류 감지
    english_warnings = check_english_residue(fixed_text)
    result["warnings"].extend(english_warnings)

    # 4. 용어집 일관성
    glossary_warnings = check_glossary_consistency(fixed_text, glossary)
    result["warnings"].extend(glossary_warnings)

    # 5. 잘림(truncation) 감지
    ch_id = file_path.stem
    truncation_warnings = check_truncation(ch_id, fixed_text)
    result["warnings"].extend(truncation_warnings)

    # 변경 적용 (오타 교정 또는 파트 헤더 제거가 있으면 저장)
    if (fix_log or strip_log) and not dry_run:
        file_path.write_text(fixed_text, encoding="utf-8")
        result["changed"] = True

    return result


def main():
    parser = argparse.ArgumentParser(description="번역 후처리")
    parser.add_argument("--dry-run", action="store_true", help="변경 없이 리포트만")
    parser.add_argument("--chapter", type=str, help="특정 챕터 ID (예: ch01)")
    args = parser.parse_args()

    if not TRANSLATED_DIR.exists():
        print("[PostProcess] output/translated/ 폴더가 없습니다.")
        sys.exit(1)

    glossary = load_glossary()

    # 대상 파일 결정
    if args.chapter:
        files = [TRANSLATED_DIR / f"{args.chapter}.txt"]
        if not files[0].exists():
            print(f"[PostProcess] {files[0]} not found.")
            sys.exit(1)
    else:
        files = sorted(TRANSLATED_DIR.glob("*.txt"))

    files = [f for f in files if f.stat().st_size > 0]

    if not files:
        print("[PostProcess] 처리할 파일이 없습니다.")
        return

    mode = "DRY-RUN" if args.dry_run else "교정 모드"
    print(f"[PostProcess] {mode} — {len(files)}개 파일")
    print()

    total_fixes = 0
    total_warnings = 0

    for file_path in files:
        result = process_chapter(file_path, glossary, args.dry_run)

        has_output = result["fixes"] or result["warnings"]
        if not has_output:
            continue

        print(f"📄 {result['file']}")

        if result["fixes"]:
            label = "교정 예정" if args.dry_run else "교정 완료"
            print(f"  [{label}]")
            for fix in result["fixes"]:
                print(fix)
            total_fixes += len(result["fixes"])

        if result["warnings"]:
            print("  [경고]")
            for warn in result["warnings"]:
                print(warn)
            total_warnings += len(result["warnings"])

        print()

    print(f"[PostProcess] 요약: 교정 {total_fixes}건, 경고 {total_warnings}건")


if __name__ == "__main__":
    main()
