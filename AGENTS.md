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
3. **Optional year-end notes (consent-first)**: ask if the user wants 4 emotional note variations (for the webpage) plus a short shareable caption (for the mobile poster) drafted from a tiny commit-title digest (`--digest-out` + `--save-snapshot` → `--notes-file`, no source code read, no numbers or internal repo slugs in the prose).
4. **Run the locked generator**:
   ```bash
   python3 scripts/codyssey.py [YEAR] --output ./codyssey-[YEAR].html
   ```
   Always render through `scripts/codyssey.py` + `templates/report.html` for consistent output. Do not write personal output files into this repository.
