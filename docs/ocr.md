# OCR Document Processing Pipeline

## Pipeline Steps

`Uploaded Document (MinIO)` ──► `PyMuPDF / Pillow Preprocessing` ──► `PaddleOCR Text Extraction` ──► `Confidence Validation`

## Low-Confidence Safety Policy
If the overall OCR confidence score is below `0.75`, the output is marked `needs_user_confirmation = true` and the workflow stops for citizen verification.
