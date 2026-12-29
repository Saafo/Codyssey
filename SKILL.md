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
- **`git: false`**: stop immediately and ask the user to install Git first.
- **`ready: false`** (neither `gh` nor `glab` is authenticated, while `git: true`): do **not** hit a dead end—report any `errors` or logged-out CLIs, and let the user choose in a blocking turn between (1) pausing to run `gh auth login` / `glab auth login`, or (2) proceeding directly with custom local Git repositories / root code directories via `--include-local <path>` (including the current-model confirmation and optional year-end summary question).
- **One or both platforms are ready**: proceed directly to the single blocking Step 3 turn (never burn a separate extra turn for single-platform confirmation).

### 3. Confirm scope, current model, repo reuse, year-end summary & output path (blocking)
**This step is strictly blocking:** stop and wait for the user's reply before scanning any directories outside the current workspace or running `scripts/codyssey.py`. Never default to one option or start fetching in parallel.

Combine all confirmations into **one single blocking turn**, putting every explanation **directly in the visible question text shown to the user** (never leave explanations only in internal thinking/reasoning, and include them in the question prompt itself even when using a structured choice tool):

1. **Question 1 — Summary scope & current-model pre-check (first question, master gate):**
   - In the visible question body, list the authenticated account(s) found by `--check` (e.g., `GitHub (@xxx)`, `GitLab (@yyy)`) and explicitly note: **Codyssey performs strictly read-only analysis (never modifies or pushes code), while repository names, summary logs, and (if enabled) commit titles will enter the current model's context; source code and the final HTML report are never uploaded.**
   - Present 3 choices:
     1. **(Recommended) Default scope**: confirm using the current model to analyze all authenticated platforms (if only one platform is ready, name it explicitly, e.g., `GitHub only` or `GitLab only`).
     2. **Custom scope**: select/exclude GitHub or GitLab (e.g., skip internal GitLab) and/or include additional local Git repos or root code directories from other Git hosts (Gitee, Bitbucket, Gerrit, self-hosted Git, or local-only repos).
     3. **Pause / do not run**: stop so the user can switch models or configure accounts first.

2. **Question 2 — Local repository reuse (for GitHub/GitLab remote fetching):**
   - In the visible question body, state both points:
     - Cloud APIs cannot accurately count per-author lines by language or deduplicate identical changes, so Codyssey performs read-only local Git analysis and automatically cleans up temporary clones on exit.
     - **Without reusing existing local repositories, cloning large or frequently used repos from scratch can take noticeably longer and consume substantial temporary disk space.**
   - Present 3 choices **in this exact 1 → 2 → 3 order**, marking option 1 as recommended:
     1. **(Recommended) Let Codyssey automatically find existing local repos** (`--auto-local`) to reuse Git objects and save time and temporary disk space.
        - When the user picks option 1, simply pass `--auto-local` to `scripts/codyssey.py`—do **not** manually `find ~` or read `~/.claude.json`, `~/.codex/config.toml`, or editor configs into your context. The script itself safely extracts only directory paths locally from Claude Code, Codex, Antigravity, Cursor, VS Code, Windsurf, and common code roots (`~/Documents`, `~/Projects`, `~/Code`, `~/Workspace`, `~/Developer`, `~/src`, `~/git`, `~/repos`), max depth 3, skipping `~/Desktop`, `~/Downloads`, and OS privacy folders.
     2. **Provide one or more root code directories** (e.g., `~/Projects`, `~/Work`) for `--local-dir` (repeatable, read-only, max depth 3).
     3. **Do not provide any local directory** — fetch everything directly into an auto-cleaned temporary directory (zero disk leftovers on exit).

3. **Question 3 — Optional year-end summary:**
   - Ask simply in the visible question whether the user wants a short AI-written **year-end summary** (in Chinese, call it `年度小结`—never `寄语`) added to the report, noting briefly that it only reads commit titles and never reads source code. Keep the option labels minimal (e.g. `好的` / `不用` in Chinese, or `Yes` / `No` in English)—**do not** expose internal implementation details such as "4 variations", "bilingual", "poster caption", or token counts in the prompt or choices.

4. **Conditional Question 4 — Output folder** (*only if CWD is inside a Git repo and no `--output` was specified*; non-Git CWD writes `./codyssey-<YEAR>.html` directly without asking):
   - Ask whether to save `codyssey-<YEAR>.html` to `~/Downloads` *(Recommended)* or `~/Documents` so you do not dirty their working tree.

**Brief follow-up (only when needed):**
- If the user chose **Pause / do not run** in Question 1, stop immediately without scanning or fetching.
- If the user chose **Custom scope** in Question 1 and/or **Provide root code directories** in Question 2, ask one brief follow-up for the specific exclusions (`--no-github` / `--no-gitlab`) and/or local paths (`--include-local <path>` accepts either an individual Git repo or a root code directory scanned recursively up to depth 4; `--local-dir <dir>` seeds GH/GL repos).
- Only scan outside the current workspace if the user explicitly picked `--auto-local` or supplied paths.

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
- `--local-dir <dir>` / `--local-repo <path>` — reuse existing local Git objects before fetching GitHub/GitLab remote delta (repeatable, read-only).
- `--include-local <path>` — include a custom local Git repo or root code directory (recursively scanned up to depth 4) directly in the report alongside or instead of GitHub/GitLab, e.g. Gitee, Bitbucket, self-hosted Git, or local-only repos (repeatable, read-only).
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
   **Writing rules (follow strictly so quality stays consistent and the 4 voices feel genuinely distinct):**
   - **Whole-year macro perspective, NEVER isolated micro-commits:** Every card must reflect the **overall year** (pace, themes, persistence, curiosity)—never dedicate a card to commenting on 1–2 specific commits, buttons, or bugfixes.
   - **4 genuinely distinct structures & voices (CRITICAL—do NOT clone the same chronological skeleton 4 times!):** All 4 address the developer warmly (`"你"` / `"you"`), but each MUST use a **different opening angle, narrative structure, and diction** so clicking `↻` feels fresh rather than like 4 rewrites of the same paragraph:
     1. **Grounded friend / teammate (conversational, work-vs-play angle)**: talks like a real teammate chatting over coffee; relaxed spoken phrasing, focusing on how the developer balanced serious engineering with tinkering for fun—not a season-by-season timeline.
     2. **Seasonal reflective prose (the ONLY card using seasonal imagery)**: uses changing seasons (spring/summer/autumn/winter) and quiet atmosphere to trace how the year's tempo shifted. **Do NOT reuse the `年初 → 春天 → 夏末 → 入冬` timeline in Cards 1, 3, or 4.**
     3. **Empathy for quiet persistence (emotion-first, non-chronological)**: opens directly with the emotional impression left by the year's history—noticing late-night stretches, quiet stubbornness, and caring about polish nobody rushed them on; ends with genuine care ("close the laptop earlier next year").
     4. **Lighthearted developer humor (punchy contrast & playful banter)**: opens with a witty contrast or dev metaphor (e.g., chill mode suddenly hitting turbo, multitasking across stacks, still shipping weekend side apps while swamped), brisk sentence rhythm and an affectionate closing joke.
   - **Anti-repetition across the 4 cards:** Never start 2 cards with the same time marker (`年初` / `上半年` / `春天`), never repeat the exact same project-by-project checklist across all 4 cards, and vary sentence cadence (warm spoken, lyrical, reflective, punchy).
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

   **Style anchors (synthetic fictional examples—use for tone, contrast, and rhythm only; never copy their facts):**
   - *BAD (single-commit review, or 4 cards all repeating `春天…夏末…入冬…`)*:
     > "你给报表导出加了个取消按钮，紧挨着进度条，手滑点错的时候刚好来得及停住。"
   - *GOOD Card 2 (seasonal prose—ONLY Card 2 uses seasons)*:
     > ZH: "春天的时候代码写得还挺松弛，像是在给日常工作台慢慢添置趁手的小工具，不赶进度，只图顺手。入秋以后风向一转，重活全压到了存储引擎和部署流水线上，好几个夜晚写到窗外彻底安静才合上电脑。可即便在最紧绷的冬天，周末还是能看见你顺手把冒出来的念头做成了能跑的程序。能扛住硬仗，也没丢掉折腾的兴致，这一年挺难得。"
     > EN: "Spring moved gently, like arranging handmade utilities around your desk just to make daily work smoother. Once autumn arrived, the current deepened into storage engines and deployment pipelines, keeping the screen glowing long after the street outside went quiet. Yet even in the tightest winter weeks, weekend commits still turned stray ideas into working tools. Carrying heavy engineering without losing curiosity makes for a rare kind of year."
   - *GOOD Card 3 (emotion-first, NO seasonal timeline)*:
     > ZH: "翻完这一年的提交记录，最让人记住的其实不是写了多少东西，而是你后半程那股闷头往前推的专注。好几次夜深了还没收工，反复打磨那些没人催、却怎么也过不去自己那关的细节，其实最耗心力。更让人会心一笑的是，忙成那样也没忍住给自己写几个好玩的小程序，大概写代码对你来说从来不只是工作。今年真的拼得很认真了，明年记得早点合上电脑。"
     > EN: "Looking across the year's history, what lingers isn't volume—it's the quiet stubbornness of your late-year focus. Night after night went into smoothing out edge cases nobody was chasing you for, simply because you couldn't leave them rough. Even at peak busyness, you still carved out room for playful little apps of your own, which says enough about how you feel about building. You poured real care into this year; next time, let yourself close the lid a bit earlier."
   - *GOOD Card 4 (lighthearted dev humor—punchy contrast, NO lyrical filler)*:
     > ZH: "前半年看着还挺岁月静好，慢悠悠给自己的命令行工具补功能；结果一进后半程画风突变，直接切进涡轮增压模式，把大半力气全砸进了底层系统和发布链路里。多条线轮着切不说，还顺手熬穿了好几个午夜。最离谱的是，都忙到这份上了，周末居然还能搓出几个独立小玩具。新的一年祝需求温和一点，让你多留点时间折腾自己喜欢的东西。"
     > EN: "The first stretch looked peacefully chill, casually polishing your own command-line helpers; then the second half hit and you slammed straight into turbo mode on storage and release plumbing. Juggling multiple tracks somehow still left room for a few runs past midnight. The wildest part is still shipping standalone weekend toys in the middle of all that. Here's hoping next year's queue stays lighter so you get more time to build purely for yourself."
   - *GOOD poster (standalone, neutral POV, ~80 chars, NOT spliced from `cards`)*:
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
- **Repository sourcing & cleanup summary**: list which repositories reused local copies (`reused_local_repos`) and any custom local repos included directly (`custom_local_repos`), state that the remaining repositories (`temp_cloned_repos` count/names) were fetched into a temporary directory, and explicitly confirm that all temporary directories have been cleaned up (`temp_dir_cleaned: true`, plus any temporary skill/notes directories you removed)
- Any incomplete repositories listed in `issues`, if non-empty
