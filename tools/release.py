#!/usr/bin/env python3
"""Make a release: name the changelog's Unreleased section with the next version and today's date, and set
that version in .claude-plugin/plugin.json (the one place it's kept; bindle reads it from there).

    python3 tools/release.py patch|minor|major|X.Y.Z [--dry-run]

It only edits the two files. Commit them on a branch, merge by PR like any change, then tag the merge
commit on main vX.Y.Z and push the tag. Standard library only.
"""
import datetime
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
UNRELEASED = "## Unreleased\n"


def next_version(current, step):
    if re.fullmatch(r"\d+\.\d+\.\d+", step):
        if tuple(map(int, step.split("."))) <= tuple(map(int, current.split("."))):
            raise SystemExit(f"{step} isn't newer than {current}.")
        return step
    major, minor, patch = map(int, current.split("."))
    if step not in ("major", "minor", "patch"):
        raise SystemExit(__doc__.strip())
    return {"major": f"{major + 1}.0.0", "minor": f"{major}.{minor + 1}.0", "patch": f"{major}.{minor}.{patch + 1}"}[step]


def name_unreleased(changelog, version, date):
    """The changelog with its Unreleased section named `version`. A release with nothing in it is refused:
    people read the entry to decide whether to run `bindle upgrade`."""
    start = changelog.find(UNRELEASED)
    if start < 0:
        raise SystemExit("CHANGELOG.md has no '## Unreleased' section: nothing to release.")
    body_from = start + len(UNRELEASED)
    following = changelog.find("\n## ", body_from)
    if not changelog[body_from:following if following >= 0 else None].strip():
        raise SystemExit("The Unreleased section is empty: nothing to release.")
    return changelog[:start] + f"## {version} ({date})\n" + changelog[body_from:]


def main(argv):
    args = [a for a in argv if a != "--dry-run"]
    if len(args) != 1:
        raise SystemExit(__doc__.strip())
    manifest_path, changelog_path = BASE / ".claude-plugin" / "plugin.json", BASE / "CHANGELOG.md"
    manifest_text = manifest_path.read_text(encoding="utf-8")
    current = json.loads(manifest_text)["version"]
    version = next_version(current, args[0])
    changelog = name_unreleased(changelog_path.read_text(encoding="utf-8"), version, datetime.date.today().isoformat())
    if "--dry-run" in argv:
        print(f"Would release {version} (now {current}).")
        return 0
    # Replace the one line, so the file's formatting stays as it is.
    for path, text in ((manifest_path, manifest_text.replace(f'"version": "{current}"', f'"version": "{version}"', 1)),
                       (changelog_path, changelog)):
        with open(path, "w", encoding="utf-8", newline="\n") as f:  # Path.write_text takes newline only from Python 3.10
            f.write(text)
    print(f"Released {version} in CHANGELOG.md and .claude-plugin/plugin.json. Commit, merge by PR, then on main: "
          f"git tag v{version} && git push origin v{version}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
