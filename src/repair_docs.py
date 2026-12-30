import json
import os
from pathlib import Path
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

DEFAULT_MODEL = "openai/gpt-oss-120b"


def generate_targeted_correction(
    client: Groq,
    finding: dict,
    model: str ="llama-3.1-8b-instant",
) -> str:
    """Step 1: Rewrites only the stale parts while preserving style and accurate text."""
    prompt = f"""You are a precise technical documentation editor.
Update the outdated documentation section below based on the code change and diagnosis.

Strict rules:
1. Rewrite ONLY the parts that are inaccurate or outdated.
2. Preserve the original tone, formatting, and wording of everything that is still accurate.
3. Do NOT invent features, parameters, or behavior not shown in the code diff.
4. Return ONLY the updated Markdown text for this section (no extra commentary).

Code ID: {finding['code_id']}
Heading: {finding['heading_path']}
Diagnosis: {finding['reason']}

Code Diff:
{finding['diff']}

Current Documentation Section:
{finding['old_doc_content']}
"""
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
    )
    return response.choices[0].message.content.strip()


def validate_correction(
    client: Groq,
    finding: dict,
    proposed_doc: str,
    model: str = DEFAULT_MODEL,
) -> dict:
    """Step 2: Quality-gate pass to verify accuracy, preservation, and style."""
    prompt = f"""You are a strict QA reviewer checking a proposed documentation edit.

Check these three criteria:
1. Accuracy: Does the proposed doc accurately reflect the code diff?
2. Preservation: Did it keep parts that were already correct unchanged?
3. Style: Is the writing style consistent with the original section?

Code Diff:
{finding['diff']}

Original Documentation:
{finding['old_doc_content']}

Proposed Documentation:
{proposed_doc}

Respond strictly in valid JSON with these exact keys:
{{
  "passed": true or false,
  "accuracy_ok": true or false,
  "preservation_ok": true or false,
  "style_ok": true or false,
  "notes": "One clear sentence explaining the verdict."
}}
"""
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        response_format={"type": "json_object"},
    )
    return json.loads(response.choices[0].message.content)


def decide_correction_mode(finding: dict, validation: dict) -> tuple[str, str]:
    """Step 3: Chooses auto_fix vs draft_with_todos based on confidence and QA gate."""
    confidence = finding.get("confidence", "low").lower()
    passed = validation.get("passed", False)

    if confidence == "high" and passed:
        return "auto_fix", "Ready for automatic PR update."

    note = validation.get("notes", finding.get("reason", "Needs human verification."))
    return "draft_with_todos", f"Flagged for human review: {note}"


def run_doc_repair(root_dir: str = "."):
    report_path = Path(root_dir) / ".doc_sync" / "staleness_report.json"
    if not report_path.exists():
        print("Error: .doc_sync/staleness_report.json not found. Run Phase 2 first.")
        return

    findings = json.loads(report_path.read_text(encoding="utf-8"))
    if not findings:
        print("No stale doc sections found in staleness_report.json. Nothing to repair!")
        return

    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        print("Error: GROQ_API_KEY not found in .env file.")
        return

    client = Groq(api_key=api_key)
    repair_plan = []

    print(f"Found {len(findings)} stale section(s). Running Doc Repair Engine...")

    for idx, finding in enumerate(findings, start=1):
        print(f"\n[{idx}/{len(findings)}] Repairing: {finding['heading_path']}")

        # Step 1: Generate targeted fix
        proposed_doc = generate_targeted_correction(client, finding)

        # Step 2: Validate the fix with a second LLM pass
        validation = validate_correction(client, finding, proposed_doc)
        gate_status = "PASS" if validation.get("passed") else "FAIL"
        print(f"   QA Gate: {gate_status} — {validation.get('notes')}")

        # Step 3: Decide mode based on confidence + QA result
        mode, summary = decide_correction_mode(finding, validation)
        print(f"   Mode:    {mode.upper()} ({summary})")

        final_doc = proposed_doc
        if mode == "draft_with_todos":
            todo_banner = f"<!-- TODO: Human review needed ({finding['confidence']} confidence) - {finding['reason']} -->\n"
            final_doc = todo_banner + proposed_doc

        repair_plan.append({
            "code_id": finding["code_id"],
            "doc_id": finding["doc_id"],
            "doc_file": finding["doc_file"],
            "heading_path": finding["heading_path"],
            "mode": mode,
            "confidence": finding.get("confidence", "low"),
            "validation": validation,
            "old_doc_content": finding["old_doc_content"],
            "repaired_doc_content": final_doc,
        })

    out_path = Path(root_dir) / ".doc_sync" / "repair_plan.json"
    out_path.write_text(json.dumps(repair_plan, indent=2), encoding="utf-8")
    print(f"\nDone! Saved {len(repair_plan)} repair plan(s) to {out_path}")


if __name__ == "__main__":
    run_doc_repair(".")
