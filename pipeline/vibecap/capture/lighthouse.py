"""Lighthouse (optional step) -> derived/lighthouse_{desktop,mobile}.json.zst

Two modes, because performance numbers are only valid when nothing else
competes for CPU/network:
  * audit (accessibility, best-practices, seo): parallel-safe, may run while
    other captures run.  -> lighthouse_<preset>.json.zst
  * performance: strictly serial across ALL processes on this machine
    (threading lock + fcntl file lock in WORK_ROOT).  -> lighthouse_perf_<preset>.json.zst
Chrome is Playwright's Chromium (CHROME_PATH), so the browser version matches
the instrumentation pass. Mode is always 'live' (re-visit of the live URL).
Large screenshot payloads are dropped from the stored report (recorded in
the `vibecap` block) to keep the archive small.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from .. import config
from .instrument import MOBILE_UA, write_zst

LH_BIN = config.PIPELINE_DIR / "node_modules" / ".bin" / "lighthouse"
AUDIT_CATEGORIES = ["accessibility", "best-practices", "seo"]
PERF_CATEGORIES = ["performance"]
MEDIA_GLOBS = ["*.mp4", "*.webm", "*.mov", "*.m4v", "*.avi", "*.mkv", "*.ogv", "*.mp3", "*.wav", "*.ogg", "*.m4a",
               "*.flac", "*.aac", "*.m3u8*", "*.mpd*", "*.m4s*", "*youtube.com/embed*", "*player.vimeo.com*"]
DROP_AUDITS = ("screenshot-thumbnails", "final-screenshot", "full-page-screenshot")
_perf_lock = threading.Lock()


@contextmanager
def _serial():
    lockfile = config.WORK_ROOT / "lighthouse_perf.lock"
    lockfile.parent.mkdir(parents=True, exist_ok=True)
    with _perf_lock, open(lockfile, "a") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


@contextmanager
def activity():
    """Shared side of the performance lock (review 2026-12-09). Capture batches and
    parallel audit runs hold it, so a performance run (exclusive side) never
    overlaps them on this machine; it waits until they finish."""
    lockfile = config.WORK_ROOT / "lighthouse_perf.lock"
    lockfile.parent.mkdir(parents=True, exist_ok=True)
    with open(lockfile, "a") as fh:
        fcntl.flock(fh, fcntl.LOCK_SH)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def chrome_path() -> str:
    if os.environ.get("CHROME_PATH"):
        return os.environ["CHROME_PATH"]
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        return p.chromium.executable_path


def lighthouse_version() -> str:
    try:
        return subprocess.run([str(LH_BIN), "--version"], capture_output=True, text=True, timeout=60,
                              env=_env()).stdout.strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def _env() -> dict:
    env = dict(os.environ)
    env["PATH"] = f"{config.NODE_BIN}:{env.get('PATH', '')}"
    return env


def run_one(url: str, preset: str, categories: list[str], timeout_s: int = 240) -> dict:
    with tempfile.TemporaryDirectory(dir=str(config.WORK_ROOT)) as td:
        out = Path(td) / "lh.json"
        cmd = [str(LH_BIN), url, "--output=json", f"--output-path={out}", "--quiet",
               f"--only-categories={','.join(categories)}",
               "--chrome-flags=--headless=new --no-first-run --disable-gpu",
               "--max-wait-for-load=45000", "--locale=en-US",
               f"--emulated-user-agent={config.USER_AGENT if preset == 'desktop' else MOBILE_UA}",
               "--blocked-url-patterns", *MEDIA_GLOBS]
        if preset == "desktop":
            cmd.append("--preset=desktop")
        env = _env()
        env["CHROME_PATH"] = chrome_path()
        t0 = time.monotonic()
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s, env=env)
            rc, err = p.returncode, p.stderr[-1500:]
        except subprocess.TimeoutExpired:
            rc, err = "timeout", f"lighthouse timeout {timeout_s}s"
        dur = round(time.monotonic() - t0, 1)
        if not out.exists():
            return {"ok": False, "returncode": rc, "error": err, "duration_s": dur}
        rep = json.loads(out.read_text())
    dropped = []
    for a in DROP_AUDITS:
        if a in rep.get("audits", {}) and rep["audits"][a].get("details"):
            rep["audits"][a]["details"] = None
            dropped.append(a)
    rep.pop("i18n", None)
    rep["vibecap"] = {"mode": "live", "preset": preset, "categories": categories, "returncode": rc,
                      "duration_s": dur, "dropped_audit_details": dropped, "chrome_path": env["CHROME_PATH"],
                      "media_block_patterns": MEDIA_GLOBS, "run_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    return {"ok": rep.get("runtimeError") is None, "report": rep, "duration_s": dur, "returncode": rc,
            "scores": {k: (v or {}).get("score") for k, v in rep.get("categories", {}).items()},
            "runtime_error": rep.get("runtimeError")}


def run_audits(url: str, derived: Path, presets=("desktop", "mobile")) -> dict:
    """Parallel-safe categories (a11y / best practices / SEO)."""
    summary = {}
    for preset in presets:
        r = run_one(url, preset, AUDIT_CATEGORIES)
        if r.get("report"):
            write_zst(derived / f"lighthouse_{preset}.json.zst", json.dumps(r["report"]))
        summary[preset] = {k: r.get(k) for k in ("ok", "scores", "duration_s", "error", "runtime_error", "returncode")}
    return summary


def run_performance(url: str, derived: Path, presets=("desktop", "mobile")) -> dict:
    """Performance category, strictly one at a time machine-wide."""
    summary = {}
    for preset in presets:
        with _serial():
            r = run_one(url, preset, PERF_CATEGORIES)
        if r.get("report"):
            write_zst(derived / f"lighthouse_perf_{preset}.json.zst", json.dumps(r["report"]))
        summary[preset] = {k: r.get(k) for k in ("ok", "scores", "duration_s", "error", "runtime_error", "returncode")}
    return summary


def run_for_capture(capture_dir: Path, performance: bool = False) -> dict:
    """Run on an existing capture dir (uses meta.json url/final_url) and record
    the result in meta.json under `lighthouse`."""
    meta_p = capture_dir / "meta.json"
    meta = json.loads(meta_p.read_text())
    url = meta.get("final_url") or meta["url"]
    derived = capture_dir / "derived"
    res = {"version": lighthouse_version(), "audits": run_audits(url, derived)}
    if performance:
        res["performance"] = run_performance(url, derived)
    meta["lighthouse"] = res
    meta_p.write_text(json.dumps(meta, indent=1, default=str))
    return res


def run_many(caps: list[dict], perf: bool = False, form_factor: str = "desktop", concurrency: int = 4,
             sample_name: str | None = None) -> dict:
    """CLI entry (`vibecap lighthouse`): run on capture rows (dicts with capture_id,
    capture_dir, url, final_url) inside one provenance run. Audit categories run
    in parallel; performance is forced serial (machine-wide lock)."""
    import concurrent.futures as cf

    from ..provenance import run as prov_run
    presets = ("desktop", "mobile") if form_factor == "both" else (form_factor,)
    workers = 1 if perf else max(1, concurrency)
    with prov_run("lighthouse", None, sample_name=sample_name, perf=perf, presets=list(presets),
                  categories=PERF_CATEGORIES if perf else AUDIT_CATEGORIES, concurrency=workers,
                  lighthouse_version=lighthouse_version(), mode="live") as r:
        def one(c):
            cdir = Path(c["capture_dir"])
            url = c.get("final_url") or c["url"]
            derived = cdir / "derived"
            res = run_performance(url, derived, presets) if perf else run_audits(url, derived, presets)
            meta_p = cdir / "meta.json"
            try:
                meta = json.loads(meta_p.read_text())
                meta.setdefault("lighthouse", {})["performance" if perf else "audits"] = res
                meta_p.write_text(json.dumps(meta, indent=1, default=str))
            except Exception:  # noqa: BLE001
                pass
            return c, res
        with (contextlib.nullcontext() if perf else activity()), cf.ThreadPoolExecutor(max_workers=workers) as ex:
            for c, res in ex.map(one, caps):
                for preset, s in res.items():
                    if s.get("ok"):
                        r.count("lighthouse_ok")
                    else:
                        r.exclude("lighthouse_failed")
                        r.note(f"{c['capture_id']} {preset}: {s.get('error') or s.get('runtime_error')}")
                print(f"{c['capture_id']} {c.get('final_url') or c['url']}: "
                      f"{ {p: s.get('scores') for p, s in res.items()} }", flush=True)
        return {"run_id": r.run_id, "ok": r.counts.get("lighthouse_ok", 0),
                "failed": r.excluded.get("lighthouse_failed", 0)}
