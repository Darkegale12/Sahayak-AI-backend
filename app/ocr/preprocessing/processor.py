"""
Sahayak AI Engine — OCR Preprocessing.

Layer:
    Core → OCR → Preprocessing

Responsibility:
    Image and PDF preprocessing prior to OCR extraction (quality inspection,
    resolution check, blur detection, denoising, contrast enhancement, and
    PyMuPDF rendering of PDF pages).
"""

from __future__ import annotations

import asyncio
from io import BytesIO

from app.observability.logging import get_logger

logger = get_logger(__name__)


class DocumentPreprocessor:
    """Handles image and PDF document preprocessing for optimal OCR quality."""

    async def preprocess_image(self, image_bytes: bytes) -> bytes:
        """Apply contrast enhancement and denoising while preserving compatibility."""
        processed, _ = await self.preprocess_image_with_report(image_bytes)
        return processed

    async def preprocess_image_with_report(self, image_bytes: bytes) -> tuple[bytes, list[str]]:
        """Offload CPU-heavy Pillow/OpenCV preprocessing to a worker thread."""
        return await asyncio.to_thread(self._preprocess_image_sync, image_bytes)

    def _preprocess_image_sync(self, image_bytes: bytes) -> tuple[bytes, list[str]]:
        """Preprocess image synchronously and return (enhanced_png_bytes, quality_issues)."""
        logger.info("preprocessing_image", byte_length=len(image_bytes))
        quality_issues: list[str] = []

        try:
            from PIL import Image, ImageOps

            with Image.open(BytesIO(image_bytes)) as opened_img:
                transposed = ImageOps.exif_transpose(opened_img)
                img: Image.Image = (transposed or opened_img).convert("RGB")
                width, height = img.size

                if width < 400 or height < 300:
                    quality_issues.append(
                        f"Low image resolution ({width}x{height}); OCR accuracy may be reduced."
                    )
                    scale = max(800 / max(width, 1), 600 / max(height, 1), 1.0)
                    img = img.resize((int(width * scale), int(height * scale)))

                try:
                    import cv2
                    import numpy as np

                    arr = np.array(img)
                    gray = cv2.cvtColor(arr, cv2.COLOR_RGB2GRAY)
                    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
                    if lap_var < 35.0:
                        quality_issues.append(
                            f"Image appears blurry (sharpness score {lap_var:.1f})."
                        )

                    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
                    enhanced = clahe.apply(gray)
                    denoised = cv2.fastNlMeansDenoising(enhanced, None, h=8, templateWindowSize=7, searchWindowSize=21)
                    rgb_out = cv2.cvtColor(denoised, cv2.COLOR_GRAY2RGB)
                    out_img = Image.fromarray(rgb_out)
                except Exception:
                    out_img = ImageOps.autocontrast(img)

                buf = BytesIO()
                out_img.save(buf, format="PNG")
                return buf.getvalue(), quality_issues
        except Exception as exc:
            logger.warning("image_preprocessing_skipped", error=str(exc))
            return image_bytes, quality_issues

    async def pdf_to_images(self, pdf_bytes: bytes) -> list[bytes]:
        """Convert multi-page PDF into rendered PNG image page bytes using PyMuPDF."""
        logger.info("converting_pdf_to_images", byte_length=len(pdf_bytes))
        page_images: list[bytes] = []
        try:
            import fitz  # PyMuPDF

            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            try:
                for page in doc:
                    pix = page.get_pixmap(dpi=300)
                    page_images.append(pix.tobytes("png"))
            finally:
                doc.close()
        except ImportError:
            logger.warning("pymupdf_not_installed", msg="pip install PyMuPDF")
            page_images.append(pdf_bytes)
        except Exception as exc:
            logger.error("pdf_conversion_error", error=str(exc))
            page_images.append(pdf_bytes)

        return page_images
