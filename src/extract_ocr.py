"""Tesseract OCR 기반 텍스트 추출 — Kindle 스크린샷에서 본문 텍스트만 추출"""

import os
import re
import sys
from pathlib import Path

import pytesseract
from PIL import Image

# Tesseract 경로 설정 (Windows)
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

SCREENSHOTS_DIR = Path("output/screenshots")
TEXT_DIR = Path("output/text")

# Kindle UI 크롭 영역 (800x1270 기준)
CROP_TOP = 60
CROP_BOTTOM = 95
CROP_LEFT = 50
CROP_RIGHT = 50

# UI 텍스트 잔여물 제거 패턴
UI_PATTERNS = [
    re.compile(r"Page \d+ of \d+.*", re.IGNORECASE),
    re.compile(r"Location \d+ of \d+.*", re.IGNORECASE),
    re.compile(r"Back to \d+", re.IGNORECASE),
    re.compile(r"Kindle Library", re.IGNORECASE),
    re.compile(r"PRINCE LESTAT:\s*TH.*", re.IGNORECASE),
    re.compile(r"^\s*[<>]\s*$"),  # 좌우 화살표 잔여
    re.compile(r"^\s*[©®™]\s*$"),  # 특수문자 노이즈
]


def crop_kindle_ui(img: Image.Image) -> Image.Image:
    """Kindle UI 영역을 잘라내고 본문만 반환"""
    w, h = img.size
    left = CROP_LEFT
    top = CROP_TOP
    right = w - CROP_RIGHT
    bottom = h - CROP_BOTTOM
    return img.crop((left, top, right, bottom))


def clean_text(text: str) -> str:
    """UI 텍스트 잔여물 제거 및 정리"""
    lines = text.split("\n")
    cleaned = []
    for line in lines:
        skip = False
        for pattern in UI_PATTERNS:
            if pattern.search(line):
                skip = True
                break
        if not skip:
            cleaned.append(line)

    result = "\n".join(cleaned)
    # 연속 빈 줄 정리 (3줄 이상 → 2줄)
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result.strip()


def extract_page(filepath: Path) -> str:
    """단일 페이지 OCR 추출"""
    img = Image.open(filepath)
    cropped = crop_kindle_ui(img)
    text = pytesseract.image_to_string(cropped, lang="eng", config="--psm 6")
    return clean_text(text)


def main():
    if not SCREENSHOTS_DIR.exists():
        print("[OCR] 스크린샷 폴더가 없습니다. capture를 먼저 실행하세요.")
        sys.exit(1)

    TEXT_DIR.mkdir(parents=True, exist_ok=True)

    screenshots = sorted(f for f in SCREENSHOTS_DIR.iterdir() if f.suffix == ".png")
    total = len(screenshots)

    print(f"[OCR] 총 스크린샷: {total}")
    print(f"[OCR] Tesseract: {pytesseract.pytesseract.tesseract_cmd}")
    print(f"[OCR] 크롭 영역: top={CROP_TOP}, bottom={CROP_BOTTOM}, left={CROP_LEFT}, right={CROP_RIGHT}")

    success = 0
    empty = 0

    for i, screenshot in enumerate(screenshots, 1):
        try:
            text = extract_page(screenshot)
            out_file = TEXT_DIR / screenshot.name.replace(".png", ".txt")
            out_file.write_text(text, encoding="utf-8")

            if text:
                success += 1
                chars = len(text)
            else:
                empty += 1
                chars = 0

            print(f"[OCR] {i}/{total} — {screenshot.name} ({chars} chars)")
        except Exception as e:
            print(f"[OCR] ERROR {screenshot.name}: {e}")
            empty += 1

    print(f"\n[OCR] 완료!")
    print(f"[OCR] 성공: {success}, 빈 페이지: {empty}")


if __name__ == "__main__":
    main()
