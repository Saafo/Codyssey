# Agent Instructions

This repository is an Agent Skill (**Codyssey**) that generates a self-contained bilingual (ZH/EN) annual Git code statistics HTML report from locally authenticated `gh` and/or `glab` accounts.

Read and follow [SKILL.md](SKILL.md) before running commands.

## Quick Execution Contract

1. **Preflight first**:
   ```bash
   python3 scripts/codyssey.py --check
   ```
   - If neither platform is authenticated, guide the user to configure `gh` / `glab`.
   - If only one platform is authenticated, confirm whether to run for that platform alone (skipping the other) or configure the missing one first.
2. **Ask before local repo reuse**: briefly note that cloud APIs cannot compute accurate per-author filtered line counts—so read-only local Git analysis is required, strictly for local statistics with nothing ever uploaded—then present 3 choices **in this exact order**: (1) *(Recommended)* let the agent locate local repos from known workspaces/configs, (2) user supplies one or more root code directories (`--local-dir`, repeatable), or (3) clone into an auto-cleaned temporary directory with no local directory.
3. **Optional year-end summary (consent-first)**: ask simply whether the user wants a short year-end summary (`年度小结` in Chinese—never `寄语`) added to the report based only on commit titles (no source code read). Keep the option labels minimal (e.g. `好的` / `不用`, or `Yes` / `No`)—never expose internal details like "4 variations", "bilingual", or "poster caption" in the prompt. If the user agrees, follow Step 5 of `SKILL.md` (`--digest-out` + `--save-snapshot` → `--notes-file`).
4. **Run the locked generator**:
   ```bash
   python3 scripts/codyssey.py [YEAR] --output ./codyssey-[YEAR].html
   ```
   Always render through `scripts/codyssey.py` + `templates/report.html` for consistent output. Do not write personal output files into this repository.
