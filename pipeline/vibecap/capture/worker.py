"""Capture worker: one app -> one capture directory + one `captures` row.

Per capture (protocol in DESIGN.md; visits happen in this order, seconds apart):
  0. robots.txt check for the app origin (agent token CornellVibeDatasetResearch)
  1. raw fetch of the entry URL (no JS)                      -> derived/raw.html
  2. probe render (Playwright desktop, short settle): status classification
     (status.py) + link discovery for priority pages. Non-ok apps stop here
     and keep the evidence (status code, screenshot, raw HTML, rendered DOM).
  3. browsertrix: entry + up to 5 priority pages              -> capture.wacz
  4. instrumentation pass (desktop / mobile / JS-off)         -> derived/*
  5. optional Lighthouse (lighthouse.py)
Status: ok | partial | dead | login_wall | blocked | error.

capture_many() runs each capture in its own subprocess (`python -m
vibecap.capture.worker _one ...`) with a hard wall-clock timeout, so a hanging
site or browser can never stall the batch; at most
config.CAPTURE_MAX_PER_PLATFORM_CONCURRENT captures per platform run at once.
"""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform as _platform
import signal
import subprocess
import sys
import time
import urllib.robotparser
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .. import config
from ..ids import app_id as make_app_id, host_of, new_id, normalize_url, platform_from_host
from ..provenance import run as prov_run
from ..state import connect, now, upsert_app
from . import browsertrix, instrument, status as st
from .instrument import write_json, write_zst

CAP = config.CAPTURE
ROBOTS_AGENT = "CornellVibeDatasetResearch"
HARD_TIMEOUT_S = 900
FINAL = ("ok", "partial", "dead", "login_wall", "blocked", "not_frontend", "error")


# ---------------------------------------------------------------------------
def ensure_app(url: str, source: str = "manual:capture_test", channel: str = "legacy") -> str:
    """Register a URL in the apps table (for tests / ad-hoc captures)."""
    u = normalize_url(url)
    aid = make_app_id(u)
    con = connect()
    try:
        p = platform_from_host(u)
        upsert_app(con, app_id=aid, url=u, host=host_of(u), platform=p, platform_evidence="host_suffix" if p else None,
                   source=source, channel=channel)
        con.commit()
    finally:
        con.close()
    return aid


def capture_dir_for(app_id: str, platform: str | None, capture_id: str) -> Path:
    return config.CAPTURES_DIR / f"platform={platform or 'unknown'}" / app_id[:2] / app_id / capture_id


def tool_versions(browser_version: str | None = None) -> dict:
    cache = config.WORK_ROOT / "tool_versions_cache.json"
    tv = None
    if cache.exists():
        try:
            tv = json.loads(cache.read_text())
            if tv.get("_image") != CAP["browsertrix_image"]:
                tv = None
        except Exception:  # noqa: BLE001
            tv = None
    if tv is None:
        tv = {"_image": CAP["browsertrix_image"], "browsertrix": browsertrix.image_info()}
        cache.write_text(json.dumps(tv))
    out = {"browsertrix": tv["browsertrix"],
           "playwright": importlib.metadata.version("playwright"),
           "chromium": browser_version,
           "axe_core": instrument.axe_version(),
           "lighthouse_pinned": CAP["lighthouse_version"],
           "python": _platform.python_version(),
           "httpx": importlib.metadata.version("httpx"),
           "tldextract": importlib.metadata.version("tldextract"),
           "pillow": importlib.metadata.version("pillow"),
           "vibecap_git": config.git_commit(), "vibecap_git_dirty": config.git_dirty()}
    return out


class Robots:
    def __init__(self, url: str):
        p = urlsplit(url)
        self.origin = f"{p.scheme}://{p.netloc}"
        self.status = None
        self.text = None
        self.rp: urllib.robotparser.RobotFileParser | None = None
        try:
            r = httpx.get(self.origin + "/robots.txt", headers={"User-Agent": config.DISCOVERY_UA}, timeout=15,
                          follow_redirects=True)
            self.status = r.status_code
            ctype = r.headers.get("content-type", "")
            if r.status_code == 200 and "html" not in ctype.lower():
                self.text = r.text[:200_000]
                self.rp = urllib.robotparser.RobotFileParser()
                self.rp.parse(self.text.splitlines())
            elif r.status_code == 200:
                self.status = "200_html_fallback"  # SPA catch-all serving index.html: no robots rules
        except Exception as e:  # noqa: BLE001
            self.status = f"error:{type(e).__name__}"

    def allowed(self, url: str) -> bool:
        if self.rp is None:
            return True
        return self.rp.can_fetch(ROBOTS_AGENT, url)


# ---------------------------------------------------------------------------
def _insert_row(con, capture_id, app_id, url, run_id, sample_name, cdir, prev):
    con.execute(
        "INSERT OR REPLACE INTO captures(capture_id,app_id,url,run_id,sample_name,status,started_at,capture_dir,"
        "protocol_version,config_hash,prev_capture_id) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (capture_id, app_id, url, run_id, sample_name, "running", now(), str(cdir), CAP["protocol_version"],
         config.CONFIG_HASH, prev))
    con.commit()


def _finish_row(con, meta: dict) -> None:
    con.execute(
        "UPDATE captures SET status=?, status_detail=?, finished_at=?, final_url=?, http_status=?, bytes_wacz=?, "
        "n_pages=?, tool_versions_json=? WHERE capture_id=?",
        (meta["status"], meta.get("status_detail"), meta.get("finished_at"), meta.get("final_url"),
         meta.get("http_status"), meta.get("bytes_wacz"), meta.get("n_pages"),
         json.dumps(meta.get("tool_versions"), default=str), meta["capture_id"]))
    con.commit()


def _already_ok(con, app_id: str, sample_name: str | None) -> bool:
    row = con.execute("SELECT 1 FROM captures WHERE app_id=? AND status='ok' AND sample_name IS ?",
                      (app_id, sample_name)).fetchone()
    return row is not None


def capture_one(app_id: str, capture_id: str | None = None, run_id: str | None = None,
                sample_name: str | None = None, lighthouse: bool = False, do_browsertrix: bool = True) -> dict:
    """Do the capture in *this* process. Prefer capture_app()/capture_many(),
    which add the subprocess isolation and the provenance run."""
    from playwright.sync_api import sync_playwright

    capture_id = capture_id or new_id()
    con = connect()
    row = con.execute("SELECT url, platform FROM apps WHERE app_id=?", (app_id,)).fetchone()
    if row is None:
        con.close()
        raise KeyError(f"unknown app_id {app_id}")
    url, plat = row["url"], row["platform"]
    prev = con.execute("SELECT capture_id FROM captures WHERE app_id=? ORDER BY started_at DESC LIMIT 1",
                       (app_id,)).fetchone()
    cdir = capture_dir_for(app_id, plat, capture_id)
    derived = cdir / "derived"
    derived.mkdir(parents=True, exist_ok=True)
    _insert_row(con, capture_id, app_id, url, run_id, sample_name, cdir, prev["capture_id"] if prev else None)

    t0 = time.monotonic()
    meta: dict = {
        "capture_id": capture_id, "app_id": app_id, "url": url, "platform": plat, "final_url": None,
        "status": "error", "status_detail": None, "http_status": None, "started_at": now(), "finished_at": None,
        "n_pages": 0, "pages": [], "tool_versions": {}, "config_hash": config.CONFIG_HASH,
        "protocol_version": CAP["protocol_version"], "user_agent": config.USER_AGENT,
        "user_agent_mobile": instrument.MOBILE_UA,
        "viewports": [{"name": k, "width": v[0], "height": v[1]} for k, v in CAP["viewports"].items()],
        "vantage": config.VANTAGE, "timezone": config.TIMEZONE, "locale": "en-US", "run_id": run_id,
        "sample_name": sample_name, "errors": [], "timings_s": {},
    }
    errors = meta["errors"]

    def finish():
        meta["finished_at"] = now()
        meta["timings_s"]["total"] = round(time.monotonic() - t0, 1)
        wz = cdir / "capture.wacz"
        meta["bytes_wacz"] = wz.stat().st_size if wz.exists() else None
        meta["bytes_total"] = sum(f.stat().st_size for f in cdir.rglob("*") if f.is_file())
        write_json(cdir / "meta.json", meta)
        _finish_row(con, meta)
        con.close()
        return meta

    try:
        # 0. robots
        rb = Robots(url)
        meta["robots"] = {"status": rb.status, "agent": ROBOTS_AGENT}
        if rb.text:
            (derived / "robots.txt").write_text(rb.text)
        if not rb.allowed(url):
            meta.update(status="blocked", status_detail="robots_txt_disallow")
            meta["tool_versions"] = tool_versions()
            return finish()

        # 1. raw fetch
        ts = time.monotonic()
        raw = instrument.fetch_raw(url, derived)
        meta["timings_s"]["raw"] = round(time.monotonic() - ts, 1)
        meta["raw"] = {k: raw.get(k) for k in ("status", "final_url", "bytes", "redirects", "error", "http_version")}
        meta["raw"]["headers"] = instrument._headers_filter(raw.get("headers") or {})

        with sync_playwright() as pw:
            browser = instrument.launch(pw)
            meta["tool_versions"] = tool_versions(browser.version)
            # 2. probe
            ts = time.monotonic()
            pr = instrument.probe(browser, url)
            meta["timings_s"]["probe"] = round(time.monotonic() - ts, 1)
            ev = st.Evidence(
                url=url, final_url=pr.get("final_url") or raw.get("final_url"),
                http_status=pr.get("http_status") or raw.get("status"),
                # a rendering failure only counts as a network failure if the
                # plain fetch failed too (otherwise classify on the raw response)
                net_error=(pr.get("net_error") or raw.get("error")) if not (pr.get("http_status") or raw.get("status")) else None,
                title=pr.get("title") or "", text=pr.get("text") or "",
                html_head=(raw.get("text") or "")[:50000] + "\n" + (pr.get("html") or "")[:50000],
                headers=pr.get("headers") or raw.get("headers"), has_password_input=bool(pr.get("has_password_input")),
                n_visible_chars=pr.get("n_visible_chars"))
            if not pr.get("text") and raw.get("text"):
                ev.text = raw["text"][:20000]  # probe failed: fall back to raw HTML text for placeholder matching
            status, detail = st.classify(ev)
            meta.update(final_url=ev.final_url, http_status=ev.http_status)
            meta["probe"] = {k: pr.get(k) for k in ("http_status", "final_url", "title", "n_visible_chars", "n_images",
                                                    "has_password_input", "net_error", "notes", "console_errors", "errors")}
            meta["probe"]["n_links"] = len(pr.get("links") or [])

            if status != "ok":
                if pr.get("screenshot"):
                    (derived / "shot_desktop_viewport.png").write_bytes(pr["screenshot"])
                if pr.get("html"):
                    write_zst(derived / "dom_desktop.html.zst", pr["html"])
                meta.update(status=status, status_detail=detail)
                browser.close()
                return finish()

            # choose priority pages
            prio = instrument.choose_priority_pages(url, pr.get("final_url"), pr.get("links") or [],
                                                   n=CAP["max_pages_per_app"] - 1, allowed=rb.allowed)
            meta["priority_pages"] = prio

            # 3. browsertrix
            bt = None
            if do_browsertrix:
                ts = time.monotonic()
                try:
                    bt = browsertrix.crawl(capture_id, [url] + [p["url"] for p in prio], cdir, derived)
                except Exception as e:  # noqa: BLE001
                    errors.append({"step": "browsertrix", "error": f"{type(e).__name__}: {e}"[:400]})
                meta["timings_s"]["browsertrix"] = round(time.monotonic() - ts, 1)
                if bt is not None:
                    cat = {p["url"]: p["category"] for p in prio}
                    meta["pages"] = [{**p, "category": "entry" if p.get("seed") and p["url"] == url else cat.get(p["url"])}
                                     for p in bt["pages"]]
                    meta["n_pages"] = len(bt["pages"])
                    meta["browsertrix"] = {k: bt.get(k) for k in ("exit_code", "duration_s", "stats", "n_js_errors",
                                                                   "failures", "limits_hit", "skipped_pages", "wacz_bytes")}
                    meta["browsertrix"]["n_blocked"] = len(bt["blocked"])
                    meta["blocked_requests_wacz"] = bt["blocked"][:500]
                    for e in bt["errors"]:
                        errors.append({"step": "browsertrix", "error": e})

            # 4. instrumentation
            ts = time.monotonic()
            ins = instrument.instrument(browser, url, derived, raw)
            meta["timings_s"]["instrument"] = round(time.monotonic() - ts, 1)
            errors.extend(ins.pop("errors", []))
            ins.pop("links", None)
            meta["instrument"] = ins
            if ins.get("final_url"):
                meta["final_url"] = ins["final_url"]
            browser.close()

        # 5. lighthouse (optional)
        if lighthouse:
            from . import lighthouse as lh
            ts = time.monotonic()
            try:
                meta["lighthouse"] = {"version": lh.lighthouse_version(),
                                      "audits": lh.run_audits(meta["final_url"] or url, derived)}
            except Exception as e:  # noqa: BLE001
                errors.append({"step": "lighthouse", "error": str(e)[:300]})
            meta["timings_s"]["lighthouse"] = round(time.monotonic() - ts, 1)

        # WACZ sanity: the entry page must be in the archive with a non-error status
        # (a 403/429 here while the probe saw 200 means we were rate-limited/blocked mid-capture)
        if do_browsertrix and meta.get("pages"):
            entry = next((p for p in meta["pages"] if p.get("category") == "entry"), meta["pages"][0])
            meta["n_pages_http_error"] = sum(1 for p in meta["pages"] if (p.get("status") or 0) >= 400)
            if (entry.get("status") or 0) >= 400:
                errors.append({"step": f"wacz_entry_status_{entry.get('status')}", "error": entry.get("url")})
        # final status
        failed_steps = sorted({e["step"] for e in errors})
        if "desktop_goto" in failed_steps:
            meta.update(status="partial", status_detail="instrument_desktop_failed")
        elif failed_steps or (do_browsertrix and not (cdir / "capture.wacz").exists()):
            if do_browsertrix and not (cdir / "capture.wacz").exists() and "browsertrix" not in failed_steps:
                failed_steps.append("browsertrix:no_wacz")
            meta.update(status="partial", status_detail="failed_steps:" + ",".join(failed_steps))
        else:
            meta["status"] = "ok"
            if st.is_blank_render(meta["instrument"].get("n_visible_chars"), meta["probe"].get("n_images")):
                meta["status_detail"] = "blank_render"
        return finish()
    except Exception as e:  # noqa: BLE001
        errors.append({"step": "worker", "error": f"{type(e).__name__}: {e}"[:600]})
        meta.update(status="error", status_detail=f"exception:{type(e).__name__}")
        return finish()


# ---------------------------------------------------------------------------
def _child_cmd(app_id, capture_id, run_id, sample_name, lighthouse, do_browsertrix) -> list[str]:
    cmd = [sys.executable, "-m", "vibecap.capture.worker", "_one", "--app-id", app_id, "--capture-id", capture_id]
    if run_id:
        cmd += ["--run-id", run_id]
    if sample_name:
        cmd += ["--sample", sample_name]
    if lighthouse:
        cmd.append("--lighthouse")
    if not do_browsertrix:
        cmd.append("--no-browsertrix")
    return cmd


def _mark_hard_timeout(app_id: str, capture_id: str, url: str, run_id, sample_name, reason: str) -> None:
    browsertrix.kill(capture_id)
    con = connect()
    try:
        row = con.execute("SELECT capture_dir, status FROM captures WHERE capture_id=?", (capture_id,)).fetchone()
        if row is None:
            con.execute("INSERT INTO captures(capture_id,app_id,url,run_id,sample_name,status,status_detail,started_at,"
                        "finished_at,protocol_version,config_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        (capture_id, app_id, url, run_id, sample_name, "error", reason, now(), now(),
                         CAP["protocol_version"], config.CONFIG_HASH))
        elif row["status"] not in FINAL:
            con.execute("UPDATE captures SET status='error', status_detail=?, finished_at=? WHERE capture_id=?",
                        (reason, now(), capture_id))
            mp = Path(row["capture_dir"]) / "meta.json" if row["capture_dir"] else None
            if mp is not None and mp.parent.exists() and not mp.exists():
                write_json(mp, {"capture_id": capture_id, "app_id": app_id, "url": url, "status": "error",
                                "status_detail": reason, "finished_at": now(), "config_hash": config.CONFIG_HASH,
                                "protocol_version": CAP["protocol_version"], "errors": [{"step": "worker", "error": reason}]})
        con.commit()
    finally:
        con.close()


def _env() -> dict:
    env = dict(os.environ)
    env["PATH"] = f"{config.NODE_BIN}:{env.get('PATH', '')}"
    env["PYTHONPATH"] = str(config.PIPELINE_DIR) + (":" + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return env


def capture_many(app_ids: list[str], concurrency: int = 4, sample_name: str | None = None, force: bool = False,
                 lighthouse: bool = False, do_browsertrix: bool = True, hard_timeout_s: int = HARD_TIMEOUT_S,
                 progress=lambda s: print(s, flush=True)) -> dict:
    """Capture many apps in isolated subprocesses inside one provenance run.
    Resumable: apps with an `ok` capture in the same sample are skipped unless force."""
    with prov_run("capture", None, n_apps=len(app_ids), concurrency=concurrency, sample_name=sample_name,
                  force=force, lighthouse=lighthouse, browsertrix=do_browsertrix, hard_timeout_s=hard_timeout_s,
                  per_platform_cap=config.CAPTURE_MAX_PER_PLATFORM_CONCURRENT,
                  protocol_version=CAP["protocol_version"]) as r:
        con = connect()
        todo = []
        for aid in dict.fromkeys(app_ids):
            row = con.execute("SELECT url, platform FROM apps WHERE app_id=?", (aid,)).fetchone()
            if row is None:
                r.exclude("unknown_app_id")
                continue
            if not force and _already_ok(con, aid, sample_name):
                r.count("skipped_already_ok")
                continue
            todo.append((aid, row["url"], row["platform"] or "unknown"))
        con.close()
        from .lighthouse import activity
        lock = activity()  # keeps serial Lighthouse performance runs from overlapping this batch
        lock.__enter__()
        running: dict[str, dict] = {}
        per_plat: dict[str, int] = {}
        results = {}
        env = _env()
        cap = config.CAPTURE_MAX_PER_PLATFORM_CONCURRENT
        try:
            while todo or running:
                # launch
                i = 0
                while i < len(todo) and len(running) < concurrency:
                    aid, url, plat = todo[i]
                    if per_plat.get(plat, 0) >= cap:
                        i += 1
                        continue
                    todo.pop(i)
                    cid = new_id()
                    logf = config.WORK_ROOT / "capture_logs" / f"{cid}.log"
                    logf.parent.mkdir(parents=True, exist_ok=True)
                    fh = open(logf, "w")
                    p = subprocess.Popen(_child_cmd(aid, cid, r.run_id, sample_name, lighthouse, do_browsertrix),
                                         stdout=subprocess.PIPE, stderr=fh, text=True, env=env,
                                         cwd=str(config.PIPELINE_DIR), start_new_session=True)
                    running[cid] = {"p": p, "aid": aid, "url": url, "plat": plat, "t": time.monotonic(), "fh": fh}
                    per_plat[plat] = per_plat.get(plat, 0) + 1
                # reap
                for cid, job in list(running.items()):
                    p = job["p"]
                    rc = p.poll()
                    elapsed = time.monotonic() - job["t"]
                    if rc is None and elapsed < hard_timeout_s:
                        continue
                    if rc is None:
                        try:
                            os.killpg(p.pid, signal.SIGKILL)
                        except Exception:  # noqa: BLE001
                            p.kill()
                        p.wait()
                        _mark_hard_timeout(job["aid"], cid, job["url"], r.run_id, sample_name, "hard_timeout")
                        status = "error"
                        res = {"status": "error", "status_detail": "hard_timeout"}
                    else:
                        out = p.stdout.read() if p.stdout else ""
                        res = {}
                        for line in reversed(out.strip().splitlines()):
                            if line.startswith("{"):
                                try:
                                    res = json.loads(line)
                                    break
                                except json.JSONDecodeError:
                                    pass
                        if not res:
                            _mark_hard_timeout(job["aid"], cid, job["url"], r.run_id, sample_name, f"child_exit_{rc}")
                            res = {"status": "error", "status_detail": f"child_exit_{rc}"}
                        status = res.get("status", "error")
                    job["fh"].close()
                    r.count(f"status:{status}")
                    r.count("captured")
                    if status == "error":
                        r.note(f"{job['aid']} {cid}: {res.get('status_detail')}")
                    results[job["aid"]] = {"capture_id": cid, "status": status, "detail": res.get("status_detail"),
                                           "seconds": round(elapsed, 1), "platform": job["plat"]}
                    progress(f"[{len(results)}] {job['plat']:<10} {status:<10} {res.get('status_detail') or '':<35} "
                             f"{elapsed:6.1f}s {job['url']}")
                    per_plat[job["plat"]] -= 1
                    del running[cid]
                time.sleep(0.5)
        except KeyboardInterrupt:
            for cid, job in running.items():
                try:
                    os.killpg(job["p"].pid, signal.SIGKILL)
                except Exception:  # noqa: BLE001
                    pass
                _mark_hard_timeout(job["aid"], cid, job["url"], r.run_id, sample_name, "interrupted")
            raise
        finally:
            lock.__exit__(None, None, None)
        return {"run_id": r.run_id, "results": results}


def capture_app(app_id: str, sample_name: str | None = None, force: bool = False, lighthouse: bool = False,
                do_browsertrix: bool = True, hard_timeout_s: int = HARD_TIMEOUT_S) -> dict:
    """Capture one app (isolated subprocess, own provenance run)."""
    out = capture_many([app_id], concurrency=1, sample_name=sample_name, force=force, lighthouse=lighthouse,
                       do_browsertrix=do_browsertrix, hard_timeout_s=hard_timeout_s, progress=lambda *_: None)
    return out["results"].get(app_id, {"status": "skipped_already_ok"}) | {"run_id": out["run_id"]}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="vibecap.capture.worker")
    sub = ap.add_subparsers(dest="cmd", required=True)
    one = sub.add_parser("_one", help="internal: capture one app in this process")
    one.add_argument("--app-id", required=True)
    one.add_argument("--capture-id", required=True)
    one.add_argument("--run-id")
    one.add_argument("--sample")
    one.add_argument("--lighthouse", action="store_true")
    one.add_argument("--no-browsertrix", action="store_true")
    many = sub.add_parser("urls", help="register URLs (manual source) and capture them")
    many.add_argument("urls", nargs="+")
    many.add_argument("-j", "--concurrency", type=int, default=4)
    many.add_argument("--sample")
    many.add_argument("--force", action="store_true")
    many.add_argument("--lighthouse", action="store_true")
    many.add_argument("--no-browsertrix", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd == "_one":
        m = capture_one(a.app_id, a.capture_id, a.run_id, a.sample, a.lighthouse, not a.no_browsertrix)
        print(json.dumps({"status": m["status"], "status_detail": m.get("status_detail"),
                          "capture_id": m["capture_id"]}))
    else:
        ids = [ensure_app(u) for u in a.urls]
        res = capture_many(ids, a.concurrency, a.sample, a.force, a.lighthouse, not a.no_browsertrix)
        print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
