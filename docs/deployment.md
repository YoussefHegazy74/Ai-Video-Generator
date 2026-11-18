# Deployment and Security

## Local development (default)

```bash
python -m pip install -e ".[web]"
python scripts/run_web_studio.py --host 127.0.0.1 --port 8000
```

Local mode is credential-free and intentionally single-user. Bind it to a
loopback address. Do not expose local mode directly to a network.

## Non-local deployment

The run script refuses non-loopback binding unless an explicit auth mode is set.
For browser users on a trusted network:

```bash
AIVG_WEB_AUTH_MODE=accounts \
AIVG_WEB_REGISTRATION_ENABLED=false \
AIVG_WEB_COOKIE_SECURE=true \
python scripts/run_web_studio.py --host 0.0.0.0 --port 8000 --allow-nonlocal

# Create accounts without public registration
python scripts/create_user.py --email teacher@example.org
```

Put TLS in front of the app; `AIVG_WEB_COOKIE_SECURE=true` marks session and
CSRF cookies Secure. Accounts use SQLite under `<storage>/web/auth.db`,
PBKDF2-HMAC-SHA256 password hashes, opaque tokens hashed at rest, a 12-hour
default session lifetime (`AIVG_WEB_SESSION_HOURS`), per-client/email login
throttling, and double-submit CSRF protection.

Alternative modes:

- `proxy`: a trusted reverse proxy authenticates every request and sets
  `X-Authenticated-User`. The app sanitizes that header into a stable owner ID.
  Never allow untrusted clients to reach the app with this header.
- `token`: set `AIVG_WEB_API_TOKEN` to a strong random value. `/api/*` requests
  except `/api/health` require `Authorization: Bearer <token>`. This is intended
  for API clients; the browser studio does not manage bearer tokens.

Every job, upload, video, log, figure, quality report, and control is scoped to
the owner in the backend. Another user's identifiers return a generic 404.

## Security controls present

- 25 MB PDF upload limit and `%PDF-` signature check.
- Server-generated upload/job identifiers.
- Path containment for media, figures, uploads, and restore.
- No absolute paths or credentials in API responses.
- Tail-limited, path-redacted logs.
- Same-origin frontend, no permissive CORS.
- CSP, `X-Content-Type-Options`, `X-Frame-Options`, and `Referrer-Policy`.
- Long-running jobs execute in owned subprocesses with persisted owner IDs.
- Session cookies, CSRF, generic login failures, and login throttling.
- Daily LLM quota failures are not retried.

## Legacy data migration

```bash
# Inspect legacy records; no files change
python scripts/migrate_ownership.py --owner local

# Apply with a verified backup; conflicts with another owner refuse the migration
python scripts/migrate_ownership.py --owner local --apply
```

Backups created by `scripts/backup_jobs.py` now record `owner_id`. Restores
refuse a mismatched owner and refuse to overwrite another user's web record.

## Not implemented

- API rate limiting beyond login throttling and local queue concurrency.
- Upload retention automation as a server task; use
  `python scripts/cleanup_uploads.py` manually.
- TLS termination (use a reverse proxy).
- External identity providers or multi-node session storage.

## Operational checks

```bash
python scripts/cache_admin.py --json
python scripts/cleanup_uploads.py
python scripts/evaluate_job.py --job-dir artifacts/jobs/<id> --json
python scripts/evaluate_education.py --workflow-dir artifacts/pdf_runs/<id> --json
```
