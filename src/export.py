"""번역된 텍스트를 DOCX + HTML + EPUB으로 출력합니다.

chapter_map.json 기준으로 챕터 순서와 제목을 결정합니다.
(glob 알파벳 정렬 사용 안 함 — 순서 보장)

출력:
    output/Prince_Lestat_번역.docx   (primary)
    output/Prince_Lestat_번역.html   (브라우저 미리보기용)
    output/Prince_Lestat_번역.epub   (e-reader용 — Leaf 3 등)
"""

import json
from pathlib import Path

TRANSLATED_DIR = Path("output/translated")
CHAPTERS_DIR = Path("output/chapters")
OUTPUT_DIR = Path("output")
CONFIG_PATH = Path("config.json")


# ──────────────────────────────────────────────
# 공통 데이터 로딩
# ──────────────────────────────────────────────

def load_config() -> dict:
    if not CONFIG_PATH.exists():
        print("[Export] config.json not found.")
        raise SystemExit(1)
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def load_chapter_map() -> list[dict]:
    map_file = CHAPTERS_DIR / "chapter_map.json"
    if not map_file.exists():
        print("[Export] chapter_map.json not found. Run build_chapters.py first.")
        raise SystemExit(1)
    return json.loads(map_file.read_text(encoding="utf-8"))


def parse_blocks(text: str) -> list[dict]:
    """텍스트를 블록 단위로 파싱.

    마크다운 헤딩(#, ##, ###)과 구분선(---)을 별도 타입으로 처리.
    반환: [{"type": "text"|"h1"|"h2"|"h3"|"hr", "content": str}]
    """
    blocks: list[dict] = []
    for raw in text.split("\n\n"):
        para = raw.strip()
        if not para:
            continue
        if para == "---":
            # 장면 전환 구분선
            blocks.append({"type": "hr", "content": ""})
        elif para.startswith("### "):
            blocks.append({"type": "h3", "content": para[4:].strip()})
        elif para.startswith("## "):
            blocks.append({"type": "h2", "content": para[3:].strip()})
        elif para.startswith("# "):
            blocks.append({"type": "h1", "content": para[2:].strip()})
        else:
            blocks.append({"type": "text", "content": para})
    return blocks


def load_chapters(chapter_map: list[dict]) -> list[dict]:
    """chapter_map 순서대로 번역 텍스트 로드.

    반환: [{"id", "title", "part", "narrator", "blocks": [{"type", "content"}]}]
    """
    chapters = []
    for entry in chapter_map:
        ch_id = entry["id"]
        translated_file = TRANSLATED_DIR / f"{ch_id}.txt"

        if not translated_file.exists():
            print(f"  ⚠ 번역 파일 없음: {ch_id}.txt — 건너뜀")
            continue

        text = translated_file.read_text(encoding="utf-8").strip()
        blocks = parse_blocks(text)

        chapters.append({
            "id": ch_id,
            "title": entry.get("title", ch_id),
            "part": entry.get("part", ""),
            "narrator": entry.get("narrator", ""),
            "blocks": blocks,
        })

    return chapters


# ──────────────────────────────────────────────
# DOCX 출력
# ──────────────────────────────────────────────

def export_docx(chapters: list[dict], title: str, output_path: Path) -> None:
    """python-docx로 DOCX 생성."""
    try:
        from docx import Document
        from docx.shared import Pt, Cm
        from docx.enum.text import WD_ALIGN_PARAGRAPH
    except ImportError:
        print("[Export] python-docx 없음. pip install python-docx")
        raise

    doc = Document()

    # ── 기본 스타일 설정 ──
    style = doc.styles["Normal"]
    style.font.name = "맑은 고딕"
    style.font.size = Pt(11)
    style.paragraph_format.line_spacing = Pt(20)
    style.paragraph_format.space_after = Pt(6)

    # 페이지 여백
    for section in doc.sections:
        section.top_margin = Cm(2.5)
        section.bottom_margin = Cm(2.5)
        section.left_margin = Cm(3.0)
        section.right_margin = Cm(3.0)

    # ── 책 제목 ──
    title_para = doc.add_paragraph()
    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title_para.add_run(title)
    title_run.font.name = "맑은 고딕"
    title_run.font.size = Pt(24)
    title_run.bold = True
    doc.add_paragraph()  # 빈 줄

    # 파트 변경 추적 (파트 제목 중복 방지)
    seen_parts: set[str] = set()

    for chapter in chapters:
        part = chapter["part"]
        ch_title = chapter["title"]
        narrator = chapter["narrator"]
        blocks = chapter["blocks"]

        # ── 파트 구분자 (Part I, Part II 등) ──
        if part and part not in seen_parts and not part.startswith("_"):
            seen_parts.add(part)
            doc.add_page_break()
            h1 = doc.add_heading(part, level=1)
            h1.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in h1.runs:
                run.font.name = "맑은 고딕"

        # ── 챕터 제목 ──
        h2 = doc.add_heading(ch_title, level=2)
        for run in h2.runs:
            run.font.name = "맑은 고딕"

        # ── 화자 (있을 때만) ──
        if narrator:
            narrator_para = doc.add_paragraph()
            narrator_run = narrator_para.add_run(f"— {narrator} 의 시점 —")
            narrator_run.font.name = "맑은 고딕"
            narrator_run.font.size = Pt(10)
            narrator_run.italic = True
            narrator_para.alignment = WD_ALIGN_PARAGRAPH.CENTER

        # ── 본문 블록 ──
        for block in blocks:
            btype = block["type"]
            content = block["content"]
            if btype == "hr":
                # 장면 전환 구분선: 빈 단락 + 상단 테두리
                from docx.oxml.ns import qn
                from docx.oxml import OxmlElement
                hr_para = doc.add_paragraph()
                hr_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                hr_run = hr_para.add_run("✦ ✦ ✦")
                hr_run.font.name = "맑은 고딕"
                hr_run.font.size = Pt(9)
                hr_run.font.color.rgb = None  # 기본 색
            elif btype == "h1":
                h = doc.add_heading(content, level=3)
                for run in h.runs:
                    run.font.name = "맑은 고딕"
            elif btype == "h2":
                h = doc.add_heading(content, level=4)
                for run in h.runs:
                    run.font.name = "맑은 고딕"
            elif btype == "h3":
                h = doc.add_heading(content, level=5)
                for run in h.runs:
                    run.font.name = "맑은 고딕"
            else:
                p = doc.add_paragraph(content)
                p.style = doc.styles["Normal"]

    doc.save(str(output_path))
    print(f"[Export] DOCX 저장: {output_path} ({output_path.stat().st_size // 1024:,} KB)")


# ──────────────────────────────────────────────
# HTML 출력
# ──────────────────────────────────────────────

HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="ko">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{title}</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}

        body {{
            font-family: '맑은 고딕', 'Malgun Gothic', 'Apple SD Gothic Neo', sans-serif;
            font-size: 17px;
            line-height: 1.9;
            color: #1a1a1a;
            background: #f8f8f6;
        }}

        .book-wrapper {{
            max-width: 720px;
            margin: 0 auto;
            padding: 48px 24px 80px;
        }}

        h1.book-title {{
            font-size: 32px;
            font-weight: 700;
            text-align: center;
            margin-bottom: 64px;
            padding-bottom: 24px;
            border-bottom: 3px solid #222;
            letter-spacing: -0.5px;
        }}

        h2.part-title {{
            font-size: 13px;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 3px;
            color: #888;
            text-align: center;
            margin-top: 72px;
            margin-bottom: 8px;
        }}

        h3.chapter-title {{
            font-size: 22px;
            font-weight: 700;
            text-align: center;
            margin-top: 16px;
            margin-bottom: 8px;
            color: #111;
        }}

        .narrator {{
            font-size: 13px;
            color: #999;
            text-align: center;
            font-style: italic;
            margin-bottom: 32px;
        }}

        .chapter-body {{
            margin-bottom: 64px;
        }}

        p {{
            margin-bottom: 14px;
            text-align: justify;
            word-break: keep-all;
        }}

        hr.chapter-sep {{
            border: none;
            border-top: 1px solid #ddd;
            margin: 56px 0;
        }}

        h4.section-title, h5.section-title, h6.section-title {{
            font-size: 16px;
            font-weight: 600;
            margin: 24px 0 12px;
            color: #333;
        }}

        p.scene-break {{
            text-align: center;
            color: #bbb;
            font-size: 13px;
            margin: 28px 0;
            letter-spacing: 6px;
        }}
    </style>
</head>
<body>
<div class="book-wrapper">
    <h1 class="book-title">{title}</h1>
    {body}
</div>
</body>
</html>
"""


def _esc(text: str) -> str:
    """HTML 특수문자 이스케이프."""
    return (
        text
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def export_html(chapters: list[dict], title: str, output_path: Path) -> None:
    """HTML 생성 (Jinja2 없이 직접 렌더링)."""
    seen_parts: set[str] = set()
    body_parts: list[str] = []

    for i, chapter in enumerate(chapters):
        part = chapter["part"]
        ch_title = chapter["title"]
        narrator = chapter["narrator"]
        blocks = chapter["blocks"]

        # 챕터 구분선 (첫 챕터 제외)
        if i > 0:
            body_parts.append('<hr class="chapter-sep">')

        # 파트 제목
        if part and part not in seen_parts and not part.startswith("_"):
            seen_parts.add(part)
            body_parts.append(f'<h2 class="part-title">{_esc(part)}</h2>')

        # 챕터 제목
        body_parts.append(f'<h3 class="chapter-title">{_esc(ch_title)}</h3>')

        # 화자
        if narrator:
            body_parts.append(f'<p class="narrator">— {_esc(narrator)} 의 시점 —</p>')

        # 본문 블록
        body_parts.append('<div class="chapter-body">')
        for block in blocks:
            btype = block["type"]
            content = _esc(block["content"])
            if btype == "hr":
                body_parts.append('<p class="scene-break">✦ ✦ ✦</p>')
            elif btype == "h1":
                body_parts.append(f'<h4 class="section-title">{content}</h4>')
            elif btype == "h2":
                body_parts.append(f'<h5 class="section-title">{content}</h5>')
            elif btype == "h3":
                body_parts.append(f'<h6 class="section-title">{content}</h6>')
            else:
                body_parts.append(f"<p>{content}</p>")
        body_parts.append("</div>")

    html = HTML_TEMPLATE.format(
        title=_esc(title),
        body="\n".join(body_parts),
    )
    output_path.write_text(html, encoding="utf-8")
    print(f"[Export] HTML 저장: {output_path} ({output_path.stat().st_size // 1024:,} KB)")


# ──────────────────────────────────────────────
# EPUB 출력
# ──────────────────────────────────────────────

EPUB_CSS = """\
body {
    font-family: serif;
    font-size: 1em;
    line-height: 1.8;
    margin: 1em 1.5em;
    color: #1a1a1a;
    word-break: keep-all;
}
h1.book-title {
    font-size: 1.8em;
    font-weight: bold;
    text-align: center;
    margin: 2em 0 1em;
    padding-bottom: 0.5em;
    border-bottom: 2px solid #333;
}
h2.part-title {
    font-size: 0.85em;
    font-weight: bold;
    letter-spacing: 0.15em;
    color: #888;
    text-align: center;
    margin-top: 3em;
    margin-bottom: 0.5em;
    text-transform: uppercase;
}
h2.chapter-title {
    font-size: 1.4em;
    font-weight: bold;
    text-align: center;
    margin: 0.5em 0 0.3em;
}
p.narrator {
    font-size: 0.85em;
    color: #999;
    text-align: center;
    font-style: italic;
    margin-bottom: 1.5em;
}
p {
    margin: 0 0 0.8em 0;
    text-align: justify;
}
p.scene-break {
    text-align: center;
    color: #bbb;
    letter-spacing: 0.4em;
    margin: 1.5em 0;
}
h3.section-title {
    font-size: 1.1em;
    font-weight: bold;
    margin: 1.5em 0 0.5em;
}
"""


def _blocks_to_html(blocks: list[dict], part: str, ch_title: str, narrator: str,
                    show_part: bool) -> str:
    """챕터 블록 목록을 EPUB용 XHTML 본문 문자열로 변환."""
    parts: list[str] = []

    if show_part and part and not part.startswith("_"):
        parts.append(f'<h2 class="part-title">{_esc(part)}</h2>')

    parts.append(f'<h2 class="chapter-title">{_esc(ch_title)}</h2>')

    if narrator:
        parts.append(f'<p class="narrator">— {_esc(narrator)} 의 시점 —</p>')

    for block in blocks:
        btype = block["type"]
        content = _esc(block["content"])
        if btype == "hr":
            parts.append('<p class="scene-break">✦ ✦ ✦</p>')
        elif btype in ("h1", "h2", "h3"):
            parts.append(f'<h3 class="section-title">{content}</h3>')
        else:
            parts.append(f"<p>{content}</p>")

    return "\n".join(parts)


def export_epub(chapters: list[dict], title: str, output_path: Path,
                author: str = "Anne Rice", language: str = "ko") -> None:
    """EbookLib으로 EPUB 3 생성.

    TOC, 챕터별 파일, 북마크 지원 구조로 생성.
    Leaf 3(Android) e-reader 호환.
    """
    try:
        from ebooklib import epub
    except ImportError:
        print("[Export] ebooklib 없음. pip install ebooklib")
        raise

    import uuid

    book = epub.EpubBook()

    # ── 메타데이터 ──
    book.set_identifier(str(uuid.uuid4()))
    book.set_title(title)
    book.set_language(language)
    book.add_author(author)
    book.add_metadata("DC", "description", f"{title} — 한국어 번역")

    # ── CSS ──
    css = epub.EpubItem(
        uid="style",
        file_name="style.css",
        media_type="text/css",
        content=EPUB_CSS.encode("utf-8"),
    )
    book.add_item(css)

    # ── 표지 페이지 ──
    cover_html = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<!DOCTYPE html>'
        '<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="ko" lang="ko">'
        '<head><meta charset="utf-8"/>'
        '<link rel="stylesheet" type="text/css" href="style.css"/>'
        f'<title>{_esc(title)}</title>'
        "</head><body>"
        f'<h1 class="book-title">{_esc(title)}</h1>'
        f'<p style="text-align:center;color:#666;font-size:0.9em;">{_esc(author)}</p>'
        '<p style="text-align:center;color:#aaa;font-size:0.8em;margin-top:3em;">한국어 번역</p>'
        "</body></html>"
    )
    cover_chapter = epub.EpubHtml(
        uid="cover",
        file_name="cover.xhtml",
        title="표지",
        lang="ko",
    )
    cover_chapter.content = cover_html.encode("utf-8")
    cover_chapter.add_item(css)
    book.add_item(cover_chapter)

    # ── 챕터별 EPUB 아이템 생성 ──
    epub_chapters: list[epub.EpubHtml] = [cover_chapter]
    toc_items: list[epub.Link] = []
    seen_parts: set[str] = set()

    for chapter in chapters:
        ch_id = chapter["id"]
        ch_title = chapter["title"]
        part = chapter["part"]
        narrator = chapter["narrator"]
        blocks = chapter["blocks"]

        show_part = part and part not in seen_parts and not part.startswith("_")
        if show_part:
            seen_parts.add(part)

        body_html = _blocks_to_html(blocks, part, ch_title, narrator, show_part)

        xhtml = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<!DOCTYPE html>'
            '<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="ko" lang="ko">'
            '<head><meta charset="utf-8"/>'
            '<link rel="stylesheet" type="text/css" href="style.css"/>'
            f'<title>{_esc(ch_title)}</title>'
            f'</head><body id="{ch_id}">'
            f'{body_html}'
            "</body></html>"
        )

        item = epub.EpubHtml(
            uid=ch_id,
            file_name=f"{ch_id}.xhtml",
            title=ch_title,
            lang="ko",
        )
        item.content = xhtml.encode("utf-8")
        item.add_item(css)
        book.add_item(item)
        epub_chapters.append(item)
        toc_items.append(epub.Link(f"{ch_id}.xhtml", ch_title, ch_id))

    # ── TOC + spine ──
    book.toc = tuple(toc_items)
    book.spine = ["nav"] + epub_chapters  # type: ignore[list-item]

    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())

    epub.write_epub(str(output_path), book, {})
    print(f"[Export] EPUB 저장: {output_path} ({output_path.stat().st_size // 1024:,} KB)")


# ──────────────────────────────────────────────
# 메인
# ──────────────────────────────────────────────

def export() -> None:
    config = load_config()
    title: str = config.get("book_title", "번역서")
    output_formats: list[str] = config.get("output_format", ["docx"])

    if not TRANSLATED_DIR.exists():
        print("[Export] output/translated/ 폴더 없음. 번역을 먼저 실행하세요.")
        raise SystemExit(1)

    chapter_map = load_chapter_map()
    chapters = load_chapters(chapter_map)

    if not chapters:
        print("[Export] 번역 파일이 없습니다.")
        raise SystemExit(1)

    total_paragraphs = sum(len(ch["blocks"]) for ch in chapters)
    print(f"[Export] 챕터: {len(chapters)}개, 문단: {total_paragraphs:,}개")
    print(f"[Export] 출력 형식: {output_formats}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    safe_title = title.replace(" ", "_")

    if "docx" in output_formats:
        docx_path = OUTPUT_DIR / f"{safe_title}_번역.docx"
        export_docx(chapters, title, docx_path)

    if "html" in output_formats:
        html_path = OUTPUT_DIR / f"{safe_title}_번역.html"
        export_html(chapters, title, html_path)

    if "epub" in output_formats:
        epub_path = OUTPUT_DIR / f"{safe_title}_번역.epub"
        epub_author: str = config.get("epub_author", "")
        epub_language: str = config.get("epub_language", "ko")
        export_epub(chapters, title, epub_path, author=epub_author, language=epub_language)

    print("[Export] 완료!")


if __name__ == "__main__":
    try:
        export()
    except KeyboardInterrupt:
        print("\n[Export] 중단됨.")
    except Exception as e:
        print(f"[Export] Error: {e}")
        raise SystemExit(1)
