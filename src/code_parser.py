import ast
from pathlib import Path


def parse_python_codebase(root_dir: str = ".") -> list[dict]:
    """Walks through Python files and extracts functions/classes as semantic chunks."""
    chunks = []
    root = Path(root_dir)
    ignore_dirs = {".git", "__pycache__", "venv", ".venv", "node_modules"}

    for py_file in root.rglob("*.py"):
        if any(part in ignore_dirs for part in py_file.parts):
            continue

        rel_path = py_file.relative_to(root).as_posix()
        try:
            source = py_file.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=rel_path)
        except (SyntaxError, UnicodeDecodeError):
            continue

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                # Build a clean signature or class header
                args = []
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    args = [arg.arg for arg in node.args.args]
                    signature = f"def {node.name}({', '.join(args)})"
                    kind = "function"
                else:
                    signature = f"class {node.name}"
                    kind = "class"

                docstring = ast.get_docstring(node) or ""
                chunk_id = f"{rel_path}::{node.name}"

                chunks.append({
                    "id": chunk_id,
                    "file": rel_path,
                    "name": node.name,
                    "kind": kind,
                    "signature": signature,
                    "docstring": docstring,
                    "text": f"{signature}\n{docstring}".strip(),
                })

    return chunks