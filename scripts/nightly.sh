#!/usr/bin/env bash
# Deletes projects archived over 30 days ago, then mirrors the workspace to S3. Run it daily from cron.
set -euo pipefail
cd "$(dirname "$0")/.."
setting() { sed -n "s/^$1=//p" .env; }

# Without this, a half-renamed .env would skip the backup and still look like a success.
if grep -q '^STUDIO_HUB_' .env; then
  echo "ERROR: STUDIO_HUB_* settings in .env were renamed. See Upgrading in README.md." >&2
  exit 1
fi
workspace=$(realpath "$(setting SHARED_WORKSPACE_FOLDER)")
bucket=$(setting SHARED_WORKSPACE_S3_BUCKET)
region=$(setting AWS_REGION)
cutoff=$(python3 -c 'from datetime import *; print((datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H-%M-%S"))')
echo "$(date -u +%FT%TZ) start"

# The name holds the archive time: moving a folder does not change its own dates.
for archived in "$workspace"/.trash/[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T*" "*; do
  [ -d "$archived" ] && [ ! -L "$archived" ] || continue
  name=${archived##*/}
  if [[ "${name:0:19}" < "$cutoff" ]]; then
    rm -rf -- "$archived"
    echo "deleted $name"
  fi
done

[ -n "$bucket" ] || { echo "no bucket set, cleanup only"; exit 0; }
# An empty workspace means a mistake such as a missing disk, so it must not empty the backup.
[ -n "$(find "$workspace" -mindepth 1 -maxdepth 1 ! -name '.*' -print -quit)" ] || { echo "ERROR: empty workspace" >&2; exit 1; }

docker run --rm --memory 512m -e AWS_REGION="$region" \
  -v "$workspace:/workspace:ro" -v "$PWD/aws:/root/.aws:ro" \
  "${AWS_CLI_IMAGE:-amazon/aws-cli:2.35.24}" s3 sync /workspace "s3://$bucket/workspace" \
  --delete --no-follow-symlinks --no-progress --exclude '.trash/*' --exclude '*/node_modules/*'
echo "$(date -u +%FT%TZ) done"
