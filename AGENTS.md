# Agent Instructions

This repository is an Agent Skill (**Codyssey**) that generates a self-contained bilingual (ZH/EN) annual Git code statistics HTML report from locally authenticated `gh` and/or `glab` accounts.

Read and follow [SKILL.md](SKILL.md) before running commands.

## Quick Execution Contract

1. **Preflight first**:
   ```bash
   python3 scripts/codyssey.py --check
   ```
   - Also quietly check if CWD is inside a Git repo (`git rev-parse --is-inside-work-tree 2>/dev/null`).
   - If `ready: false`, stop and guide the user to configure `gh` / `glab` (surface any `errors`).
   - If only one platform is ready, fold the single-platform confirmation into the Step 2 blocking turn below rather than asking twice.
2. **Blocking confirmation before scanning or fetching**: **stop and wait for the user's reply**—never pick a default option, scan directories, or run `codyssey.py` before the user answers. Put the explanation **directly in the visible question body** (never only in internal thinking/reasoning):
   - Cloud APIs cannot accurately count per-author lines by language or deduplicate identical changes, so Codyssey runs read-only local Git analysis without uploading code or reports and auto-cleans temporary clones.
   - Without reusing existing local repos, cloning large or frequently used repositories from scratch takes noticeably longer and uses substantial temporary disk space.
   Then present 3 choices **in this exact order**: (1) *(Recommended)* let Codyssey auto-discover existing local repos via `--auto-local` (script-side read-only extraction from Claude Code / Codex / Antigravity / Cursor / VS Code workspace paths and common code dirs—never manually `find ~` or read config files into agent context), (2) user supplies one or more root code directories (`--local-dir`, repeatable), or (3) clone into an auto-cleaned temporary directory with no local directory.
   In the **same blocking turn**:
   - Ask simply in the visible question whether the user wants a short year-end summary (`年度小结` in Chinese—never `寄语`) added to the report based only on commit titles (no source code read). Keep option labels minimal (`好的` / `不用`, or `Yes` / `No`)—never expose internal details like "4 variations", "bilingual", or "poster caption".
   - If CWD is a Git repository and no `--output` was specified, ask whether to save to `~/Downloads` or `~/Documents` (non-Git CWD writes `./codyssey-<YEAR>.html` directly; never write personal reports into this skill repo).
3. **Run the locked generator**:
   ```bash
   python3 scripts/codyssey.py [YEAR] --output <OUTPUT_PATH>
   ```
   - Omit `YEAR` when unspecified: the script automatically defaults to the **previous calendar year in January** and the **current calendar year from February onward** (no need to ask).
   - Allow a generous timeout (≥ 5–10 minutes) for large repo sets; never abort early or rewrite the script/HTML.
   - If year-end summary is enabled, use a `mktemp -d` temp dir for `--save-snapshot` / `--digest-out` / `--notes-file`, follow Step 5 of `SKILL.md` strictly (each of the 4 `cards` reflects the whole year in ~130–180 ZH chars / ~65–95 EN words with **4 distinct structures and openings**—only Card 2 uses a seasonal timeline, never repeat the same `春天→夏末→入冬` skeleton or single-commit reviews; standalone neutral-POV `poster` in ~65–95 ZH chars / ~30–50 EN words—not spliced from `cards`; plain prose in both `zh` and `en`), and `rm -rf` all temp dirs afterward.
4. **Deliver concisely**: do **not** auto-open the browser unless asked; put a prominent clickable link to the generated HTML at the top of the reply along with headline metrics from `SUMMARY_JSON`, list which repositories reused local copies (`reused_local_repos`), note that the rest (`temp_cloned_repos`) were fetched into a temporary directory, and confirm the temporary directory has been cleaned up (`temp_dir_cleaned`).
