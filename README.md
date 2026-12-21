# Self-Healing Technical Documentation

An automated GitHub Action that detects outdated documentation and opens a PR with fixes.

## Codebase Parsing
The `parse_python_codebase` function walks through Python files and extracts functions and classes as semantic chunks.

## Documentation Parsing
The `parse_markdown_docs` function splits Markdown files by heading and collects backticked code references.

## Mapping & Link Graph
`build_code_to_docs_map` connects code chunks to documentation sections using `cosine_similarity` and exact name matching, then saves the graph to `.doc_sync/mapping.json`.