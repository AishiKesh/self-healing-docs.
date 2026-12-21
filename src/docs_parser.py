import re
from pathlib import Path


def parse_markdown_docs(root_dir: str = ".") -> list[dict]:
    """Splits Markdown files into heading-based sections and extracts code references."""
    sections = []
    root = Path(root_dir)
    ignore_dirs = {".git", "venv", ".venv", "node_modules"}

    heading_pattern = re.compile(r"^(#{1,6})\s+(.+)$")
    code_ref_pattern = re.compile(r"`([A-Za-z_][A-Za-z0-9_.\-/]*)`")

    for md_file in root.rglob("*.md"):
        if any(part in ignore_dirs for part in md_file.parts):
            continue

        rel_path = md_file.relative_to(root).as_posix()
        lines = md_file.read_text(encoding="utf-8", errors="ignore").splitlines()

        heading_stack = []  # Tracks [(level, title), ...]
        current_lines = []

        def flush_section():
            content = "\n".join(current_lines).strip()
            if not content and not heading_stack:
                return
            heading_path = " > ".join(title for _, title in heading_stack) or "Introduction"
            refs = sorted(set(code_ref_pattern.findall(content)))
            sections.append({
                "id": f"{rel_path}::{heading_path}",
                "file": rel_path,
                "heading_path": heading_path,
                "content": content,
                "code_refs": refs,
            })

        for line in lines:
            match = heading_pattern.match(line)
            if match:
                flush_section()
                current_lines = []
                level = len(match.group(1))
                title = match.group(2).strip()
                # Pop headings that are at the same level or deeper
                while heading_stack and heading_stack[-1][0] >= level:
                    heading_stack.pop()
                heading_stack.append((level, title))
            else:
                current_lines.append(line)

        flush_section()

    return sections