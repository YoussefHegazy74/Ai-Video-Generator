# Deployment and Security

## Local development (default)

```bash
python -m pip install -e ".[web]"
python scripts/run_web_studio.py --host 127.0.0.1 --port 8000
```

The local app has no authentication. Bind it to a loopback address. Do not
expose it directly to a network.

## Non-local deployment

The run script refuses non-loopback binding unless both conditions are met:

```bash
AIVG_WEB_AUTH_MODE=proxy \
python scripts/run_web_studio.py --host 0.0.0.0 --port 8000 --allow-nonlocal
```

- `proxy`: a trusted reverse proxy must authenticate every request and set the
  network boundary. The app still has no user accounts of its own.
- `token`: set `AIVG_WEB_API_TOKEN` to a strong random value. `/api/*` requests
  except `/api/health` require `Authorization: Bearer <token>`. This is intended
  for API clients, not a browser UI.

The guard is a deployment safety rail, not a complete identity system. There is
no multi-user authorization, password storage, session model, or per-user job
ownership in this version. Add an authenticated proxy or a dedicated auth layer
before serving multiple users.

## Security controls present

- 25 MB PDF upload limit and `%PDF-` signature check.
- Server-generated upload/job identifiers.
- Path containment for media, figures, uploads, and restore.
- No absolute paths or credentials in API responses.
- Tail-limited, path-redacted logs.
- Same-origin frontend, no permissive CORS.
- CSP, `X-Content-Type-Options`, `X-Frame-Options`, and `Referrer-Policy`.
- Long-running jobs execute in owned subprocesses.
- Daily LLM quota failures are not retried.

## Not implemented

- User accounts and cross-user authorization.
- CSRF tokens (no cookie-based auth is implemented).
- API rate limiting beyond local queue concurrency.
- Upload retention automation as a server task; use
  `python scripts/cleanup_uploads.py` manually.
- TLS termination (use a reverse proxy).

## Operational checks

```bash
python scripts/cache_admin.py --json
python scripts/cleanup_uploads.py
python scripts/evaluate_job.py --job-dir artifacts/jobs/<id> --json
python scripts/evaluate_education.py --workflow-dir artifacts/pdf_runs/<id> --json
```
