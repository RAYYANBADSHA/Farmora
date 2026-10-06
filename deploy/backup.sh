#!/bin/sh
# Daily PostgreSQL backup, run by the `backup` service in
# docker-compose.prod.yml. Keeps the last $BACKUP_KEEP_DAYS days of
# compressed dumps in the `backups` volume.
#
# Restore one:
#   gunzip -c /backups/farmora-YYYYMMDD-HHMMSS.sql.gz | psql -h db -U "$POSTGRES_USER" "$POSTGRES_DB"
#
# Copy them off the server regularly (e.g. rclone to S3/R2/Google Drive):
# a backup on the same disk as the database doesn't survive losing the disk.
set -eu

KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"
INTERVAL_SECONDS="${BACKUP_INTERVAL_SECONDS:-86400}"
export PGPASSWORD="$POSTGRES_PASSWORD"

while true; do
  file="/backups/farmora-$(date +%Y%m%d-%H%M%S).sql.gz"
  if pg_dump -h db -U "$POSTGRES_USER" --no-owner "$POSTGRES_DB" | gzip > "$file.tmp"; then
    mv "$file.tmp" "$file"
    echo "$(date -Iseconds) backup written: $file ($(du -h "$file" | cut -f1))"
  else
    rm -f "$file.tmp"
    echo "$(date -Iseconds) BACKUP FAILED" >&2
  fi
  find /backups -name 'farmora-*.sql.gz' -mtime +"$KEEP_DAYS" -delete
  sleep "$INTERVAL_SECONDS"
done
