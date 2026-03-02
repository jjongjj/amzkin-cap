# amzkin-cap: Kindle 영어 소설 → 한국어 번역 자동화

## Project Overview

Kindle Cloud Reader에서 영어 소설을 캡처 → Tesseract OCR 텍스트 추출 → 챕터 빌드 → Claude API 한국어 번역 → DOCX 출력하는 자동화 파이프라인.

현재 대상: **Prince Lestat** (Anne Rice) — 598페이지, 36개 챕터.

## Tech Stack

| 역할 | 도구 |
|------|------|
| 브라우저 자동화 | Playwright (Node.js) |
| 텍스트 추출 (1차) | Tesseract OCR (pytesseract + Pillow) — 무료 로컬 |
| 텍스트 추출 (대체) | OpenAI GPT-4o-mini Vision API — 유료, 정확도 높음 |
| 챕터 빌드 | Python (build_chapters.py) — TOC 감지 + 마커 매칭 |
| 번역 | Anthropic Claude API (claude-sonnet-4-20250514) — 용어집 + 화자 컨텍스트 |
| 번역 (대체) | DeepL API (무료 플랜) — 단순 번역용 |
| 문서 출력 | Python (python-docx) |

## Package Management

- **Node.js**: `npm` 사용
- **Python**: `pip` 사용

## Project Structure

```
src/
├── capture.js           # Step 1: Playwright 페이지 캡처
├── extract_ocr.py       # Step 2a: Tesseract OCR 텍스트 추출 (메인)
├── extract.js           # Step 2b: GPT Vision 텍스트 추출 (대체)
├── build_chapters.py    # Step 3: 페이지 → 챕터 병합 (TOC 감지 + 마커 매칭)
├── translate_claude.py  # Step 4a: Claude API 번역 (메인, 용어집/화자 지원)
├── translate.py         # Step 4b: DeepL 번역 (대체)
├── export.py            # Step 5: DOCX/HTML 출력
└── run.js               # 파이프라인 오케스트레이터
output/
├── screenshots/         # 페이지별 PNG (598개)
├── text/                # 추출된 영문 텍스트 (page_0001.txt ~ page_0598.txt)
├── chapters/            # 챕터별 병합 텍스트 (ch01.txt ~ appendix2.txt + chapter_map.json)
└── translated/          # 번역된 한국어 텍스트 (챕터 ID별)
prince-lestat-glossary.json  # 용어집 (55+ 인물, 장소, 뱀파이어 용어, 챕터 화자)
config.json                  # 설정 (시작/끝 페이지, 딜레이 등)
.env                         # API 키
tasks/
├── todo.md              # 진행 상황 추적
└── lessons.md           # 디버깅 교훈 기록
```

## Commands

```bash
# 설치
npm install
pip install -r requirements.txt
npx playwright install chromium

# 파이프라인 개별 실행
node src/capture.js            # Step 1: 페이지 캡처
python src/extract_ocr.py      # Step 2: Tesseract OCR 텍스트 추출
python src/build_chapters.py   # Step 3: 챕터 빌드 (36개 챕터 생성)
python src/translate_claude.py # Step 4: Claude API 번역
python src/export.py           # Step 5: DOCX 출력

# 대체 스텝 (필요 시)
node src/extract.js            # Step 2 대체: GPT Vision 추출
python src/translate.py        # Step 4 대체: DeepL 번역
```

## Key Files

### prince-lestat-glossary.json
번역 품질을 위한 용어집. 구조:
- `characters`: 인물 이름 영→한 매핑 (55+ 항목)
- `places`: 장소 이름 매핑
- `vampire_terms`: 뱀파이어 고유 용어 (Blood Genesis, Dark Gift 등)
- `chapter_narrators`: 챕터별 화자 매핑
- `character_notes`: 캐릭터 관계/특성 설명

### output/chapters/chapter_map.json
build_chapters.py 실행 결과. 36개 챕터 메타데이터:
- `id`, `part`, `narrator`, `title`, `pages`, `page_count`, `char_count`

## Coding Conventions

### JavaScript (capture.js, extract.js)
- ES modules (`import/export`)
- `async/await` 패턴
- `dotenv`로 환경 변수 로드
- 재시작 지원: 이미 처리된 파일 스킵 로직 필수

### Python (build_chapters.py, translate_claude.py, export.py)
- Type hints 사용
- `python-dotenv`로 환경 변수 로드
- 재시작 지원: 처리 완료 파일 추적

## Environment Variables

`.env` 파일에 관리 (절대 커밋 금지):
```
OPENAI_API_KEY=sk-...
DEEPL_API_KEY=...
ANTHROPIC_API_KEY=sk-ant-...
```

## build_chapters.py 알고리즘 요약

598 페이지 OCR 텍스트를 36개 챕터로 병합. 핵심 로직:

1. **CHAPTER_MARKERS**: 36개 챕터 마커 (front_blood_genesis ~ appendix2) + `_skip_end` (출판사 페이지)
2. **TOC 감지** (`is_toc_page`): 3단계 — 키워드 / 숫자밀도(3+ 독립 숫자 라인) / 다중마커(상단 10줄 짧은 라인에서 2+ 긴 제목)
3. **챕터 시작 감지** (`find_chapter_start`): 커리 따옴표 정규화 → `\b` 단어 경계 매칭 → 상단 5줄, 60자 이하 라인만
4. **match-once**: 각 마커는 최대 1회만 매칭 (`found_markers` set)
5. **`_skip` 파트**: 챕터 파일 미생성, chapter_map에서 제외

### OCR 관련 주의사항
- Tesseract OCR은 커리 따옴표(`'` U+2019, `"` U+201C/201D) 출력 → `normalize_quotes()` 필수
- 챕터 제목은 짧은 단독 라인에 등장 (나레이션은 60자+)
- 소설 속 엔티티 이름이 챕터 제목과 같을 수 있음 (예: "The Voice") → 단어 경계 + 위치 제약 필수

## translate_claude.py 번역 설정

- 모델: `claude-sonnet-4-20250514`, max_tokens: 8192
- 용어집 (`prince-lestat-glossary.json`) 주입 — 인물, 장소, 뱀파이어 용어
- 챕터별 화자(narrator) 컨텍스트 포함
- 이전 챕터 끝 500자 오버랩으로 문맥 연속성 유지
- 재시작: `output/translated/` 폴더의 기존 파일 스킵
- `_skip` 파트 이중 필터링 (build_chapters + translate_claude 양쪽)

## Rules

- API 키를 소스 코드에 하드코딩 금지
- `.env` 파일 git 커밋 금지
- `output/` 폴더 내용물 git 추적 금지
- API 호출 시 레이트 리밋 대응 딜레이 포함
- 모든 스텝에 재시작(resume) 로직 구현

---

## Workflow Orchestration

### 1. Plan Node Default
- Enter plan mode for ANY non-trivial task (3+ steps or architectural decisions)
- If something goes sideways, STOP and re-plan immediately – don't keep pushing
- Use plan mode for verification steps, not just building
- Write detailed specs upfront to reduce ambiguity

### 2. Subagent Strategy
- Use subagents liberally to keep main context window clean
- Offload research, exploration, and parallel analysis to subagents
- For complex problems, throw more compute at it via subagents
- One tack per subagent for focused execution

### 3. Self-Improvement Loop
- After ANY correction from the user: update `tasks/lessons.md` with the pattern
- Write rules for yourself that prevent the same mistake
- Ruthlessly iterate on these lessons until mistake rate drops
- Review lessons at session start for relevant project

### 4. Verification Before Done
- Never mark a task complete without proving it works
- Diff behavior between main and your changes when relevant
- Ask yourself: "Would a staff engineer approve this?"
- Run tests, check logs, demonstrate correctness

### 5. Demand Elegance (Balanced)
- For non-trivial changes: pause and ask "is there a more elegant way?"
- If a fix feels hacky: "Knowing everything I know now, implement the elegant solution"
- Skip this for simple, obvious fixes – don't over-engineer
- Challenge your own work before presenting it

### 6. Autonomous Bug Fixing
- When given a bug report: just fix it. Don't ask for hand-holding
- Point at logs, errors, failing tests – then resolve them
- Zero context switching required from the user
- Go fix failing CI tests without being told how

---

## Task Management

1. **Plan First**: Write plan to `tasks/todo.md` with checkable items
2. **Verify Plan**: Check in before starting implementation
3. **Track Progress**: Mark items complete as you go
4. **Explain Changes**: High-level summary at each step
5. **Document Results**: Add review section to `tasks/todo.md`
6. **Capture Lessons**: Update `tasks/lessons.md` after corrections

---

## Core Principles

- **Simplicity First**: Make every change as simple as possible. Impact minimal code.
- **No Laziness**: Find root causes. No temporary fixes. Senior developer standards.
- **Minimal Impact**: Changes should only touch what's necessary. Avoid introducing bugs.
