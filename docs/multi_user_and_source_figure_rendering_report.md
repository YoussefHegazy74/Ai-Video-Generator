# Multi-User Ownership and Source-Figure Rendering Report

**Date:** 2026-11-18  
**Branch:** `integration/full-team-integration`  
**Base HEAD at mission start:** `404de36ad78ade585f0f554880a94143b440f754`  
**Implementation commits:** `ef36535` (authentication, ownership, source-figure rendering, tests, docs), `6da7b6a` (workflow review artifacts in backups, accounts deployment guard), and `1714c08` (legacy figure-quality compatibility)  
**Report commits:** `1d2daeb` (initial report) and the follow-up documentation commit recording `1714c08`.

No push, merge, rebase, reset, clean, or history rewrite was performed. `.env`
was not read into source or committed. Generated media, caches, disposable
browser storage, and OCR bundles remain outside Git.

## 1. Executive summary

This milestone added two capabilities to the existing product rather than
replacing its architecture:

1. Optional local user accounts with protected sessions, CSRF, login throttling,
   password hashing, and server-enforced ownership on every job and artifact.
2. Explicit source-figure usage decisions and actual rendering of grounded PDF
   figures in final videos through the existing deterministic whiteboard
   renderer, validation, assembly, and quality-reporting paths.

The local credential-free single-user mode remains the default. Accounts are
explicit (`AIVG_WEB_AUTH_MODE=accounts`), public registration is disabled by
default, and no default credentials exist. Legacy records without an owner
continue to resolve to `local` until an operator runs the documented migration.

Full offline suite: **517 passed**. Static checks: Python `compileall` and
JavaScript syntax checks passed. A disposable accounts-enabled server was
verified in a real browser for registration, login, logout, Arabic/English
switching, owner-specific project lists, generic 404 for another user's project,
real figure-decision persistence, and session-expiry return to login.

No live LLM request was made in this milestone. Groq quota was already known to
be exhausted, so no quota retry was attempted. All reported results are offline,
synthetic-media, cached-demo, or local-service results. No live-provider success
is claimed.

## 2. Authentication architecture

### Modes

| Mode | Configuration | Behavior |
| --- | --- | --- |
| `local` | default | Credential-free single-user studio. Owner is `local`. |
| `accounts` | `AIVG_WEB_AUTH_MODE=accounts` | SQLite users, cookie sessions, CSRF, per-user ownership. |
| `token` | explicit mode or `AIVG_WEB_API_TOKEN` at startup | Bearer token for API clients. |
| `proxy` | `AIVG_WEB_AUTH_MODE=proxy` | Trusted reverse proxy supplies `X-Authenticated-User`. |

The existing runtime token behavior is preserved: setting
`AIVG_WEB_API_TOKEN` without an explicit mode still activates token protection,
including the existing deployment-guard test that sets the token after app
construction.

### Password storage

- PBKDF2-HMAC-SHA256, 390,000 iterations.
- 16-byte random per-user salt.
- No plaintext password is stored, logged, or returned.
- Failed logins for missing accounts execute a dummy hash to reduce account
  enumeration through timing.
- Minimum password length is 10 characters; maximum 512.
- Email addresses are normalized (trim + casefold) and validated.

### Sessions

- Opaque 256-bit-class URL-safe session token generated with `secrets`.
- Only `SHA-256(token)` is stored in SQLite.
- Server-side expiry, default 12 hours (`AIVG_WEB_SESSION_HOURS`).
- `DELETE` on logout; a new login also revokes the previous session cookie token.
- Session lookup joins active users and rejects expired sessions.
- Public user records expose only `user_id`, `email`, and `created_at`.

### Cookies and CSRF

- `lecture_session`: HttpOnly, SameSite=Lax, path `/`, optional Secure.
- `lecture_csrf`: JS-readable double-submit token, SameSite=Lax, optional Secure.
- Every non-GET account-mode API call requires `X-CSRF-Token` equal to the CSRF
  cookie. Missing or mismatched values return 403.
- Secure cookies are enabled on HTTPS or with `AIVG_WEB_COOKIE_SECURE=true`.
- Login errors are generic: `invalid email or password`, identical for unknown
  accounts and wrong passwords.
- Login/registration attempts are throttled (5 failures per client/email in a
  15-minute window).
- Registration is disabled unless
  `AIVG_WEB_REGISTRATION_ENABLED=true`; it is also unavailable outside accounts
  mode.
- Accounts can be created offline with `scripts/create_user.py`.

### Security headers

CSP, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and
`Referrer-Policy: no-referrer` are applied to successful responses and also to
401/403 middleware rejections.

## 3. Ownership model

### Owner identifiers

New web jobs, upload sidecars, media job manifests, and scene-set records carry
an `owner_id`. Account IDs use `usr_<hex>`, local mode uses `local`, and proxy
mode sanitizes the trusted header into a safe owner ID.

### Enforced operations

Server-side owner checks cover:

- job list and detail;
- logs and quality reports;
- final video and extracted figure images;
- figure review listing and decision updates;
- upload lookup and job creation from an upload;
- cancel, resume, and rebuild.

A valid identifier belonging to another user raises `WebJobNotFound`, mapped to
`404 {"error": "not found"}`. This is the same response as a missing identifier,
so the API does not reveal whether another user's resource exists. Job IDs and
upload IDs are never treated as authorization tokens.

### Worker ownership

- Queued records retain `owner_id`; restart recovery does not rewrite it.
- Queue dispatch is global but each record's owner remains immutable.
- Resume and rebuild derive the owner from the persisted record, never from the
  requester's supplied job ID.
- Rebuild copies reviewed figure decisions into the new workflow directory and
  preserves the owner.
- Cancellation still verifies the application-owned process and now also verifies
  job ownership before sending a signal.
- No cross-user details are exposed in log tails or API diagnostics.

## 4. Storage isolation

- Uploads use server-generated 32-hex IDs; browser filenames are reduced to a
  basename only for display.
- Upload IDs, job IDs, figure IDs, and owner IDs are validated against safe
  character patterns.
- Video, figure, upload, backup, and restore paths are resolved and checked
  against their storage roots.
- Source-figure artifact keys are relative and validated by
  `normalize_artifact_key`; the renderer re-resolves them under the job source
  root and rejects traversal.
- Figure bytes are SHA-256 verified against extraction metadata before attachment
  and again when loaded for rendering.
- Restore refuses paths outside the target root and refuses to overwrite another
  user's web-job record.
- Backup includes only the selected media job, web job, optional source upload,
  and optional PDF workflow review directory.

## 5. Legacy migration

`services/ownership_migration.py` and `scripts/migrate_ownership.py` provide:

- read-only planning by default;
- explicit `--apply` before writes;
- target owner validation;
- conflict detection for records owned by another user;
- verified backup before apply;
- preservation of original record bytes in the backup;
- atomic JSON replacement per record;
- optional job-ID filtering;
- support for legacy uploads that have no ownership sidecar.

Example:

```bash
# Inspect; no files change
python scripts/migrate_ownership.py --owner local

# Apply with a verified backup
python scripts/migrate_ownership.py --owner local --apply
```

A sidecar-less PDF is migrated only when a selected legacy job references it.
Unreferenced/orphan PDFs are left untouched. This avoids silently assigning
arbitrary files to a user. Tests cover dry-run, conflict refusal, backup
creation, sidecar creation, and owner assignment for both jobs and uploads.

## 6. Source-figure architecture

### Provenance retained

Every rendered source figure carries:

- figure ID;
- original source PDF SHA-256;
- page number;
- extracted figure SHA-256;
- caption;
- extraction method;
- association confidence;
- associated lesson section/source excerpt and scene IDs in the review
  artifacts;
- source excerpt supporting the association;
- source origin (`pdf_embedded_figure`/`pdf_page_crop`) and visual origin
  (`original_source_figure`/`extracted_image`);
- explicit flags distinguishing an extracted source image from an AI
  interpretation or generated whiteboard diagram;
- review flag and decision reason.

The scene contract never presents a source image as an AI-generated visual.

### Usage decisions

`ingestion/figure_usage.py` supports:

- `display_source_figure`;
- `source_with_explanation`;
- `explain_with_generated_diagram`;
- `preserve_for_review`;
- `ignore`.

Default policy:

| Association | Default |
| --- | --- |
| Confirmed with a grounding scene | Display source figure |
| Confirmed without a lesson scene | Preserve for review |
| Probable | Preserve for review; never render automatically |
| Unmapped | Ignore |

Rendering a probable or unmapped figure requires an explicit reviewed override.
Unknown figure IDs and stale decisions are rejected. Decisions are persisted in
`figures/figure_decisions.json`; associations and decisions remain separate so
automatic confidence is not falsified by user review.

### Scene contract changes

`VisualSpec` gained `source_figures`, an optional list of `SourceFigureSpec`.
Backward compatibility is preserved: old scene JSON deserializes with an empty
list and unchanged scene IDs. A scene can render at most one source figure to
protect layout and caption checks.

`SourceFigureSpec` supports:

- `full_width`;
- `source_with_caption`;
- `side_by_side`;
- `highlight`.

A highlight layout requires a reviewed normalized `highlight_box`. If reliable
coordinates are absent, validation refuses the layout rather than fabricating a
region. PDF literature extraction currently does not produce a page bounding box
reliably; reviewed image-relative coordinates are the supported highlight path.

### Rendering integration

The existing `DeterministicWhiteboardProvider` was extended; no parallel video
pipeline was created.

- A reserved pane is computed below the title and above the safe bottom.
- Images are decoded with a bounded draft/thumbnail path for large textbook
  assets, then resized with LANCZOS while preserving aspect ratio.
- Full-width/caption layouts suppress generated body text to avoid collisions.
- Side-by-side layouts transform drawing geometry, text regions, labels, and
  highlights into the explanation pane, constrained away from the figure pane.
- Captions are wrapped in a reserved caption band below the image.
- Cards, borders, page provenance in metadata, optional highlights, and the
  existing progress bar/cursor behavior are deterministic.
- The renderer records normalized image, card, caption, and highlight rectangles
  in its manifest.
- Renderer version was bumped, so old scene caches cannot masquerade as
  source-figure renders.

The PDF workflow copies approved figure assets into the media job directory
before generation. This keeps scene references relative and lets
`resume_job.py` reload the same assets after restart.

## 7. Validation

New deterministic checks include:

- missing source figure asset;
- figure hash mismatch;
- missing/invalid source PDF reference;
- missing page or extraction provenance;
- uncertain figure rendered without review;
- unsupported layout or highlight without coordinates;
- image/card overflow outside the frame;
- caption outside the card or overlapping the image;
- aspect-ratio drift;
- highlight outside the image;
- narration/figure vocabulary relevance;
- renderer manifest missing or disagreeing with the scene contract.

Rendering failures raise typed provider errors rather than producing a misleading
scene. The validator also checks the source asset on disk, so a cached clip
cannot hide a deleted or modified source image.

## 8. Quality reporting

Separate dimensions are reported, not folded into one aggregate score:

- `figure.provenance`;
- `figure.association`;
- `figure.usage_justification`;
- `figure.rendering_integrity`;
- `figure.narration_relevance`;
- `figure.caption_layout`.

Coverage also reports extracted figures, confirmed/probable/unmapped counts,
rendered figure count, and per-dimension status. Quality reads persisted
associations, decisions, scene set, and figure bytes. A probable figure rendered
without review, an unmapped figure rendered without review, a missing asset, or
a hash mismatch is a failure.

The figure relevance check is a transparent lexical overlap heuristic between
caption/excerpt and narration. It is not a factual or semantic truth score and no
word-level synchronization is claimed; the product has no audio timestamps at
that granularity.

## 9. Website and UX

Added to the existing warm editorial studio:

- login page;
- registration page only when enabled;
- logout;
- authenticated workspace and user-specific project/history list;
- session-expiry notice and return to login;
- CSRF header on all mutating requests;
- account navigation with current email;
- source-figure review cards with thumbnail, page, caption, section, confidence,
  evidence, recommendation, usage selector, layout selector, grounded scene
  selector, review checkbox, decision note, and optional highlight coordinates;
- scene table showing which figures were included;
- English/Arabic localization and RTL support for the new flows.

Every button performs a real backend action. Figure decisions are persisted and
applied by a rebuild. Active jobs reject decision changes to avoid racing a
running render; uncertain figures remain withheld until review.

## 10. PDF-to-video flow

```text
PDF upload
 -> text/page/figure extraction
 -> figure-to-section association
 -> lesson planning
 -> explicit usage decisions (confirmed auto, uncertain review-only)
 -> scene planning
 -> reviewed figure attachment to SceneSpec.visual
 -> deterministic source/generated rendering
 -> narration
 -> validation
 -> assembly
 -> quality report
```

The workflow does not fail because an unrelated figure is unmapped. The figure is
ignored or preserved for review while the lesson continues. Confirmed figures can
render automatically; probable figures wait.

## 11. Test results

### Offline full suite

```text
517 passed, 3 warnings in 44.41s
```

Warnings are dependency deprecations from Starlette TestClient/httpx and pypdf;
no product failure warnings.

### New test coverage

`tests/integration/test_auth_ownership.py`:

- anonymous API rejection;
- registration disabled by default;
- registration, login, logout;
- CSRF rejection and valid double-submit;
- generic login errors;
- session expiry;
- login throttling;
- cross-user job, upload, log, quality, figure, video, cancel, resume, rebuild;
- cross-user figure review and decision update;
- path traversal rejection;
- proxy-mode owner scoping;
- worker restart owner preservation;
- legacy dry-run, backup, conflict, missing-sidecar migration;
- backup/restore owner enforcement;
- password/session secret storage checks;
- media job owner persistence.

`tests/unit/test_source_figure_rendering.py`:

- side-by-side layout and aspect preservation;
- caption position;
- highlight containment;
- full-width layout;
- invalid/missing asset failure;
- contract rejection of unreviewed probable figures and fabricated highlights;
- conservative usage policy;
- provenance preservation during attachment;
- real MP4 generation containing the source figure.

`tests/integration/test_source_figure_pipeline.py`:

- one source-figure scene through generation, validation, assembly, and final MP4;
- figure validation checks pass;
- final decoded frame contains expected source-image content;
- separate educational-quality figure dimensions.

`tests/unit/test_pdf_workflow.py`:

- a real PDF with an embedded raster figure attaches a reviewed probable figure;
- source PDF hash and figure hash survive into the scene;
- unreviewed probable figures are not attached.

### Static checks

```text
python -m compileall -q src tests examples scripts   # passed
node --check web/assets/app.js                       # passed
node --check web/assets/i18n.js                      # passed
git diff --check                                     # passed
```

### Browser verification

Disposable storage root and disposable accounts only:

- accounts mode served login when unauthenticated;
- registration created an account and logged in;
- Arabic switch preserved the session and workspace;
- logout returned to login;
- login worked in Arabic;
- workspace showed only the current user's projects;
- another user's synthetic job URL showed a generic “Not found” page;
- source-figure review rendered confidence, caption, section, evidence, usage,
  layout, scene, review checkbox, note, and highlight fields;
- saving a probable figure as “source + explanation” with review persisted
  `reviewed: true` and `usage: source_with_explanation` in
  `figures/figure_decisions.json`;
- after restart the UI read the current decisions artifact;
- expiring the session in SQLite and navigating returned to
  `#/login?expired=1` with the Arabic session-expired notice;
- console contained only expected 401/404 network messages, no JavaScript
  exceptions.

## 12. Live provider usage

No live provider request was attempted in this milestone. Previous Groq daily
quota exhaustion was treated as a known blocker and not retried. Therefore:

- offline tests: passed;
- cached demo path: unchanged and available;
- live planning: not run;
- full live video generation: not run.

No claim of live-provider success is made from cached or synthetic artifacts.

## 13. Known limitations

- The auth layer is local-first SQLite, not an external identity provider or
  multi-node session store.
- CSRF protection uses double-submit cookies; TLS termination is delegated to a
  reverse proxy.
- Registration error messages can reveal that an email is already registered
  when registration is enabled. Login errors remain generic.
- Proxy mode trusts `X-Authenticated-User`; the app must not be reachable without
  that trusted proxy.
- Legacy media jobs without a web record have no user identity; they remain
  local/operator data.
- PDF figure extraction does not reliably expose page bounding boxes. Highlights
  require reviewed image-relative coordinates; otherwise they are refused.
- A scene renders at most one source figure by design.
- Uncertain figures are withheld from the initial video. Review applies through
  a rebuild; there is no separate pre-generation pause screen.
- Figure/narration relevance is a lexical heuristic, not semantic fact checking.
- No word-level narration timestamps are available, so no such synchronization
  is claimed.
- Backups are operator CLI operations, not browser endpoints.
- OCR confidence is not parsed or reported.

## 14. Startup instructions

### Local single-user (unchanged)

```bash
python -m pip install -e ".[web]"
python scripts/run_web_studio.py --host 127.0.0.1 --port 8000
```

### Accounts mode

```bash
AIVG_WEB_AUTH_MODE=accounts \
AIVG_WEB_REGISTRATION_ENABLED=false \
AIVG_WEB_COOKIE_SECURE=true \
python scripts/run_web_studio.py --host 127.0.0.1 --port 8000

python scripts/create_user.py --email teacher@example.org
```

Non-loopback accounts deployment:

```bash
AIVG_WEB_AUTH_MODE=accounts \
AIVG_WEB_COOKIE_SECURE=true \
python scripts/run_web_studio.py \
  --host 0.0.0.0 --port 8000 --allow-nonlocal --auth-mode accounts
```

Terminate TLS at a trusted reverse proxy.

### Reviewed figure decisions

```bash
python scripts/run_pdf_to_video.py --pdf lesson.pdf --pages 1-4 \
  --duration 60 --max-scenes 3 --owner-id usr_example \
  --figure-decisions artifacts/pdf_runs/<run>/figures/figure_decisions.json
```

## 15. Backup and recovery

```bash
# Create with owner verification and workflow review artifacts
python scripts/backup_jobs.py create \
  --job-id <media-job-id> --web-job-id <web-job-id> \
  --backup-dir backups/<name> --owner <owner-id>

# Verify SHA-256 manifest
python scripts/backup_jobs.py verify --backup-dir backups/<name>

# Dry-run owner-checked restore
python scripts/backup_jobs.py restore \
  --backup-dir backups/<name> --target-root /tmp/restored \
  --owner <owner-id>

# Apply
python scripts/backup_jobs.py restore \
  --backup-dir backups/<name> --target-root /tmp/restored \
  --owner <owner-id> --apply
```

Recovery procedure:

1. Stop the server.
2. Verify the backup.
3. Restore into a disposable target and inspect.
4. Restore into the configured storage root only with explicit intent.
5. Restart; interrupted jobs can be resumed or rebuilt, retaining owner.

## 16. Acceptance mapping

| Acceptance | Evidence |
| --- | --- |
| A. User A registers/logs in and creates a project | Browser and API account tests; upload/job creation with owner in manifest. |
| B. User B cannot access A's project/PDF/job/video/logs/figures/controls | Cross-user integration tests; generic 404; browser not-found page. |
| C. Worker restart preserves ownership and resumes eligible work | Restart owner-preservation test; existing queue/recovery tests. |
| D. Confirmed figure produces a scene with the correct source figure | Confirmed association/attachment tests; reviewed PDF workflow test. |
| E. Probable follows conservative review policy | Default `preserve_for_review`; render requires reviewed override; tests. |
| F. Unmapped figure is not silently inserted | Default `ignore`; contract rejects unreviewed unmapped render. |
| G. Source figure and generated explanation together | Side-by-side renderer/integration tests; real MP4 frame. |
| H. Captions/safe areas/aspect/placement validated | Figure layout, caption, overflow, aspect, highlight validation tests. |
| I. Final MP4 decodes and contains expected visual | Deterministic provider MP4 test and full validation/assembly test. |
| J. Quality report identifies figure provenance/usage | Separate figure dimensions and coverage in educational quality. |
| K. Existing jobs/workflows compatible | 517-test suite; default local mode; scene fields optional. |
| L. Arabic and English flows work | Browser registration/login/language/session-expiry/figure-review checks. |

## 17. Final repository state

At report creation:

- branch: `integration/full-team-integration`;
- implementation HEAD: `1714c08`;
- previous implementation commits: `ef36535` and `6da7b6a`;
- working tree before the final report update: clean except this report;
- no generated media or caches staged;
- `.env` ignored and unchanged;
- no push or merge performed.

Run `git log -3 --oneline` after the report commit for the exact final HEAD.
