---
name: codyssey
description: Generate a self-contained bilingual (ZH/EN) annual Git code statistics HTML report from locally authenticated `gh` (GitHub) and `glab` (GitLab) accounts, with zero third-party uploads, automatic temporary-cache cleanup, and optional AI year-end notes.
---

# Codyssey

Generate a consistent, offline single-file HTML annual code report using the user's locally authenticated `gh` and/or `glab` accounts.

## Core Rules

1. **Use the bundled script and locked template.** Always run `scripts/codyssey.py` against `templates/report.html`. Never hand-write custom HTML or redesign the report unless the user explicitly asks to customize the template.
2. **Read-only remote access, zero leftover cache.** By default, the script fetches bare Git history into an OS temporary directory and deletes it automatically on exit. Never modify the user's working repositories or push anything.
3. **Blocking consent before scanning or fetching.** Always stop and wait for the user's explicit answer in Step 3 before scanning directories outside the current workspace or running `scripts/codyssey.py`. Never assume a default choice or start fetching while asking.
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

### 3. Ask how to source local Git repositories & optional year-end summary (blocking)
**This step is strictly blocking:** stop and wait for the user's reply before scanning any directories outside the current workspace or running `scripts/codyssey.py`. Never default to one option or start fetching in parallel.

Include the privacy explanation **directly in the visible question text shown to the user** (never leave it only in internal thinking/reasoning, and include it in the question prompt itself even when using a structured choice tool): explain that cloud APIs cannot accurately count per-author lines by language or deduplicate identical changes, so Codyssey performs read-only local Git analysis, never uploads code or reports, and automatically cleans up temporary clones when finished.

Then present the user with these three options **in this exact order**, marking option 1 as recommended:
1. **(Recommended) Let the agent find existing local repos** (e.g., from known workspaces or local agent workspace configs) and pass them via `--local-dir` / `--local-repo` to reuse Git objects and save bandwidth and time.
2. **Provide one or more root code directories** (e.g., `~/Projects`, `~/Work`) for `--local-dir` (repeatable, read-only, max depth 3).
3. **Do not provide any local directory** — fetch everything directly into an auto-cleaned temporary directory (zero disk leftovers on exit).

Keep this exact 1 → 2 → 3 ordering when prompting the user. Only scan outside the current workspace if the user explicitly picks option 1 or provides paths in option 2.

In the same blocking turn (or right after generation), ask simply whether the user wants a short AI-written **year-end summary** (in Chinese, call it `年度小结`—never `寄语`) added to the report, noting briefly in the visible question that it only reads commit titles and never reads source code. Keep the option labels minimal (e.g. `好的` / `不用` in Chinese, or `Yes` / `No` in English)—**do not** expose internal implementation details such as "4 variations", "bilingual", "poster caption", or token counts in the prompt or choices.

### 4. Generate the report
Infer the target year from the user's request (omit `YEAR` to default to the current calendar year):

```bash
python3 scripts/codyssey.py [YEAR] --output ./codyssey-[YEAR].html
```

If the user opted in to year-end notes, also pass `--save-snapshot /tmp/codyssey-snap.json --digest-out /tmp/codyssey-digest.json` on this first run so you do not fetch twice.

Useful flags:
- `--local-dir <dir>` / `--local-repo <path>` — reuse existing local Git objects before fetching remote delta (repeatable, read-only).
- `--cache-dir <dir>` — persist bare repos and `<YEAR>.json` snapshot instead of using an auto-cleaned temp directory (enables fast `--offline` rebuilds).
- `--save-snapshot <path>` — save a lightweight JSON snapshot for fast re-rendering via `--from-snapshot`.
- `--digest-out <path>` — write a compact commit-title digest (~1–2k tokens) for drafting optional year-end notes.
- `--notes-file <path>` — embed bilingual year-end notes JSON into the rendered report.
- `--csv-dir <dir>` — also export `commits.csv` and `languages.csv`.
- `--no-github` / `--no-gitlab` — restrict to a single platform.
- `--gitlab-host <host>` — specify a self-hosted GitLab hostname if not auto-detected.
- `--tz <tz>` — override local system timezone (e.g. `+08:00`, `UTC`, `America/Los_Angeles`).
- `--email <addr>` — match an additional Git author email (repeatable).
- `--exclude <glob>` — treat extra file globs as generated output (repeatable).

### 5. Optional: Write personal year-end summary (only with explicit user consent)
If the user opted in:
1. Read ONLY `/tmp/codyssey-digest.json` (never read raw diffs or full commit logs).
2. Write `/tmp/codyssey-notes.json` with this exact structure:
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
   **Writing guidelines (important for natural, non-AI prose):**
   - `cards`: 4 distinct emotional voices (3–4 sentences each) addressed warmly to the developer—(1) grounded friend/teammate note, (2) seasonal reflective prose, (3) late-night empathy, (4) lighthearted developer humor. The UI shows only the text with a minimal cycle button (no tone titles).
   - `poster`: 2–3 ultra-short poetic sentences written in a **public-shareable caption tone** (subject-free / neutral POV rather than addressing "you", so it reads naturally when the user shares the poster on social media).
   - **Avoid raw numbers and English repository slugs.** The page already displays all stats and repo names; translate what the developer built into plain human language (which also prevents leaking internal project names in screenshots).
   - Avoid AI clichés, hollow praise, motivational slogans, and em-dash overuse.
3. Re-render instantaneously without network access, then delete temporary JSON files:
   ```bash
   python3 scripts/codyssey.py [YEAR] --from-snapshot /tmp/codyssey-snap.json --notes-file /tmp/codyssey-notes.json --output ./codyssey-[YEAR].html
   rm -f /tmp/codyssey-snap.json /tmp/codyssey-digest.json /tmp/codyssey-notes.json
   ```

### 6. Report the result
The script prints a final `SUMMARY_JSON={...}` line. Use it to reply concisely with:
- The clickable path to the generated HTML file
- Headline numbers (lines added/deleted, commits, active days, repos, top languages)
- Any incomplete repositories listed in `issues`, if non-empty
