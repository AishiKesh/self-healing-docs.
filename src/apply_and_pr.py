import json
import os
import subprocess
from pathlib import Path
import requests


def run_cmd(cmd: list[str], check: bool = True) -> str:
    """Runs a shell/git command and returns stdout."""
    result = subprocess.run(cmd, capture_output=True, text=True, check=check)
    return result.stdout.strip()


def apply_repairs_to_files(auto_fixes: list[dict], root_dir: str = ".") -> list[str]:
    """Replaces old_doc_content with repaired_doc_content inside the Markdown files."""
    modified_files = set()
    for item in auto_fixes:
        doc_path = Path(root_dir) / item["doc_file"]
        if not doc_path.exists():
            continue
        text = doc_path.read_text(encoding="utf-8")
        old_text = item["old_doc_content"]
        new_text = item["repaired_doc_content"]
        if old_text in text:
            doc_path.write_text(text.replace(old_text, new_text, 1), encoding="utf-8")
            modified_files.add(item["doc_file"])
    return sorted(modified_files)


def create_fix_pr(
    repo: str,
    token: str,
    base_branch: str,
    pr_number: str,
    auto_fixes: list[dict],
) -> dict | None:
    """Creates a new branch, commits the doc fixes, pushes, and opens a GitHub PR."""
    branch_name = f"docs/auto-heal-pr-{pr_number}"

    run_cmd(["git", "config", "user.name", "doc-healer-bot"])
    run_cmd(["git", "config", "user.email", "doc-healer-bot@users.noreply.github.com"])
    run_cmd(["git", "checkout", "-b", branch_name])

    modified_files = apply_repairs_to_files(auto_fixes)
    if not modified_files:
        print("No exact text matches found to auto-apply.")
        return None

    run_cmd(["git", "add"] + modified_files)
    run_cmd(["git", "commit", "-m", f"docs: auto-heal stale documentation for PR #{pr_number}"])
    run_cmd(["git", "push", "--force", "origin", branch_name])

    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }
    body_lines = [
        f"This PR automatically updates documentation made stale by PR #{pr_number}.\n",
        "### Updated Sections",
    ]
    for fix in auto_fixes:
        body_lines.append(f"- **`{fix['doc_file']}`** (`{fix['heading_path']}`)")

    payload = {
        "title": f"docs: auto-heal docs for PR #{pr_number}",
        "head": branch_name,
        "base": base_branch,
        "body": "\n".join(body_lines),
    }
    resp = requests.post(
        f"https://api.github.com/repos/{repo}/pulls",
        headers=headers,
        json=payload,
        timeout=30,
    )
    if resp.status_code in (200, 201):
        return resp.json()
    print(f"Could not create PR: {resp.status_code} {resp.text}")
    return None


def post_pr_comment(repo: str, token: str, pr_number: str, body: str):
    """Posts the summary comment on the original Pull Request."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
    }
    requests.post(
        f"https://api.github.com/repos/{repo}/issues/{pr_number}/comments",
        headers=headers,
        json={"body": body},
        timeout=30,
    )


def run_pr_workflow(root_dir: str = "."):
    repo = os.getenv("GITHUB_REPOSITORY", "")
    token = os.getenv("INPUT_GITHUB_TOKEN") or os.getenv("GITHUB_TOKEN", "")
    pr_number = os.getenv("PR_NUMBER", "")
    base_branch = os.getenv("BASE_BRANCH", "main")

    repair_path = Path(root_dir) / ".doc_sync" / "repair_plan.json"
    repairs = json.loads(repair_path.read_text(encoding="utf-8")) if repair_path.exists() else []

    auto_fixes = [r for r in repairs if r.get("mode") == "auto_fix"]
    flagged = [r for r in repairs if r.get("mode") != "auto_fix"]

    pr_info = None
    if auto_fixes and repo and token and pr_number:
        pr_info = create_fix_pr(repo, token, base_branch, pr_number, auto_fixes)

    # Build the Step 3 PR summary comment
    pr_link_text = (
        f" (see PR #{pr_info['number']})" if pr_info else ""
    )
    summary_lines = [
        "### Doc Check Results",
        f"- **{len(auto_fixes)}** section(s) auto-fixed{pr_link_text}",
        f"- **{len(flagged)}** section(s) flagged for human review",
    ]
    if flagged:
        summary_lines.append("\n**Sections needing review:**")
        for item in flagged:
            summary_lines.append(
                f"- `{item['doc_file']}` — **{item['heading_path']}** ({item['confidence']} confidence)"
            )

    summary_comment = "\n".join(summary_lines)
    print("\n" + summary_comment)

    if repo and token and pr_number:
        post_pr_comment(repo, token, pr_number, summary_comment)


if __name__ == "__main__":
    run_pr_workflow(".")
