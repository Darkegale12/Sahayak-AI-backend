"""
Sahayak AI Engine — Real OCR Provider (PyMuPDF + PaddleOCR).

Layer:
    Core → Providers → OCR

Responsibility:
    Extracts text, regions, bounding boxes, and confidence scores from
    PDFs and images using PyMuPDF (for native PDF text & page rendering)
    and PaddleOCR (for scanned PDFs and camera/scan images).
    Degrades gracefully when PaddleOCR models or packages are unavailable.
"""

from __future__ import annotations

import asyncio
from io import BytesIO
from typing import Any

from app.observability.logging import get_logger
from app.providers.base import OCRProvider

logger = get_logger(__name__)


class PaddleOCRProvider(OCRProvider):
    """OCR provider combining PyMuPDF for PDFs and PaddleOCR for images."""

    def __init__(self, lang: str = "en", enable_paddle: bool = True) -> None:
        self._lang = lang
        self._enable_paddle = enable_paddle
        self._paddle_engine: Any = None
        self._paddle_unavailable: bool = False

    def _get_paddle_engine(self) -> Any:
        """Lazily initialize PaddleOCR engine if installed and enabled."""
        if not self._enable_paddle or self._paddle_unavailable:
            return None
        if self._paddle_engine is not None:
            return self._paddle_engine

        try:
            from paddleocr import PaddleOCR

            self._paddle_engine = PaddleOCR(use_angle_cls=True, lang=self._lang, show_log=False)
            logger.info("paddleocr_initialized", lang=self._lang)
            return self._paddle_engine
        except ImportError:
            logger.warning("paddleocr_not_installed", msg="Falling back to basic PDF/image metadata extraction")
            self._paddle_unavailable = True
            return None
        except Exception as exc:
            logger.warning("paddleocr_init_failed", error=str(exc))
            self._paddle_unavailable = True
            return None

    def _run_paddle_sync(self, image_bytes: bytes) -> dict[str, Any]:
        """Run PaddleOCR synchronously on image bytes."""
        engine = self._get_paddle_engine()
        if engine is None:
            return {
                "text": "",
                "confidence": 0.0,
                "regions": [],
                "engine": "unavailable",
                "warnings": ["PaddleOCR engine is unavailable in the current environment."],
            }

        try:
            import numpy as np
            from PIL import Image

            img = Image.open(BytesIO(image_bytes)).convert("RGB")
            width, height = img.size
            np_img = np.array(img)
            raw_result = engine.ocr(np_img, cls=True)

            regions: list[dict[str, Any]] = []
            lines: list[str] = []
            confidences: list[float] = []

            page_lines = raw_result[0] if raw_result and isinstance(raw_result, list) else []
            for item in page_lines or []:
                if not item or len(item) < 2:
                    continue
                box, text_info = item[0], item[1]
                text_val = str(text_info[0]).strip()
                conf_val = float(text_info[1])
                if not text_val:
                    continue

                xs = [pt[0] / max(width, 1) for pt in box]
                ys = [pt[1] / max(height, 1) for pt in box]
                norm_bbox = [
                    round(max(0.0, min(xs)), 4),
                    round(max(0.0, min(ys)), 4),
                    round(min(1.0, max(xs)), 4),
                    round(min(1.0, max(ys)), 4),
                ]
                lines.append(text_val)
                confidences.append(conf_val)
                regions.append(
                    {
                        "text": text_val,
                        "confidence": round(conf_val, 4),
                        "bbox": norm_bbox,
                    }
                )

            avg_conf = sum(confidences) / len(confidences) if confidences else 0.0
            return {
                "text": "\n".join(lines),
                "confidence": round(avg_conf, 4),
                "regions": regions,
                "engine": "paddleocr",
                "warnings": [],
            }
        except Exception as exc:
            logger.error("paddleocr_execution_error", error=str(exc))
            return {
                "text": "",
                "confidence": 0.0,
                "regions": [],
                "engine": "paddleocr_error",
                "warnings": [f"PaddleOCR failed to process image: {exc}"],
            }

    async def extract_text(
        self,
        image_bytes: bytes,
        *,
        language: str = "en",
    ) -> dict[str, Any]:
        """Extract text and regions from an image using PaddleOCR."""
        return await asyncio.to_thread(self._run_paddle_sync, image_bytes)

    def _extract_pdf_sync(
        self,
        pdf_bytes: bytes,
        pages: list[int] | None = None,
    ) -> dict[str, Any]:
        """Extract text from PDF via PyMuPDF native text layer, falling back to PaddleOCR on scanned pages."""
        try:
            import fitz  # PyMuPDF
        except ImportError:
            logger.warning("pymupdf_not_installed", msg="pip install PyMuPDF")
            return {
                "pages": [],
                "full_text": "",
                "confidence": 0.0,
                "regions": [],
                "engine": "unavailable",
                "warnings": ["PyMuPDF is not installed."],
            }

        page_results: list[dict[str, Any]] = []
        all_regions: list[dict[str, Any]] = []
        all_warnings: list[str] = []
        full_text_parts: list[str] = []
        confidences: list[float] = []

        try:
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            try:
                total_pages = len(doc)
                target_indices = (
                    [p - 1 for p in pages if 1 <= p <= total_pages]
                    if pages
                    else list(range(total_pages))
                )

                for idx in target_indices:
                    page = doc[idx]
                    native_text = (page.get_text("text") or "").strip()
                    if len(native_text) >= 20:
                        # Native digital PDF text layer
                        page_regions: list[dict[str, Any]] = []
                        rect = page.rect
                        pw = max(rect.width, 1.0)
                        ph = max(rect.height, 1.0)
                        for block in page.get_text("blocks"):
                            if len(block) >= 5 and str(block[4]).strip():
                                page_regions.append(
                                    {
                                        "text": str(block[4]).strip(),
                                        "confidence": 0.95,
                                        "bbox": [
                                            round(max(0.0, block[0] / pw), 4),
                                            round(max(0.0, block[1] / ph), 4),
                                            round(min(1.0, block[2] / pw), 4),
                                            round(min(1.0, block[3] / ph), 4),
                                        ],
                                    }
                                )
                        page_conf = 0.95
                        page_results.append(
                            {
                                "page_number": idx + 1,
                                "text": native_text,
                                "confidence": page_conf,
                                "method": "pymupdf_text",
                            }
                        )
                        full_text_parts.append(native_text)
                        all_regions.extend(page_regions)
                        confidences.append(page_conf)
                    else:
                        # Scanned PDF page -> render at 300 DPI and run PaddleOCR
                        pix = page.get_pixmap(dpi=300)
                        ocr_res = self._run_paddle_sync(pix.tobytes("png"))
                        page_text = ocr_res.get("text", "")
                        page_conf = float(ocr_res.get("confidence", 0.0))
                        page_results.append(
                            {
                                "page_number": idx + 1,
                                "text": page_text,
                                "confidence": page_conf,
                                "method": ocr_res.get("engine", "paddleocr"),
                            }
                        )
                        if page_text:
                            full_text_parts.append(page_text)
                        all_regions.extend(ocr_res.get("regions", []))
                        all_warnings.extend(ocr_res.get("warnings", []))
                        confidences.append(page_conf)
            finally:
                doc.close()
        except Exception as exc:
            logger.error("pymupdf_pdf_parse_error", error=str(exc))
            return {
                "pages": [],
                "full_text": "",
                "confidence": 0.0,
                "regions": [],
                "engine": "pymupdf_error",
                "warnings": [f"Failed to parse PDF document: {exc}"],
            }

        overall_conf = sum(confidences) / len(confidences) if confidences else 0.0
        return {
            "pages": page_results,
            "full_text": "\n\n".join(full_text_parts),
            "confidence": round(overall_conf, 4),
            "regions": all_regions,
            "engine": "pymupdf+paddleocr",
            "warnings": all_warnings,
        }

    async def extract_from_pdf(
        self,
        pdf_bytes: bytes,
        *,
        language: str = "en",
        pages: list[int] | None = None,
    ) -> dict[str, Any]:
        """Extract text from PDF pages using PyMuPDF and PaddleOCR fallback."""
        return await asyncio.to_thread(self._extract_pdf_sync, pdf_bytes, pages)
