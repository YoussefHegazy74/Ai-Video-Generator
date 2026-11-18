# OCR Setup

Text PDFs work without OCR. Scanned pages are reported as requiring OCR.

## Option A: system Tesseract

```bash
sudo apt-get install tesseract-ocr tesseract-ocr-eng tesseract-ocr-ara
```

## Option B: local bundle without sudo (Debian/Ubuntu)

```bash
python scripts/setup_local_ocr.py --languages eng,ara
export PATH="$PWD/.tools/ocr/usr/bin:$PATH"
export TESSDATA_PREFIX="$PWD/.tools/ocr/usr/share/tesseract-ocr/5/tessdata"
```

The adapter also accepts `AIVG_OCR_TESSERACT_PATH` and
`AIVG_OCR_TESSDATA_PREFIX`.

## Verify

```bash
PYTHONPATH=src python - <<'PY'
from ai_video_generator.ingestion.ocr import detect_ocr_backend
print(detect_ocr_backend())
PY
```

`languages=('ara', 'eng', ...)` means both language packs are available. OCR
results are explicitly marked `source="ocr"`; they are never silently treated as
native PDF text. Confidence is `None` because this adapter does not parse
Tesseract TSV confidence.
