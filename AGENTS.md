# Agent Instructions

This repository is an Agent Skill (**Codyssey**) that generates a self-contained bilingual (ZH/EN) annual Git code statistics HTML report from locally authenticated `gh` / `glab` accounts and/or user-specified local Git repositories.

Read and follow [SKILL.md](SKILL.md) before running commands.

## Quick Execution Contract

1. **Preflight first**:
   ```bash
   python3 scripts/codyssey.py --check
   ```
   - Also quietly check if CWD is inside a Git repo (`git rev-parse --is-inside-work-tree 2>/dev/null`).
   - If `git: false`, stop and ask the user to install Git.
   - If `ready: false` (neither `gh` nor `glab` authenticated), surface any `errors` and let the user choose between configuring `gh`/`glab` or proceeding directly with custom local Git repos / root dirs (`--include-local <path>`).
2. **Single blocking confirmation turn before scanning or fetching**: **stop and wait for the user's reply**—never pick a default option, scan directories, or run `codyssey.py` before the user answers. Put every explanation **directly in the visible question body** (never only in internal thinking/reasoning):
   - **Q1 (Scope & current-model pre-check — first question)**: list authenticated account(s) and state clearly that analysis is **read-only** (never modifies/pushes code), while repo names, summary logs, and (if enabled) commit titles enter the current model's context; source code and the HTML report are never uploaded. Offer 3 choices: (1) *(Recommended)* Default scope (confirm current model for all authenticated platforms; name the single platform if only one is ready), (2) Custom scope (filter platforms and/or include other Git hosts via local repo/root dir paths using `--include-local`), or (3) Pause / do not run (switch models or configure accounts first).
   - **Q2 (Local repo reuse)**: explain that cloud APIs cannot accurately count per-author lines by language or deduplicate identical changes, temporary clones are auto-cleaned on exit, and without reusing local repos cloning large/frequently used repos takes noticeably longer and uses substantial temporary disk space. Present 3 choices **in this exact order**: (1) *(Recommended)* `--auto-local` (script-side read-only extraction from Claude Code / Codex / Antigravity / Cursor / VS Code workspace paths and common code dirs—never manually `find ~` or read config files into agent context), (2) user supplies one or more root code directories (`--local-dir`, repeatable), or (3) clone into an auto-cleaned temporary directory with no local directory.
   - **Q3 (Optional year-end summary)**: ask simply whether to add a short year-end summary (`年度小结` in Chinese—never `寄语`) based only on commit titles (no source code read). Keep option labels minimal (`好的` / `不用`, or `Yes` / `No`)—never expose internal details like "4 variations", "bilingual", or "poster caption".
   - **Conditional Q4 (Output folder)**: if CWD is a Git repository and no `--output` was specified, ask whether to save to `~/Downloads` *(Recommended)* or `~/Documents` (non-Git CWD writes `./codyssey-<YEAR>.html` directly; never write personal reports into this skill repo).
   - If the user chose Custom scope or manual local directories, ask one brief follow-up for exclusions (`--no-github`/`--no-gitlab`) and/or paths (`--include-local` recursively scans single repos or root directories up to depth 4).
3. **Run the locked generator**:
   ```bash
   python3 scripts/codyssey.py [YEAR] --output <OUTPUT_PATH>
   ```
   - Omit `YEAR` when unspecified: the script automatically defaults to the **previous calendar year in January** and the **current calendar year from February onward** (no need to ask).
   - Allow a generous timeout (≥ 5–10 minutes) for large repo sets; never abort early or rewrite the script/HTML.
   - If year-end summary is enabled, use a `mktemp -d` temp dir for `--save-snapshot` / `--digest-out` / `--notes-file`, follow Step 5 of `SKILL.md` strictly (each of the 4 `cards` reflects the whole year in ~130–180 ZH chars / ~65–95 EN words with **4 distinct structures and openings**—only Card 2 uses a seasonal timeline, never repeat the same `春天→夏末→入冬` skeleton or single-commit reviews; standalone neutral-POV `poster` in ~65–95 ZH chars / ~30–50 EN words—not spliced from `cards`; plain prose in both `zh` and `en`), and `rm -rf` all temp dirs afterward.
4. **Deliver concisely**: do **not** auto-open the browser unless asked; put a prominent clickable link to the generated HTML at the top of the reply along with headline metrics from `SUMMARY_JSON`, list which repositories reused local copies (`reused_local_repos`) or were included directly from local paths (`custom_local_repos`), note that the rest (`temp_cloned_repos`) were fetched into a temporary directory, and confirm the temporary directory has been cleaned up (`temp_dir_cleaned`).
