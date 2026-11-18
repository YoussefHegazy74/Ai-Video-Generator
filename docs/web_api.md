# Web Studio and API

## Start the application

```bash
python -m pip install -e ".[web]"
python scripts/run_web_studio.py --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`.

Authentication is selectable. The default `local` mode is a credential-free
single-user studio and should be bound to localhost. `accounts` mode enables
real local users, sessions, CSRF, and per-user ownership. `token` and `proxy`
modes remain available for API clients and trusted reverse proxies.

## Pages

- `#/login`, `#/register` account screens when accounts mode is enabled.
- `#/` landing page with real product capabilities and cached demo action.
- `#/workspace` the authenticated user's persistent projects.
- `#/new` PDF upload, page inspection, duration/scene/audience configuration.
- `#/jobs/<id>` real status, scenes, MP4 playback/download, quality report,
  logs, resume/rebuild, and source-figure review/render decisions.
- `#/how` workflow explanation.

The interface is responsive at desktop/tablet/mobile widths and uses the warm
editorial design system in `web/assets/styles.css`. Authentication, workspace,
job, figure-review, and session-expiry flows have complete English/Arabic copy
with RTL support. Switching language does not clear the session or active form.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | liveness and demo availability |
| GET | `/api/config` | safe public capabilities, auth mode, registration flag |
| GET | `/api/auth/me` | current session/user and CSRF token |
| POST | `/api/auth/register` | account creation only when explicitly enabled |
| POST | `/api/auth/login` | create an opaque session and CSRF cookie |
| POST | `/api/auth/logout` | revoke the session and clear cookies |
| POST | `/api/uploads` | multipart PDF upload, signature/size/page validation |
| GET | `/api/jobs` | list persisted web jobs |
| POST | `/api/jobs` | create a PDF generation job |
| POST | `/api/demo-jobs` | create a cached real-engine demo job |
| GET | `/api/jobs/{id}` | status, scenes, quality summary, media URL |
| GET | `/api/jobs/{id}/quality` | quality report JSON, including educational dimensions and publication gate |
| GET | `/api/jobs/{id}/log` | tail of the CLI log |
| GET | `/api/jobs/{id}/video` | safe final MP4 response |
| GET | `/api/jobs/{id}/figures` | owner-scoped figure review records |
| GET | `/api/jobs/{id}/figures/{figure_id}` | safe extracted source-figure image |
| POST | `/api/jobs/{id}/figures/{figure_id}/decision` | persist a reviewed usage/layout decision |
| POST | `/api/jobs/{id}/resume` | resume persisted media job or PDF retry |
| POST | `/api/jobs/{id}/rebuild` | create a new forced-rebuild job |
| POST | `/api/jobs/{id}/cancel` | cancel a queued/owned running job safely |

### Authentication modes

| `AIVG_WEB_AUTH_MODE` | Behavior |
| --- | --- |
| `local` (default when no token) | Credential-free single-user mode; legacy records resolve to owner `local`. |
| `accounts` | Local SQLite users; registration disabled unless `AIVG_WEB_REGISTRATION_ENABLED=true`; cookie sessions and CSRF required. |
| `token` | Bearer token for API clients; enabled dynamically when `AIVG_WEB_API_TOKEN` is set and no explicit mode is configured. |
| `proxy` | Trusted reverse proxy supplies `X-Authenticated-User`; the header is sanitized into a stable owner ID. |

Accounts mode uses `lecture_session` (HttpOnly) and `lecture_csrf`
(JS-readable) cookies. Non-GET API calls must send `X-CSRF-Token` equal to the
CSRF cookie. Cookie `Secure` is enabled on HTTPS or with
`AIVG_WEB_COOKIE_SECURE=true`. Sessions expire after
`AIVG_WEB_SESSION_HOURS` (default 12). Login failures are generic and throttled
per client/email. Passwords are PBKDF2-HMAC-SHA256 with per-user salts.

### Ownership behavior

Every web job and upload carries an immutable `owner_id`. Media job/scene-set
records also persist the owner. Lists, details, logs, quality, figures, video,
cancel, resume, rebuild, and figure decisions are owner-scoped in the backend.
Another user's valid identifier returns the same `404 {"error":"not found"}` as
a missing identifier. Upload IDs and job IDs are never authorization tokens.

### Security behavior

- PDF uploads are limited to 25 MB and must start with `%PDF-`.
- Browser filenames are reduced to a basename; stored upload names are
  server-generated UUIDs.
- Job IDs and upload IDs must match a safe identifier pattern.
- Video paths are resolved and checked under the storage root.
- Responses do not expose absolute workflow/log paths or credentials.
- Login/session/CSRF failures and all API responses include security headers.
- Logs are truncated to a tail and repository/storage paths are redacted.
- Long-running work runs in an owned subprocess, not in a request handler.
- A persistent local queue limits concurrency (`AIVG_WEB_MAX_CONCURRENT_JOBS`,
  default 1) and preserves creation order.
- Duplicate active submissions with the same fingerprint return the existing job.
- Running jobs are recovered safely: owned processes are identified through
  `/proc`, orphaned jobs are marked `interrupted`, and queued jobs are dispatched.
- Cancellation terminates only the authenticated owned process group and
  preserves completed scene/assembly artifacts.
- Non-loopback startup requires an explicit deployment auth mode; see
  `docs/deployment.md`.

## Frontend implementation

The frontend is dependency-free HTML/CSS/JavaScript served by FastAPI. This keeps
the product operable without a Node build step while still using real API data,
real polling, real job manifests, and the real MP4 endpoint. There is no mocked
progress or fabricated project history.
