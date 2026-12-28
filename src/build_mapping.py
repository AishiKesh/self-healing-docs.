import json
from pathlib import Path
import numpy as np
from sentence_transformers import SentenceTransformer

from code_parser import parse_python_codebase
from docs_parser import parse_markdown_docs


def compute_cosine_score(vec_a: np.ndarray, vec_b: np.ndarray, metric: str) -> float:
    denom = np.linalg.norm(vec_a) * np.linalg.norm(vec_b)
    if denom == 0:
        return 0.0
    return float(np.dot(vec_a, vec_b) / denom)


def build_code_to_docs_map(root_dir: str = ".", similarity_threshold: float = 0.45):
    print("1. Parsing codebase...")
    code_chunks = parse_python_codebase(root_dir)
    print(f"   Found {len(code_chunks)} code chunks.")

    print("2. Parsing documentation...")
    doc_sections = parse_markdown_docs(root_dir)
    print(f"   Found {len(doc_sections)} doc sections.")

    if not code_chunks or not doc_sections:
        print("Need both Python files and Markdown files to build a mapping.")
        return

    print("3. Computing embeddings (local, free model)...")
    model = SentenceTransformer("all-MiniLM-L6-v2")
    code_embeddings = model.encode([c["text"] for c in code_chunks])
    doc_embeddings = model.encode([f"{d['heading_path']}\n{d['content']}" for d in doc_sections])

    print("4. Building link graph...")
    links = []
    for i, doc in enumerate(doc_sections):
        doc_lower = doc["content"].lower()
        doc_refs_lower = {r.lower() for r in doc["code_refs"]}

        for j, code in enumerate(code_chunks):
            name_lower = code["name"].lower()
            exact_match = (
                name_lower in doc_refs_lower
                or f"{name_lower}(" in doc_lower
            )
            score = compute_cosine_score(doc_embeddings[i], code_embeddings[j], "cosine")

            if exact_match or score >= similarity_threshold:
                reason = "both" if (exact_match and score >= similarity_threshold) else (
                    "exact_name_match" if exact_match else "semantic_similarity"
                )
                links.append({
                    "code_id": code["id"],
                    "doc_id": doc["id"],
                    "score": round(score, 4),
                    "reason": reason,
                })

    output_dir = Path(root_dir) / ".doc_sync"
    output_dir.mkdir(exist_ok=True)
    output_file = output_dir / "mapping.json"

    mapping = {
        "code_chunks": code_chunks,
        "doc_sections": doc_sections,
        "links": links,
    }
    output_file.write_text(json.dumps(mapping, indent=2), encoding="utf-8")
    print(f"Done! Saved {len(links)} links to {output_file}")


if __name__ == "__main__":
    build_code_to_docs_map(".")
