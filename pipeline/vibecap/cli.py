"""vibecap command line.

    vibecap sources                                   list discovery adapters
    vibecap discover <source|module|all> [--limit N]  run discovery adapter(s)
    vibecap frame stats                               sampling-frame summary
    vibecap sample pilot --name pilot-500 --seed 20261209 [--dry-run] [--replace]
    vibecap capture --sample pilot-500 [--concurrency 6] [--limit N] [--recapture]
    vibecap lighthouse --sample pilot-500 [--perf] [--limit N]
    vibecap effort --sample pilot-500 [--limit N] [--force]
    vibecap export                                    Parquet catalog
    vibecap report methods                            docs/methodology/generated/
    vibecap gallery build [--sample S]                browsable HTML gallery on the archive
    vibecap gallery serve [--port 8765]               localhost server: gallery + WACZ replay

Heavy modules (capture, effort, lighthouse, duckdb) are imported lazily so that
`vibecap sources` etc. work even while other parts are still being built.
"""
from __future__ import annotations

import inspect
import json
import os
import subprocess
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from . import config

app = typer.Typer(add_completion=False, no_args_is_help=True, help="Vibe-coded apps dataset pipeline")
frame_app = typer.Typer(no_args_is_help=True, help="Sampling frame")
sample_app = typer.Typer(no_args_is_help=True, help="Seeded samples")
report_app = typer.Typer(no_args_is_help=True, help="Generated documentation")
gallery_app = typer.Typer(no_args_is_help=True, help="Browsable HTML gallery of the captures")
analyze_app = typer.Typer(no_args_is_help=True, help="Phase 2 value analyses")
app.add_typer(frame_app, name="frame")
app.add_typer(sample_app, name="sample")
app.add_typer(report_app, name="report")
app.add_typer(gallery_app, name="gallery")
app.add_typer(analyze_app, name="analyze")
geo_app = typer.Typer(no_args_is_help=True, help="Regional reachability and performance")
app.add_typer(geo_app, name="geo")
console = Console(width=None if os.isatty(1) else 160)


def _table(title: str, cols: list[str], rows) -> None:
    t = Table(title=title, show_lines=False)
    for c in cols:
        t.add_column(c, overflow="fold")
    for r in rows:
        t.add_row(*["" if v is None else str(v) for v in r])
    console.print(t)


# ----------------------------------------------------------------------- discovery
@app.command()
def sources():
    """List discovery modules/adapters and whether they load."""
    from .discovery.registry import module_status
    rows = []
    for m in module_status():
        if m["sources"]:
            for s, ch, desc in zip(m["sources"], m["channels"], m["descriptions"]):
                rows.append((m["module"], "ok", s, ch, (desc or "")[:90]))
        else:
            rows.append((m["module"], m["status"], "", "", m["error"] or ""))
    _table("discovery sources", ["module", "status", "SOURCE", "channel", "description / error"], rows)


@app.command()
def discover(source: str = typer.Argument(..., help="SOURCE string, module name, or 'all'"),
             limit: Optional[int] = typer.Option(None, help="max sightings per adapter (testing)"),
             opt: list[str] = typer.Option([], "--opt", help="adapter option key=value (value parsed as JSON "
                                                              "if possible), e.g. --opt enrich=true; repeatable")):
    """Run discovery adapter(s) inside provenance runs."""
    params = {}
    for o in opt:
        k, _, v = o.partition("=")
        try:
            params[k] = json.loads(v)
        except ValueError:
            params[k] = v
    from .discovery.base import run_adapter
    from .discovery.registry import all_adapters, get
    if source == "all":
        adapters = all_adapters()
    else:
        try:
            adapters = get(source)
        except KeyError:
            console.print(f"[red]unknown or unloadable source {source!r}[/red]; see `vibecap sources`")
            raise typer.Exit(2)
    failed = 0
    for a in adapters:
        console.print(f"[bold]discover[/bold] {a.SOURCE} (limit={limit})")
        try:
            rid = run_adapter(a, limit=limit, **params)
            _print_run(rid)
        except Exception as e:  # run_adapter already recorded status=failed
            failed += 1
            console.print(f"[red]{a.SOURCE} failed:[/red] {type(e).__name__}: {e}")
    if failed:
        # keep going through the remaining adapters of a module; report at the end
        console.print(f"[yellow]{failed} adapter(s) failed[/yellow]")
        if source != "all":
            raise typer.Exit(1)


def _print_run(run_id: str) -> None:
    from .state import connect
    con = connect()
    try:
        r = con.execute("SELECT status, counts_json FROM runs WHERE run_id=?", (run_id,)).fetchone()
    finally:
        con.close()
    console.print(f"  run {run_id}: {r['status']} {r['counts_json']}")


# ----------------------------------------------------------------------- frame
@frame_app.command("stats")
def frame_stats():
    """Counts per source, platform, channel and exclusion reason."""
    from .state import connect
    con = connect()
    try:
        tot = con.execute("SELECT COUNT(*), SUM(eligible), SUM(is_control), SUM(n_sources>1) FROM apps").fetchone()
        console.print(f"apps: {tot[0]}  eligible: {tot[1] or 0}  controls: {tot[2] or 0}  multi-source: {tot[3] or 0}  "
                      f"sightings: {con.execute('SELECT COUNT(*) FROM discoveries').fetchone()[0]}")
        _table("by source", ["source", "channel", "sightings", "unique apps", "excluded sightings", "last found"],
               con.execute("SELECT source, channel, COUNT(*), COUNT(DISTINCT app_id), SUM(excluded_reason IS NOT NULL), "
                           "MAX(found_at) FROM discoveries GROUP BY 1,2 ORDER BY 3 DESC").fetchall())
        _table("eligible apps by platform", ["platform", "apps", "with repo", "controls"],
               con.execute("SELECT COALESCE(platform,'unknown'), COUNT(*), SUM(repo_url IS NOT NULL), SUM(is_control) "
                           "FROM apps WHERE eligible=1 GROUP BY 1 ORDER BY 2 DESC").fetchall())
        _table("excluded apps", ["reason", "apps"],
               con.execute("SELECT excluded_reason, COUNT(*) FROM apps WHERE eligible=0 GROUP BY 1 ORDER BY 2 DESC").fetchall())
        _table("samples", ["sample", "apps", "strata"],
               con.execute("SELECT sample_name, COUNT(*), COUNT(DISTINCT stratum) FROM samples GROUP BY 1").fetchall())
        _table("captures", ["status", "n"],
               con.execute("SELECT status, COUNT(*) FROM captures GROUP BY 1 ORDER BY 2 DESC").fetchall())
    finally:
        con.close()


@frame_app.command("rebuild")
def frame_rebuild(yes: bool = typer.Option(False, "--yes", help="really rewrite app_ids and the apps table")):
    """Recompute app_id for every discovery (after an ids.py rule change) and rebuild
    the apps table from the append-only discoveries log, in discovery order.
    Samples/captures that reference old app_ids are reported, not rewritten."""
    from .ids import app_id as mk, host_of, platform_from_host
    from .provenance import run
    from .state import connect, upsert_app
    if not yes:
        console.print("[yellow]dry run; pass --yes to rewrite[/yellow]")
    with run("rebuild_frame", None, apply=yes) as r:
        con = connect()
        try:
            rows = con.execute("SELECT discovery_id, source, channel, app_id, url, platform, excluded_reason, meta_json "
                               "FROM discoveries ORDER BY discovery_id").fetchall()
            changed = [(mk(x["url"]), x["discovery_id"]) for x in rows if mk(x["url"]) != x["app_id"]]
            r.count("discoveries", len(rows))
            r.count("app_id_changed", len(changed))
            old_ids = {x["app_id"] for x in rows}
            orphan = con.execute("SELECT COUNT(*) FROM samples").fetchone()[0]
            console.print(f"{len(changed)} of {len(rows)} discoveries change app_id; samples rows present: {orphan}")
            if yes:
                con.executemany("UPDATE discoveries SET app_id=? WHERE discovery_id=?", changed)
                repo = {row[0]: row[1] for row in con.execute("SELECT app_id, repo_url FROM apps")}
                con.execute("DELETE FROM apps")
                for x in con.execute("SELECT * FROM discoveries ORDER BY discovery_id").fetchall():
                    ph = platform_from_host(x["url"])
                    upsert_app(con, app_id=x["app_id"], url=x["url"], host=host_of(x["url"]),
                               platform=x["platform"] or ph,
                               platform_evidence="host_suffix" if ph else ("source" if x["platform"] else None),
                               source=x["source"], channel=x["channel"], repo_url=repo.get(x["app_id"]),
                               is_control=x["channel"] == "control", excluded_reason=x["excluded_reason"])
                con.commit()
                n_apps = con.execute("SELECT COUNT(*) FROM apps").fetchone()[0]
                r.count("apps_after", n_apps)
                r.count("apps_before", len(old_ids))
                console.print(f"apps: {len(old_ids)} -> {n_apps}")
        finally:
            con.close()


# ----------------------------------------------------------------------- sampling
@sample_app.command("pilot")
def sample_pilot(name: str = typer.Option("pilot-500", help="sample name"),
                 seed: Optional[int] = typer.Option(None, help="RNG seed (default: from the YAML)"),
                 design: Optional[str] = typer.Option(None, help="design YAML (default: samples/<name>.yaml)"),
                 dry_run: bool = typer.Option(False, "--dry-run", help="show allocation, write nothing"),
                 replace: bool = typer.Option(False, "--replace", help="redraw an existing sample")):
    """Draw the seeded stratified pilot sample."""
    from .sample import sample, summary_table
    try:
        plan = sample(design or name, name=name, seed=seed, dry_run=dry_run, replace=replace)
    except RuntimeError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(1)
    console.print(summary_table(plan))
    if dry_run:
        console.print("[yellow]dry run: nothing written[/yellow]")


def _sample_targets(sample_name: str, *, statuses_done=("ok", "partial", "dead", "login_wall", "blocked", "not_frontend"),
                    recapture: bool = False, limit: Optional[int] = None) -> list[dict]:
    from .state import connect
    con = connect()
    try:
        rows = con.execute("""
            SELECT s.app_id, a.url, a.platform, s.stratum, s.weight, s.draw_rank,
                   (SELECT c.status FROM captures c WHERE c.app_id=s.app_id
                    ORDER BY COALESCE(c.finished_at,c.started_at) DESC LIMIT 1) AS last_status
            FROM samples s JOIN apps a USING(app_id) WHERE s.sample_name=? ORDER BY s.draw_rank""",
                           (sample_name,)).fetchall()
    finally:
        con.close()
    if not rows:
        console.print(f"[red]sample {sample_name!r} is empty or does not exist[/red]")
        raise typer.Exit(1)
    out = [dict(r) | {"sample_name": sample_name} for r in rows
           if recapture or r["last_status"] not in statuses_done]
    return out[:limit] if limit else out


def _call_flex(fn, first_value_by_name: dict, **kw):
    """Call a function written by another module owner whose exact signature may
    vary: pass the first positional argument chosen by its parameter name and
    only the keyword arguments it accepts."""
    sig = inspect.signature(fn)
    params = list(sig.parameters.values())
    accepts_var_kw = any(p.kind == p.VAR_KEYWORD for p in params)
    args = []
    if params and params[0].kind in (params[0].POSITIONAL_ONLY, params[0].POSITIONAL_OR_KEYWORD):
        pname = params[0].name
        val = first_value_by_name.get(pname, first_value_by_name["*"])
        args.append(val)
        kw.pop(pname, None)
    kw = {k: v for k, v in kw.items() if v is not None and (accepts_var_kw or k in sig.parameters)}
    return fn(*args, **kw)


@app.command()
def capture(sample: str = typer.Option(..., "--sample", help="sample name, e.g. pilot-500"),
            concurrency: int = typer.Option(6, help="parallel captures"),
            limit: Optional[int] = typer.Option(None, help="capture at most N apps (in draw order)"),
            recapture: bool = typer.Option(False, help="also re-capture apps that already have a final capture")):
    """Capture sampled apps (browsertrix WACZ + live instrumentation)."""
    try:
        from .capture.worker import capture_many
    except Exception as e:
        console.print(f"[red]capture worker not available:[/red] {type(e).__name__}: {e}")
        raise typer.Exit(1)
    targets = _sample_targets(sample, recapture=recapture, limit=limit)
    console.print(f"capturing {len(targets)} apps from {sample} (concurrency={concurrency})")
    if not targets:
        return
    # worker API: capture_many(app_ids, concurrency, sample_name, force, ...) -> {run_id, results}
    res = capture_many([t["app_id"] for t in targets], concurrency=concurrency, sample_name=sample,
                       force=recapture)
    if isinstance(res, dict) and "results" in res:
        from collections import Counter
        console.print({"run_id": res.get("run_id"),
                       "status": dict(Counter(v["status"] for v in res["results"].values()))})
        return
    console.print(res if res is not None else "done")


@app.command()
def lighthouse(sample: str = typer.Option(..., "--sample"),
               perf: bool = typer.Option(False, "--perf", help="performance category, strictly serial, live"),
               form_factor: str = typer.Option("desktop", help="desktop | mobile | both"),
               concurrency: int = typer.Option(4, help="parallel runs for non-perf categories (ignored with --perf)"),
               limit: Optional[int] = typer.Option(None),
               force: bool = typer.Option(False, help="re-run even if a report exists")):
    """Run Lighthouse on ok/partial captures of a sample."""
    caps = _sample_captures(sample, limit=limit)
    # file names written by vibecap.capture.lighthouse
    fname = f"lighthouse_{'perf_' if perf else ''}{'desktop' if form_factor == 'both' else form_factor}.json.zst"
    if not force:
        caps = [c for c in caps if not (Path(c["capture_dir"]) / "derived" / fname).exists()]
    console.print(f"lighthouse ({'perf, serial' if perf else 'a11y/bp/seo'}) on {len(caps)} captures")
    if not caps:
        return
    try:
        from .capture import lighthouse as lhmod  # owned by the capture module, if it exists
        fn = lhmod.run_many
        res = fn(caps, perf=perf, form_factor=form_factor, concurrency=1 if perf else concurrency,
                 sample_name=sample)
        console.print(res if res is not None else "done")
        return
    except (ImportError, AttributeError):
        pass
    _lighthouse_fallback(caps, sample=sample, perf=perf, form_factor=form_factor,
                         concurrency=1 if perf else concurrency, fname=fname)


def _chromium_path() -> str:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        return p.chromium.executable_path


def _lighthouse_fallback(caps, *, sample, perf, form_factor, concurrency, fname):
    """Minimal built-in runner: live Lighthouse CLI against final_url, output
    zstd JSON {mode, categories, form_factor, lhr} into derived/."""
    import concurrent.futures as cf

    import zstandard

    from .provenance import run
    lh = config.PIPELINE_DIR / "node_modules" / ".bin" / "lighthouse"
    cats = "performance" if perf else "accessibility,best-practices,seo"
    env = dict(os.environ, CHROME_PATH=_chromium_path(), PATH=f"{config.NODE_BIN}:{os.environ.get('PATH', '')}")
    with run("lighthouse", None, sample_name=sample, perf=perf, form_factor=form_factor, categories=cats,
             concurrency=concurrency, lighthouse_version=config.CAPTURE["lighthouse_version"], mode="live") as r:
        def one(c):
            url = c["final_url"] or c["url"]
            cmd = [str(lh), url, "--output=json", "--output-path=stdout", f"--only-categories={cats}", "--quiet",
                   "--chrome-flags=--headless=new --no-sandbox", "--max-wait-for-load=45000"]
            if form_factor == "desktop":
                cmd.append("--preset=desktop")
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=240, env=env)
            if p.returncode != 0 or not p.stdout.strip().startswith("{"):
                return c, f"exit {p.returncode}: {p.stderr[-300:]}"
            out = {"mode": "live", "categories": cats.split(","), "form_factor": form_factor, "lhr": json.loads(p.stdout)}
            dst = Path(c["capture_dir"]) / "derived" / fname
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(zstandard.ZstdCompressor(level=10).compress(json.dumps(out).encode()))
            return c, None
        with cf.ThreadPoolExecutor(max_workers=max(1, concurrency)) as ex:
            for c, err in ex.map(one, caps):
                if err:
                    r.exclude("lighthouse_failed")
                    r.note(f"{c['capture_id']}: {err}")
                    console.print(f"[red]{c['capture_id']}[/red] {err[:120]}")
                else:
                    r.count("lighthouse_ok")
        console.print(dict(r.counts) | {"failed": r.excluded.get("lighthouse_failed", 0)})


def _sample_captures(sample: str, *, limit: Optional[int] = None) -> list[dict]:
    """Latest ok/partial capture per sampled app."""
    from .state import connect
    con = connect()
    try:
        rows = con.execute("""
            SELECT c.* FROM samples s JOIN captures c ON c.app_id = s.app_id
            WHERE s.sample_name=? AND c.status IN ('ok','partial') AND c.capture_dir IS NOT NULL
              AND c.capture_id = (SELECT c2.capture_id FROM captures c2 WHERE c2.app_id=s.app_id
                                  AND c2.status IN ('ok','partial')
                                  ORDER BY COALESCE(c2.finished_at,c2.started_at) DESC LIMIT 1)
            ORDER BY s.draw_rank""", (sample,)).fetchall()
    finally:
        con.close()
    rows = [dict(r) for r in rows]
    return rows[:limit] if limit else rows


@app.command()
def effort(sample: str = typer.Option(..., "--sample"),
           limit: Optional[int] = typer.Option(None),
           force: bool = typer.Option(False, help="recompute existing rows")):
    """Compute build-effort proxy features for each ok/partial capture of a sample."""
    try:
        from .effort import features as fmod
    except Exception as e:
        console.print(f"[red]effort features not available:[/red] {type(e).__name__}: {e}")
        raise typer.Exit(1)
    from .catalog import ensure_effort_table
    from .provenance import run
    from .state import connect, now
    caps = _sample_captures(sample)
    version = str(getattr(fmod, "FEATURES_VERSION", getattr(fmod, "VERSION", "unversioned")))
    with run("effort", None, sample_name=sample, features_version=version, force=force, limit=limit) as r:
        con = connect()
        try:
            ensure_effort_table(con)
            done = {x[0] for x in con.execute("SELECT capture_id FROM effort_features")}
            todo = [c for c in caps if force or c["capture_id"] not in done]
            todo = todo[:limit] if limit else todo
            console.print(f"effort features for {len(todo)} captures ({len(caps) - len(todo)} skipped)")
            for c in todo:
                try:
                    feats = _call_flex(fmod.compute_features,
                                       {"capture": c, "row": c, "capture_row": c, "*": Path(c["capture_dir"])})
                except Exception as e:
                    r.exclude("features_error")
                    r.note(f"{c['capture_id']}: {type(e).__name__}: {e}")
                    continue
                con.execute("INSERT OR REPLACE INTO effort_features(capture_id,app_id,run_id,computed_at,features_version,"
                            "features_json) VALUES (?,?,?,?,?,?)",
                            (c["capture_id"], c["app_id"], r.run_id, now(), version, json.dumps(feats, default=str)))
                r.count("features_ok")
            con.commit()
        finally:
            con.close()
        console.print(dict(r.counts) | {"excluded": dict(r.excluded)})


# ----------------------------------------------------------------------- catalog / report
@app.command()
def export(out: Optional[Path] = typer.Option(None, help="catalog dir (default config.CATALOG_DIR)")):
    """Export state + derived summaries to hive-partitioned Parquet (DuckDB)."""
    from .catalog import export as do_export
    m = do_export(out)
    console.print_json(json.dumps(m))


@report_app.command("methods")
def report_methods(out: Optional[Path] = typer.Option(None, help="output dir (default docs/methodology/generated)"),
                   methods_md: Optional[Path] = typer.Option(None, help="METHODS.md to fill (default docs/methodology/METHODS.md)"),
                   fill: bool = typer.Option(True, help="fill <!--n:key--> spans in METHODS.md")):
    """Generate methods numbers, flow diagram and fill METHODS.md placeholders."""
    from .report import methods
    res = methods(out, fill=fill, methods_path=methods_md)
    console.print_json(json.dumps(res))


@gallery_app.command("build")
def gallery_build(sample: Optional[str] = typer.Option(None, "--sample", help="only apps in this sample"),
                  out: Optional[Path] = typer.Option(None, help="output dir (default ARCHIVE_ROOT/gallery)"),
                  do_export: bool = typer.Option(True, "--export/--no-export", help="refresh the Parquet catalog first"),
                  thumbs: bool = typer.Option(True, "--thumbs/--no-thumbs", help="make missing thumbnails")):
    """Write gallery/index.html + data.js + thumbnails (latest capture of every captured app)."""
    from .gallery import build
    res = build(out, sample=sample, export_first=do_export, thumbs=thumbs, progress=console.print)
    console.print_json(json.dumps(res))
    console.print(f"open: file://{res['gallery']}   or   vibecap gallery serve")


@gallery_app.command("serve")
def gallery_serve(port: int = typer.Option(8765, help="port"),
                  host: str = typer.Option("127.0.0.1", help="bind address (keep localhost; share via tailscale serve/funnel)"),
                  auth: bool = typer.Option(True, "--auth/--no-auth", help="require a named account (no-auth: this machine only)")):
    """Serve the gallery, WACZ replay and inert HTML views; sign-in required unless --no-auth."""
    from .gallery import serve
    serve(host=host, port=port, auth=auth)


@gallery_app.command("user")
def gallery_user(action: str = typer.Argument(..., help="add | remove | list"),
                 name: Optional[str] = typer.Argument(None, help="account name, e.g. jdoe"),
                 note: str = typer.Option("", help="who this is / affiliation (stored with the account)")):
    """Manage gallery accounts (one per person). `add` prints a new random password once."""
    from .gallery import access
    if action == "list":
        for n, u in access.load_users().items():
            console.print(f"{n}\t{u.get('created', '')}\t{u.get('note', '')}")
    elif action == "add" and name:
        pw = access.add_user(name, note)
        console.print(f"account [bold]{name.lower()}[/bold] password: [bold]{pw}[/bold]  (shown once; adding again resets it)")
    elif action == "remove" and name:
        console.print("removed" if access.remove_user(name) else "no such account")
    else:
        raise typer.BadParameter("use: add <name> | remove <name> | list")


def _progress_once(sample: str, log: Optional[Path], with_lighthouse: bool = False) -> None:
    import datetime as dt
    from .state import connect
    con = connect()
    try:
        rows = con.execute("""
            SELECT s.app_id,
                   (SELECT c.status FROM captures c WHERE c.app_id=s.app_id
                     ORDER BY COALESCE(c.finished_at,c.started_at) DESC LIMIT 1) AS status,
                   (SELECT c.capture_dir FROM captures c WHERE c.app_id=s.app_id
                     ORDER BY COALESCE(c.finished_at,c.started_at) DESC LIMIT 1) AS cdir
            FROM samples s WHERE s.sample_name=?""", (sample,)).fetchall()
        since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=1)).isoformat()
        last_hour = con.execute("""SELECT COUNT(*) FROM captures c JOIN samples s
              ON s.app_id=c.app_id AND s.sample_name=? WHERE c.finished_at >= ?""",
                                (sample, since)).fetchone()[0]
    finally:
        con.close()
    if not rows:
        console.print(f"[red]no sample named {sample}[/]")
        return
    from collections import Counter
    st = Counter(r["status"] or "not yet" for r in rows)
    n = len(rows)
    done = sum(v for k, v in st.items() if k in ("ok", "partial", "dead", "login_wall", "blocked", "not_frontend"))
    left = n - done
    good = [r for r in rows if r["status"] in ("ok", "partial") and r["cdir"]]
    stages = [ln for ln in log.read_text(errors="replace").splitlines()
              if ln.startswith("=== ")] if log and log.exists() else []
    # counting Lighthouse reports stats thousands of files on the HDD: only while it runs
    lh_now = with_lighthouse or (stages and "lighthouse" in stages[-1])
    lh = {k: sum((Path(r["cdir"]) / "derived" / f).exists() for r in good)
          for k, f in (("a11y", "lighthouse_desktop.json.zst"), ("perf", "lighthouse_perf_desktop.json.zst"))
          } if lh_now else None
    console.rule(f"{sample}   {dt.datetime.now():%a %H:%M}")
    console.print(f"captured  {done:>6,} / {n:,}  ({100*done/n:.0f}%)   left {left:,}   "
                  f"last hour {last_hour:,}" + (f"   ETA ~{left/last_hour:.0f} h" if last_hour and left else ""))
    console.print("statuses  " + "  ".join(f"{k} {v:,}" for k, v in st.most_common()))
    console.print(f"usable    {len(good):,} ok/partial" +
                  (f"   lighthouse a11y {lh['a11y']:,}   perf {lh['perf']:,}" if lh else ""))
    if stages:
        console.print(f"stage     {stages[-1][4:]}")


@app.command()
def progress(sample: str = typer.Option("main-1", "--sample"),
             log: Optional[Path] = typer.Option(None, help="runner log (default console/<sample>.log)"),
             watch: int = typer.Option(0, help="refresh every N seconds (Ctrl-C to stop)"),
             lighthouse: bool = typer.Option(False, "--lighthouse", help="also count Lighthouse reports (slow)")):
    """How far a sample's capture and Lighthouse runs are."""
    import time
    if log is None:
        log = config.WORK_ROOT / "console" / f"{sample.replace('-', '')}.log"
    while True:
        _progress_once(sample, log, with_lighthouse=lighthouse)
        if not watch:
            break
        time.sleep(watch)


def _catalog_con():
    import duckdb
    con = duckdb.connect()
    con.execute((config.CATALOG_DIR / "views.sql").read_text())
    return con


@analyze_app.command("core")
def analyze_core(split: str = typer.Option("explore", help="explore | confirm | all"),
                 out: Optional[Path] = typer.Option(None, help="report dir (default docs/analysis/core_v1[_<split>])"),
                 workers: int = typer.Option(8, help="processes for feature extraction")):
    """Core value metrics: per-app features, then between-platform statistics and a report."""
    import datetime as dt
    from .analysis import core, features
    con = _catalog_con()
    frame = core.load_frame(con)
    caps = con.execute("SELECT capture_id, capture_dir FROM captures").df()
    caps = caps[caps["capture_id"].isin(set(frame["capture_id"]))]
    feats = features.build(caps, workers=workers, progress=console.print)
    d = core.derive(frame, feats)
    if split != "all":
        d = d[d["split"] == split]
    console.print(f"analysing {len(d):,} apps ({split}) in {d['grp'].nunique()} groups")
    res = core.analyse(d)
    if out is None:
        out = config.PIPELINE_DIR.parent / "docs" / "analysis" / ("core_v1" if split == "explore" else f"core_v1_{split}")
    meta = {"generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "git": config.git_commit(), "config_hash": config.CONFIG_HASH, "split": split,
            "n_apps": int(len(d)), "feature_version": features.FEATURE_VERSION}
    rep = core.write_report(res, out, meta)
    (out / "results.json").write_text(json.dumps({"meta": meta, **res}, default=float, indent=1))
    console.print(f"report: {rep}")


@geo_app.command("sample")
def geo_sample(run: str = typer.Option("geo-1", "--run"), per: int = typer.Option(50, help="apps per group")):
    """Draw the regional sample: equal numbers of analysable apps per platform group."""
    from . import geo
    from .analysis import core
    p = geo.draw_sample(core.load_frame(_catalog_con()), run, per=per)
    console.print(json.loads((p.parent / "sample.json").read_text()))


@geo_app.command("run")
def geo_run(region: str = typer.Option(..., "--region", help="label, e.g. ng-los"),
            expect: str = typer.Option(..., "--expect", help="expected Cloudflare trace loc, e.g. NG"),
            run: str = typer.Option("geo-1", "--run"), concurrency: int = typer.Option(6),
            limit: Optional[int] = typer.Option(None)):
    """Load every sampled app once from the current network exit (set the exit node first)."""
    from . import geo
    out = geo.run_region(run, region, expect, concurrency=concurrency, limit=limit, progress=console.print)
    console.print(f"done: {out}")


@geo_app.command("dns-probe")
def geo_dns_probe(run: str = typer.Option("geo-1", "--run")):
    """China DNS-injection probe for the sampled apps' hosting domains and common third-party hosts."""
    import pandas as pd
    from urllib.parse import urlsplit
    from . import geo
    apps = pd.read_csv(geo.GEO_DIR / run / "apps.csv")
    hosts = []
    for g, sub in apps.groupby("grp"):       # five real app hosts per platform
        hosts += [urlsplit(u).hostname for u in sub["url"].head(5) if urlsplit(u).hostname]
    res = geo.dns_probe(sorted(set(hosts)) + list(geo.THIRD_PARTY))
    host_grp = {urlsplit(u).hostname: g for u, g in zip(apps["url"], apps["grp"])}
    for r in res["rows"]:
        r["grp"] = host_grp.get(r["name"])
    out = geo.GEO_DIR / run / "cn_dns_probe.json"
    out.write_text(json.dumps(res, indent=1))
    console.print(f"controls valid: {res['controls_valid']}  targets {res['targets']}")
    for r in res["rows"]:
        console.print(f"  {r['kind']:15} {r['grp'] or '':12} {r['name']:45} injected {r['injected_share']:.0%}")
    console.print(f"saved {out}")


@app.command()
def info():
    """Paths, config hash and git state."""
    console.print({"ARCHIVE_ROOT": str(config.ARCHIVE_ROOT), "WORK_ROOT": str(config.WORK_ROOT),
                   "STATE_DB": str(config.STATE_DB), "CATALOG_DIR": str(config.CATALOG_DIR),
                   "CONFIG_HASH": config.CONFIG_HASH, "git": config.git_commit(), "dirty": config.git_dirty()})


if __name__ == "__main__":
    app()
