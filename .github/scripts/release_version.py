#!/usr/bin/env python3
"""Automated SemVer bumper and CHANGELOG.md generator for BhoroshaDesk.

Behavior on push/merge to main:
  - If no `vX.Y.Z` tag exists yet, creates initial release `v1.0.0`.
  - Otherwise computes next SemVer from Conventional Commits since last tag:
      * BREAKING CHANGE / `!:` -> major bump
      * feat                   -> minor bump
      * any other commit       -> patch bump (guarantees every main push releases)
  - Prepends categorized release notes to CHANGELOG.md.
  - Syncs version in backend/pyproject.toml, backend/app/main.py, and frontend/package.json.
  - Emits `version`, `tag`, and `notes_file` to $GITHUB_OUTPUT (when set).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEMVER_RE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
CONVENTIONAL_RE = re.compile(r"^(?P<type>[a-zA-Z]+)(?:\((?P<scope>[^)]+)\))?(?P<bang>!)?:\s*(?P<desc>.+)$")


def run_git(*args: str) -> str:
    res = subprocess.run(["git", *args], cwd=ROOT, text=True, capture_output=True, check=True)
    return res.stdout.strip()


def get_latest_tag() -> str | None:
    tags = run_git("tag", "--list", "v[0-9]*.[0-9]*.[0-9]*", "--sort=-v:refname").splitlines()
    for tag in tags:
        if SEMVER_RE.match(tag.strip()):
            return tag.strip()
    return None


def get_commits(prev_tag: str | None) -> list[dict[str, str]]:
    rev_range = f"{prev_tag}..HEAD" if prev_tag else "HEAD"
    fmt = "%H%x1f%h%x1f%s%x1f%b%x1e"
    raw = run_git("log", "--no-merges", f"--pretty=format:{fmt}", rev_range)
    commits: list[dict[str, str]] = []
    for entry in raw.split("\x1e"):
        entry = entry.strip()
        if not entry:
            continue
        parts = entry.split("\x1f")
        if len(parts) < 4:
            continue
        full_sha, short_sha, subject, body = parts[0], parts[1], parts[2].strip(), parts[3].strip()
        if subject.startswith("chore(release):"):
            continue
        commits.append(
            {
                "full_sha": full_sha,
                "short_sha": short_sha,
                "subject": subject,
                "body": body,
            }
        )
    if not commits:
        # Fallback to merge commit if PR was merged with only a merge commit
        raw_all = run_git("log", f"--pretty=format:{fmt}", rev_range)
        for entry in raw_all.split("\x1e"):
            entry = entry.strip()
            if not entry:
                continue
            parts = entry.split("\x1f")
            if len(parts) < 4:
                continue
            full_sha, short_sha, subject, body = parts[0], parts[1], parts[2].strip(), parts[3].strip()
            if subject.startswith("chore(release):"):
                continue
            commits.append(
                {
                    "full_sha": full_sha,
                    "short_sha": short_sha,
                    "subject": subject,
                    "body": body,
                }
            )
    return commits


def compute_next_version(prev_tag: str | None, commits: list[dict[str, str]]) -> str:
    if prev_tag is None:
        return "1.0.0"

    match = SEMVER_RE.match(prev_tag)
    if not match:
        raise ValueError(f"Unexpected tag format: {prev_tag}")
    major, minor, patch = int(match.group(1)), int(match.group(2)), int(match.group(3))

    has_breaking = False
    has_feat = False
    for commit in commits:
        subject = commit["subject"]
        body = commit["body"]
        m = CONVENTIONAL_RE.match(subject)
        if "BREAKING CHANGE" in body or "BREAKING-CHANGE" in body or (m and m.group("bang")):
            has_breaking = True
            break
        if m and m.group("type").lower() == "feat":
            has_feat = True

    if has_breaking:
        return f"{major + 1}.0.0"
    if has_feat:
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def build_release_notes(
    *,
    tag: str,
    prev_tag: str | None,
    commits: list[dict[str, str]],
    repo_url: str,
) -> str:
    sections: dict[str, list[str]] = {
        "Breaking Changes": [],
        "Features": [],
        "Bug Fixes": [],
        "Performance & Refactoring": [],
        "Documentation, Tests & Maintenance": [],
    }

    for c in commits:
        subject = c["subject"]
        body = c["body"]
        sha_link = f"[`{c['short_sha']}`]({repo_url}/commit/{c['full_sha']})" if repo_url else f"`{c['short_sha']}`"
        m = CONVENTIONAL_RE.match(subject)
        if m:
            ctype = m.group("type").lower()
            scope = m.group("scope")
            desc = m.group("desc")
            prefix = f"**{scope}:** " if scope else ""
            bullet = f"- {prefix}{desc} ({sha_link})"
            if m.group("bang") or "BREAKING CHANGE" in body or "BREAKING-CHANGE" in body:
                sections["Breaking Changes"].append(bullet)
            elif ctype == "feat":
                sections["Features"].append(bullet)
            elif ctype == "fix":
                sections["Bug Fixes"].append(bullet)
            elif ctype in ("perf", "refactor"):
                sections["Performance & Refactoring"].append(bullet)
            else:
                sections["Documentation, Tests & Maintenance"].append(bullet)
        else:
            sections["Documentation, Tests & Maintenance"].append(f"- {subject} ({sha_link})")

    today = datetime.now(UTC).strftime("%Y-%m-%d")
    if prev_tag and repo_url:
        header = f"## [{tag}]({repo_url}/compare/{prev_tag}...{tag}) ({today})"
    else:
        header = f"## {tag} ({today})"

    lines = [header, ""]
    any_entry = False
    for heading, items in sections.items():
        if items:
            any_entry = True
            lines.append(f"### {heading}")
            lines.extend(items)
            lines.append("")

    if not any_entry:
        lines.append("- Maintenance release.")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def update_changelog(section_md: str) -> None:
    changelog_path = ROOT / "CHANGELOG.md"
    preamble = (
        "# Changelog\n\n"
        "All notable changes to **BhoroshaDesk** are automatically documented in this file on every push or pull request merge to `main`.\n\n"
    )
    if changelog_path.exists():
        existing = changelog_path.read_text(encoding="utf-8")
        if existing.startswith("# Changelog"):
            parts = existing.split("\n## ", 1)
            if len(parts) == 2:
                updated = preamble + section_md + "\n## " + parts[1]
            else:
                updated = preamble + section_md
        else:
            updated = preamble + section_md + "\n" + existing
    else:
        updated = preamble + section_md

    changelog_path.write_text(updated, encoding="utf-8")


def sync_project_versions(version: str) -> None:
    # 1. backend/pyproject.toml
    pyproject = ROOT / "backend" / "pyproject.toml"
    if pyproject.exists():
        text = pyproject.read_text(encoding="utf-8")
        updated = re.sub(r'(?m)^version\s*=\s*"[^"]+"', f'version = "{version}"', text, count=1)
        pyproject.write_text(updated, encoding="utf-8")

    # 2. backend/app/main.py
    main_py = ROOT / "backend" / "app" / "main.py"
    if main_py.exists():
        text = main_py.read_text(encoding="utf-8")
        updated = re.sub(r'(?m)^(\s*version=)"[^"]+"(,)', rf'\1"{version}"\2', text, count=1)
        main_py.write_text(updated, encoding="utf-8")

    # 3. frontend/package.json
    pkg_json = ROOT / "frontend" / "package.json"
    if pkg_json.exists():
        data = json.loads(pkg_json.read_text(encoding="utf-8"))
        data["version"] = version
        pkg_json.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    prev_tag = get_latest_tag()
    commits = get_commits(prev_tag)
    if prev_tag is not None and not commits:
        print("No releasable commits since last tag; skipping release.", file=sys.stderr)
        return 0

    next_version = compute_next_version(prev_tag, commits)
    next_tag = f"v{next_version}"
    repo = os.environ.get("GITHUB_REPOSITORY", "MusfiqDehan/BhoroshaDesk")
    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com").rstrip("/")
    repo_url = f"{server}/{repo}"

    notes_md = build_release_notes(
        tag=next_tag,
        prev_tag=prev_tag,
        commits=commits,
        repo_url=repo_url,
    )
    update_changelog(notes_md)
    sync_project_versions(next_version)

    notes_file = Path(os.environ.get("RELEASE_NOTES_FILE", "/tmp/bhoroshadesk-release-notes.md"))
    notes_file.write_text(notes_md, encoding="utf-8")

    github_output = os.environ.get("GITHUB_OUTPUT")
    if github_output:
        with open(github_output, "a", encoding="utf-8") as fh:
            fh.write(f"version={next_version}\n")
            fh.write(f"tag={next_tag}\n")
            fh.write(f"notes_file={notes_file}\n")

    print(f"Prepared release {next_tag} (previous: {prev_tag or 'none'}, commits: {len(commits)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
