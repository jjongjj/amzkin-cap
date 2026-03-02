# Prince Lestat 번역 파이프라인 — 진행 상황

## ✅ 완료 (2026-03-02)

- [x] Kindle Cloud Reader 캡처 (598 페이지, capture.js)
- [x] Tesseract OCR 텍스트 추출 (598 페이지, extract_ocr.py)
- [x] 용어집 생성 (prince-lestat-glossary.json — 55+ 인물, 장소, 뱀파이어 용어)
- [x] build_chapters.py 구현 + 디버깅
  - TOC 감지 (키워드 + 숫자밀도 + 다중마커)
  - 단어 경계 + 라인 길이 + 커리 따옴표 정규화
  - match-once 로직
  - 부록 분리 (appendix1/appendix2) + 출판사 페이지 스킵
  - **결과: 36개 챕터 정확히 생성**
- [x] translate_claude.py 구현 (_skip 파트 필터링 포함)
  - 모델: claude-sonnet-4-6, MAX_TOKENS: 16384
  - 청크 기준: 20000자, 청크 크기: 10000자
  - 용어집 + 화자 컨텍스트 + 이전 챕터 오버랩
- [x] **번역 완료** — 36개 챕터 전체 번역 (`output/translated/`)
  - 잘림 발견 → 10개 챕터 재번역 완료
- [x] postprocess.py 구현 + 실행
  - 오타 교정 (KNOWN_FIXES)
  - 영문 잔류 감지
  - 번역 잘림 감지 (`check_truncation`)
  - 파트 헤더 중복 제거 (`strip_trailing_part_header`) — 4개 파일 처리
- [x] export.py 전면 재구현
  - chapter_map.json 기반 순서 보장
  - python-docx DOCX 출력 (맑은 고딕, 파트/챕터 헤딩 구조)
  - 순수 HTML 출력 (Jinja2/WeasyPrint 제거)
  - `---` → `✦ ✦ ✦` 장면 전환 렌더링
- [x] **최종 출력 완료**
  - `output/Prince_Lestat_번역.docx` (462 KB)
  - `output/Prince_Lestat_번역.html` (1.3 MB)
- [x] RUNBOOK.md 작성 (다음 세션/책을 위한 가이드)
- [x] GitHub 업로드

## 다음 책 (예정)

- [ ] 다음 Anne Rice 소설 번역 시작 → RUNBOOK.md 참조
