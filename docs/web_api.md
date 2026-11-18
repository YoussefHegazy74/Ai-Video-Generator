# Web Studio and API

## Start the application

```bash
python -m pip install -e ".[web]"
python scripts/run_web_studio.py --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`.

This is a local single-user product MVP. It has no authentication layer; bind it
to localhost unless you put an authenticated reverse proxy in front of it.

## Pages

- `#/` landing page with real product capabilities and cached demo action.
- `#/workspace` persistent project list from `artifacts/web/jobs`.
- `#/new` PDF upload, page inspection, duration/scene/audience configuration.
- `#/jobs/<id>` real status, scenes, MP4 playback/download, quality report,
  logs, resume and rebuild.
- `#/how` workflow explanation.

The interface is responsive at desktop/tablet/mobile widths and uses the warm
editorial design system in `web/assets/styles.css`. Navigation and footer have an
EN/AR shell toggle; full body-copy localization remains future work.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | liveness and demo availability |
| GET | `/api/config` | safe public capabilities; no credentials |
| POST | `/api/uploads` | multipart PDF upload, signature/size/page validation |
| GET | `/api/jobs` | list persisted web jobs |
| POST | `/api/jobs` | create a PDF generation job |
| POST | `/api/demo-jobs` | create a cached real-engine demo job |
| GET | `/api/jobs/{id}` | status, scenes, quality summary, media URL |
| GET | `/api/jobs/{id}/quality` | quality report JSON |
| GET | `/api/jobs/{id}/log` | tail of the CLI log |
| GET | `/api/jobs/{id}/video` | safe final MP4 response |
| POST | `/api/jobs/{id}/resume` | resume persisted media job or PDF retry |
| POST | `/api/jobs/{id}/rebuild` | create a new forced-rebuild job |

### Security behavior

- PDF uploads are limited to 25 MB and must start with `%PDF-`.
- Browser filenames are reduced to a basename; stored upload names are
  server-generated UUIDs.
- Job IDs and upload IDs must match a safe identifier pattern.
- Video paths are resolved and checked under the storage root.
- Responses do not expose absolute workflow/log paths or credentials.
- Logs are truncated to a tail and repository/storage paths are redacted.
- Long-running work runs in a subprocess, not in a request handler.
- Duplicate active submissions with the same fingerprint return the existing job.
- Jobs interrupted by a server restart are marked `interrupted` and can be
  resumed from persisted artifacts.

## Frontend implementation

The frontend is dependency-free HTML/CSS/JavaScript served by FastAPI. This keeps
the product operable without a Node build step while still using real API data,
real polling, real job manifests, and the real MP4 endpoint. There is no mocked
progress or fabricated project history.
