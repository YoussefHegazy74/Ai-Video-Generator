# Local narration models

These model files are not committed. Download them once:

## Kokoro-82M (primary, Apache-2.0)

```bash
mkdir -p models/kokoro
curl -L -o models/kokoro/kokoro-v1.0.onnx \
  https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/kokoro-v1.0.onnx
curl -L -o models/kokoro/voices-v1.0.bin \
  https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/voices-v1.0.bin
```

Voice: `af_heart` (US English). Install with
`.venv/bin/python -m pip install --ignore-requires-python 'kokoro-onnx>=0.6,<0.7'`
on Python 3.14.

## Piper fallback (public-domain LJSpeech voice)

```bash
mkdir -p models/piper
curl -L -o models/piper/en_US-ljspeech-high.onnx \
  https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ljspeech/high/en_US-ljspeech-high.onnx
curl -L -o models/piper/en_US-ljspeech-high.onnx.json \
  https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ljspeech/high/en_US-ljspeech-high.onnx.json
```

`en_US-ljspeech-high` is public-domain LJSpeech-derived. The `en_US-lessac`
voice is research-only and is not the default.
