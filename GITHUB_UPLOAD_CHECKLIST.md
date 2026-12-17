# GitHub Upload Checklist

The repository has already been cleaned so that source history is preserved without committing local runtime clutter or research data.

## Recommended two-commit history

If this is a new GitHub repository and there is no existing Git history, use two commits so the development transition remains visible.

### Commit 1 — preserve the pre-UI-redesign baseline

```bash
git init
git add .gitignore .gitattributes requirements.txt archive/
git commit -m "archive: preserve pre-UI redesign CIRCUL extraction milestones"
```

This commit records the selected v7-v11 monolithic milestones and the complete modular v11 snapshot from before the CIRCUL UI redesign.

### Commit 2 — add the current Metrics-based implementation

```bash
git add README.md CHANGELOG.md GITHUB_UPLOAD_CHECKLIST.md main.py circul/ tests/ tools/ docs/
git commit -m "feat: migrate CIRCUL extraction to redesigned Metrics UI"
```

This commit makes the December 2026 Metrics-based production workflow the current repository root while keeping the older implementation in `archive/`.

## Before pushing

Run:

```bash
git status --short
git status --ignored --short
```

Confirm that none of the following are staged:

- `.venv/`
- `__pycache__/`
- `.idea/`
- `__MACOSX/`
- `.DS_Store`
- generated `.xlsx` research-data files
- debug screenshots / Android XML dumps
- UI inspection bundles
- generated test-result JSON files
- nested zip backups
- credentials or `.env` files

Then push using your normal GitHub remote workflow.

## Important data rule

Do not override `.gitignore` to add generated participant workbooks, screenshots, XML dumps, or other participant-level research artifacts to a public GitHub repository.
