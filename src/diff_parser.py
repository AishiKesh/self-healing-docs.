import re
import subprocess
from pathlib import Path


def get_git_diff(base_ref: str = "HEAD") -> str:
    """Runs git diff and returns the unified diff text."""
    # Allow Git to run inside GitHub Actions' mounted /github/workspace directory
    subprocess.run(
        ["git", "config", "--global", "--add", "safe.directory", "*"],
        capture_output=True,
        text=True,
    )

    result = subprocess.run(
        ["git", "diff", "-U3", base_ref],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )

    if result.returncode != 0:
        print(f"   [git diff warning] {result.stderr.strip()}")
        fallback = subprocess.run(
            ["git", "diff", "-U3", "HEAD~1", "HEAD"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
        )
        if fallback.returncode == 0 and fallback.stdout.strip():
            print("   [git diff] Fell back to HEAD~1...HEAD")
            return fallback.stdout

    return result.stdout


def is_meaningful_line(line: str) -> bool:
    """Filters out blank lines and comment-only changes."""
    stripped = line.strip()
    if not stripped:
        return False
    if stripped.startswith("#"):
        return False
    return True


def is_test_file(file_path: str) -> bool:
    """Skips test files since they usually don't affect user docs."""
    p = Path(file_path)
    return "test" in p.name.lower() or "tests" in [part.lower() for part in p.parts]


def parse_git_diff(diff_text: str) -> list[dict]:
    """
    Parses git diff output into structured file changes.
    Only keeps meaningful Python changes (skips tests, whitespace, comments).
    """
    changes = []
    current_file = None
    removed_lines = []
    added_lines = []
    meaningful = False

    def flush_file():
        nonlocal current_file, removed_lines, added_lines, meaningful
        if current_file and current_file.endswith(".py") and not is_test_file(current_file):
            if meaningful:
                changes.append({
                    "file": current_file,
                    "old_lines": "\n".join(removed_lines),
                    "new_lines": "\n".join(added_lines),
                    "full_diff": "\n".join(
                        [f"- {l}" for l in removed_lines] + [f"+ {l}" for l in added_lines]
                    ),
                })
        removed_lines = []
        added_lines = []
        meaningful = False

    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            flush_file()
            match = re.search(r"b/(.+)$", line)
            current_file = match.group(1) if match else None
            continue

        if current_file is None:
            continue

        # Skip diff headers
        if line.startswith("---") or line.startswith("+++") or line.startswith("@@"):
            continue

        if line.startswith("-"):
            content = line[1:]
            removed_lines.append(content)
            if is_meaningful_line(content):
                meaningful = True
        elif line.startswith("+"):
            content = line[1:]
            added_lines.append(content)
            if is_meaningful_line(content):
                meaningful = True

    flush_file()
    return changes


def map_changes_to_code_chunks(changes: list[dict], mapping: dict) -> list[dict]:
    """Matches changed files and modified names to code chunks from Phase 1."""
    matched = []
    chunks = mapping.get("code_chunks", [])

    for change in changes:
        file_chunks = [c for c in chunks if c["file"] == change["file"]]
        # Prioritize chunks whose function/class name appears in the diff
        direct_hits = [
            c for c in file_chunks
            if c["name"] in change["old_lines"] or c["name"] in change["new_lines"]
        ]
        affected = direct_hits if direct_hits else file_chunks

        for chunk in affected:
            matched.append({
                "code_id": chunk["id"],
                "file": change["file"],
                "signature": chunk["signature"],
                "old_lines": change["old_lines"],
                "new_lines": change["new_lines"],
                "full_diff": change["full_diff"],
            })

    return matched
