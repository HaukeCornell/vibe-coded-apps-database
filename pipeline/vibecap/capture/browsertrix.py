"""browsertrix-crawler run for one app -> capture.wacz.

Page selection: the worker first renders the entry page (instrument.probe)
and picks up to 5 same-origin priority pages from its links
(instrument.choose_priority_pages). Those URLs plus the entry URL are passed
as explicit seeds with --scopeType page, so browsertrix crawls exactly that
list (no link following). This is deterministic and works for SPAs, whose
links only exist after JS runs.

The container is not bind-mounted (scratch paths are outside the colima
mounts and root-owned files on the host are a nuisance): we `docker create`,
`docker start -a` with a hard timeout, `docker cp` the WACZ / pages / reports
out, then `docker rm -v`.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import time
from functools import lru_cache
from pathlib import Path

from .. import config
from .instrument import write_zst

CAP = config.CAPTURE
COLL = "vc"
DOCKER = shutil.which("docker", path=f"{config.NODE_BIN}:/usr/local/bin:/opt/homebrew/bin:/usr/bin") or "docker"
# Log contexts we drop (very chatty, not needed for provenance)
LOG_EXCLUDE = "behaviorScript,recorderNetwork,redis,memoryStatus,healthcheck,screencast"


def container_name(capture_id: str) -> str:
    return f"vibecap-{capture_id.lower()}"


@lru_cache(maxsize=1)
def image_info() -> dict:
    img = CAP["browsertrix_image"]
    info = {"image": img}
    try:
        out = subprocess.run([DOCKER, "image", "inspect", img, "--format", "{{json .RepoDigests}}|{{.Id}}"],
                             capture_output=True, text=True, timeout=30)
        digests, _id = out.stdout.strip().split("|", 1)
        info.update(repo_digests=json.loads(digests), image_id=_id)
        v = subprocess.run([DOCKER, "run", "--rm", img, "crawl", "--version"], capture_output=True, text=True, timeout=60)
        info["crawler_version"] = v.stdout.strip().splitlines()[-1] if v.stdout.strip() else None
    except Exception as e:  # noqa: BLE001
        info["error"] = str(e)[:200]
    return info


def build_args(seeds: list[str]) -> list[str]:
    args = ["crawl"]
    for s in seeds:
        args += ["--url", s]
    args += [
        "--scopeType", "page", "--pageLimit", str(len(seeds)), "--workers", "1",
        "--generateWACZ", "--text", "to-pages", "--screenshot", "view",
        "--blockRules", CAP["block_media_regex"], "--blockMessage", "vibecap: media blocked by capture protocol",
        "--sizeLimit", str(CAP["size_limit_bytes"]), "--timeLimit", str(CAP["time_limit_s"]),
        "--pageLoadTimeout", str(CAP["page_load_timeout_s"]), "--postLoadDelay", "2",
        "--behaviors", "autoscroll,autofetch", "--behaviorTimeout", "20", "--pageExtraDelay", "1",
        "--userAgent", config.USER_AGENT, "--lang", "en",
        "--useRobots", "--robotsAgent", "CornellVibeDatasetResearch",
        "--logging", "stats,jserrors,debug", "--logExcludeContext", LOG_EXCLUDE,
        "--collection", COLL, "--reportSkipped",
    ]
    return args


def _docker(*a, timeout=60, check=False):
    return subprocess.run([DOCKER, *a], capture_output=True, text=True, timeout=timeout, check=check)


def kill(capture_id: str) -> None:
    """Remove a (possibly running) container; used by the worker on hard timeouts."""
    try:
        _docker("rm", "-f", "-v", container_name(capture_id), timeout=60)
    except Exception:  # noqa: BLE001
        pass


def crawl(capture_id: str, seeds: list[str], capture_dir: Path, derived: Path) -> dict:
    name = container_name(capture_id)
    res: dict = {"seeds": seeds, "container": name, "pages": [], "blocked": [], "errors": []}
    t0 = time.monotonic()
    kill(capture_id)
    cr = _docker("create", "--name", name, "--shm-size=1g", CAP["browsertrix_image"], *build_args(seeds), timeout=120)
    if cr.returncode != 0:
        res["errors"].append(f"docker create failed: {cr.stderr.strip()[:300]}")
        res["exit_code"] = None
        return res
    log_lines: list[str] = []
    hard = CAP["time_limit_s"] + 150
    try:
        p = subprocess.run([DOCKER, "start", "-a", name], capture_output=True, text=True, timeout=hard)
        res["exit_code"] = p.returncode
        log_lines = (p.stdout + "\n" + p.stderr).splitlines()
    except subprocess.TimeoutExpired as e:
        res["exit_code"] = "timeout"
        res["errors"].append(f"browsertrix hard timeout {hard}s")
        _docker("stop", "-t", "15", name, timeout=60)
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        log_lines = out.splitlines()
    res["duration_s"] = round(time.monotonic() - t0, 1)

    with tempfile.TemporaryDirectory(dir=str(config.WORK_ROOT)) as td:
        td = Path(td)
        base = f"{name}:/crawls/collections/{COLL}"
        cp = _docker("cp", f"{base}/{COLL}.wacz", str(capture_dir / "capture.wacz"), timeout=300)
        if cp.returncode != 0:
            res["errors"].append("no WACZ produced: " + cp.stderr.strip()[:200])
        for sub in ("pages", "reports"):
            _docker("cp", f"{base}/{sub}", str(td / sub), timeout=120)
        for fn in ("pages/pages.jsonl", "pages/extraPages.jsonl"):
            f = td / fn
            if f.exists():
                for line in f.read_text(errors="replace").splitlines():
                    try:
                        j = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if "url" not in j:
                        continue
                    res["pages"].append({k: j.get(k) for k in ("url", "title", "status", "loadState", "ts", "mime", "seed", "depth")}
                                        | {"text_chars": len(j.get("text") or "")})
        sk = td / "reports" / "skippedPages.jsonl"
        if sk.exists():
            res["skipped_pages"] = [json.loads(x) for x in sk.read_text().splitlines() if x.strip().startswith("{")][:50]
    kill(capture_id)

    # Parse the JSON log
    kept, js_errors, failures = [], 0, []
    stats = None
    for line in log_lines:
        try:
            j = json.loads(line)
        except (json.JSONDecodeError, ValueError):
            continue
        kept.append(line)
        ctx, msg, det = j.get("context"), j.get("message", ""), j.get("details") or {}
        if ctx == "blocking" and "Blocked" in msg:
            res["blocked"].append({"url": det.get("url"), "page": det.get("page"), "frame": det.get("frameUrl"), "msg": msg})
        elif ctx == "jsError":
            js_errors += 1
        elif ctx == "crawlStatus":
            stats = det
        elif j.get("logLevel") in ("error", "fatal") or (ctx == "pageStatus" and "fail" in msg.lower()):
            failures.append({"context": ctx, "message": msg[:300], "page": det.get("page") or det.get("url")})
        elif ctx == "general" and ("Size threshold" in msg or "Time threshold" in msg or "limit" in msg.lower() and "reached" in msg.lower()):
            res.setdefault("limits_hit", []).append(msg[:200])
    res["n_js_errors"] = js_errors
    res["failures"] = failures[:50]
    res["stats"] = {k: (stats or {}).get(k) for k in ("crawled", "total", "pending", "failed", "excluded", "limit")}
    write_zst(derived / "browsertrix_log.jsonl.zst", "\n".join(kept) + "\n")
    # dedupe blocked (rules fire per frame)
    seen, uniq = set(), []
    for b in res["blocked"]:
        k = (b["url"], b["page"])
        if k not in seen:
            seen.add(k)
            uniq.append(b)
    res["blocked"] = uniq
    w = capture_dir / "capture.wacz"
    res["wacz_bytes"] = w.stat().st_size if w.exists() else 0
    return res
