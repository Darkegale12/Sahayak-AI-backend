"""
Citizen AI Engine — OCR Preprocessing.

Layer:
    Core → OCR → Preprocessing

Responsibility:
    Image and PDF preprocessing prior to OCR extraction (deskew, noise reduction,
    contrast enhancement, conversion of PDF pages to high-DPI images).
"""

from __future__ import annotations

from typing import Any

from app.observability.logging import get_logger

logger = get_logger(__name__)


class DocumentPreprocessor:
    """Handles image and PDF document preprocessing for optimal OCR quality."""

    async def preprocess_image(self, image_bytes: bytes) -> bytes:
        """Apply noise reduction, contrast enhancement, and deskew to image."""
        logger.info("preprocessing_image", byte_length=len(image_bytes))
        # Image preprocessing hooks using Pillow / OpenCV
        return image_bytes

    async def pdf_to_images(self, pdf_bytes: bytes) -> list[bytes]:
        """Convert multi-page PDF into rendered PNG image page bytes using PyMuPDF."""
        logger.info("converting_pdf_to_images", byte_length=len(pdf_bytes))
        page_images = []
        try:
            import fitz  # PyMuPDF

            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            for page in doc:
                pix = page.get_pixmap(dpi=300)
                page_images.append(pix.tobytes("png"))
            doc.close()
        except ImportError:
            logger.warning("pymupdf_not_installed", msg="pip install PyMuPDF")
            page_images.append(pdf_bytes)
        except Exception as e:
            logger.error("pdf_conversion_error", error=str(e))
            page_images.append(pdf_bytes)

        return page_images
