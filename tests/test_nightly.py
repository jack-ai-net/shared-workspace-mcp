"""The nightly script with a stand-in for docker, which records what it was asked to do."""

import os
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from shared_workspace_mcp.store import stamp

SCRIPT = Path(__file__).parent.parent / "scripts" / "nightly.sh"


@pytest.fixture
def hub(tmp_path):
    (tmp_path / "scripts").mkdir()
    shutil.copy(SCRIPT, tmp_path / "scripts")
    (tmp_path / "my work" / ".trash").mkdir(parents=True)
    (tmp_path / "bin").mkdir()
    docker = tmp_path / "bin" / "docker"
    docker.write_text('#!/bin/sh\necho "$@" > "$DOCKER_CALL"\n')
    docker.chmod(0o755)
    return tmp_path


def run(hub, bucket):
    (hub / ".env").write_text(f"SHARED_WORKSPACE_FOLDER={hub / 'my work'}\nSHARED_WORKSPACE_S3_BUCKET={bucket}\nAWS_REGION=eu\n")
    env = {**os.environ, "PATH": f"{hub / 'bin'}:{os.environ['PATH']}", "DOCKER_CALL": str(hub / "call")}
    return subprocess.run([hub / "scripts" / "nightly.sh"], env=env, capture_output=True, text=True)


def test_only_projects_archived_over_30_days_ago_are_deleted(hub):
    trash = hub / "my work" / ".trash"
    now = datetime.now(timezone.utc)
    old = trash / f"{stamp(now - timedelta(days=31))} حملة قديمة"
    recent = trash / f"{stamp(now - timedelta(days=29))} recent"
    live = hub / "my work" / "2020-01-01T00-00-00-000000Z live"
    for folder in (old, recent, live, trash / "notes"):
        folder.mkdir()
    assert run(hub, "").returncode == 0
    assert not old.exists() and recent.exists() and live.exists() and (trash / "notes").exists()
    assert not (hub / "call").exists()


def test_backup_mirrors_without_the_trash(hub):
    (hub / "my work" / "reels").mkdir()
    assert run(hub, "bucket").returncode == 0
    call = (hub / "call").read_text()
    assert "s3://bucket/workspace" in call and "--delete" in call and "--exclude .trash/*" in call


def test_a_half_renamed_env_fails_instead_of_skipping_the_backup(hub):
    old = hub / "my work" / ".trash" / f"{stamp(datetime.now(timezone.utc) - timedelta(days=31))} old"
    old.mkdir()
    result = run(hub, "\nSTUDIO_HUB_S3_BUCKET=bucket")
    assert result.returncode != 0 and "renamed" in result.stderr
    assert old.exists() and not (hub / "call").exists()


def test_an_empty_workspace_does_not_empty_the_backup(hub):
    result = run(hub, "bucket")
    assert result.returncode != 0 and "empty workspace" in result.stderr
    assert not (hub / "call").exists()
