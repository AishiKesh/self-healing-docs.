# Self-Healing Docs

A plug-and-play GitHub Action that automatically detects stale documentation on pull requests, verifies drift with an LLM, repairs outdated sections, and posts a summary comment or fix PR.

---

## How It Works

The pipeline runs in four modular phases inside a Dockerized GitHub Action:

1. **Mapping (Phase 1):** Scans source code chunks and documentation sections to build `.doc_sync/mapping.json` linking code to docs. *(Runs automatically on the first PR if `mapping.json` doesn't exist yet.)*
2. **Detection (Phase 2):** Parses the PR's `git diff` against the base branch, filters out comments/whitespace/tests, maps changes to linked docs, and asks Groq (`openai/gpt-oss-120b`) to verify staleness in strict JSON.
3. **Repair (Phase 3):** Generates targeted updates for stale documentation sections saved in `.doc_sync/staleness_report.json`.
4. **PR & Summary (Phase 4):** Auto-fixes high-confidence drift (or flags it for human review) and posts a clean results comment directly on the pull request.

---

## Quick Start

Add Self-Healing Docs to **any** repository in two steps:

### 1. Add your Groq API key
Go to **Settings → Secrets and variables → Actions → New repository secret** and add:
- **Name:** `GROQ_API_KEY`
- **Value:** Your Groq API key

### 2. Add the workflow file
Create `.github/workflows/self-healing-docs.yml` in your repository:

```yaml
name: Self-Healing Docs

on:
  pull_request:
    types: [opened, synchronize, reopened]

permissions:
  contents: write
  pull-requests: write

jobs:
  heal-docs:
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - name: Run Self-Healing Docs Action
        uses: AishiKesh/self-healing-docs.@main
        env:
          PR_NUMBER: ${{ github.event.pull_request.number }}
          BASE_BRANCH: ${{ github.event.pull_request.base.ref }}
        with:
          groq_api_key: ${{ secrets.GROQ_API_KEY }}
          github_token: ${{ secrets.GITHUB_TOKEN }}
