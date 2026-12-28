import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.build_mapping import build_code_to_docs_map
from src.detect_staleness import run_change_detection
from src.repair_docs import run_doc_repair
from src.apply_and_pr import run_pr_workflow


def main():
    # Map GitHub Action input to the env var your scripts expect
    if os.getenv("INPUT_GROQ_API_KEY"):
        os.environ["GROQ_API_KEY"] = os.environ["INPUT_GROQ_API_KEY"]

    # Auto-build mapping.json on the first run for any new repository
    mapping_path = Path(".doc_sync/mapping.json")
    if not mapping_path.exists():
        build_code_to_docs_map(src_dir)
        print("=== Running Phase 1: Building Initial Mapping ===")
        build_mapping(".")

    base_branch = os.getenv("BASE_BRANCH")
    base_ref = f"origin/{base_branch}...HEAD" if base_branch else "HEAD"

    print("\n=== Running Phase 2: Change Detection ===")
    run_change_detection(".", base_ref=base_ref)

    print("\n=== Running Phase 3: Doc Repair Engine ===")
    run_doc_repair(".")

    print("\n=== Running Phase 4: PR Workflow & Summary Comment ===")
    run_pr_workflow(".")


if __name__ == "__main__":
    main()
