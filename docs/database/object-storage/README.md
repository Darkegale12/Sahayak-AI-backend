# Object Storage (MinIO local / S3-compatible cloud)

## Purpose
**Simple:** A warehouse for files: uploaded documents, CAPTCHA images, and the PDF packets we generate. Files are kept only as long as needed.
**Technical:** S3-API bucket layout with lifecycle rules. Code uses the S3 API (boto3 / minio SDK) so MinIO (local), Cloudflare R2 or Supabase Storage are interchangeable via config.

## Buckets
| Bucket | Contents | Retention | Access |
| :--- | :--- | :--- | :--- |
| `sahayak-docs` | Uploaded documents | 7 days after confirmation (lifecycle + `delete_after`) | Private; engine only; signed URLs ≤ 5 min |
| `sahayak-packets` | Fallback packet PDFs | 30 days | Private; signed URL for download |
| `sahayak-captcha` | CAPTCHA images shown to user | 15 min | Private; signed URL ≤ 2 min |

## Key Layout
```
sahayak-docs/{citizen_id}/{doc_type}/{yyyy-mm-dd}-{shortid}.{ext}
sahayak-packets/{citizen_id}/{application_id}.pdf
sahayak-captcha/{application_id}/{checkpoint_id}.png
```

## Rules
- Buckets are **never public**. The frontend uploads through a short-lived presigned PUT limited by content-type and size (max 10 MB).
- Server-side encryption enabled (SSE-S3 / MinIO KMS in prod).
- Allowed types: `application/pdf`, `image/jpeg`, `image/png`. Verify magic bytes, not only the header.
- Antivirus scan hook before OCR (phase 3).
- Deleting a citizen deletes the whole `{citizen_id}/` prefix.

## Local & Free
- Local: `docker run -p 9000:9000 -p 9001:9001 minio/minio server /data --console-address ":9001"`
- Free cloud: Cloudflare R2 (free tier) or Supabase Storage.

