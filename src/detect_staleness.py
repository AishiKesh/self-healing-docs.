import json
import os
from pathlib import Path
from dotenv import load_dotenv
from groq import Groq

from diff_parser import get_git_diff, parse_git_diff, map_changes_to_code_chunks

load_dotenv()


def verify_staleness_with_llm(
    client: Groq,
    code_change: dict,
    doc_section: dict,
    model: str = "llama-3.1-8b-instant",
) -> dict:
    """Asks the LLM whether a doc section is now outdated given a code change."""
    prompt = f"""You are a senior technical documentation reviewer.
A developer modified a Python file. Check whether the linked documentation section is still accurate.

Code Chunk: {code_change['code_id']}
Signature: {code_change['signature']}

Old Code (removed lines):
{code_change['old_lines'] or '(none)'}

New Code (added lines):
{code_change['new_lines'] or '(none)'}

Documentation Section ({doc_section['heading_path']}):
{doc_section['content']}

Respond strictly in valid JSON with these exact keys:
{{
  "is_stale": true or false,
  "confidence": "high" or "medium" or "low",
  "reason": "One or two clear sentences explaining what is wrong or why it is still accurate."
}}
"""
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        response_format={"type": "json_object"},
    )
    return json.loads(response.choices[0].message.content)


def run_change_detection(root_dir: str = ".", base_ref: str = None, max_links_per_chunk: int = 10):
    mapping_path = Path(root_dir) / ".doc_sync" / "mapping.json"
    if not mapping_path.exists():
        print("Error: .doc_sync/mapping.json not found. Run Phase 1 first.")
        return

    mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    docs_by_id = {d["id"]: d for d in mapping["doc_sections"]}
    links = mapping["links"]

    # Determine git diff target: PR base branch in GitHub Actions, or HEAD locally
    if base_ref is None:
        base_branch = os.environ.get("BASE_BRANCH")
        if base_branch:
            base_ref = f"origin/{base_branch}...HEAD"
        else:
            base_ref = "HEAD"

    print(f"1. Parsing git diff ({base_ref})...")
    diff_text = get_git_diff(base_ref)
    if not diff_text.strip():
        print("   No changes detected. Make a small edit to a .py file to test.")
        return

    changes = parse_git_diff(diff_text)
    print(f"   Found {len(changes)} meaningful Python file change(s).")
    if not changes:
        print("   All changes were comments, whitespace, or tests. Skipping LLM check.")
        return

    affected_chunks = map_changes_to_code_chunks(changes, mapping)
    print(f"2. Mapped to {len(affected_chunks)} affected code chunk(s).")

    api_key = os.getenv("GROQ_API_KEY") or os.getenv("INPUT_GROQ_API_KEY")
    if not api_key:
        print("Error: GROQ_API_KEY not found in environment or .env file.")
        return

    client = Groq(api_key=api_key)
    stale_findings = []
    checked_pairs = set()

    print("3. Checking suspect doc sections with LLM...")
    for chunk_change in affected_chunks:
        code_id = chunk_change["code_id"]

        # Filter out changelog files and cap at the top N highest-scoring links
        suspect_links = [
            lnk for lnk in links
            if lnk["code_id"] == code_id
            and (doc := docs_by_id.get(lnk["doc_id"]))
            and "changelog" not in doc["file"].lower()
        ]
        suspect_links = sorted(
            suspect_links,
            key=lambda x: x.get("score", 0),
            reverse=True,
        )[:max_links_per_chunk]

        for lnk in suspect_links:
            doc_id = lnk["doc_id"]
            if (code_id, doc_id) in checked_pairs:
                continue
            checked_pairs.add((code_id, doc_id))

            doc_section = docs_by_id.get(doc_id)
            if not doc_section:
                continue

            verdict = verify_staleness_with_llm(client, chunk_change, doc_section)
            status = "STALE" if verdict.get("is_stale") else "OK"
            print(f"   [{status}] {code_id} -> {doc_section['heading_path']}")
            print(f"          Reason: {verdict.get('reason')}")

            if verdict.get("is_stale"):
                stale_findings.append({
                    "code_id": code_id,
                    "doc_id": doc_id,
                    "doc_file": doc_section["file"],
                    "heading_path": doc_section["heading_path"],
                    "old_doc_content": doc_section["content"],
                    "diff": chunk_change["full_diff"],
                    "confidence": verdict.get("confidence", "medium"),
                    "reason": verdict.get("reason", ""),
                })

    report_path = Path(root_dir) / ".doc_sync" / "staleness_report.json"
    report_path.write_text(json.dumps(stale_findings, indent=2), encoding="utf-8")
    print(f"Done! Found {len(stale_findings)} stale doc section(s). Saved to {report_path}")


if __name__ == "__main__":
    run_change_detection(".")
