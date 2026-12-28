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

    # Read optional layout inputs from action.yml
    docs_dir = os.getenv("INPUT_DOCS_DIR") or "docs"
    src_dir = os.getenv("INPUT_SRC_DIR") or "."
    base_branch = os.getenv("INPUT_BASE_BRANCH") or os.getenv("BASE_BRANCH")
    extensions_raw = os.getenv("INPUT_FILE_EXTENSIONS") or ".py"
    file_extensions = [ext.strip() for ext in extensions_raw.split(",") if ext.strip()]

    # Make them available to helper scripts
    os.environ["DOCS_DIR"] = docs_dir
    os.environ["SRC_DIR"] = src_dir
    os.environ["FILE_EXTENSIONS"] = ",".join(file_extensions)

    # Auto-build mapping.json on the first run for any new repository
    mapping_path = Path(".doc_sync/mapping.json")
    if not mapping_path.exists():
        print(f"=== Running Phase 1: Building Initial Mapping (src={src_dir}, docs={docs_dir}) ===")
        build_code_to_docs_map(src_dir)

    base_ref = f"origin/{base_branch}...HEAD" if base_branch else "HEAD"

    print("\n=== Running Phase 2: Change Detection ===")
    run_change_detection(".", base_ref=base_ref)

    print("\n=== Running Phase 3: Doc Repair Engine ===")
    run_doc_repair(".")

    print("\n=== Running Phase 4: PR Workflow & Summary Comment ===")
    run_pr_workflow(".")


if __name__ == "__main__":
    main()
