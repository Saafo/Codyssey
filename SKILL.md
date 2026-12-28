---
name: codyssey
description: Generate a self-contained bilingual (ZH/EN) annual Git code statistics HTML report from locally authenticated `gh` (GitHub) and `glab` (GitLab) accounts, with zero third-party uploads, automatic temporary-cache cleanup, and optional AI year-end summary.
---

# Codyssey

Generate a consistent, offline single-file HTML annual code report using the user's locally authenticated `gh` and/or `glab` accounts.

## Core Rules

1. **Use the bundled script and locked template.** Always run `scripts/codyssey.py` against `templates/report.html`. Give multi-repo runs generous command timeouts (at least 5–10 minutes) and watch progress logs—never abort early, rewrite the collector, or hand-write custom HTML unless the user explicitly asks to customize the template.
2. **Read-only remote access, zero leftover cache.** By default, the script fetches bare Git history into an OS temporary directory and deletes it automatically on exit. Clean up any temporary skill clone or snapshot/digest temp directory you create. Never modify the user's working repositories or push anything.
3. **Blocking consent before scanning or fetching.** Always stop and wait for the user's explicit answer in Step 3 before scanning directories outside the current workspace or running `scripts/codyssey.py`. Never assume a default choice or start fetching while asking.
4. **Safe output path.** Never write personal reports into this skill repository. If the user's current working directory is not a Git repository, write `./codyssey-<YEAR>.html` directly. If it is inside a Git repository and the user did not specify an output path, ask in Step 3 whether to save to `~/Downloads/codyssey-<YEAR>.html` or `~/Documents/codyssey-<YEAR>.html`.

## Step-by-Step Workflow

### 1. Locate or fetch this skill
If you were only given the GitHub repository URL and do not have a local checkout yet, clone into a fresh temporary directory (so repeat runs never collide or reuse a stale template):

```bash
SKILL_DIR=$(mktemp -d -t codyssey-skill)
git clone --depth 1 https://github.com/Saafo/Codyssey "$SKILL_DIR"
```

Use `"$SKILL_DIR/scripts/codyssey.py"` below (or `./scripts/codyssey.py` if already inside a local checkout), and remove `"$SKILL_DIR"` in Step 6 if you cloned it here.

### 2. Preflight check (`git`, `gh`, `glab`)
Run a fast, read-only auth check before fetching anything:

```bash
python3 scripts/codyssey.py --check
```

Also quietly check whether the current working directory is inside a Git work tree (`git rev-parse --is-inside-work-tree 2>/dev/null`) so you know whether to ask for an output folder in Step 3.

Handle the `--check` JSON output as follows:
- **`ready: false`** (neither `gh` nor `glab` is usable): stop immediately, report any `errors` or missing/logged-out CLIs, and guide the user to run `gh auth login` and/or `glab auth login`.
- **Only one platform is ready** (the other is unauthenticated or failed in `errors`): do **not** burn a separate turn—combine the single-platform confirmation ("proceed with just `<platform>` or pause to configure the other?") into the **same blocking Step 3 turn**. Single-platform runs are fully supported.
- **Both platforms are ready**: proceed directly to Step 3.

### 3. Confirm repo source, optional year-end summary & output path (blocking)
**This step is strictly blocking:** stop and wait for the user's reply before scanning any directories outside the current workspace or running `scripts/codyssey.py`. Never default to one option or start fetching in parallel.

Include the explanation **directly in the visible question text shown to the user** (never leave it only in internal thinking/reasoning, and include it in the question prompt itself even when using a structured choice tool):
- Cloud APIs cannot accurately count per-author lines by language or deduplicate identical changes, so Codyssey performs read-only local Git analysis, never uploads code or reports, and automatically cleans up temporary clones when finished.
- **Without reusing existing local repositories, cloning large or frequently used repos from scratch can take noticeably longer and consume substantial temporary disk space.**

Then present the user with these three options **in this exact order**, marking option 1 as recommended:
1. **(Recommended) Let Codyssey automatically find existing local repos** (`--auto-local`) to reuse Git objects and save time and temporary disk space.
   - When the user picks option 1, simply pass `--auto-local` to `scripts/codyssey.py`—do **not** manually `find ~` or read `~/.claude.json`, `~/.codex/config.toml`, or editor configs into your context. The script itself safely extracts only directory paths locally from Claude Code, Codex, Antigravity, Cursor, VS Code, Windsurf, and common code roots (`~/Documents`, `~/Projects`, `~/Code`, `~/Workspace`, `~/Developer`, `~/src`, `~/git`, `~/repos`), max depth 3, skipping `~/Desktop`, `~/Downloads`, and OS privacy folders.
2. **Provide one or more root code directories** (e.g., `~/Projects`, `~/Work`) for `--local-dir` (repeatable, read-only, max depth 3).
3. **Do not provide any local directory** — fetch everything directly into an auto-cleaned temporary directory (zero disk leftovers on exit).

Keep this exact 1 → 2 → 3 ordering when prompting the user. Only scan outside the current workspace if the user explicitly picks option 1 or provides paths in option 2.

In the **same blocking turn**, also ask:
- **Optional year-end summary**: ask simply in the visible question whether the user wants a short AI-written **year-end summary** (in Chinese, call it `年度小结`—never `寄语`) added to the report, noting briefly that it only reads commit titles and never reads source code. Keep the option labels minimal (e.g. `好的` / `不用` in Chinese, or `Yes` / `No` in English)—**do not** expose internal implementation details such as "4 variations", "bilingual", "poster caption", or token counts in the prompt or choices.
- **If only one platform was ready in Step 2**: confirm in the same turn whether to run for that platform alone or pause to configure the other.
- **If the current working directory is a Git repo** (and the user did not specify `--output`): ask whether to save `codyssey-<YEAR>.html` to `~/Downloads` or `~/Documents` so you do not dirty their working tree.

### 4. Generate the report
**Target year default (no need to ask the user):**
- If the user specified a year, pass that `YEAR`.
- If omitted, omit `YEAR` so `scripts/codyssey.py` automatically selects the **previous calendar year in January** (`month == 1`) and the **current calendar year from February onward** (`month >= 2`).

```bash
python3 scripts/codyssey.py [YEAR] --output <OUTPUT_PATH>
```

Allow a generous command timeout (at least 5–10 minutes) for accounts with many or large repositories; monitor progress lines and do not kill the process early.

If the user opted in to the year-end summary, create a private temp directory (`WORK_TMP=$(mktemp -d -t codyssey-work)`) and pass `--save-snapshot "$WORK_TMP/snap.json" --digest-out "$WORK_TMP/digest.json"` on this first run so you do not fetch twice.

Useful flags:
- `--auto-local` — auto-discover existing local repos from common code dirs and Claude Code / Codex / Antigravity / Cursor / VS Code workspace metadata (read-only, only use after user picks Option 1).
- `--local-dir <dir>` / `--local-repo <path>` — reuse existing local Git objects before fetching remote delta (repeatable, read-only).
- `--cache-dir <dir>` — persist bare repos and `<YEAR>.json` snapshot instead of using an auto-cleaned temp directory (enables fast `--offline` rebuilds).
- `--save-snapshot <path>` — save a lightweight JSON snapshot for fast re-rendering via `--from-snapshot`.
- `--digest-out <path>` — write a compact commit-title digest (~1–2k tokens) for drafting the optional year-end summary.
- `--notes-file <path>` — embed bilingual year-end summary JSON into the rendered report.
- `--csv-dir <dir>` — also export `commits.csv` and `languages.csv`.
- `--no-github` / `--no-gitlab` — restrict to a single platform.
- `--gitlab-host <host>` — specify a self-hosted GitLab hostname if not auto-detected.
- `--tz <tz>` — override local system timezone (e.g. `+08:00`, `UTC`, `America/Los_Angeles`).
- `--email <addr>` — match an additional Git author email (repeatable).
- `--exclude <glob>` — treat extra file globs as generated output (repeatable).

### 5. Optional: Write personal year-end summary (only with explicit user consent)
If the user opted in:
1. Read ONLY `"$WORK_TMP/digest.json"` (never read raw diffs, source files, or full commit logs).
2. Write `"$WORK_TMP/notes.json"` with this exact structure (exactly 4 `cards` + 1 `poster`):
   ```json
   {
     "cards": [
       {"zh": "...", "en": "..."},
       {"zh": "...", "en": "..."},
       {"zh": "...", "en": "..."},
       {"zh": "...", "en": "..."}
     ],
     "poster": {"zh": "...", "en": "..."}
   }
   ```
   **Writing guidelines (follow strictly for clean, natural prose):**
   - **Both `zh` and `en` are required** for every item, written idiomatically in each language (never leave one blank or produce stiff literal translation).
   - **`cards` (4 distinct voices, 3–4 short sentences each, ~60–110 Chinese chars / ~40–70 English words)** addressed warmly to the developer: (1) grounded friend/teammate note, (2) seasonal reflective prose, (3) late-night empathy, (4) lighthearted developer humor.
   - **`poster` (strictly 2 short sentences, ~30–55 Chinese chars / ~18–35 English words)** so it fits cleanly in 2–3 lines on the 360px mobile share card, written in a **public-shareable neutral / subject-free POV** (not addressing "you") so it reads naturally on social media.
   - **Plain prose only**: never include tone titles/labels (`【暖心版】`, `Style 1:`), numbering, wrapping quotation marks, Markdown syntax, or emoji inside the strings.
   - **Grounded & private**: base strictly on facts in `digest.json` (never invent projects or languages), and **avoid raw numbers and English repository slugs**—translate what the developer built into plain human language so screenshots stay readable and never leak internal project names.
   - Avoid AI clichés, hollow praise, motivational slogans, and em-dash overuse.
3. Re-render instantaneously without network access, then delete temporary working files:
   ```bash
   python3 scripts/codyssey.py [YEAR] --from-snapshot "$WORK_TMP/snap.json" --notes-file "$WORK_TMP/notes.json" --output <OUTPUT_PATH>
   rm -rf "$WORK_TMP"
   ```

### 6. Report the result
If you cloned the skill into `"$SKILL_DIR"` in Step 1, remove it now (`rm -rf "$SKILL_DIR"`).

**Do not auto-open the browser** (`open` / `xdg-open`) unless the user explicitly asks. Using the script's final `SUMMARY_JSON={...}` line, reply concisely with:
- A **prominent clickable link** to the generated HTML file right at the top (e.g. `[codyssey-2026.html](file:///abs/path/to/codyssey-2026.html)`)
- Key headline numbers (lines added/deleted, commits, active days, repos, top languages)
- **Repository sourcing & cleanup summary**: list which repositories reused local copies (`reused_local_repos`), state that the remaining repositories (`temp_cloned_repos` count/names) were fetched into a temporary directory, and explicitly confirm that all temporary directories have been cleaned up (`temp_dir_cleaned: true`, plus any temporary skill/notes directories you removed)
- Any incomplete repositories listed in `issues`, if non-empty
