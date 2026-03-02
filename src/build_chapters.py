"""페이지 텍스트를 챕터별로 병합합니다.

TOC에서 챕터 제목을 자동 감지하고, 본문 텍스트에서 해당 제목이 등장하면
새 챕터로 분리합니다. 재캡처 후 페이지 수가 바뀌어도 자동 대응.
"""

import json
import re
import sys
from pathlib import Path

TEXT_DIR = Path("output/text")
CHAPTERS_DIR = Path("output/chapters")
GLOSSARY_PATH = Path("prince-lestat-glossary.json")

# 챕터 제목 목록 (TOC 기반 — 챕터 시작을 감지하는 마커)
# 각 항목: (챕터번호, 파트, 화자, 제목 키워드)
CHAPTER_MARKERS = [
    # Front Matter
    ("front_blood_genesis", "Front Matter", None, "Blood Genesis"),
    ("front_blood_argot", "Front Matter", None, "Blood Argot"),
    # Part I — THE VAMPIRE LESTAT
    ("ch01", "Part I", "Lestat", "The Voice"),
    ("ch02", "Part I", "Lestat", "Benji Mahmoud"),
    ("ch03", "Part I", "Lestat", "Fareed and Seth"),
    ("ch04", "Part I", "Lestat", "Trouble in the Talamasca"),
    # Part II — THE OPEN HIGHWAY THROUGH THE SAVAGE GARDEN
    ("ch05", "Part II", "Rose", "The Story of Rose"),
    ("ch06", "Part II", "Cyril", "Cyril"),
    ("ch07", "Part II", "Antoine", "The Story of Antoine"),
    ("ch08", "Part II", "Marius", "Marius and the Flowers"),
    ("ch09", "Part II", "Gregory", "The Story of Gregory"),
    ("ch10", "Part II", "Everard", "Everard de Landen"),
    ("ch11", "Part II", "Gremt", "Gremt Stryker Knollys"),
    ("ch12", "Part II", "Lestat", "Jungles of the Amazon"),
    ("ch13", "Part II", "Marius", "Reunion on the Brazilian Shore"),
    ("ch14", "Part II", "Rhoshamandes", "Rhoshamandes and Benedict"),
    ("ch15", "Part II", "Lestat", "Be It Ever So Humble"),
    ("ch16", "Part II", "Fareed", "Moment of Decision"),
    ("ch17", "Part II", "Gregory", "Shall We Dance"),
    ("ch18", "Part II", "Lestat", "Sevraine and the Caves of Gold"),
    ("ch19", "Part II", "Rhoshamandes", "Murder Most Foul"),
    # Part III — RAGNAROK IN THE CAPITAL OF THE WORLD
    ("ch20", "Part III", "Rose", "Topless Towers of Midtown"),
    ("ch21", "Part III", "Rhoshamandes", "The Devil's Gambit"),
    ("ch22", "Part III", "Gregory", "Inheriting the Wind"),
    ("ch23", "Part III", "Lestat", "In the Multitude of Counselors"),
    ("ch24", "Part III", "Lestat", "He Who Cuts the Knot"),
    ("ch25", "Part III", "Lestat", "The Garden of Love"),
    ("ch26", "Part III", "Lestat", "Hostages to Fortune"),
    ("ch27", "Part III", "Lestat", "Mirror, Mirror on the Wall"),
    # Part IV — THE PRINCIPALITY OF DARKNESS
    ("ch28", "Part IV", "Lestat", "The Prince's Speech"),
    ("ch29", "Part IV", "Lestat", "Pomp and Circumstance"),
    ("ch30", "Part IV", "Cyril", "The Silence Heard Round the World"),
    ("ch31", "Part IV", "Rose", "The People of the Moon and Stars"),
    ("ch32", "Part IV", "Louis", "Its Hour Come at Last"),
    # Appendices
    ("appendix1", "Appendix", None, "Characters and Their Chronology"),
    ("appendix2", "Appendix", None, "Informal Guide to the Vampire Chronicles"),
    # Back Matter (skip — 출판사 홍보/저자 서지)
    ("_skip_end", "_skip", None, "Books By"),
]

# TOC/목차/저작권 영역으로 간주할 페이지 키워드
TOC_MARKERS = ["Contents", "Also by Anne Rice", "Dedication", "Epigraph"]


def load_all_pages() -> list[tuple[str, str]]:
    """모든 텍스트 파일을 순서대로 읽어 (파일명, 텍스트) 리스트 반환"""
    if not TEXT_DIR.exists():
        print("[BuildChapters] output/text/ 폴더가 없습니다.")
        sys.exit(1)

    pages = []
    for f in sorted(TEXT_DIR.glob("*.txt")):
        text = f.read_text(encoding="utf-8").strip()
        pages.append((f.name, text))

    return pages


def normalize_quotes(text: str) -> str:
    """커리 따옴표를 직선 따옴표로 정규화 (OCR 출력 대응)"""
    return (
        text
        .replace("\u2018", "'")   # ' → '
        .replace("\u2019", "'")   # ' → '
        .replace("\u201c", '"')   # " → "
        .replace("\u201d", '"')   # " → "
    )


def is_toc_page(text: str) -> bool:
    """목차/저작권 페이지인지 확인.

    3가지 방법으로 감지:
    1. 키워드 체크 ("Contents", "Also by Anne Rice" 등)
    2. 숫자 밀도 체크 — 독립된 1-2자리 숫자 라인이 3개 이상이면 목차
    3. 다중 마커 체크 — 2개 이상의 챕터 제목이 나타나면 목차
    """
    # 1. 키워드 체크
    for marker in TOC_MARKERS:
        if marker in text:
            return True

    lines = text.split("\n")

    # 2. 숫자 밀도: 독립된 1-2자리 숫자 라인이 3개 이상 → 목차
    number_lines = sum(
        1 for line in lines if re.match(r"^\d{1,2}$", line.strip())
    )
    if number_lines >= 3:
        return True

    # 3. 다중 마커: 상단 10줄 중 짧은 라인(< 45자)에서 긴(15자+) 챕터 제목
    #    2개 이상 발견되면 목차. 짧은 이름은 본문에 자주 등장하므로 제외.
    #    긴 나레이션 라인(45자+)도 제외 — 제목은 단독 짧은 라인에 등장.
    top_lines = lines[:10]
    match_count = 0
    for _, _, _, title in CHAPTER_MARKERS:
        if len(title) < 15:
            continue
        for line in top_lines:
            if len(line.strip()) > 45:
                continue
            if re.search(re.escape(title), line, re.IGNORECASE):
                match_count += 1
                break
        if match_count >= 2:
            return True

    return False


def find_chapter_start(text: str, marker_title: str) -> int | None:
    """텍스트에서 챕터 제목이 등장하는 위치를 찾음.

    조건:
    - TOC 페이지가 아닐 것
    - 페이지 상단 5줄 이내에 등장
    - 단어 경계(\b) 매칭 (예: "The Voice" ≠ "The voices")
    - 60자 이하의 짧은 라인 (나레이션 텍스트 제외)
    """
    if is_toc_page(text):
        return None

    # 커리 따옴표 정규화 후 단어 경계 매칭
    normalized = normalize_quotes(text)
    pattern = r"\b" + re.escape(marker_title) + r"\b"
    for i, line in enumerate(normalized.split("\n")):
        # 챕터 제목은 보통 페이지 상단 5줄 이내에 등장
        if i > 5:
            break
        # 60자 이상의 긴 라인은 나레이션이므로 무시
        if len(line.strip()) > 60:
            continue
        if re.search(pattern, line, re.IGNORECASE):
            return i
    return None


def build_chapters():
    pages = load_all_pages()
    print(f"[BuildChapters] 총 페이지: {len(pages)}")

    CHAPTERS_DIR.mkdir(parents=True, exist_ok=True)

    # 각 챕터의 시작 페이지 인덱스 찾기 (각 마커는 최대 1번만 매칭)
    chapter_assignments: list[tuple[int, int]] = []  # (page_index, marker_index)
    found_markers: set[int] = set()

    for page_idx, (filename, text) in enumerate(pages):
        if not text:
            continue
        for marker_idx, (ch_id, part, narrator, title) in enumerate(CHAPTER_MARKERS):
            if marker_idx in found_markers:
                continue
            pos = find_chapter_start(text, title)
            if pos is not None:
                chapter_assignments.append((page_idx, marker_idx))
                found_markers.add(marker_idx)
                print(f"[BuildChapters] Found '{title}' at {filename}")
                break

    if not chapter_assignments:
        print("[BuildChapters] 챕터를 찾을 수 없습니다!")
        sys.exit(1)

    # 챕터 사이의 페이지 정렬
    chapter_assignments.sort(key=lambda x: x[0])

    # 챕터별 텍스트 병합
    chapter_map = []

    for i, (start_page_idx, marker_idx) in enumerate(chapter_assignments):
        ch_id, part, narrator, title = CHAPTER_MARKERS[marker_idx]

        # 다음 챕터 시작 전까지의 페이지
        if i + 1 < len(chapter_assignments):
            end_page_idx = chapter_assignments[i + 1][0]
        else:
            end_page_idx = len(pages)

        # _skip 파트는 번역 대상이 아니므로 건너뜀
        if part == "_skip":
            print(
                f"[BuildChapters] {ch_id}: '{title}' — 스킵 (비번역 대상)"
            )
            continue

        # 해당 범위의 텍스트 병합
        chapter_text_parts = []
        page_files = []
        for j in range(start_page_idx, end_page_idx):
            filename, text = pages[j]
            if text:
                chapter_text_parts.append(text)
                page_files.append(filename)

        chapter_text = "\n\n".join(chapter_text_parts)

        # 저장
        out_file = CHAPTERS_DIR / f"{ch_id}.txt"
        out_file.write_text(chapter_text, encoding="utf-8")

        chapter_info = {
            "id": ch_id,
            "part": part,
            "narrator": narrator,
            "title": title,
            "pages": page_files,
            "page_count": len(page_files),
            "char_count": len(chapter_text),
        }
        chapter_map.append(chapter_info)

        print(
            f"[BuildChapters] {ch_id}: '{title}' "
            f"({len(page_files)} pages, {len(chapter_text):,} chars)"
        )

    # 챕터 맵 저장
    map_file = CHAPTERS_DIR / "chapter_map.json"
    map_file.write_text(
        json.dumps(chapter_map, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(f"\n[BuildChapters] 완료! {len(chapter_map)}개 챕터 생성")
    print(f"[BuildChapters] 챕터 맵: {map_file}")

    # 미할당 페이지 확인
    assigned_pages = set()
    for i, (start_idx, _) in enumerate(chapter_assignments):
        end_idx = (
            chapter_assignments[i + 1][0]
            if i + 1 < len(chapter_assignments)
            else len(pages)
        )
        for j in range(start_idx, end_idx):
            assigned_pages.add(j)

    unassigned = [
        pages[j][0]
        for j in range(len(pages))
        if j not in assigned_pages and pages[j][1]
    ]
    if unassigned:
        print(f"[BuildChapters] ⚠ 미할당 페이지 {len(unassigned)}개: {unassigned[:5]}...")


if __name__ == "__main__":
    build_chapters()
