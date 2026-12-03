#!/usr/bin/env python3
"""Build the demo fixture: a small git repo with real commits + a session log.

Everything here is deterministic. Author/committer dates are fixed, so running
this script twice produces the same commit SHAs (on any machine with git).

Outputs
-------
fixture/sample_repo.bundle   a real git bundle (clone it to inspect history)
fixture/sessions.jsonl       the coding-agent session log (one session per line)

Run:
    python fixture/make_fixture.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / ".build"
REPO = BUILD / "sample-repo"
BUNDLE = ROOT / "sample_repo.bundle"
SESSIONS = ROOT / "sessions.jsonl"

AUTHOR_NAME = "Fixture Bot"
AUTHOR_EMAIL = "fixture@example.invalid"

# Fixed timestamps keep commit SHAs stable.
COMMITS = [
    {
        "at": "2026-11-18T09:20:00+00:00",
        "message": "Add export endpoint with offset pagination",
        "files": {
            "src/export.py": '''"""CSV export endpoint."""

PAGE_SIZE = 100


def export_rows(rows, offset=0, limit=PAGE_SIZE):
    """Return one page of rows, using offset pagination."""
    return rows[offset : offset + limit]
''',
            "tests/test_export.py": '''from src.export import export_rows


def test_export_rows_pages_by_offset():
    rows = list(range(250))
    assert export_rows(rows, offset=100, limit=100) == list(range(100, 200))
''',
        },
    },
    {
        "at": "2026-11-18T10:05:00+00:00",
        "message": "Switch export endpoint to cursor pagination",
        "files": {
            "src/export.py": '''"""CSV export endpoint."""

PAGE_SIZE = 500


def export_rows(rows, cursor=0, limit=PAGE_SIZE):
    """Return one page of rows plus the cursor for the next page.

    Cursor pagination is used because offset pagination skips rows when the
    underlying table changes between requests.
    """
    start = int(cursor)
    page = rows[start : start + limit]
    next_cursor = start + len(page)
    return page, (next_cursor if next_cursor < len(rows) else None)
''',
            "tests/test_export.py": '''from src.export import export_rows


def test_export_rows_returns_next_cursor():
    rows = list(range(1200))
    page, cursor = export_rows(rows, cursor=0)
    assert len(page) == 500
    assert cursor == 500


def test_export_rows_stops_at_the_end():
    rows = list(range(10))
    page, cursor = export_rows(rows, cursor=0)
    assert page == rows
    assert cursor is None
''',
        },
    },
    {
        "at": "2026-11-18T11:15:00+00:00",
        "message": "Cache export manifests in Redis",
        "files": {
            "src/cache.py": '''"""Export manifest cache."""

MANIFEST_TTL_SECONDS = 600


def cache_key(export_id):
    return f"export:manifest:{export_id}"


def remember(redis, export_id, manifest):
    redis.setex(cache_key(export_id), MANIFEST_TTL_SECONDS, manifest)


def recall(redis, export_id):
    return redis.get(cache_key(export_id))
''',
        },
    },
    {
        "at": "2026-11-24T14:30:00+00:00",
        "message": "Fix nightly import timezone handling",
        "files": {
            "src/import_job.py": '''"""Nightly import job."""

from datetime import datetime, timezone


def parse_timestamp(value):
    """Parse an ISO timestamp as UTC.

    The nightly import used to call datetime.fromisoformat without a timezone,
    which made naive timestamps local time and shifted rows by the host offset.
    """
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)
''',
        },
    },
    {
        "at": "2026-11-24T15:20:00+00:00",
        "message": "Retry nightly import with backoff",
        "files": {
            "src/import_job.py": '''"""Nightly import job."""

import time
from datetime import datetime, timezone

MAX_ATTEMPTS = 3


def parse_timestamp(value):
    """Parse an ISO timestamp as UTC."""
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def run_with_retry(step):
    """Run a step three times with exponential backoff."""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return step()
        except Exception:
            if attempt == MAX_ATTEMPTS:
                raise
            time.sleep(2 ** (attempt - 1))
''',
        },
    },
    {
        "at": "2026-12-01T10:40:00+00:00",
        "message": "Remove legacy auth middleware",
        "files": {
            "src/auth.py": '''"""Session authentication."""

COOKIE_NAME = "session"
TOKEN_TTL_MINUTES = 30


def current_user(request):
    """Read the signed session cookie. No legacy middleware is used."""
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    return verify_session(token)
''',
        },
    },
    {
        "at": "2026-12-01T11:05:00+00:00",
        "message": "Document 30-minute token TTL",
        "files": {
            "docs/auth.md": '''# Session tokens

Session tokens expire after **30 minutes**. Activity refreshes the expiry.

The legacy auth middleware was removed; every route reads the signed session
cookie directly.
''',
        },
    },
]


def git(*args: str, cwd: Path = REPO, env: dict | None = None) -> str:
    merged = os.environ.copy()
    if env:
        merged.update(env)
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=merged,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{result.stdout}\n{result.stderr}")
    return result.stdout.strip()


def build_repo() -> list[dict]:
    if BUILD.exists():
        shutil.rmtree(BUILD)
    REPO.mkdir(parents=True)

    git("init", "-b", "main")
    git("config", "user.name", AUTHOR_NAME)
    git("config", "user.email", AUTHOR_EMAIL)
    git("config", "commit.gpgsign", "false")

    for spec in COMMITS:
        for relative, content in spec["files"].items():
            path = REPO / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")
        git("add", "-A")
        env = {
            "GIT_AUTHOR_NAME": AUTHOR_NAME,
            "GIT_AUTHOR_EMAIL": AUTHOR_EMAIL,
            "GIT_AUTHOR_DATE": spec["at"],
            "GIT_COMMITTER_NAME": AUTHOR_NAME,
            "GIT_COMMITTER_EMAIL": AUTHOR_EMAIL,
            "GIT_COMMITTER_DATE": spec["at"],
        }
        git("commit", "-m", spec["message"], env=env)

    if BUNDLE.exists():
        BUNDLE.unlink()
    git("bundle", "create", str(BUNDLE), "--all")

    log = git("log", "--reverse", "--format=%H%x1f%s%x1f%aI")
    commits = []
    for line in log.splitlines():
        sha, message, at = line.split("\x1f")
        commits.append({"sha": sha, "message": message, "at": at})
    return commits


def build_sessions(commits: list[dict]) -> list[dict]:
    by_message = {c["message"]: c for c in commits}

    def commit(message: str, files: list[str], informed_by: list[str]) -> dict:
        c = by_message[message]
        return {
            "sha": c["sha"],
            "message": message,
            "at": c["at"],
            "files": files,
            "informed_by": informed_by,
        }

    sessions = [
        {
            "id": "ses-export",
            "tool": "claude-code",
            "title": "Export API pagination",
            "started_at": "2026-11-18T09:10:00Z",
            "ended_at": "2026-11-18T11:40:00Z",
            "agent": "main",
            "skills": ["relate", "playwright"],
            "checkpoints": [
                {
                    "id": "ck-1",
                    "at": "2026-11-18T09:25:00Z",
                    "summary": "Drafted the first export endpoint",
                    "notes": [
                        "Decision: Use offset pagination for the export endpoint.",
                    ],
                },
                {
                    "id": "ck-2",
                    "at": "2026-11-18T10:02:00Z",
                    "summary": "Load test at 10k rows showed skipped rows",
                    "notes": [
                        "Decision: Use cursor pagination for the export endpoint; offset pagination skips rows under concurrent writes.",
                        "Fact: The export endpoint caps a page at 500 rows.",
                        "Supersedes: m-ck-1-1",
                    ],
                },
                {
                    "id": "ck-3",
                    "at": "2026-11-18T11:10:00Z",
                    "summary": "Added a manifest cache",
                    "notes": [
                        "Decision: Cache export manifests in Redis with a 10-minute TTL.",
                    ],
                },
            ],
            "commits": [
                commit(
                    "Add export endpoint with offset pagination",
                    ["src/export.py", "tests/test_export.py"],
                    ["m-ck-1-1"],
                ),
                commit(
                    "Switch export endpoint to cursor pagination",
                    ["src/export.py", "tests/test_export.py"],
                    ["m-ck-2-1"],
                ),
                commit(
                    "Cache export manifests in Redis",
                    ["src/cache.py"],
                    ["m-ck-3-1"],
                ),
            ],
        },
        {
            "id": "ses-import",
            "tool": "claude-code",
            "title": "Nightly import failure",
            "started_at": "2026-11-24T14:05:00Z",
            "ended_at": "2026-11-24T15:45:00Z",
            "agent": "main",
            "skills": ["relate"],
            "checkpoints": [
                {
                    "id": "ck-4",
                    "at": "2026-11-24T14:20:00Z",
                    "summary": "Nightly run failed on a timestamp shift",
                    "notes": [
                        "Error: The nightly import failed because timestamps were parsed as local time; parse them as UTC.",
                    ],
                },
                {
                    "id": "ck-5",
                    "at": "2026-11-24T15:05:00Z",
                    "summary": "Hardened the import against transient failures",
                    "notes": [
                        "Decision: Retry the nightly import three times with exponential backoff.",
                    ],
                },
                {
                    "id": "ck-6",
                    "at": "2026-11-24T15:30:00Z",
                    "summary": "Checked concurrent writers",
                    "notes": [
                        "Fact: The import job takes an advisory lock in Postgres before writing.",
                    ],
                },
            ],
            "commits": [
                commit(
                    "Fix nightly import timezone handling",
                    ["src/import_job.py"],
                    ["m-ck-4-1"],
                ),
                commit(
                    "Retry nightly import with backoff",
                    ["src/import_job.py"],
                    ["m-ck-5-1"],
                ),
            ],
        },
        {
            "id": "ses-auth",
            "tool": "claude-code",
            "title": "Auth refactor and token TTL",
            "started_at": "2026-12-01T09:50:00Z",
            "ended_at": "2026-12-01T11:30:00Z",
            "agent": "main",
            "skills": ["relate", "frontend-design"],
            "checkpoints": [
                {
                    "id": "ck-7",
                    "at": "2026-12-01T10:05:00Z",
                    "summary": "Audited routes that still used the old middleware",
                    "notes": [],
                },
                {
                    "id": "ck-8",
                    "at": "2026-12-01T10:35:00Z",
                    "summary": "Removed the legacy auth middleware",
                    "notes": [
                        "Decision: Remove the legacy auth middleware; all routes use the signed session cookie.",
                    ],
                },
                {
                    "id": "ck-9",
                    "at": "2026-12-01T11:00:00Z",
                    "summary": "Reviewer checked token lifetime",
                    "agent": "reviewer",
                    "notes": [
                        "Fact: Session tokens expire after 30 minutes and refresh on activity.",
                    ],
                },
            ],
            "commits": [
                commit(
                    "Remove legacy auth middleware",
                    ["src/auth.py"],
                    ["m-ck-8-1"],
                ),
                commit(
                    "Document 30-minute token TTL",
                    ["docs/auth.md"],
                    ["m-ck-9-1"],
                ),
            ],
        },
    ]
    return sessions


def main() -> int:
    commits = build_repo()
    sessions = build_sessions(commits)
    SESSIONS.write_text(
        "".join(json.dumps(s, ensure_ascii=False) + "\n" for s in sessions),
        encoding="utf-8",
        newline="\n",
    )
    print(f"wrote {BUNDLE.relative_to(ROOT.parent)} ({BUNDLE.stat().st_size} bytes)")
    print(f"wrote {SESSIONS.relative_to(ROOT.parent)} ({len(sessions)} sessions)")
    for c in commits:
        print(f"  {c['sha'][:10]}  {c['message']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
