#!/usr/bin/env python3
"""Collect annual Git code statistics from authenticated gh and glab accounts and render a single-file HTML report."""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import quote, unquote, urlencode, urlparse

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = ROOT / "templates" / "report.html"

LANGS = {
    "Swift": "swift",
    "Objective-C": "m",
    "Objective-C++": "mm",
    "C/C++ Header": "h hpp hxx",
    "C": "c",
    "C++": "cc cpp cxx",
    "Metal": "metal",
    "Rust": "rs",
    "Go": "go",
    "Python": "py pyi",
    "TypeScript": "ts tsx mts cts",
    "JavaScript": "js jsx mjs cjs",
    "HTML": "html htm",
    "CSS": "css scss sass less",
    "Vue": "vue",
    "Svelte": "svelte",
    "Shell": "sh zsh bash fish",
    "PowerShell": "ps1 psm1",
    "Batch": "bat cmd",
    "Ruby": "rb gemspec podspec",
    "Lua": "lua",
    "Kotlin": "kt kts",
    "Java": "java",
    "SQL": "sql",
    "Dart": "dart",
    "C#": "cs",
    "PHP": "php",
    "Perl": "pl pm",
    "Protobuf": "proto",
    "GraphQL": "graphql gql",
    "Zig": "zig",
    "Vim Script": "vim",
    "AppleScript": "applescript",
    "R": "r",
    "Scala": "scala",
    "Elixir": "ex exs",
    "Haskell": "hs",
    "Clojure": "clj cljs",
    "OCaml": "ml mli",
    "XSLT": "xsl xslt",
    "Tcl": "tcl",
    "MDX": "mdx",
    "Markdown": "md markdown",
    "JSON": "json json5 jsonc jsonl",
    "YAML": "yaml yml",
    "TOML": "toml",
    "XML": "xml",
    "SVG": "svg",
    "CSV": "csv tsv",
    "Text": "txt text",
}
EXT = {ext: lang for lang, extensions in LANGS.items() for ext in extensions.split()}
SPECIAL = {
    "makefile": "Makefile",
    "dockerfile": "Dockerfile",
    "gemfile": "Ruby",
    "rakefile": "Ruby",
    "podfile": "Ruby",
    "fastfile": "Ruby",
    "cmakelists.txt": "CMake",
    "justfile": "Just",
}
NON_CODE_EXT = {"json", "json5", "jsonc", "jsonl", "yaml", "yml", "toml", "xml", "svg", "csv", "tsv"}
LOCK_NAMES = {
    "package.resolved",
    "package-lock.json",
    "pnpm-lock.yaml",
    "npm-shrinkwrap.json",
    "bun.lock",
    "go.sum",
    "yarn.lock",
    "uv.lock",
    "cargo.lock",
    "poetry.lock",
    "composer.lock",
    "gemfile.lock",
    "podfile.lock",
    "flake.lock",
}
GENERATED_DIR_RE = re.compile(
    r"(^|/)(node_modules|pods|vendor|vendored|third[_-]?party|external|carthage|\.build|"
    r"\.swiftpm/artifacts|dist|build|coverage|generated|__generated__|out|deriveddata|\.next|\.output)/"
)
GENERATED_FILE_RE = re.compile(r"\.(min|bundle|generated|gen|pb|grpc)\.|\.map$|^generated\.")
L10N_EXT = {"strings", "stringsdict", "xcstrings", "xliff", "po", "pot"}
DOC_EXT = {"md", "mdx", "markdown", "txt", "rst", "adoc", "text"}

SCOPE_MAP = {"默认分支": 0, "default": 0, "其他分支": 1, "other": 1}
KIND_CODES = ["code", "config", "l10n", "docs", "lock", "gen", "bin"]
KIND_ALIASES = {
    "code": 0,
    "代码": 0,
    "config": 1,
    "配置、资源及其他": 1,
    "l10n": 2,
    "本地化": 2,
    "docs": 3,
    "文档": 3,
    "lock": 4,
    "依赖锁文件": 4,
    "gen": 5,
    "生成或第三方文件": 5,
    "bin": 6,
    "二进制": 6,
}


def parse_tz(spec: str | None) -> dt.tzinfo:
    if not spec:
        return dt.datetime.now().astimezone().tzinfo or dt.timezone.utc
    if spec.upper() == "UTC":
        return dt.timezone.utc
    m = re.fullmatch(r"([+-])(\d{1,2})(?::?(\d{2}))?", spec.strip())
    if m:
        sign = 1 if m.group(1) == "+" else -1
        hours, mins = int(m.group(2)), int(m.group(3) or 0)
        return dt.timezone(dt.timedelta(hours=sign * hours, minutes=sign * mins))
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(spec)
    except Exception as exc:
        raise ValueError(f"Unsupported timezone: {spec}") from exc


def run(*cmd: str, data: bytes | None = None, cwd: Path | None = None, timeout: int = 900, attempts: int = 1) -> bytes:
    env = dict(
        os.environ,
        GIT_TERMINAL_PROMPT="0",
        GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=25",
    )
    last_err = ""
    for attempt in range(attempts):
        p = subprocess.run(cmd, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=cwd, timeout=timeout, env=env)
        if p.returncode == 0:
            return p.stdout
        last_err = p.stderr.decode(errors="replace")[-600:]
        if attempt + 1 < attempts:
            time.sleep(2 + attempt)
    raise RuntimeError(last_err or f"Command failed: {' '.join(cmd)}")


def git(folder: Path, *args: str, **kw) -> bytes:
    return run("git", "-c", "gc.auto=0", *args, cwd=folder, **kw)


def git_credential_args(platform: str, url: str) -> list[str]:
    if not url.startswith(("https://", "http://")):
        return []
    if platform == "GitHub" and shutil.which("gh"):
        return ["-c", "credential.helper=", "-c", "credential.helper=!gh auth git-credential"]
    if platform == "GitLab" and shutil.which("glab"):
        return ["-c", "credential.helper=", "-c", "credential.helper=!glab auth git-credential"]
    return []


def gh_api(path: str, *args: str):
    return json.loads(run("gh", "api", path, *args, attempts=3, timeout=100))


def glab_api(host: str, path: str):
    return json.loads(run("glab", "api", "--hostname", host, path, attempts=3, timeout=100))


def pages(api_fn, path: str, **params):
    page = 1
    while True:
        sep = "&" if "?" in path else "?"
        r = api_fn(f"{path}{sep}{urlencode(dict(params, page=page, per_page=100))}")
        items = r["items"] if isinstance(r, dict) and "items" in r else r
        if not isinstance(items, list):
            return
        yield from items
        if len(items) < 100:
            return
        page += 1


def detect_gh_available() -> bool:
    if not shutil.which("gh"):
        return False
    p = subprocess.run(["gh", "auth", "status"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return p.returncode == 0


def gh_git_protocol() -> str:
    try:
        proto = run("gh", "config", "get", "git_protocol", timeout=15).decode().strip().lower()
        return "https" if proto == "https" else "ssh"
    except Exception:
        return "ssh"


def glab_git_protocol(host: str) -> str:
    try:
        proto = run("glab", "config", "get", "git_protocol", "--host", host, timeout=15).decode().strip().lower()
        return "https" if proto == "https" else "ssh"
    except Exception:
        return "ssh"


def detect_glab_hosts(explicit_hosts: list[str]) -> list[str]:
    if explicit_hosts:
        return explicit_hosts
    if not shutil.which("glab"):
        return []
    hosts: list[str] = []
    cfg_path = Path.home() / ".config" / "glab-cli" / "config.yml"
    if cfg_path.exists():
        in_hosts = False
        for line in cfg_path.read_text(errors="replace").splitlines():
            if line.startswith("hosts:"):
                in_hosts = True
                continue
            if in_hosts:
                if line and not line.startswith(" "):
                    in_hosts = False
                else:
                    m = re.match(r"^  ([A-Za-z0-9._-]+):\s*$", line)
                    if m:
                        hosts.append(m.group(1))
    if not hosts:
        p = subprocess.run(["glab", "auth", "status"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out = (p.stdout + p.stderr).decode(errors="replace")
        for m in re.finditer(r"Logged in to ([A-Za-z0-9._-]+)", out):
            if m.group(1) not in hosts:
                hosts.append(m.group(1))
    valid: list[str] = []
    for h in hosts:
        try:
            glab_api(h, "user")
            valid.append(h)
        except Exception:
            continue
    return valid


def normalize_remote_url(url: str) -> str | None:
    u = url.strip()
    m = re.match(r"^https?://(?:[^@]+@)?([^/]+)/(.+?)(?:\.git)?/?$", u)
    if not m:
        m = re.match(r"^(?:ssh://)?(?:[^@]+@)?([^:/]+)(?::\d+)?[:/](.+?)(?:\.git)?/?$", u)
    if not m:
        return None
    return f"{m.group(1).lower()}/{m.group(2).lower().strip('/')}"


def discover_auto_local_paths() -> tuple[list[Path], list[Path]]:
    """Read-only discovery of common code dirs and workspace paths from local coding tools (no chat logs or secrets)."""
    home = Path.home().resolve()
    blocked = {
        Path("/"),
        home,
        home / "Desktop",
        home / "Downloads",
        home / "Library",
        home / "Pictures",
        home / "Movies",
        home / "Music",
        Path("/tmp"),
        Path("/private/tmp"),
    }

    def is_blocked(p: Path) -> bool:
        try:
            rp = p.expanduser().resolve()
        except Exception:
            return True
        if rp in blocked:
            return True
        for b in (home / "Desktop", home / "Downloads", home / "Library", home / "Pictures", home / "Movies", home / "Music"):
            if rp == b or b in rp.parents:
                return True
        return False

    workspace_candidates: list[Path] = []

    def add_path(raw: str | Path):
        try:
            s = str(raw).strip()
            if not s:
                return
            if s.startswith("file://"):
                parsed = urlparse(s)
                if parsed.scheme != "file" or (parsed.netloc and parsed.netloc != "localhost"):
                    return
                s = unquote(parsed.path)
            p = Path(s).expanduser().resolve()
            if p.is_dir() and not is_blocked(p):
                workspace_candidates.append(p)
        except Exception:
            return

    # 1. Claude Code (~/.claude.json -> top-level keys of "projects" only)
    claude_cfg = home / ".claude.json"
    if claude_cfg.is_file():
        try:
            data = json.loads(claude_cfg.read_text(encoding="utf-8", errors="replace"))
            projects = data.get("projects")
            if isinstance(projects, dict):
                for k in projects.keys():
                    add_path(k)
        except Exception:
            pass

    # 2. Codex (~/.codex/config.toml -> [projects."<path>"] headers only)
    codex_cfg = home / ".codex" / "config.toml"
    if codex_cfg.is_file():
        try:
            for line in codex_cfg.read_text(encoding="utf-8", errors="replace").splitlines():
                m = re.match(r'^\s*\[projects\.(?:"([^"]+)"|\'([^\']+)\')\]\s*$', line)
                if m:
                    add_path(m.group(1) or m.group(2))
        except Exception:
            pass

    # 3. Antigravity / Cursor / VS Code / Windsurf workspace path metadata
    app_names = ("Antigravity", "Cursor", "Code", "Windsurf")
    storage_bases = [home / "Library" / "Application Support", home / ".config"]
    for base in storage_bases:
        for app in app_names:
            st = base / app / "User" / "globalStorage" / "storage.json"
            if not st.is_file():
                continue
            try:
                data = json.loads(st.read_text(encoding="utf-8", errors="replace"))
                pa = data.get("profileAssociations")
                if isinstance(pa, dict) and isinstance(pa.get("workspaces"), dict):
                    for uri in pa["workspaces"].keys():
                        add_path(uri)
                bw = data.get("backupWorkspaces")
                if isinstance(bw, dict) and isinstance(bw.get("folders"), list):
                    for item in bw["folders"]:
                        if isinstance(item, dict) and item.get("folderUri"):
                            add_path(item["folderUri"])
                ws = data.get("windowsState")
                if isinstance(ws, dict):
                    wins = list(ws.get("openedWindows") or [])
                    if isinstance(ws.get("lastActiveWindow"), dict):
                        wins.append(ws["lastActiveWindow"])
                    for w in wins:
                        if isinstance(w, dict):
                            for key in ("folder", "folderUri"):
                                if w.get(key):
                                    add_path(w[key])
            except Exception:
                continue

    local_dirs: list[Path] = []
    local_repos: list[Path] = []
    seen_dirs: set[Path] = set()
    seen_repos: set[Path] = set()

    # Common code roots (only existing directories)
    for name in ("Documents", "Projects", "Code", "Workspace", "Workspaces", "Developer", "src", "git", "repos", "dev"):
        d = (home / name).resolve()
        if d.is_dir() and d not in seen_dirs and not is_blocked(d):
            seen_dirs.add(d)
            local_dirs.append(d)

    # Classify discovered workspace paths: direct repos go to local_repos, non-repo dirs go to local_dirs
    for p in workspace_candidates:
        if (p / ".git").exists() or (p / "HEAD").exists():
            if p not in seen_repos:
                seen_repos.add(p)
                local_repos.append(p)
        elif p not in seen_dirs:
            seen_dirs.add(p)
            local_dirs.append(p)

    return local_dirs, local_repos


def index_local_repos(local_dirs: list[Path], local_repos: list[Path]) -> dict[str, Path]:
    """Index user-approved local Git repositories by normalized host/owner/repo for fast local object seeding."""
    index: dict[str, Path] = {}
    candidates: list[Path] = []
    seen: set[Path] = set()
    for p in local_repos:
        rp = p.expanduser().resolve()
        if rp not in seen and ((rp / ".git").exists() or (rp / "HEAD").exists()):
            seen.add(rp)
            candidates.append(rp)
    skip_dirs = {".git", "node_modules", ".venv", "venv", "target", "build", "dist", "Pods", ".build", "DerivedData"}
    for root in local_dirs:
        base = root.expanduser().resolve()
        if not base.is_dir():
            continue
        for cur, dirs, _files in os.walk(base):
            cur_path = Path(cur)
            depth = len(cur_path.relative_to(base).parts)
            if (cur_path / ".git").exists():
                if cur_path not in seen:
                    seen.add(cur_path)
                    candidates.append(cur_path)
                dirs[:] = []
                continue
            if depth >= 3:
                dirs[:] = []
                continue
            dirs[:] = [d for d in dirs if d not in skip_dirs and not d.startswith(".")]

    for repo_path in candidates:
        try:
            url = run("git", "-C", str(repo_path), "remote", "get-url", "origin", timeout=10).decode().strip()
            key = normalize_remote_url(url)
            if key and key not in index:
                index[key] = repo_path
        except Exception:
            continue
    return index


def collect_identities(use_gh: bool, gl_hosts: list[str], extra_emails: list[str]):
    identities: dict[str, dict] = {}
    emails: set[str] = {e.lower() for e in extra_emails if e}
    gh_user = None
    gl_users: dict[str, dict] = {}

    if use_gh:
        gh_user = gh_api("user")
        identities["github"] = {"login": gh_user["login"], "name": gh_user.get("name") or gh_user["login"]}
        try:
            for item in gh_api("user/emails"):
                if item.get("verified") and item.get("email"):
                    emails.add(item["email"].lower())
        except Exception:
            if gh_user.get("email"):
                emails.add(gh_user["email"].lower())
        emails.add(f"{gh_user['login']}@users.noreply.github.com".lower())
        emails.add(f"{gh_user['id']}+{gh_user['login']}@users.noreply.github.com".lower())

    for host in gl_hosts:
        u = glab_api(host, "user")
        gl_users[host] = u
        if "gitlab" not in identities:
            identities["gitlab"] = {
                "login": u["username"],
                "name": u.get("name") or u["username"],
                "host": host,
            }
        try:
            for item in glab_api(host, "user/emails"):
                if item.get("confirmed_at") and item.get("email"):
                    emails.add(item["email"].lower())
        except Exception:
            pass
        for field in ("email", "commit_email", "public_email"):
            if u.get(field):
                emails.add(u[field].lower())

    try:
        cfg_email = run("git", "config", "--global", "user.email").decode().strip()
        if cfg_email:
            emails.add(cfg_email.lower())
    except Exception:
        pass

    return gh_user, gl_users, identities, emails


def discover_jobs(start: dt.datetime, end: dt.datetime, gh_user: dict | None, gl_users: dict[str, dict]):
    since = (start - dt.timedelta(days=1)).date().isoformat()

    def stamp(t: dt.datetime) -> str:
        return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Job tuple: (platform, name, urls_ordered, extra_refs, host)
    jobs: list[tuple[str, str, list[str], list[str], str]] = []

    if gh_user:
        proto = gh_git_protocol()
        q = (
            "query($from: DateTime!, $to: DateTime!) {viewer {contributionsCollection(from:$from,to:$to){"
            "totalRepositoriesWithContributedCommits commitContributionsByRepository(maxRepositories:100){"
            "repository {nameWithOwner}}}}}"
        )
        names: set[str] = set()
        mid = start.replace(month=7)
        for a, b in [(start, min(end, mid)), (mid, end)]:
            if a >= b:
                continue
            c = gh_api("graphql", "-f", f"query={q}", "-f", f"from={stamp(a)}", "-f", f"to={stamp(b)}")["data"]["viewer"][
                "contributionsCollection"
            ]
            repos = c["commitContributionsByRepository"]
            names.update(i["repository"]["nameWithOwner"] for i in repos)
        for r in pages(gh_api, "user/repos", affiliation="owner,collaborator", sort="pushed"):
            if (r.get("pushed_at") or "") >= since and r.get("size"):
                names.add(r["full_name"])
        try:
            for ev in pages(gh_api, f"users/{gh_user['login']}/events"):
                if ev.get("type") == "PushEvent" and since <= ev["created_at"][:10] <= end.date().isoformat():
                    names.add(ev["repo"]["name"])
        except Exception:
            pass
        refs: dict[str, set[str]] = collections.defaultdict(set)
        for pr in pages(gh_api, "search/issues", q=f"type:pr author:{gh_user['login']} updated:>={since}"):
            name = pr["repository_url"].split("/repos/")[-1]
            pr_info = pr.get("pull_request") or {}
            if pr["created_at"][:10] < since and pr["state"] == "closed" and (pr_info.get("merged_at") or "") < since:
                continue
            names.add(name)
            if not pr_info.get("merged_at"):
                refs[name].add(f"refs/pull/{pr['number']}/head")
        for n in sorted(names):
            ssh_u, https_u = f"git@github.com:{n}.git", f"https://github.com/{n}.git"
            urls = [https_u, ssh_u] if proto == "https" else [ssh_u, https_u]
            jobs.append(("GitHub", n, urls, sorted(refs[n]), "github.com"))

    for host, u in gl_users.items():
        proto = glab_git_protocol(host)
        uid = u["id"]
        api = lambda p, _h=host: glab_api(_h, p)
        projects: dict[int, dict] = {}
        for path, params in [(f"users/{uid}/contributed_projects", {}), ("projects", {"owned": "true"})]:
            try:
                for p in pages(api, path, **params):
                    if (p.get("last_activity_at") or "") >= since:
                        projects[p["id"]] = p
            except Exception:
                continue
        ids: set[int] = set()
        try:
            for ev in pages(api, f"users/{uid}/events", action="pushed", after=since):
                if ev.get("project_id"):
                    ids.add(ev["project_id"])
        except Exception:
            pass
        gl_refs: dict[int, set[str]] = collections.defaultdict(set)
        try:
            for mr in pages(api, "merge_requests", scope="created_by_me", updated_after=stamp(start)):
                ids.add(mr["project_id"])
                if mr.get("state") != "merged":
                    gl_refs[mr["project_id"]].add(f"refs/merge-requests/{mr['iid']}/head")
        except Exception:
            pass
        for pid in ids - projects.keys():
            try:
                projects[pid] = api(f"projects/{pid}")
            except Exception:
                continue
        for pid, p in sorted(projects.items(), key=lambda kv: kv[1].get("path_with_namespace", "")):
            if not p.get("default_branch"):
                continue
            ssh_u, http_u = p.get("ssh_url_to_repo"), p.get("http_url_to_repo")
            urls = [u for u in ([http_u, ssh_u] if proto == "https" else [ssh_u, http_u]) if u]
            if urls:
                jobs.append(("GitLab", p["path_with_namespace"], urls, sorted(gl_refs[pid]), host))

    return jobs


def folder_for(cache: Path, platform: str, name: str) -> Path:
    return cache / platform / (name.replace("/", "__") + ".git")


def sync_repo(cache: Path, platform: str, name: str, url: str, extra: list[str], local_seed: Path | None) -> Path:
    folder = folder_for(cache, platform, name)
    folder.mkdir(parents=True, exist_ok=True)
    is_new = not (folder / "config").exists()
    if is_new:
        git(folder, "init", "--bare", "-q")
        git(folder, "remote", "add", "origin", url)
    elif git(folder, "remote", "get-url", "origin").decode().strip() != url:
        git(folder, "remote", "set-url", "origin", url)

    # Seed git objects locally when a matching repo exists on disk (no alternates coupling)
    if is_new and local_seed is not None:
        try:
            git(folder, "fetch", "-q", "--no-tags", str(local_seed), "+refs/heads/*:refs/seed/*", "+refs/remotes/origin/*:refs/seed-remote/*")
            for ref in git(folder, "for-each-ref", "--format=%(refname)", "refs/seed", "refs/seed-remote").decode().splitlines():
                if ref:
                    git(folder, "update-ref", "-d", ref)
        except Exception:
            pass

    specs = ["+refs/heads/*:refs/heads/*"]
    for ref in extra:
        specs.append(f"+{ref}:refs/extra/{ref[5:]}")
    flags: list[str] = []
    if platform == "GitHub":
        flags = ["--filter=blob:none"]
        git(folder, "config", "remote.origin.promisor", "true")
        git(folder, "config", "remote.origin.partialclonefilter", "blob:none")
    cred = git_credential_args(platform, url)
    git(folder, *cred, "fetch", "-q", "--no-tags", "--prune", *flags, "origin", *specs, attempts=2)
    return folder


def download_job(cache: Path, job: tuple[str, str, list[str], list[str], str], local_index: dict[str, Path]) -> dict:
    platform, name, urls, extra, host = job
    url = urls[0]
    info: list[str] = []
    last_err: Exception | None = None
    for candidate in urls:
        try:
            cred = git_credential_args(platform, candidate)
            info = run("git", *cred, "ls-remote", "--symref", candidate, "HEAD", *extra, attempts=2).decode().splitlines()
            url = candidate
            last_err = None
            break
        except Exception as exc:
            last_err = exc
    if last_err is not None:
        raise last_err

    branch = next(x.split()[1][11:] for x in info if x.startswith("ref: refs/heads/"))
    available = {x.split()[-1] for x in info}
    refs = [r for r in extra if r in available]
    seed_path = local_index.get(f"{host.lower()}/{name.lower()}")
    folder = sync_repo(cache, platform, name, url, refs, seed_path)
    if platform == "GitLab":
        cred = git_credential_args(platform, url)
        for ref in sorted(set(extra) - available):
            try:
                mr = glab_api(host, f"projects/{quote(name, safe='')}/merge_requests/{ref.split('/')[2]}")
                sha = mr.get("sha", "")
                if not re.fullmatch(r"[0-9a-f]{40}", sha):
                    continue
                git(folder, *cred, "fetch", "--no-tags", "origin", f"+{sha}:refs/extra/{ref[5:]}")
                refs.append(ref)
                available.add(ref)
            except Exception:
                continue
    head = git(folder, "rev-parse", f"refs/heads/{branch}").decode().strip()
    tag = " (seeded locally)" if seed_path else ""
    print(f"Fetched [{platform}] {name} ({branch}, {len(refs)} extra refs){tag}", flush=True)
    return {
        "platform": platform,
        "name": name,
        "host": host,
        "url": url,
        "branch": branch,
        "head": head,
        "extra": [f"refs/extra/{r[5:]}" for r in refs],
        "missing": sorted(set(extra) - available),
        "seeded_locally": bool(seed_path),
    }


def collect_repos(cache: Path, jobs: list[tuple[str, str, list[str], list[str], str]], local_index: dict[str, Path]) -> list[dict]:
    results: list[dict] = []
    with ThreadPoolExecutor(max_workers=5) as pool:
        tasks = {pool.submit(download_job, cache, j, local_index): j for j in jobs}
        for fut in as_completed(tasks):
            job = tasks[fut]
            try:
                results.append(fut.result())
            except Exception as exc:
                print(f"ERROR [{job[0]}] {job[1]}: {exc}", flush=True)
                results.append({"platform": job[0], "name": job[1], "error": str(exc)})
    return sorted(results, key=lambda r: (r["platform"], r["name"]))


def infer_platform_from_host(host: str) -> str:
    h = host.lower()
    if h == "github.com":
        return "GitHub"
    if h == "gitlab.com" or "gitlab" in h:
        return "GitLab"
    if h == "gitee.com" or h.endswith(".gitee.com"):
        return "Gitee"
    if h == "bitbucket.org" or "bitbucket" in h:
        return "Bitbucket"
    if h in ("dev.azure.com", "ssh.dev.azure.com") or h.endswith(".visualstudio.com"):
        return "Azure DevOps"
    if h == "codeberg.org":
        return "Codeberg"
    if h == "git.sr.ht":
        return "SourceHut"
    if "gitea" in h:
        return "Gitea"
    if "gerrit" in h:
        return "Gerrit"
    return host


def scan_local_git_repos(paths: list[Path], max_depth: int = 4) -> list[Path]:
    """Accept individual Git repos or root directories and recursively discover Git repos (read-only)."""
    skip_dirs = {".git", "node_modules", ".venv", "venv", "target", "build", "dist", "Pods", ".build", "DerivedData"}
    found: list[Path] = []
    seen: set[Path] = set()

    def is_git_repo(p: Path) -> bool:
        return (p / ".git").exists() or ((p / "HEAD").is_file() and (p / "objects").is_dir())

    for raw in paths:
        base = raw.expanduser().resolve()
        if not base.is_dir():
            continue
        if is_git_repo(base):
            if base not in seen:
                seen.add(base)
                found.append(base)
            continue
        for cur, dirs, _files in os.walk(base):
            cur_path = Path(cur)
            depth = len(cur_path.relative_to(base).parts)
            if is_git_repo(cur_path):
                if cur_path not in seen:
                    seen.add(cur_path)
                    found.append(cur_path)
                dirs[:] = []
                continue
            if depth >= max_depth:
                dirs[:] = []
                continue
            dirs[:] = [d for d in dirs if d not in skip_dirs and not d.startswith(".")]
    return found


def detect_local_default_head(repo_path: Path) -> tuple[str, str] | None:
    """Resolve (branch_name, head_sha) for a local Git repo without modifying it."""
    try:
        sym = run("git", "-C", str(repo_path), "symbolic-ref", "refs/remotes/origin/HEAD", timeout=10).decode().strip()
        if sym:
            sha = run("git", "-C", str(repo_path), "rev-parse", sym, timeout=10).decode().strip()
            branch = sym.rsplit("/", 1)[-1]
            return branch, sha
    except Exception:
        pass
    for ref in ("refs/heads/main", "refs/heads/master", "refs/remotes/origin/main", "refs/remotes/origin/master"):
        try:
            sha = run("git", "-C", str(repo_path), "rev-parse", "--verify", ref, timeout=10).decode().strip()
            if sha:
                return ref.rsplit("/", 1)[-1], sha
        except Exception:
            continue
    try:
        sha = run("git", "-C", str(repo_path), "rev-parse", "--verify", "HEAD", timeout=10).decode().strip()
        if sha:
            try:
                br = run("git", "-C", str(repo_path), "rev-parse", "--abbrev-ref", "HEAD", timeout=10).decode().strip()
            except Exception:
                br = "HEAD"
            return br or "HEAD", sha
    except Exception:
        pass
    return None


def collect_local_repos(
    include_paths: list[Path],
    existing_keys: set[str],
    emails: set[str],
) -> list[dict]:
    """Build read-only repo entries for user-supplied local Git repos / root dirs (custom hosts or local-only)."""
    repo_paths = scan_local_git_repos(include_paths, max_depth=4)
    results: list[dict] = []
    seen_ids: set[tuple[str, str]] = set()

    for rp in repo_paths:
        # Also pick up repo-local user.email so per-repo work/custom emails match commits
        try:
            le = run("git", "-C", str(rp), "config", "--local", "user.email", timeout=10).decode().strip()
            if le:
                emails.add(le.lower())
        except Exception:
            pass

        url = ""
        try:
            url = run("git", "-C", str(rp), "remote", "get-url", "origin", timeout=10).decode().strip()
        except Exception:
            try:
                remotes = run("git", "-C", str(rp), "remote", timeout=10).decode().splitlines()
                if remotes:
                    url = run("git", "-C", str(rp), "remote", "get-url", remotes[0], timeout=10).decode().strip()
            except Exception:
                url = ""

        norm = normalize_remote_url(url) if url else None
        if norm and norm in existing_keys:
            # Already covered by GitHub/GitLab remote fetch
            continue

        if norm:
            host, name = norm.split("/", 1)
            platform = infer_platform_from_host(host)
        else:
            host = "local"
            platform = "Local"
            name = rp.name
            if (platform, name) in seen_ids:
                name = f"{rp.parent.name}/{rp.name}"

        if (platform, name) in seen_ids:
            continue
        head_info = detect_local_default_head(rp)
        if not head_info:
            continue
        branch, head = head_info
        seen_ids.add((platform, name))
        if norm:
            existing_keys.add(norm)
        print(f"Included local [{platform}] {name} ({branch})", flush=True)
        results.append(
            {
                "platform": platform,
                "name": name,
                "host": host,
                "url": url,
                "branch": branch,
                "head": head,
                "extra": ["--remotes=origin"],
                "missing": [],
                "seeded_locally": True,
                "local_only": True,
                "local_path": str(rp),
            }
        )
    return results


def repo_folder(cache: Path, repo: dict) -> Path:
    if repo.get("local_path"):
        return Path(repo["local_path"])
    return folder_for(cache, repo["platform"], repo["name"])


def read_history(cache: Path, repo: dict, start: dt.datetime, end: dt.datetime, emails: set[str], tz: dt.tzinfo) -> list[dict]:
    folder = repo_folder(cache, repo)
    main_shas = set(git(folder, "rev-list", repo["head"]).decode().splitlines())
    opts = ["--branches", *repo.get("extra", [])]
    raw = git(
        folder,
        "log",
        "--format=%H%x00%T%x00%at%x00%ae%x00%P%x00%s%x00%(trailers:key=Co-authored-by,valueonly,separator=%x2C)",
        "-z",
        *opts,
    ).decode("utf8", "replace")
    parts = raw.split("\0")
    rows: list[dict] = []
    for pos in range(0, len(parts) - 1, 7):
        sha, tree, epoch_s, email, parents, title, co = parts[pos : pos + 7]
        epoch = int(epoch_s)
        if not (start.timestamp() <= epoch < end.timestamp()):
            continue
        if email.lower() in emails:
            role = "merge" if len(parents.split()) > 1 else "author"
        elif any(m.lower() in emails for m in re.findall(r"<([^<>]+)>", co)):
            role = "coauthor"
        else:
            continue
        rows.append(
            {
                "platform": repo["platform"],
                "repo": repo["name"],
                "role": role,
                "scope": "default" if sha in main_shas else "other",
                "sha": sha,
                "time": dt.datetime.fromtimestamp(epoch, tz).isoformat(),
                "tree": tree,
                "title": title,
            }
        )
    return rows


def deduplicate(rows: list[dict], personal_logins: set[str]) -> list[dict]:
    def rank(c: dict):
        repo_l = c["repo"].lower()
        is_mirror = "mirror" in repo_l
        is_personal = any(repo_l.startswith(f"{lg}/") for lg in personal_logins if lg)
        return (c["scope"] != "default", is_mirror, is_personal, c["platform"] != "GitHub", c["repo"], c["sha"])

    seen_sha: dict[str, dict] = {}
    seen_snapshot: dict[tuple[str, str, str], dict] = {}
    for c in sorted(rows, key=rank):
        sha = c["sha"]
        snap_key = (c["tree"], c["time"], c["title"])
        dup = seen_sha.get(sha)
        if not dup and snap_key in seen_snapshot and seen_snapshot[snap_key]["repo"] != c["repo"]:
            dup = seen_snapshot[snap_key]
        if dup:
            c["duplicate"] = f"{dup['repo']}@{dup['sha']}"
        else:
            seen_sha[sha] = c
            seen_snapshot[snap_key] = c
    return [c for c in rows if "duplicate" not in c and c["role"] == "author"]


def prefetch_blobs(folder: Path, platform: str, shas: bytes):
    raw = git(folder, "diff-tree", "--root", "--stdin", "--raw", "--no-abbrev", "--no-renames", "-r", "--no-commit-id", "-z", data=shas)
    oids: set[bytes] = set()
    for entry in raw.split(b"\0")[::2]:
        if not entry:
            continue
        parts = entry[1:].split()
        if len(parts) < 5:
            continue
        m1, m2, a, b = parts[:4]
        for mode, oid in ((m1, a), (m2, b)):
            if mode not in (b"000000", b"160000"):
                oids.add(oid)
    if not oids:
        return
    checks = git(folder, "--no-lazy-fetch", "cat-file", "--batch-check=%(objectname)", data=b"\n".join(oids) + b"\n")
    need = [x.split()[0] for x in checks.splitlines() if x.endswith(b" missing")]
    if not need:
        return
    url = git(folder, "remote", "get-url", "origin").decode().strip()
    cred = git_credential_args(platform, url)
    for i in range(0, len(need), 1000):
        git(
            folder,
            *cred,
            "-c",
            "fetch.negotiationAlgorithm=noop",
            "fetch",
            "--no-tags",
            "--no-write-fetch-head",
            "--no-recurse-submodules",
            "--filter=blob:none",
            "-q",
            "origin",
            "--stdin",
            data=b"\n".join(need[i : i + 1000]) + b"\n",
            attempts=2,
        )


def compute_diffs(folder: Path, group: list[dict], is_local_only: bool = False) -> dict[str, list]:
    repo = group[0]["repo"]
    platform = group[0]["platform"]
    shas = "".join(c["sha"] + "\n" for c in group).encode()
    if platform == "GitHub" and not is_local_only:
        prefetch_blobs(folder, platform, shas)
    data = git(
        folder,
        "diff-tree",
        "--root",
        "-r",
        "-M",
        "--numstat",
        "-z",
        "--stdin",
        "--format=%H",
        "--no-textconv",
        "--no-ext-diff",
        data=shas,
    )
    entries = iter(data.split(b"\0"))
    stats: dict[str, list] = {c["sha"]: [] for c in group}
    sha: str | None = None
    for item in entries:
        if not item:
            continue
        decoded = item.strip().decode(errors="ignore")
        if decoded in stats and b"\t" not in item:
            sha = decoded
            continue
        if not sha:
            continue
        added, deleted, path = item.lstrip(b"\n").split(b"\t", 2)
        old = b""
        if not path:
            old, path = next(entries), next(entries)
        stats[sha].append(
            [
                path.decode(errors="replace"),
                old.decode(errors="replace"),
                int(added) if added != b"-" else None,
                int(deleted) if deleted != b"-" else None,
            ]
        )
    print(f"Analyzed [{platform}] {repo}: {len(group)} commits, {sum(map(len, stats.values()))} files", flush=True)
    return stats


def analyze_repos(cache: Path, repos: list[dict], start: dt.datetime, end: dt.datetime, emails: set[str], personal_logins: set[str], tz: dt.tzinfo) -> list[dict]:
    rows: list[dict] = []
    folder_map: dict[tuple[str, str], tuple[Path, bool]] = {}
    for repo in repos:
        if "error" not in repo:
            folder_map[(repo["platform"], repo["name"])] = (repo_folder(cache, repo), bool(repo.get("local_only")))
            rows.extend(read_history(cache, repo, start, end, emails, tz))
    selected = deduplicate(rows, personal_logins)
    by_repo: dict[tuple[str, str], list[dict]] = collections.defaultdict(list)
    for c in selected:
        by_repo[(c["platform"], c["repo"])].append(c)
    print(f"Matched {len(selected)} author commits across {len(by_repo)} repos", flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        tasks = {}
        for key, grp in by_repo.items():
            fld, loc_only = folder_map[key]
            tasks[pool.submit(compute_diffs, fld, grp, loc_only)] = grp
        for task in as_completed(tasks):
            grp = tasks[task]
            stats = task.result()
            for c in grp:
                c["files"] = stats[c["sha"]]
    candidates: dict[tuple[str, str, str, str], list[dict]] = collections.defaultdict(list)
    for c in selected:
        if c.get("files"):
            candidates[(c["platform"], c["repo"], c["time"], c["title"])].append(c)
    for grp in candidates.values():
        if len(grp) < 2:
            continue
        folder, _loc_only = folder_map[(grp[0]["platform"], grp[0]["repo"])]
        seen_patch: dict[bytes, str] = {}
        for c in sorted(grp, key=lambda x: (x["scope"] != "default", x["sha"])):
            diff = git(folder, "show", "--format=", "--no-ext-diff", "--no-textconv", "--full-index", c["sha"])
            patch = run("git", "patch-id", "--stable", data=diff).split()
            if not patch:
                continue
            key = patch[0]
            if key in seen_patch:
                c["duplicate"] = f"{c['repo']}@{seen_patch[key]}"
                del c["files"]
            else:
                seen_patch[key] = c["sha"]
    return rows


def classify_file(path: str, binary: bool, extra_excludes: list[str] = ()) -> tuple[str, str]:
    p = path.lower()
    name = p.split("/")[-1]
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    lang = SPECIAL.get(name, EXT.get(ext, f".{ext}" if ext else "No Ext"))
    if binary:
        return "bin", "Binary"
    if any(fnmatch.fnmatch(p, pat.lower()) for pat in extra_excludes):
        return "gen", lang
    if name == "bundle.js" or name.endswith((".lock", ".lockb")) or name in LOCK_NAMES:
        return "lock" if (name.endswith((".lock", ".lockb")) or name in LOCK_NAMES) else "gen", lang
    if (
        ext in L10N_EXT
        or re.search(r"(^|/)[^/]+\.lproj/", p)
        or (re.search(r"(^|/)(locales?|translations?|i18n|l10n)/", p) and ext in ("json", "yaml", "yml"))
    ):
        return "l10n", lang
    if GENERATED_DIR_RE.search(p) or GENERATED_FILE_RE.search(name):
        return "gen", lang
    if ext in DOC_EXT or name.startswith(("license", "readme", "changelog")):
        return "docs", lang
    if name in SPECIAL or (ext in EXT and ext not in NON_CODE_EXT):
        return "code", lang
    return "config", lang


def build_payload(doc: dict, extra_excludes: list[str] = ()) -> dict:
    platforms: list[str] = []
    plat_idx: dict[str, int] = {}
    repos: list[str] = []
    repo_idx: dict[str, int] = {}
    langs: list[str] = []
    lang_idx: dict[str, int] = {}

    def idx_of(lst: list[str], mp: dict[str, int], val: str) -> int:
        if val not in mp:
            mp[val] = len(lst)
            lst.append(val)
        return mp[val]

    commits_out: list[list] = []
    counts = collections.Counter()

    for c in sorted(doc["rows"], key=lambda r: r["time"]):
        role = c.get("role", "author")
        if c.get("duplicate"):
            counts["duplicate"] += 1
            continue
        if role in ("合并", "merge"):
            counts["merge"] += 1
            continue
        if role in ("共同署名", "coauthor"):
            counts["coauthor"] += 1
            continue
        counts["author"] += 1
        if "files" not in c:
            continue

        sc = SCOPE_MAP.get(c.get("scope", "default"), 0)
        pi = idx_of(platforms, plat_idx, c["platform"])
        ri = idx_of(repos, repo_idx, c["repo"])
        summary: dict[tuple[int, int], list[int]] = collections.defaultdict(lambda: [0, 0])
        for path, _old, plus, minus in c["files"]:
            kind, lang = classify_file(path, plus is None, extra_excludes)
            if plus is None:
                continue
            ki = KIND_ALIASES.get(kind, 1)
            li = idx_of(langs, lang_idx, lang)
            entry = summary[(ki, li)]
            entry[0] += plus
            entry[1] += minus

        t_local = c["time"][:16]
        title = (c.get("title") or "").strip()[:140]
        chunks = [[ki, li, a, d] for (ki, li), (a, d) in summary.items() if a or d]
        commits_out.append([sc, pi, ri, t_local, title, chunks])

    issues = [r["name"] for r in doc.get("repos", []) if r.get("error") or r.get("missing")]
    return {
        "year": doc["year"],
        "until": doc["until"],
        "tz": doc.get("tz", ""),
        "identities": doc.get("identities") or {},
        "totalRepos": len(doc.get("repos", [])),
        "issues": issues,
        "counts": dict(counts),
        "platforms": platforms,
        "repos": repos,
        "langs": langs,
        "kinds": KIND_CODES,
        "commits": commits_out,
    }


def write_csv_exports(csv_dir: Path, doc: dict, extra_excludes: list[str] = ()):
    csv_dir.mkdir(parents=True, exist_ok=True)

    def write_csv(path: Path, header: list[str], rows: list[list]):
        def clean(v):
            if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")):
                return "'" + v
            return v

        with path.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(header)
            w.writerows([clean(v) for v in row] for row in rows)

    commits_rows: list[list] = []
    lang_agg: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0, 0, 0])
    for c in sorted(doc["rows"], key=lambda r: r["time"]):
        sc_lbl = "default" if SCOPE_MAP.get(c.get("scope", "default"), 0) == 0 else "other"
        a = d = ca = cd = 0
        for path, _old, plus, minus in c.get("files", []):
            if plus is None:
                continue
            kind, lang = classify_file(path, False, extra_excludes)
            a += plus
            d += minus
            if kind == "code":
                ca += plus
                cd += minus
                off = 0 if sc_lbl == "default" else 2
                lang_agg[lang][off] += plus
                lang_agg[lang][off + 1] += minus
        commits_rows.append(
            [sc_lbl, c["platform"], c["repo"], c["time"], c["sha"], c.get("role", ""), c.get("duplicate", ""), a, d, ca, cd, c.get("title", "")]
        )

    write_csv(
        csv_dir / "commits.csv",
        ["scope", "platform", "repo", "author_time", "sha", "role", "duplicate_of", "all_add", "all_del", "code_add", "code_del", "title"],
        commits_rows,
    )
    lang_rows = [
        [lang, a + b, d + e, a + b - d - e, a, d, b, e]
        for lang, (a, d, b, e) in sorted(lang_agg.items(), key=lambda kv: -sum(kv[1]))
    ]
    write_csv(
        csv_dir / "languages.csv",
        ["language", "add", "del", "net", "default_add", "default_del", "other_add", "other_del"],
        lang_rows,
    )


def render_html(payload: dict, output_path: Path, template_path: Path = TEMPLATE_PATH):
    template = template_path.read_text(encoding="utf-8")
    data_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    html = template.replace("/*CODYSSEY_DATA*/", data_json)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")


def save_json(path: Path, doc: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def build_digest(payload: dict) -> dict:
    """Build a compact (~1.5-2.5k tokens) macro-rhythm & commit-title digest for optional LLM year-end notes without exposing source code."""
    by_q: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    by_month = [0] * 12
    by_repo: dict[str, list[tuple[int, str, str, str]]] = collections.defaultdict(list)
    repo_platform: dict[str, str] = {}
    platform_commits: collections.Counter = collections.Counter()
    platform_repos: dict[str, set[str]] = collections.defaultdict(set)
    by_day_commits: collections.Counter = collections.Counter()
    by_day_loc: collections.Counter = collections.Counter()
    past_midnight_days: set[str] = set()
    weekend_commits = 0
    langs: collections.Counter = collections.Counter()
    latest_night = None

    for _sc, pi, ri, t_str, title, chunks in payload["commits"]:
        plat = payload["platforms"][pi]
        repo = payload["repos"][ri]
        month = int(t_str[5:7])
        q = f"Q{(month - 1) // 3 + 1}"
        by_month[month - 1] += 1
        repo_platform[repo] = plat
        platform_commits[plat] += 1
        platform_repos[plat].add(repo)
        loc = 0
        for ki, li, a, d in chunks:
            if ki == 0:
                loc += a + d
                langs[payload["langs"][li]] += a + d
        by_q[q][repo] += 1
        by_repo[repo].append((loc, t_str[:10], t_str[11:16], title))
        by_day_commits[t_str[:10]] += 1
        by_day_loc[t_str[:10]] += loc
        hr, mn = int(t_str[11:13]), int(t_str[14:16])
        try:
            if dt.date.fromisoformat(t_str[:10]).weekday() >= 5:
                weekend_commits += 1
        except ValueError:
            pass
        if hr < 7:
            past_midnight_days.add((dt.date.fromisoformat(t_str[:10]) - dt.timedelta(days=1)).isoformat())
        off = ((hr - 7 + 24) % 24) + mn / 60.0
        if latest_night is None or off > latest_night[0]:
            latest_night = (off, t_str[:10], t_str[11:16], repo, title)

    # Pick top repos by LOC plus notable secondary-platform / high-commit side repos so macro themes aren't crowded out
    by_loc_order = sorted(by_repo.items(), key=lambda kv: -sum(x[0] for x in kv[1]))
    chosen_names: list[str] = [r for r, _ in by_loc_order[:9]]
    for r, _ in sorted(by_repo.items(), key=lambda kv: -len(kv[1])):
        if len(chosen_names) >= 13:
            break
        if r not in chosen_names:
            chosen_names.append(r)

    top_repos = []
    for repo in chosen_names:
        items = by_repo[repo]
        by_time = sorted(items, key=lambda x: x[1])
        seen_t: set[str] = set()
        sample_titles: list[str] = []
        for x in sorted(items, key=lambda x: -x[0]):
            t = x[3].strip()
            if t and t.lower() not in seen_t:
                seen_t.add(t.lower())
                sample_titles.append(t)
                if len(sample_titles) >= 4:
                    break
        months_active = sorted({int(x[1][5:7]) for x in items})
        top_repos.append(
            {
                "repo": repo,
                "platform": repo_platform.get(repo, ""),
                "commits": len(items),
                "code_lines": sum(x[0] for x in items),
                "span": f"{by_time[0][1][5:]}..{by_time[-1][1][5:]}",
                "active_months": months_active,
                "sample_titles": sample_titles,
            }
        )

    total_c = len(payload["commits"])
    return {
        "year": payload["year"],
        "total_commits": total_c,
        "active_days": len(by_day_commits),
        "repo_count": len(payload["repos"]),
        "monthly_commits": {f"{i + 1:02d}": by_month[i] for i in range(12)},
        "half_year_commits": {"H1": sum(by_month[:6]), "H2": sum(by_month[6:])},
        "platform_mix": {
            p: {"repos": len(platform_repos[p]), "commits": platform_commits[p]} for p in sorted(platform_commits.keys())
        },
        "top_languages": langs.most_common(6),
        "quarters": {q: cnt.most_common(4) for q, cnt in sorted(by_q.items())},
        "top_repos": top_repos,
        "peak_commit_day": by_day_commits.most_common(1)[0] if by_day_commits else None,
        "peak_loc_day": by_day_loc.most_common(1)[0] if by_day_loc else None,
        "late_night_summary": {
            "past_midnight_days": len(past_midnight_days),
            "weekend_commits_pct": round(100.0 * weekend_commits / total_c, 1) if total_c else 0.0,
            "latest_night": (
                {"date": latest_night[1], "time": latest_night[2], "repo": latest_night[3], "title": latest_night[4]}
                if latest_night
                else None
            ),
        },
    }


def print_summary(payload: dict, output_path: Path, doc: dict | None = None):
    code_add = code_del = 0
    days: set[str] = set()
    langs: dict[str, int] = collections.defaultdict(int)
    for c in payload["commits"]:
        days.add(c[3][:10])
        for ki, li, a, d in c[5]:
            if ki == 0:
                code_add += a
                code_del += d
                langs[payload["langs"][li]] += a + d
    top_langs = sorted(langs.items(), key=lambda kv: -kv[1])[:5]
    repo_records = (doc or {}).get("repos", [])
    reused_local = sorted(r["name"] for r in repo_records if not r.get("error") and r.get("seeded_locally") and not r.get("local_only"))
    custom_local = sorted(r["name"] for r in repo_records if not r.get("error") and r.get("local_only"))
    temp_cloned = sorted(r["name"] for r in repo_records if not r.get("error") and not r.get("seeded_locally"))
    summary = {
        "output": str(output_path.resolve()),
        "year": payload["year"],
        "identities": payload["identities"],
        "commits": len(payload["commits"]),
        "active_days": len(days),
        "repos": len(payload["repos"]),
        "code_added": code_add,
        "code_deleted": code_del,
        "top_languages": [{"language": k, "lines": v} for k, v in top_langs],
        "reused_local_repos": reused_local,
        "custom_local_repos": custom_local,
        "temp_cloned_repos": temp_cloned,
        "temp_dir_cleaned": bool((doc or {}).get("temp_cleaned")),
        "issues": payload["issues"],
    }
    print("SUMMARY_JSON=" + json.dumps(summary, ensure_ascii=False), flush=True)


def default_target_year(now: dt.datetime | None = None) -> int:
    now = now or dt.datetime.now()
    return now.year - 1 if now.month == 1 else now.year


def run_check(args) -> int:
    has_git = bool(shutil.which("git"))
    has_gh = bool(shutil.which("gh"))
    has_glab = bool(shutil.which("glab"))
    use_gh = (not args.no_github) and has_gh and detect_gh_available()
    gl_hosts = [] if (args.no_gitlab or not has_glab) else detect_glab_hosts(args.gitlab_host)
    info: dict = {
        "git": has_git,
        "gh_installed": has_gh,
        "glab_installed": has_glab,
        "github": None,
        "gitlab": [],
        "errors": [],
    }
    if use_gh:
        try:
            u = gh_api("user")
            info["github"] = {"login": u["login"], "protocol": gh_git_protocol()}
        except Exception as exc:
            info["errors"].append({"platform": "github", "error": str(exc).strip()[-240:]})
    for h in gl_hosts:
        try:
            u = glab_api(h, "user")
            info["gitlab"].append({"host": h, "login": u["username"], "protocol": glab_git_protocol(h)})
        except Exception as exc:
            info["errors"].append({"platform": "gitlab", "host": h, "error": str(exc).strip()[-240:]})
    info["ready"] = bool(has_git and (info["github"] or info["gitlab"]))
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0 if info["ready"] else 2


def main() -> int:
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "year",
        type=int,
        nargs="?",
        default=default_target_year(),
        help="Target year (default: previous year in January, current year from February onward)",
    )
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output HTML path (default: ./codyssey-<YEAR>.html)")
    parser.add_argument("--check", action="store_true", help="Check git, gh, and glab auth readiness without fetching")
    parser.add_argument("--cache-dir", type=Path, default=None, help="Optional persistent cache dir (default: auto-cleaned temp dir)")
    parser.add_argument("--auto-local", action="store_true", help="Auto-discover local repos from common code dirs and Claude Code / Codex / Antigravity / Cursor / VS Code workspace metadata (read-only)")
    parser.add_argument("--local-dir", type=Path, action="append", default=[], help="Local directory containing existing Git repos to reuse for GitHub/GitLab seeding (repeatable)")
    parser.add_argument("--local-repo", type=Path, action="append", default=[], help="Specific local Git repo path to reuse for GitHub/GitLab seeding (repeatable)")
    parser.add_argument("--include-local", type=Path, action="append", default=[], help="Include custom local Git repo or root directory (scanned recursively) directly in statistics, e.g. Gitee, Bitbucket, self-hosted Git, or local-only repos (repeatable, read-only)")
    parser.add_argument("--csv-dir", type=Path, default=None, help="Optional directory to also export commits.csv and languages.csv")
    parser.add_argument("--from-snapshot", type=Path, default=None, help="Render HTML directly from an existing JSON snapshot")
    parser.add_argument("--save-snapshot", type=Path, default=None, help="Save collected JSON snapshot to a path for fast re-rendering")
    parser.add_argument("--digest-out", type=Path, default=None, help="Write a compact commit-title digest JSON (~1-2k tokens) for optional AI notes")
    parser.add_argument("--notes-file", type=Path, default=None, help="JSON file with optional year-end notes ({cards:[{zh,en}], poster:{zh,en}})")
    parser.add_argument("--offline", action="store_true", help="Reuse cached snapshot for YEAR inside --cache-dir")
    parser.add_argument("--tz", type=str, default=None, help="Timezone offset or IANA name (default: local system timezone)")
    parser.add_argument("--gitlab-host", action="append", default=[], help="Explicit GitLab hostname (repeatable)")
    parser.add_argument("--no-github", action="store_true", help="Skip GitHub")
    parser.add_argument("--no-gitlab", action="store_true", help="Skip GitLab")
    parser.add_argument("--email", action="append", default=[], help="Extra author email to match (repeatable)")
    parser.add_argument("--exclude", action="append", default=[], help="Extra glob path pattern to treat as generated (repeatable)")
    parser.add_argument("--github-id", type=str, default=None, help="Override GitHub handle shown in report header")
    parser.add_argument("--gitlab-id", type=str, default=None, help="Override GitLab handle shown in report header")
    args = parser.parse_args()

    if args.check:
        return run_check(args)

    tz = parse_tz(args.tz)
    output_path = args.output or Path.cwd() / f"codyssey-{args.year}.html"

    if args.from_snapshot:
        doc = json.loads(args.from_snapshot.read_text(encoding="utf-8"))
    elif args.offline:
        if not args.cache_dir:
            print("--offline requires --cache-dir <dir>", file=sys.stderr)
            return 2
        snap = args.cache_dir / f"{args.year}.json"
        if not snap.exists():
            print(f"Snapshot not found: {snap}", file=sys.stderr)
            return 2
        doc = json.loads(snap.read_text(encoding="utf-8"))
    else:
        start = dt.datetime(args.year, 1, 1, tzinfo=tz)
        end = min(dt.datetime.now(tz), start.replace(year=args.year + 1))
        if end <= start:
            raise ValueError(f"Year {args.year} has not started yet")

        use_gh = (not args.no_github) and detect_gh_available()
        gl_hosts = [] if args.no_gitlab else detect_glab_hosts(args.gitlab_host)
        if not use_gh and not gl_hosts and not args.include_local:
            print("No authenticated gh or glab account and no --include-local path provided. Run `gh auth login`, `glab auth login`, or pass --include-local <path>.", file=sys.stderr)
            return 2

        gh_user, gl_users, identities, emails = collect_identities(use_gh, gl_hosts, args.email)
        personal_logins = {x["login"].lower() for x in identities.values() if x.get("login")}
        local_dirs = list(args.local_dir)
        local_repos = list(args.local_repo)
        if args.auto_local:
            auto_dirs, auto_repos = discover_auto_local_paths()
            local_dirs.extend(auto_dirs)
            local_repos.extend(auto_repos)
        # Also allow --include-local paths to seed overlapping GH/GL repos locally
        for p in args.include_local:
            local_dirs.append(p)
        local_index = index_local_repos(local_dirs, local_repos) if (use_gh or gl_hosts) else {}
        if local_index:
            print(f"Indexed {len(local_index)} local repositories for object reuse", flush=True)
        print(f"Identities: {json.dumps(identities, ensure_ascii=False)} ({len(emails)} emails)", flush=True)
        jobs = discover_jobs(start, end, gh_user, gl_users) if (use_gh or gl_hosts) else []
        existing_keys = {f"{j[4].lower()}/{j[1].lower()}" for j in jobs}
        extra_local_repos = collect_local_repos(args.include_local, existing_keys, emails) if args.include_local else []
        print(f"Discovered {len(jobs)} remote + {len(extra_local_repos)} custom local candidate repositories", flush=True)

        def execute_in(cache_dir: Path) -> dict:
            repos = collect_repos(cache_dir, jobs, local_index) if jobs else []
            repos = sorted(repos + extra_local_repos, key=lambda r: (r["platform"], r["name"]))
            rows = analyze_repos(cache_dir, repos, start, end, emails, personal_logins, tz)
            tz_label = start.strftime("%z")
            tz_fmt = f"UTC{tz_label[:3]}:{tz_label[3:]}" if len(tz_label) == 5 else str(tz)
            # Strip raw local filesystem paths before persisting snapshot
            clean_repos = [{k: v for k, v in r.items() if k != "local_path"} for r in repos]
            return {
                "year": args.year,
                "until": end.isoformat(timespec="seconds"),
                "tz": tz_fmt,
                "identities": identities,
                "repos": clean_repos,
                "rows": rows,
            }

        if args.cache_dir:
            args.cache_dir.mkdir(parents=True, exist_ok=True)
            doc = execute_in(args.cache_dir)
            doc["temp_cleaned"] = False
            save_json(args.cache_dir / f"{args.year}.json", doc)
        else:
            with tempfile.TemporaryDirectory(prefix="codyssey-") as tmp:
                doc = execute_in(Path(tmp))
            doc["temp_cleaned"] = True

    identities = dict(doc.get("identities") or {})
    if args.github_id:
        identities["github"] = {"login": args.github_id, "name": args.github_id}
    elif "github" not in identities and not args.no_github and detect_gh_available():
        try:
            u = gh_api("user")
            identities["github"] = {"login": u["login"], "name": u.get("name") or u["login"]}
        except Exception:
            pass
    if args.gitlab_id:
        identities["gitlab"] = {"login": args.gitlab_id, "name": args.gitlab_id}
    elif "gitlab" not in identities and not args.no_gitlab:
        gl_hosts = detect_glab_hosts(args.gitlab_host)
        if gl_hosts:
            try:
                u = glab_api(gl_hosts[0], "user")
                identities["gitlab"] = {"login": u["username"], "name": u.get("name") or u["username"], "host": gl_hosts[0]}
            except Exception:
                pass
    doc["identities"] = identities

    payload = build_payload(doc, args.exclude)
    if args.notes_file:
        payload["notes"] = json.loads(args.notes_file.read_text(encoding="utf-8"))
    if args.save_snapshot:
        save_json(args.save_snapshot, doc)
    if args.digest_out:
        save_json(args.digest_out, build_digest(payload))
    render_html(payload, output_path)
    if args.csv_dir:
        write_csv_exports(args.csv_dir, doc, args.exclude)
    print_summary(payload, output_path, doc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
