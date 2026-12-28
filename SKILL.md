---
name: codyssey
description: Generate a self-contained bilingual (ZH/EN) annual Git code statistics HTML report from locally authenticated `gh` (GitHub) and `glab` (GitLab) accounts, with zero third-party uploads and automatic temporary-cache cleanup.
---

# Codyssey

Generate a consistent, offline single-file HTML annual code report using the user's locally authenticated `gh` and/or `glab` accounts.

## Core Rules

1. **Use the bundled script and locked template.** Always run `scripts/codyssey.py` against `templates/report.html`. Never hand-write custom HTML or redesign the report unless the user explicitly asks to customize the template.
2. **Read-only remote access, zero leftover cache.** By default, the script fetches bare Git history into an OS temporary directory and deletes it automatically on exit. Never modify the user's working repositories or push anything.
3. **Consent before local repository discovery.** Never scan directories outside the current workspace or inspect other agents' workspace lists without asking the user first.
4. **Never write personal reports into this skill repository.** Save output HTML to the user's current working directory (or a path they specify).

## Step-by-Step Workflow

### 1. Locate or fetch this skill
If you were only given the GitHub repository URL and do not have a local checkout yet:

```bash
git clone --depth 1 https://github.com/Saafo/Codyssey /tmp/codyssey-skill
```

Use `/tmp/codyssey-skill/scripts/codyssey.py` below (or `./scripts/codyssey.py` if already inside the repo).

### 2. Preflight check (`git`, `gh`, `glab`)
Run a fast, read-only auth check before fetching anything:

```bash
python3 scripts/codyssey.py --check
```

Handle the JSON output as follows:
- **`ready: false`** (neither `gh` nor `glab` is authenticated): explain which CLI is missing or logged out, and guide the user to run `gh auth login` and/or `glab auth login`.
- **Only one platform is authenticated** (e.g., `github` is ready and `gitlab` is empty, or vice versa): let the user know which platform is detected and ask whether to **proceed with just that platform** (skipping the other) or pause to configure the second one first. Single-platform runs are fully supported—users do not need both `gh` and `glab`.
- **Both platforms are authenticated**: proceed directly to Step 3.

### 3. Ask how to source local Git repositories
Before fetching, briefly explain **why** local Git clones are needed and reassure the user on privacy: GitHub and GitLab cloud APIs cannot accurately compute per-author line counts by language, exclude generated/lock/localization files, or deduplicate mirrors and rebases via `git patch-id`, so Codyssey performs read-only local `git` diff analysis (using an auto-cleaned temporary directory by default). Emphasize that repositories are fetched **strictly for local statistics and nothing is ever uploaded**.

Then present the user with these three options **in this exact order**, marking option 1 as recommended:
1. **(Recommended) Let the agent find existing local repos** (e.g., from known workspaces or local agent workspace configs) and pass them via `--local-dir` / `--local-repo` to reuse Git objects and save bandwidth and time.
2. **Provide one or more root code directories** (e.g., `~/Projects`, `~/Work`) for `--local-dir` (repeatable, read-only, max depth 3).
3. **Do not provide any local directory** — fetch everything directly into an auto-cleaned temporary directory (zero disk leftovers on exit).

Keep this exact 1 → 2 → 3 ordering when prompting the user. Only scan outside the current workspace if the user explicitly picks option 1 or provides paths in option 2.

### 4. Generate the report
Infer the target year from the user's request (omit `YEAR` to default to the current calendar year):

```bash
python3 scripts/codyssey.py [YEAR] --output ./codyssey-[YEAR].html
```

Useful flags:
- `--local-dir <dir>` / `--local-repo <path>` — reuse existing local Git objects before fetching remote delta (repeatable, read-only).
- `--cache-dir <dir>` — persist bare repos and `<YEAR>.json` snapshot instead of using an auto-cleaned temp directory (enables fast `--offline` rebuilds).
- `--csv-dir <dir>` — also export `commits.csv` and `languages.csv`.
- `--no-github` / `--no-gitlab` — restrict to a single platform.
- `--gitlab-host <host>` — specify a self-hosted GitLab hostname if not auto-detected.
- `--tz <tz>` — override local system timezone (e.g. `+08:00`, `UTC`, `America/Los_Angeles`).
- `--email <addr>` — match an additional Git author email (repeatable).
- `--exclude <glob>` — treat extra file globs as generated output (repeatable).

### 5. Report the result
The script prints a final `SUMMARY_JSON={...}` line. Use it to reply concisely with:
- The clickable path to the generated HTML file
- Headline numbers (lines added/deleted, commits, active days, repos, top languages)
- Any incomplete repositories listed in `issues`, if non-empty
