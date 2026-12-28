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
1. Read ONLY `"$WORK_TMP/digest.json"` (never read raw diffs, source files, or full commit logs). Draft the summary yourself with your main model (do not delegate to a lightweight/mini model, and do not flatten the prose into terse changelog bullets).
2. Before writing, synthesize the **year-long macro arc** from `digest.json` (`monthly_commits`, `half_year_commits`, `platform_mix`, `quarters`, `top_repos` spans/themes, and `late_night_summary`): how the pace shifted across the year, what broader kinds of systems or personal tools the developer built, whether there were late-night stretches or weekend side projects, and what lingers emotionally about their year.
3. Write `"$WORK_TMP/notes.json"` with this exact structure (exactly 4 `cards` + 1 standalone `poster`):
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
   **Writing rules (follow strictly so quality stays consistent across models):**
   - **Whole-year macro arc, NEVER isolated micro-commits:** Every single one of the 4 `cards` MUST tell the **full-year arc** (early-year rhythm → mid/late-year shift or sprint → human texture like late nights or side tinkering if present in `digest.json` → warm closing landing). **Never** dedicate a card to commenting on 1–2 specific commits, buttons, UI widgets, or bugfixes.
   - **4 distinct voices retelling the SAME whole year** (all addressed warmly to the developer, `"你"` / `"you"`):
     1. **Grounded close friend / teammate**: conversational, understated warmth, noticing pace and quiet care.
     2. **Seasonal reflective prose**: gentle sense of seasons and shifting tempo, calm and vivid without melodrama.
     3. **Empathy for quiet persistence**: noticing the unseen patience—late-night focus, polishing details nobody rushed them on, caring about the craft.
     4. **Lighthearted developer humor**: affectionate contrast in rhythm (e.g., unhurried early months vs sprint mode, or still squeezing in side toys), playful never sarcastic.
   - **Standalone `poster` closing reflection (NOT copied or stitched from `cards`):**
     - Write `poster` fresh as a cohesive postcard-style sign-off capturing the **overall rhythm and spirit of the year**.
     - Use a **neutral / subject-free POV** (never address `"你"` / `"you"`) so it reads naturally when shared publicly on social media.
     - **Never** list specific UI features/buttons, and **never** reuse or splice sentences from `cards`.
   - **Length budgets (critical—too short turns dry, too long overflows):**
     - Each `cards` entry: **3–4 flowing sentences**, **~130–180 Chinese characters** / **~65–95 English words**.
     - `poster`: **2–3 short sentences**, **~65–95 Chinese characters** / **~30–50 English words** (fits cleanly in 3–4 lines on the 360px share card).
   - **Idiom, formatting & privacy:**
     - Craft both `zh` and `en` naturally in each language (never leave one blank or translate stiffly).
     - Plain prose only: zero titles/labels (`【暖心版】`, `Style 1:`), numbering, wrapping quotation marks, Markdown, or emoji.
     - Ground strictly in `digest.json` (never invent projects, late nights, or side tools not supported by the digest).
     - **Zero raw numbers and zero English repository slugs/internal codenames**—translate project themes into plain human craft (e.g. "everyday command-line tools", "mobile client", "backend infrastructure") so screenshots read smoothly and never leak internal names.
     - Avoid AI clichés ("不仅是…更是…", "见证了你的成长", "砥砺前行", "delve", "testament", hollow hype, or em-dash overuse).

   **Style anchor (synthetic example—use for tone, scale, and rhythm only; never copy its facts):**
   - *BAD card (too narrow, reads like a single-commit review)*:
     > "你给报表导出加了个取消按钮，紧挨着进度条，手滑点错的时候刚好来得及停住。"
   - *GOOD card (whole-year arc, warm human rhythm, ~160 chars)*:
     > ZH: "上半年你的节奏不紧不慢，大多时候在打磨几款顺手的命令行小工具，像是把日常工作台一点点收拾妥帖。入秋之后重心明显沉了下来，整个人扑进分布式存储和部署流水线里，有好几周几乎连轴转，深夜也亮过不少次灯。难得的是，即便在最忙的年底，周末的记录里还是能看到你抽空写完的几个小想法。辛苦了一整年，那些没人催却反复打磨过的细节，代码都替你留着。"
     > EN: "The first half of the year moved at an unhurried clip, mostly spent refining a handful of everyday command-line tools until your workflow felt just right. After autumn, the weight shifted toward heavier storage engines and deployment plumbing, turning several stretches into late-night sprints. Even in the busiest winter weeks, weekend commits still caught you carving out room for small side ideas of your own. Every quiet detail you cared enough to polish is still sitting right there in the history."
   - *BAD poster (feature checklist stitched from commits)*:
     > "春天给工具加了导出功能。到了冬天，给部署加了重试，也给清理加了停止按钮。"
   - *GOOD poster (standalone, neutral POV, ~80 chars)*:
     > ZH: "上半年慢悠悠打磨趁手的工具，下半年把更重的系统一砖一瓦搭起来。最忙的冬天熬过几次深夜，也没丢掉顺手实现小点子的兴致。这一年，没敷衍手上的代码，也照顾好了好奇心。"
     > EN: "Spring went into crafting handy everyday tools; the second half went into building heavier systems brick by brick. Through the busiest winter nights, a few small side ideas still found their way into code. A year of steady craft without losing curiosity."

4. Re-render instantaneously without network access, then delete temporary working files:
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
