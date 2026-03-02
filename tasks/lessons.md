# Lessons Learned

## 2025-03-02: build_chapters.py 챕터 감지

### 문제 1: "The Voice"가 40+ 페이지에서 매칭
- **원인**: "The Voice"는 챕터 제목이자 소설 속 캐릭터/엔티티. 본문 전체에 등장.
- **1차 원인**: 단어 경계(\b) 미사용 → "The voices"도 매칭
- **2차 원인**: 같은 마커가 여러 페이지에서 중복 매칭
- **해결**:
  - `\b` 단어 경계 추가
  - match-once 로직 (각 마커 최대 1회 매칭)
  - 60자 이상 긴 라인 무시 (나레이션 vs 제목 구분)

### 문제 2: TOC 연속 페이지 미감지
- **원인**: 목차 첫 페이지(page_0009)만 "Contents" 키워드로 감지. 10~13 페이지는 목차 이어짐.
- **해결**:
  - 숫자 밀도 체크 (3+ 독립 숫자 라인 → 목차)
  - 다중 마커 체크 (상단 10줄의 짧은 라인에서 2+ 긴 챕터 제목 → 목차)

### 문제 3: 커리 따옴표 불일치
- **원인**: OCR 출력에 `'` (U+2019), `"` (U+201C/U+201D) 사용. Python 코드의 마커는 직선 따옴표 `'` (U+0027).
- **영향**: ch21 "The Devil's Gambit", ch28 "The Prince's Speech", ch32 "Its Hour Come at Last" 미감지
- **해결**: `normalize_quotes()` 함수로 커리 따옴표를 직선으로 정규화

### 문제 4: 다중 마커 체크 오탐
- **원인**: 전체 페이지 텍스트에서 마커를 검색 → 본문 나레이션에 등장하는 캐릭터 이름이 매칭.
  - 예: page_0580(ch32) 본문에 "Rhoshamandes and Benedict had gone to the opera" → 오탐
- **해결**:
  - 전체 텍스트 → 상단 10줄만 검사
  - 45자+ 긴 라인 제외 (제목은 짧은 단독 라인에 등장)
  - 15자 미만 짧은 마커 제외 ("Cyril", "The Voice" 등 흔한 이름)

### 패턴: OCR + 자연어 텍스트에서의 매칭은 항상 예상보다 어렵다
- 단순 부분 문자열 매칭은 위험 → 단어 경계 + 컨텍스트(라인 길이, 위치) 필수
- 유니코드 변환 문제(커리 따옴표)는 OCR 프로젝트에서 항상 고려해야 함
- match-once 같은 전역 제약이 로컬 매칭보다 더 중요할 수 있음

---

## 2026-03-02: 번역 잘림 + export 전면 수정 + 후처리

### 문제 5: 번역 잘림 (10개 챕터)
- **원인**: MAX_TOKENS=8192 + 청크 기준 30000자 → 긴 챕터가 청크 분할 없이 8192 토큰에서 잘림
- **해결**:
  - MAX_TOKENS → 16384 (Claude API 지원 최대치)
  - 청크 기준: 30000자 → 20000자 (더 적극적으로 분할)
  - 청크 크기: 15000자 → 10000자
  - 잘린 10개 챕터 삭제 후 재번역

### 문제 6: 잘림 감지 부재
- **원인**: 번역 완료 여부를 파일 존재로만 판단 → 내용이 잘려도 완료로 처리
- **해결**: `postprocess.py`에 `check_truncation()` 추가
  - 원문 대비 번역 문단 비율 < 75% → 경고
  - 원문 대비 번역 글자 비율 < 40% → 경고

### 문제 7: Claude API streaming 연결 오류
- **원인**: `stream=True` 파라미터가 `Messages.create()`에서 지원 안 됨
- **해결**: `client.messages.stream()` 컨텍스트 매니저 방식으로 교체

### 문제 8: export.py 챕터 순서 오류
- **원인**: `glob("*.txt")` 알파벳 정렬 → appendix가 앞으로, 챕터 순서 뒤섞임
- **해결**: `chapter_map.json`의 `id` 순서 기반으로 변경 (절대 glob 정렬 사용 금지)

### 문제 9: OCR 아티팩트 — 파트 타이틀 페이지 중복
- **원인**: Part II/III/IV 타이틀 페이지(1장짜리)가 직전 챕터(ch04/ch19/ch27)의 OCR에 포함됨
  → 번역 후에도 챕터 말미에 `---\n\n제N부\n[부제]` 형태로 잔류
  → export.py가 chapter_map.json에서 파트 헤더를 이미 삽입하므로 DOCX에 두 번 출력됨
- **해결**: `postprocess.py`의 `strip_trailing_part_header()` 함수로 자동 제거
  - 패턴: `\n\n---\n\n제\d+부[\s\S]*$` (파일 끝에서 탐지)

### 문제 10: `---` 구분선이 텍스트로 출력
- **원인**: `parse_blocks()`에서 `---` 단독 단락을 일반 text로 처리
- **해결**: `parse_blocks()`에 `if para == "---": type="hr"` 분기 추가
  - DOCX: `✦ ✦ ✦` 가운데 정렬 단락
  - HTML: `<p class="scene-break">✦ ✦ ✦</p>`

### 패턴: 생성 파일(export)은 반드시 명시적 순서 소스를 사용할 것
- glob/os.listdir 정렬은 절대 사용 금지 → 항상 chapter_map.json처럼 명시적 순서 파일 참조

### 패턴: 번역 완료 ≠ 내용 완전함
- 파일 존재 체크만으로는 부족 → 원문 대비 비율 체크 필수
- postprocess.py를 export 전에 항상 실행할 것

### 패턴: WeasyPrint는 Windows에서 설치 어려움
- Windows 환경에서는 `python-docx` (DOCX) + 순수 HTML 문자열 생성으로 대체
- `weasyprint`, `jinja2`는 requirements.txt에서 제거 가능
