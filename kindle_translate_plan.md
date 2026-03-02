# Kindle 영어 소설 → 한국어 번역 자동화 프로젝트
## Claude Code 바이브 코딩용 플랜 문서

---

## 📌 프로젝트 개요

**목표:** Windows 환경에서 Kindle Cloud Reader(브라우저)에 있는 영어 소설을 자동으로 캡처 → 텍스트 추출 → 한국어 번역 → 문서 저장하는 자동화 파이프라인 구축

**핵심 레퍼런스 레포:**
- `transitive-bullshit/kindle-ai-export` (GitHub) — Playwright + GPT Vision 방식, 2025년 기준 가장 최신 성공 사례
- `raudette/kindleOCRer` (GitHub) — Selenium + Marker OCR 방식, 2025년 3월 검증

**채택 방식:** kindle-ai-export 방식 기반 (Playwright + GPT-4o-mini Vision)
- DRM 우회 라이브러리 불필요
- Kindle PC앱 버전에 영향 없음
- OCR 대비 텍스트 추출 정확도 현저히 높음 (98%+)

---

## 🖥️ 실행 환경

| 항목 | 사양 |
|------|------|
| OS | Windows 11 |
| CPU | AMD Ryzen 9 9900X |
| GPU | RTX 5070 Ti 16GB |
| RAM | 64GB DDR5 |
| 런타임 | Node.js (Playwright) + Python (번역 후처리) |

---

## 🔧 기술 스택

| 역할 | 도구 | 비고 |
|------|------|------|
| 브라우저 자동화 | Playwright (Node.js) | Kindle Cloud Reader 제어 |
| 텍스트 추출 | GPT-4o-mini Vision API | 이미지 → 텍스트, 페이지당 약 $0.003 |
| 번역 | DeepL API | 소설 번역 품질 최상, 무료 플랜 월 50만자 |
| 후처리 / 저장 | Python | 텍스트 정리, DOCX/MD 출력 |
| 패키지 관리 | npm + pip | - |

**비용 추산 (300페이지 소설 기준):**
- GPT-4o-mini Vision: 약 $0.5 ~ $1.0
- DeepL API: 무료 플랜(월 50만자) 범위 내 처리 가능

---

## 📁 프로젝트 폴더 구조

```
kindle-translator/
├── src/
│   ├── capture.js          # Playwright로 페이지 캡처
│   ├── extract.js          # GPT Vision으로 텍스트 추출
│   ├── translate.py        # DeepL API로 번역
│   └── export.py           # DOCX/MD로 최종 저장
├── output/
│   ├── screenshots/        # 페이지별 PNG 저장
│   ├── text/               # 추출된 영문 텍스트
│   └── translated/         # 번역된 한국어 텍스트
├── .env                    # API 키 (OpenAI, DeepL)
├── config.json             # 설정 (시작 페이지, 끝 페이지 등)
├── package.json
└── requirements.txt
```

---

## ⚙️ config.json 설정 예시

```json
{
  "book_title": "책 제목",
  "start_page": 1,
  "end_page": 300,
  "screenshot_delay_ms": 1500,
  "kindle_url": "https://read.amazon.com",
  "output_format": "docx",
  "chunk_size": 3000
}
```

---

## 🔄 전체 파이프라인

```
[Step 1] Playwright 실행
   → Kindle Cloud Reader (read.amazon.com) 자동 로그인
   → 지정 책 열기
   → 페이지별 PNG 스크린샷 자동 저장
   → 자동 페이지 넘기기 (키보드 → 또는 버튼 클릭)
   → output/screenshots/ 에 page_001.png ~ page_300.png 저장

[Step 2] GPT-4o-mini Vision으로 텍스트 추출
   → screenshots 폴더의 PNG를 순서대로 처리
   → 각 이미지를 base64로 인코딩 후 OpenAI API 전송
   → 시스템 프롬프트: "이 Kindle 페이지에서 텍스트만 정확히 추출해줘. 줄바꿈 포함, 포맷 없이 순수 텍스트만."
   → output/text/ 에 page_001.txt ~ page_300.txt 저장

[Step 3] DeepL API로 번역
   → text 폴더의 txt 파일을 3000자 단위로 청크 분할
   → DeepL API EN→KO 번역 요청
   → output/translated/ 에 page_001_ko.txt 저장

[Step 4] 최종 출력
   → 전체 번역 텍스트 합치기
   → DOCX 또는 MD 파일로 저장
   → output/번역_책제목.docx
```

---

## 📋 Step별 세부 구현 명세

### Step 1: capture.js (Playwright 캡처)

**핵심 로직:**
```
1. Chromium 브라우저 실행 (headless: false — 로그인 확인용)
2. read.amazon.com 접속
3. Amazon 로그인 대기 (30초 타임아웃)
4. 책 선택 후 열기
5. 페이지 안정화 대기 (1.5초)
6. 전체 페이지 스크린샷 저장
7. 오른쪽 방향키 또는 "다음 페이지" 버튼으로 페이지 이동
8. config.end_page까지 반복
9. 마지막 페이지 감지 로직 포함 (같은 이미지 반복 시 종료)
```

**주의사항:**
- Kindle Cloud Reader는 텍스트가 SVG+이미지로 렌더링됨 (직접 텍스트 복사 불가)
- 스크린샷 시 Kindle UI(헤더, 사이드바) 제거 필요 → 책 본문 영역만 크롭
- 페이지 이동 후 렌더링 완료 대기 필수

### Step 2: extract.js (GPT Vision 추출)

**핵심 로직:**
```
1. screenshots/ 폴더에서 PNG 파일 목록 로드
2. 이미 처리된 파일은 스킵 (재시작 지원)
3. 이미지를 base64로 인코딩
4. OpenAI API 호출 (gpt-4o-mini, max_tokens: 2000)
5. 시스템 프롬프트로 정확한 텍스트 추출 지시
6. 결과를 text/ 폴더에 저장
7. API 레이트 리밋 대응: 요청 간 500ms 딜레이
```

**시스템 프롬프트 (중요):**
```
"You are a precise text extractor. Extract ALL text from this Kindle book page exactly as it appears. 
Preserve paragraph breaks. Do not add any formatting, headers, or commentary. 
Output only the raw text content of the page."
```

### Step 3: translate.py (DeepL 번역)

**핵심 로직:**
```
1. text/ 폴더에서 txt 파일 순서대로 로드
2. 텍스트를 3000자 단위로 청크 분할 (문장 경계 기준)
3. DeepL API 호출 (EN→KO)
4. 번역 결과를 translated/ 폴더에 저장
5. 처리 완료 파일 추적 (재시작 지원)
```

**DeepL 무료 플랜 관리:**
- 월 50만자 한도 추적
- 한도 근접 시 경고 메시지 출력

### Step 4: export.py (최종 출력)

**핵심 로직:**
```
1. translated/ 폴더의 모든 파일 합치기
2. 챕터 구분 감지 (대문자 제목, 숫자 챕터 등)
3. python-docx로 DOCX 생성
   - 제목: 책 제목
   - 폰트: 맑은 고딕 12pt
   - 단락 간격 적절히 설정
4. 또는 MD 파일로 저장
```

---

## 🚀 Claude Code에서 구현 순서

Claude Code에게 아래 순서로 요청하세요:

### 1단계: 프로젝트 초기화
```
"kindle-translator 폴더 만들고 package.json, requirements.txt, .env.example, config.json 초기화해줘"
```

### 2단계: 캡처 모듈
```
"src/capture.js 만들어줘. Playwright로 read.amazon.com 접속해서 페이지별 스크린샷을 
output/screenshots/에 저장하는 스크립트. config.json에서 설정 읽어오고, 
이미 저장된 파일은 스킵해서 재시작 가능하게 해줘."
```

### 3단계: 텍스트 추출 모듈
```
"src/extract.js 만들어줘. output/screenshots/의 PNG를 순서대로 읽어서 
OpenAI gpt-4o-mini Vision API로 텍스트 추출하고 output/text/에 저장해줘.
이미 처리된 파일 스킵 로직 포함해줘."
```

### 4단계: 번역 모듈
```
"src/translate.py 만들어줘. output/text/의 txt 파일을 DeepL API로 EN→KO 번역해서 
output/translated/에 저장해줘. 3000자 단위 청크 분할 포함."
```

### 5단계: 내보내기 모듈
```
"src/export.py 만들어줘. output/translated/의 파일을 합쳐서 
한국어 DOCX 파일로 output/에 저장해줘. python-docx 사용."
```

### 6단계: 통합 실행 스크립트
```
"전체 파이프라인을 순서대로 실행하는 run.js (또는 run.bat) 만들어줘.
각 단계 완료 후 진행상황 출력해줘."
```

---

## ⚠️ 예상 이슈 & 대응

| 이슈 | 원인 | 대응 |
|------|------|------|
| 로그인 세션 만료 | Playwright 재시작 시 | Chrome 프로필 재사용 설정 |
| 페이지 렌더링 지연 | Kindle 로딩 느릴 때 | delay를 config에서 조정 가능하게 |
| GPT API 레이트 리밋 | 요청 너무 빠를 때 | 요청 간 딜레이 + 재시도 로직 |
| 마지막 페이지 감지 실패 | 페이지 번호 없는 책 | 연속 동일 이미지 감지로 종료 |
| DeepL 50만자 초과 | 긴 책 | 진행 상황 저장 후 다음 달 재개 가능 |

---

## 🔑 필요한 API 키

`.env` 파일에 설정:

```env
OPENAI_API_KEY=sk-...
DEEPL_API_KEY=...
```

**발급 위치:**
- OpenAI: https://platform.openai.com/api-keys
- DeepL: https://www.deepl.com/ko/pro-api (무료 플랜 있음)

---

## 📦 설치 명령어 (Windows)

```bash
# Node.js 패키지
npm install playwright @playwright/test openai dotenv

# Playwright 브라우저 설치
npx playwright install chromium

# Python 패키지
pip install deepl python-docx requests python-dotenv
```

---

## 📊 예상 소요 시간 (300페이지 기준)

| 단계 | 예상 시간 |
|------|-----------|
| Step 1 캡처 | 약 15~20분 (페이지당 3~4초) |
| Step 2 추출 | 약 20~30분 (API 호출 포함) |
| Step 3 번역 | 약 5~10분 |
| Step 4 출력 | 약 1분 |
| **전체** | **약 40~60분** |

---

## 💡 추가 개선 아이디어 (구현 후 선택)

- [ ] 진행 상황 프로그레스바 표시
- [ ] 각 단계 완료 후 데스크탑 알림
- [ ] 챕터 자동 감지 및 목차 생성
- [ ] 번역 품질 체크 (너무 짧은 번역 재시도)
- [ ] 다음 책도 재사용 가능한 CLI 인터페이스

---

*문서 작성 기준일: 2026년 2월*
*레퍼런스: github.com/transitive-bullshit/kindle-ai-export, github.com/raudette/kindleOCRer*
