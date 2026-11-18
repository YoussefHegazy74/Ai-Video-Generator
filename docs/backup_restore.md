# Backup and Restore

Backups are portable directories with a SHA-256 manifest. They include only a
selected job, optional web-job manifest, and optional source PDF. `.env`,
credentials, unrelated uploads, and arbitrary files are never included.

## Create

```bash
python scripts/backup_jobs.py create \
  --job-id <media-job-id> \
  --web-job-id <web-job-id> \
  --backup-dir backups/<name>
```

## Verify

```bash
python scripts/backup_jobs.py verify --backup-dir backups/<name>
```

The command checks the manifest schema, path containment, file presence, sizes,
and SHA-256 hashes.

## Restore

```bash
# dry run: shows conflicts and does not write
python scripts/backup_jobs.py restore \
  --backup-dir backups/<name> --target-root /tmp/restored

# apply (refuses to overwrite existing files unless --overwrite)
python scripts/backup_jobs.py restore \
  --backup-dir backups/<name> --target-root /tmp/restored --apply
```

Restore places files under `jobs/<job-id>`, `web/jobs/`, and `uploads/web/` as
appropriate. It never uses paths outside the target root.

## Recovery procedure

1. Stop the server.
2. Verify the backup.
3. Restore into a disposable target and inspect.
4. Restore into the configured storage root with `--overwrite` only when
   intentionally replacing the job.
5. Restart the server; jobs marked interrupted can be resumed or rebuilt.
