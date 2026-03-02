# RUNBOOK — Kindle 소설 한국어 번역 자동화 파이프라인

> **대상**: 새 세션 시작 시, 또는 새로운 책을 번역할 때 반드시 이 문서를 먼저 읽을 것.

---

## 개요

Kindle Cloud Reader에서 영어 소설을 캡처 → OCR 텍스트 추출 → 챕터 분할 →
Claude API 한국어 번역 → DOCX + HTML 출력하는 자동화 파이프라인.

```
[Step 1] capture.js         Kindle 페이지 스크린샷 (PNG)
[Step 2] extract_ocr.py     Tesseract OCR → 텍스트 파일
[Step 3] build_chapters.py  페이지별 텍스트 → 챕터별 병합
[Step 4] translate_claude.py Claude API 한국어 번역
[Step 4.5] postprocess.py   후처리 (오타 교정 + 잘림 감지 + 파트 헤더 정리)
[Step 5] export.py          DOCX + HTML 최종 출력
```

---

## 1. 새 책 시작 전 준비 사항

### 1-1. config.json 수정

```json
{
  "book_title": "책 제목 (한국어 or 영어)",
  "start_page": 1,
  "end_page": 598,
  "screenshot_delay_ms": 1500,
  "kindle_url": "https://read.amazon.com",
  "output_format": ["docx", "html"],
  "chunk_size": 3000
}
```

| 항목 | 설명 |
|------|------|
| `book_title` | 출력 파일명에 사용됨 (`{title}_번역.docx`) |
| `start_page` / `end_page` | Kindle 페이지 번호 (소설 본문 시작~끝) |
| `screenshot_delay_ms` | 페이지 로딩 대기 시간. 네트워크가 느리면 2000~2500으로 늘림 |
| `chunk_size` | 챕터 빌더용 청크 크기. 기본값 3000 유지 |

### 1-2. 용어집 생성

새 책 전용 용어집 JSON 파일 생성:

```json
{
  "characters": {
    "Louis de Pointe du Lac": "루이 드 포인트 뒤 라크",
    "Lestat de Lioncourt": "레스타 드 리옹쿠르"
  },
  "places": {
    "New Orleans": "뉴올리언스"
  },
  "vampire_terms": {
    "Dark Gift": "어둠의 선물",
    "Blood Bond": "혈연"
  },
  "organizations": {},
  "chapter_narrators": {
    "ch01": "루이"
  }
}
```

**파일명 규칙**: `{책 영어 제목 소문자-하이픈}.json`
- 예: `prince-lestat-glossary.json`, `interview-vampire-glossary.json`

`translate_claude.py` 상단의 `GLOSSARY_PATH`를 새 파일로 변경:

```python
GLOSSARY_PATH = Path("새-책-glossary.json")
```

### 1-3. build_chapters.py CHAPTER_MARKERS 수정

`src/build_chapters.py` 파일 내 `CHAPTER_MARKERS` 리스트를 새 책의 챕터 제목으로 교체.
TOC 페이지를 보고 정확한 챕터 제목을 입력해야 함.

**주의**: 커리 따옴표(`'` `"`) → 직선 따옴표(`'` `"`)로 변경 필수 (OCR 정규화 있음)

### 1-4. 이전 output/ 정리

새 책 시작 전 아래 폴더를 비우거나 rename:

```bash
# 백업 후 새로 시작
mv output/translated output/translated_이전책
mv output/chapters output/chapters_이전책
mv output/screenshots output/screenshots_이전책
mv output/text output/text_이전책
```

---

## 2. 전체 실행 명령어 (순서대로)

```bash
# 전제: .env 파일에 API 키 설정 완료
# ANTHROPIC_API_KEY=sk-ant-...
# OPENAI_API_KEY=sk-...  (GPT Vision 사용 시)

# Step 1: Kindle 캡처 (Chromium 브라우저 자동화)
node src/capture.js

# Step 2: OCR 텍스트 추출
python src/extract_ocr.py

# Step 3: 챕터 빌드
python src/build_chapters.py

# Step 4: Claude API 번역 (중단 시 재실행하면 자동 재개)
python src/translate_claude.py

# Step 4.5: 후처리 (오타 교정 + 잘림 감지 + 파트 헤더 제거)
python src/postprocess.py

# Step 5: 최종 출력
python src/export.py
```

---

## 3. 단계별 주의사항

### Step 1 — capture.js

- Kindle Cloud Reader에 **로그인된 상태**에서 실행해야 함
- 실행 전 브라우저에서 Kindle 책이 열려 있어야 함
- 재시작 지원: 이미 캡처된 페이지는 자동 스킵 (`output/screenshots/page_XXXX.png` 존재 확인)
- 캡처 실패 페이지가 있으면 해당 PNG 삭제 후 재실행

### Step 2 — extract_ocr.py

- Tesseract가 설치되어 있어야 함 (`tesseract --version` 확인)
- 재시작 지원: 이미 추출된 텍스트 파일 스킵
- OCR 품질이 낮으면 대안: `node src/extract.js` (GPT-4o-mini Vision, 유료)

### Step 3 — build_chapters.py

- `CHAPTER_MARKERS`가 실제 책 챕터 제목과 정확히 일치해야 함
- TOC 페이지 번호 확인: 로그에서 "TOC skip" 메시지로 확인
- **chapter_map.json 생성 확인**: `output/chapters/chapter_map.json` 존재해야 다음 단계 진행 가능
- 챕터 수가 예상과 다르면: OCR 오류 또는 마커 불일치 → build_chapters.py 디버깅 필요

### Step 4 — translate_claude.py

- 모델: `claude-sonnet-4-6` (변경 시 비용/품질 주의)
- MAX_TOKENS: `16384` — 줄이면 긴 챕터 잘림 위험
- 청크 기준: `20000자`초과 챕터만 분할, 청크 크기 `10000자`
- 재시작: `output/translated/` 에 파일 있으면 자동 스킵
- **잘림 감지**: 번역 후 `postprocess.py`로 반드시 확인
- 번역 완료 확인: `dir output\translated | find /c ".txt"`로 파일 수 확인

### Step 4.5 — postprocess.py

```bash
# 실제 교정 적용
python src/postprocess.py

# 변경 없이 리포트만 (테스트용)
python src/postprocess.py --dry-run

# 특정 챕터만 처리
python src/postprocess.py --chapter ch01
```

**확인 항목**:
- `⚠ 문단 수 부족` 경고 → 해당 챕터 번역 삭제 후 재번역
- `⚠ 글자 수 부족` 경고 → 잘림 가능성, 원문 대비 확인
- `말미 파트 헤더 제거` → OCR 아티팩트 자동 제거됨

**잘림 챕터 재번역**:

```bash
# 잘린 챕터 파일 삭제 (예: ch01, ch05)
del output\translated\ch01.txt
del output\translated\ch05.txt

# 재번역 (삭제된 챕터만 자동 번역)
python src/translate_claude.py
```

### Step 5 — export.py

- 출력 파일: `output/{book_title}_번역.docx`, `output/{book_title}_번역.html`
- `chapter_map.json` 순서 기반으로 출력 (알파벳 순서 아님)
- DOCX 폰트: `맑은 고딕` (Windows 기본 탑재)
- 장면 전환 `---` → `✦ ✦ ✦`로 렌더링됨

---

## 4. 같은 세계관 다른 책 번역 시 체크리스트

Anne Rice 뱀파이어 연대기 시리즈 (또는 유사 소설) 번역 시:

- [ ] `config.json` — `book_title`, `end_page` 수정
- [ ] 새 용어집 JSON 생성 (기존 용어집에서 공통 항목 복사 가능)
- [ ] `translate_claude.py` — `GLOSSARY_PATH` 변경
- [ ] `build_chapters.py` — `CHAPTER_MARKERS` 전면 교체
- [ ] `postprocess.py` — `KNOWN_FIXES`에 새 책 고유 오타 추가 (필요 시)
- [ ] `output/` 폴더 정리 (이전 책 데이터 백업)
- [ ] `prince-lestat-glossary.json` 참조용으로 보존 (용어 일관성)

**공통 용어 재사용 팁**: Anne Rice 시리즈는 캐릭터와 뱀파이어 용어가 겹침.
`prince-lestat-glossary.json`에서 `vampire_terms`와 반복 등장 인물 항목을 복사하면 번역 일관성 유지.

---

## 5. 자주 발생하는 문제 및 해결법

| 문제 | 원인 | 해결 |
|------|------|------|
| 챕터 수가 예상보다 적음 | CHAPTER_MARKERS 불일치 (커리 따옴표 등) | `normalize_quotes()` 확인, 마커 재검토 |
| 번역이 중간에 잘림 | MAX_TOKENS 부족 또는 청크 크기 초과 | 해당 파일 삭제 후 재번역, chunk_size 줄이기 |
| DOCX 파트 헤더 중복 | OCR이 파트 타이틀 페이지를 직전 챕터에 포함 | `postprocess.py` 자동 처리 (`strip_trailing_part_header`) |
| `---` 텍스트로 출력됨 | parse_blocks 인식 실패 | `---`가 단독 `\n\n` 단락으로 있는지 확인 |
| OCR 인식률 낮음 | 스크린샷 품질 / Tesseract 한계 | GPT Vision 대체 (`node src/extract.js`) |
| Kindle 페이지 캡처 안 됨 | 세션 만료 / DRM | 브라우저에서 수동 로그인 후 재실행 |
| `python-docx` ImportError | 패키지 미설치 | `pip install python-docx` |
| `No module named 'anthropic'` | 패키지 미설치 | `pip install -r requirements.txt` |

---

## 6. 설치 (최초 1회)

```bash
# Node.js 패키지
npm install
npx playwright install chromium

# Python 패키지
pip install -r requirements.txt

# Tesseract OCR (Windows)
# https://github.com/UB-Mannheim/tesseract/wiki
# 설치 후 PATH 등록 필요
tesseract --version  # 확인
```

**필수 환경 변수** (`.env` 파일):

```
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...
DEEPL_API_KEY=...
```

---

## 7. 완료된 번역 목록

| 책 제목 | 완료 날짜 | 챕터 수 | 용어집 |
|---------|----------|---------|--------|
| Prince Lestat (Anne Rice) | 2026-03-02 | 36챕터 | `prince-lestat-glossary.json` |

---

## 8. 파일 구조 참고

```
amzkin-cap/
├── src/
│   ├── capture.js           # Step 1
│   ├── extract_ocr.py       # Step 2a (메인)
│   ├── extract.js           # Step 2b (GPT Vision 대체)
│   ├── build_chapters.py    # Step 3
│   ├── translate_claude.py  # Step 4 (메인)
│   ├── translate.py         # Step 4b (DeepL 대체)
│   ├── postprocess.py       # Step 4.5
│   └── export.py            # Step 5
├── srt/                     # 자막 번역 (별개 프로젝트, SRT 파일용)
├── output/
│   ├── screenshots/         # Step 1 결과 (git 제외)
│   ├── text/                # Step 2 결과 (git 제외)
│   ├── chapters/            # Step 3 결과
│   │   └── chapter_map.json # 챕터 메타데이터 (중요!)
│   └── translated/          # Step 4 결과 (git 제외)
├── prince-lestat-glossary.json
├── config.json
├── RUNBOOK.md               # 이 파일
├── CLAUDE.md                # Claude Code 지시사항
└── tasks/
    ├── todo.md              # 진행 상황
    └── lessons.md           # 디버깅 교훈
```
