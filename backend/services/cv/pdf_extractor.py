from __future__ import annotations

import re
from dataclasses import dataclass

import fitz
import pytesseract
from fastapi import HTTPException
from PIL import Image

OCR_DPI = 300
PAGE_TEXT_QUALITY_THRESHOLD = 80
IMAGE_OCR_AREA_RATIO_THRESHOLD = 0.12


@dataclass
class PageResult:
    page_number: int
    text: str
    method: str
    ocr_confidence: float | None = None


@dataclass
class OcrResult:
    text: str
    confidence: float


def extract_pages(document: fitz.Document) -> list[PageResult]:
    return [_extract_single_page(page, i + 1) for i, page in enumerate(document)]


def merge_page_results(page_results: list[PageResult]) -> tuple[str, str]:
    parts = []
    methods = set()

    for r in page_results:
        if r.text.strip():
            parts.append(f"\n--- PAGE {r.page_number} ---\n{r.text}")
        methods.add(r.method)

    merged = "\n".join(parts)

    if methods == {"text"}:
        return merged, "text"
    if methods == {"ocr"}:
        return merged, "ocr"
    if methods == {"text+ocr"}:
        return merged, "text+ocr"

    return merged, "mixed"


def get_average_ocr_confidence(page_results: list[PageResult]) -> float | None:
    values = [
        r.ocr_confidence
        for r in page_results
        if r.ocr_confidence is not None
    ]

    if not values:
        return None

    return sum(values) / len(values)


def _extract_single_page(page: fitz.Page, page_number: int) -> PageResult:
    raw_text = page.get_text("text") or ""
    quality = _measure_text_quality(raw_text)
    should_ocr_images = _should_ocr_images(page)

    if quality >= PAGE_TEXT_QUALITY_THRESHOLD and not should_ocr_images:
        return PageResult(page_number, raw_text, "text")

    ocr = _ocr_page(page)

    if quality >= PAGE_TEXT_QUALITY_THRESHOLD and should_ocr_images:
        merged = _merge_text_and_ocr(raw_text, ocr.text)
        return PageResult(page_number, merged, "text+ocr", ocr.confidence)

    if len(ocr.text.strip()) >= len(raw_text.strip()):
        return PageResult(page_number, ocr.text, "ocr", ocr.confidence)

    return PageResult(page_number, raw_text, "text", ocr.confidence)


def _measure_text_quality(text: str) -> int:
    return len(re.sub(r"[\s\x00-\x1f\x7f-\x9f]+", "", text))


def _should_ocr_images(page: fitz.Page) -> bool:
    page_area = page.rect.width * page.rect.height
    if page_area <= 0:
        return False

    image_area = 0.0

    for image in page.get_images(full=True):
        xref = image[0]
        for rect in page.get_image_rects(xref):
            image_area += rect.width * rect.height

    return (image_area / page_area) >= IMAGE_OCR_AREA_RATIO_THRESHOLD


def _ocr_page(page: fitz.Page) -> OcrResult:
    pixmap = page.get_pixmap(dpi=OCR_DPI, alpha=False)
    image = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)

    best = OcrResult(text="", confidence=0.0)

    for config in ("--oem 3 --psm 4", "--oem 3 --psm 6"):
        try:
            data = pytesseract.image_to_data(
                image,
                lang="eng+vie",
                config=config,
                output_type=pytesseract.Output.DICT,
            )
        except pytesseract.TesseractNotFoundError:
            raise HTTPException(status_code=500, detail="Server chưa cài Tesseract OCR binary.")
        except Exception:
            continue

        text = _text_from_tesseract_data(data)
        confidence = _confidence_from_tesseract_data(data)

        if _ocr_score(text, confidence) > _ocr_score(best.text, best.confidence):
            best = OcrResult(text=text, confidence=confidence)

    return best


def _text_from_tesseract_data(data: dict) -> str:
    lines: dict[tuple[int, int, int], list[str]] = {}

    for i, word in enumerate(data.get("text", [])):
        word = (word or "").strip()
        if not word:
            continue

        key = (
            int(data["block_num"][i]),
            int(data["par_num"][i]),
            int(data["line_num"][i]),
        )
        lines.setdefault(key, []).append(word)

    return "\n".join(" ".join(words) for words in lines.values())


def _confidence_from_tesseract_data(data: dict) -> float:
    values = []

    for raw in data.get("conf", []):
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue

        if value >= 0:
            values.append(value)

    return sum(values) / len(values) if values else 0.0


def _ocr_score(text: str, confidence: float) -> float:
    return len(text.strip()) * max(confidence, 1.0)


def _merge_text_and_ocr(text_layer: str, ocr_text: str) -> str:
    existing = {line.strip() for line in text_layer.splitlines() if line.strip()}
    extras = [
        line
        for line in ocr_text.splitlines()
        if line.strip() and line.strip() not in existing
    ]

    if extras:
        return text_layer.strip() + "\n" + "\n".join(extras)

    return text_layer
