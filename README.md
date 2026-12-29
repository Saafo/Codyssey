# Codyssey

Generate a self-contained annual Git code report across your GitHub and GitLab (including self-hosted) accounts using locally authenticated `gh` and `glab` CLIs.

No third-party servers. No external JS or CSS dependencies. Every chart runs offline inside a single HTML file, and temporary Git clones are deleted automatically when finished.

- **Demo report**: Open [examples/demo.html](examples/demo.html) locally (or via [HTMLPreview](https://htmlpreview.github.io/?https://github.com/Saafo/Codyssey/blob/main/examples/demo.html)) to preview a sample report built from synthetic data.

## Use with an AI Agent

Send this repository URL to your coding agent (Claude Code, Codex, Cursor, Antigravity, etc.) and ask it to generate your annual code report:

> Read `https://github.com/Saafo/Codyssey` and generate my annual code report.

The agent follows [SKILL.md](SKILL.md) / [AGENTS.md](AGENTS.md) and runs the bundled script against the locked HTML template so everyone gets the same visual style and statistical rules.

## Run Directly

Requirements: Python 3.9+, `git`, and at least one authenticated CLI (`gh auth login` and/or `glab auth login`). Both SSH and HTTPS Git protocols are detected automatically.

```bash
# 1. Verify local git / gh / glab readiness
python3 scripts/codyssey.py --check

# 2. Generate report (previous year in January, current year from Feb onward; auto-cleans temp cache)
python3 scripts/codyssey.py --output ./codyssey.html
```

Speed up fetching by reusing repositories you already have cloned locally (read-only; never modifies your working tree):

```bash
python3 scripts/codyssey.py 2025 --local-dir ~/Projects --output ./codyssey-2025.html
```

Common options:

| Flag | Description |
| --- | --- |
| `--check` | Verify `git`, `gh`, and `glab` auth status without fetching |
| `--output <path>` | Output HTML path (default: `./codyssey-<YEAR>.html`) |
| `--auto-local` | Auto-discover local repos from common code dirs & Claude Code / Codex / Antigravity / Cursor / VS Code workspace paths (read-only) |
| `--local-dir <dir>` | Reuse local Git objects under `<dir>` for GitHub/GitLab seeding (max depth 3, repeatable, read-only) |
| `--local-repo <path>` | Reuse a specific local Git repository for GitHub/GitLab seeding (repeatable, read-only) |
| `--include-local <path>` | Include a custom local Git repo or root directory (recursively scanned) directly in statistics, e.g. Gitee, Bitbucket, self-hosted Git, or local-only repos (repeatable, read-only) |
| `--cache-dir <dir>` | Persist bare repos and `<YEAR>.json` snapshot instead of using a temp dir |
| `--save-snapshot <path>` | Save a lightweight JSON snapshot for fast re-rendering via `--from-snapshot` |
| `--digest-out <path>` | Export a compact commit-title digest (~1–2k tokens) for optional AI year-end notes |
| `--notes-file <path>` | Embed optional bilingual year-end notes JSON into the report and share poster |
| `--offline` | Rebuild HTML from `<YEAR>.json` inside `--cache-dir` without network access |
| `--csv-dir <dir>` | Also export `commits.csv` and `languages.csv` |
| `--gitlab-host <host>` | Specify a GitLab hostname explicitly (auto-detected by default) |
| `--no-github` / `--no-gitlab` | Collect from one platform only |
| `--tz <tz>` | Timezone offset or IANA name (default: local system timezone) |
| `--email <addr>` | Match an extra Git author email (repeatable) |
| `--exclude <glob>` | Treat matching file paths as generated output (repeatable) |

## What's Inside the Report

- **Global Filters**: Expandable filter popover for platform, branch scope (default vs. other branches), file scope (code vs. all text), and searchable multi-select repositories
- **Bilingual & Theme-Aware**: Auto-detects browser language (ZH / EN) and system light/dark theme, both manually switchable
- **Charts**: 52-week contribution calendar (2D & 3D isometric log-scale view), monthly additions/deletions, cumulative net curve, Linguist language evolution & churn rate, interactive repository treemap, monthly repository stacked bars, commit size histogram, commit intent breakdown, peak day highlights, and daily latest-commit scatter plot (07:00 next-day cutoff)
- **Optional Year-End Summary**: Consent-first AI summary drafted from a compact commit-title digest (never reads source code), with switchable voices on the page and a shareable closing caption on the mobile poster
- **Mobile Share Card**: One-click offline vertical Retina PNG poster generated in-browser via Canvas, with toggles for platform filter, account handles, and closing note

## Methodology

- Matches commits by verified GitHub/GitLab account emails and global Git config
- Deduplicates across forks, mirrors, and rebases via commit SHA, tree snapshot, and `git patch-id --stable`
- Separates merge commits and co-authored commits from author line counts
- Excludes lockfiles, vendor/build artifacts, localization bundles, and docs from the default code scope
