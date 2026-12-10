"""`vibecap report methods`: generate the numbers of the methods section.

Everything here is computed from the state DB (runs, discoveries, apps,
samples, captures, effort_features). Nothing is typed by hand. Outputs go to
``docs/methodology/generated/``:

  methods_numbers.md   human-readable tables (sources, flow, exclusions, sample
                       composition, capture outcomes, dates, tool versions,
                       config hashes, runs)
  numbers.json         flat key -> value map used to fill METHODS.md
  flow.json            PRISMA-style nodes/edges per stage and source
  flow.mmd             the same as a mermaid flowchart

``fill_methods()`` replaces every ``<!--n:key-->...<!--/n-->`` span in
docs/methodology/METHODS.md with the current value of ``key``.
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from . import config
from .catalog import ensure_effort_table
from .state import connect, now

DOCS_DIR = config.REPO_DIR / "docs" / "methodology"
GEN_DIR = DOCS_DIR / "generated"
CAPTURE_STATUSES = ("ok", "partial", "dead", "blocked", "login_wall", "not_frontend", "error", "queued", "running")


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")


def _q(con, sql, *a):
    return con.execute(sql, a).fetchall()


def collect(con) -> dict:
    ensure_effort_table(con)
    d: dict = {"generated_at": now(), "config_hash_current": config.CONFIG_HASH, "git_commit": config.git_commit(),
               "git_dirty": config.git_dirty(), "capture_config": config.CAPTURE}

    # ---- discovery per source
    src = []
    for r in _q(con, "SELECT source, channel, COUNT(*) n, COUNT(DISTINCT app_id) u, "
                     "SUM(excluded_reason IS NOT NULL) ex, MIN(found_at) f0, MAX(found_at) f1 "
                     "FROM discoveries GROUP BY source, channel ORDER BY n DESC"):
        runs = _q(con, "SELECT COUNT(*), MIN(started_at), MAX(finished_at), "
                       "GROUP_CONCAT(DISTINCT status) FROM runs WHERE kind='discover' AND source=?", r[0])[0]
        elig = _q(con, "SELECT COUNT(DISTINCT d.app_id) FROM discoveries d JOIN apps a USING(app_id) "
                       "WHERE d.source=? AND a.eligible=1", r[0])[0][0]
        platforms = dict(_q(con, "SELECT COALESCE(platform,'unknown'), COUNT(DISTINCT app_id) FROM discoveries "
                                 "WHERE source=? GROUP BY 1 ORDER BY 2 DESC", r[0]))
        src.append({"source": r[0], "channel": r[1], "sightings": r[2], "unique_apps": r[3], "excluded_sightings": r[4] or 0,
                    "eligible_apps": elig, "first_found": r[5], "last_found": r[6], "n_runs": runs[0],
                    "run_statuses": runs[3], "platforms": platforms})
    d["sources"] = src

    # discovery runs that yielded nothing / failed (also part of the record)
    d["discover_runs"] = [dict(zip(("source", "status", "n", "first", "last"), x)) for x in _q(
        con, "SELECT source, status, COUNT(*), MIN(started_at), MAX(finished_at) FROM runs WHERE kind='discover' "
             "GROUP BY source, status ORDER BY source")]

    # ---- frame
    f = _q(con, "SELECT COUNT(*), SUM(eligible=1), SUM(is_control=1), SUM(eligible=1 AND is_control=0), "
                "SUM(n_sources>1), COUNT(DISTINCT platform) FROM apps")[0]
    d["frame"] = {"unique_apps": f[0] or 0, "eligible": f[1] or 0, "controls": f[2] or 0, "eligible_vibe": f[3] or 0,
                  "multi_source": f[4] or 0, "n_platforms": f[5] or 0,
                  "by_platform": dict(_q(con, "SELECT COALESCE(platform,'unknown'), COUNT(*) FROM apps WHERE eligible=1 "
                                              "GROUP BY 1 ORDER BY 2 DESC")),
                  "by_evidence": dict(_q(con, "SELECT COALESCE(platform_evidence,'none'), COUNT(*) FROM apps GROUP BY 1 ORDER BY 2 DESC"))}
    d["sightings_total"] = _q(con, "SELECT COUNT(*) FROM discoveries")[0][0]

    # ---- exclusions: sighting-level, app-level, and run-level counters
    excl: dict[str, Counter] = {"sighting": Counter(), "app": Counter(), "run": Counter()}
    for reason, n in _q(con, "SELECT excluded_reason, COUNT(*) FROM discoveries WHERE excluded_reason IS NOT NULL GROUP BY 1"):
        excl["sighting"][reason] += n
    for reason, n in _q(con, "SELECT excluded_reason, COUNT(*) FROM apps WHERE eligible=0 GROUP BY 1"):
        excl["app"][reason or "ineligible"] += n
    for kind, source, cj in _q(con, "SELECT kind, source, counts_json FROM runs WHERE counts_json IS NOT NULL"):
        try:
            for reason, n in (json.loads(cj).get("excluded") or {}).items():
                excl["run"][f"{kind}:{source or '-'}:{reason}"] += n
        except Exception:
            pass
    d["exclusions"] = {k: dict(v.most_common()) for k, v in excl.items()}

    # ---- samples
    samples = {}
    for (name,) in _q(con, "SELECT DISTINCT sample_name FROM samples ORDER BY 1"):
        strata = []
        for stratum, n, w in _q(con, "SELECT stratum, COUNT(*), AVG(weight) FROM samples WHERE sample_name=? "
                                     "GROUP BY 1 ORDER BY 1", name):
            strata.append({"stratum": stratum, "n_h": n, "weight": w, "N_h": round((w or 0) * n)})
        # latest capture per sampled app
        outcome = Counter()
        by_stratum = defaultdict(Counter)
        for app_id, stratum, status in _q(con, """
            SELECT s.app_id, s.stratum, (SELECT c.status FROM captures c WHERE c.app_id=s.app_id
                                         ORDER BY COALESCE(c.finished_at, c.started_at) DESC LIMIT 1)
            FROM samples s WHERE s.sample_name=?""", name):
            st = status or "not_captured"
            outcome[st] += 1
            by_stratum[stratum][st] += 1
        analysed = _q(con, """SELECT COUNT(DISTINCT c.app_id) FROM captures c JOIN effort_features e USING(capture_id)
                              JOIN samples s ON s.app_id=c.app_id AND s.sample_name=? WHERE c.status IN ('ok','partial')""", name)[0][0]
        run = _q(con, "SELECT run_id, started_at, params_json FROM runs WHERE kind='sample' AND status='ok' AND "
                      "json_extract(params_json,'$.sample_name')=? ORDER BY started_at DESC LIMIT 1", name)
        params = json.loads(run[0][2]) if run else {}
        cap_dates = _q(con, "SELECT MIN(c.started_at), MAX(c.finished_at) FROM captures c JOIN samples s "
                            "ON s.app_id=c.app_id AND s.sample_name=?", name)[0]
        samples[name] = {"n": sum(s["n_h"] for s in strata),
                         "n_counted": sum(s["n_h"] for s in strata if not s["stratum"].split("/")[0] in ("templates", "controls")),
                         "strata": strata, "capture_outcome": dict(outcome),
                         "capture_outcome_by_stratum": {k: dict(v) for k, v in by_stratum.items()},
                         "analysed": analysed, "seed": params.get("seed"), "design_sha256": params.get("design_sha256"),
                         "sample_run_id": run[0][0] if run else None, "drawn_at": run[0][1] if run else None,
                         "capture_first": cap_dates[0], "capture_last": cap_dates[1]}
    d["samples"] = samples

    # ---- captures overall
    d["captures"] = {"by_status": dict(_q(con, "SELECT status, COUNT(*) FROM captures GROUP BY 1 ORDER BY 2 DESC")),
                     "apps_captured": _q(con, "SELECT COUNT(DISTINCT app_id) FROM captures WHERE status NOT IN ('queued','running')")[0][0],
                     "first": _q(con, "SELECT MIN(started_at) FROM captures")[0][0],
                     "last": _q(con, "SELECT MAX(finished_at) FROM captures")[0][0],
                     "protocol_versions": dict(_q(con, "SELECT COALESCE(protocol_version,'?'), COUNT(*) FROM captures GROUP BY 1")),
                     "config_hashes": dict(_q(con, "SELECT COALESCE(config_hash,'?'), COUNT(*) FROM captures GROUP BY 1")),
                     "status_detail_top": [list(x) for x in _q(con, "SELECT status, status_detail, COUNT(*) FROM captures "
                                                                     "WHERE status NOT IN ('ok') GROUP BY 1,2 ORDER BY 3 DESC LIMIT 25")]}
    tv = Counter()
    for (j,) in _q(con, "SELECT tool_versions_json FROM captures WHERE tool_versions_json IS NOT NULL"):
        try:
            for k, v in json.loads(j).items():
                tv[f"{k}={v}"] += 1
        except Exception:
            pass
    d["tool_versions"] = dict(tv.most_common())
    d["effort"] = {"captures_with_features": _q(con, "SELECT COUNT(*) FROM effort_features")[0][0]}

    # ---- runs (provenance)
    d["runs"] = [dict(zip(("kind", "status", "n", "first", "last"), x)) for x in _q(
        con, "SELECT kind, status, COUNT(*), MIN(started_at), MAX(finished_at) FROM runs GROUP BY 1,2 ORDER BY 1,2")]
    d["config_hashes"] = dict(_q(con, "SELECT config_hash, COUNT(*) FROM runs GROUP BY 1 ORDER BY 2 DESC"))
    d["git_commits"] = dict(_q(con, "SELECT git_commit || CASE WHEN git_dirty THEN '+dirty' ELSE '' END, COUNT(*) "
                                    "FROM runs GROUP BY 1 ORDER BY 2 DESC"))
    dr = _q(con, "SELECT MIN(found_at), MAX(found_at) FROM discoveries")[0]
    d["discovery_first"], d["discovery_last"] = dr
    return d


def flat_numbers(d: dict) -> dict:
    n = {"generated_at": d["generated_at"], "config_hash": d["config_hash_current"], "git_commit": d["git_commit"],
         "n_sources": len(d["sources"]), "n_sightings": d["sightings_total"],
         "n_unique_apps": d["frame"]["unique_apps"], "n_eligible": d["frame"]["eligible"],
         "n_eligible_vibe": d["frame"]["eligible_vibe"], "n_controls": d["frame"]["controls"],
         "n_multi_source": d["frame"]["multi_source"], "n_platforms": d["frame"]["n_platforms"],
         "n_excluded_apps": sum(d["exclusions"]["app"].values()),
         "n_excluded_sightings": sum(d["exclusions"]["sighting"].values()),
         "discovery_first": (d["discovery_first"] or "n/a")[:10], "discovery_last": (d["discovery_last"] or "n/a")[:10],
         "capture_first": (d["captures"]["first"] or "n/a")[:10], "capture_last": (d["captures"]["last"] or "n/a")[:10],
         "n_captures": sum(d["captures"]["by_status"].values()), "n_apps_captured": d["captures"]["apps_captured"],
         "n_analysed": d["effort"]["captures_with_features"],
         "protocol_version": config.CAPTURE["protocol_version"], "browsertrix_image": config.CAPTURE["browsertrix_image"].split("@")[0],
         "lighthouse_version": config.CAPTURE["lighthouse_version"], "axe_version": config.CAPTURE["axe_version"],
         "chromium": config.CAPTURE["chromium"], "max_pages_per_app": config.CAPTURE["max_pages_per_app"],
         "size_limit_mb": config.CAPTURE["size_limit_bytes"] // 1_000_000, "time_limit_s": config.CAPTURE["time_limit_s"],
         "post_load_wait_s": config.CAPTURE["post_load_wait_s"], "second_snapshot_delay_s": config.CAPTURE["second_snapshot_delay_s"],
         "viewport_desktop": "x".join(map(str, config.CAPTURE["viewports"]["desktop"])),
         "viewport_mobile": "x".join(map(str, config.CAPTURE["viewports"]["mobile"])),
         "discovery_min_interval_s": config.DISCOVERY_MIN_INTERVAL_S}
    for st in CAPTURE_STATUSES:
        n[f"n_captures_{st}"] = d["captures"]["by_status"].get(st, 0)
    for name, s in d["samples"].items():
        k = _slug(name)
        n[f"{k}_n"] = s["n"]
        n[f"{k}_n_counted"] = s["n_counted"]
        n[f"{k}_seed"] = s["seed"]
        n[f"{k}_analysed"] = s["analysed"]
        n[f"{k}_drawn_at"] = (s["drawn_at"] or "n/a")[:10]
        for st, c in s["capture_outcome"].items():
            n[f"{k}_{st}"] = c
        fams = {x["stratum"].split("/")[0] for x in s["strata"]} | {"templates", "controls"}
        for fam in sorted(fams):
            n[f"{k}_{fam}"] = sum(x["n_h"] for x in s["strata"] if x["stratum"].split("/")[0] == fam)
    return n


# --------------------------------------------------------------------------- outputs
def _md_table(rows: list[dict], cols: list[str]) -> str:
    if not rows:
        return "_none_\n"
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        out.append("| " + " | ".join("" if r.get(c) is None else str(r.get(c)) for c in cols) + " |")
    return "\n".join(out) + "\n"


def render_md(d: dict) -> str:
    L = [f"# Methods numbers (generated)\n",
         f"Generated {d['generated_at']} by `vibecap report methods` from the state DB. "
         f"Do not edit by hand. Git {d['git_commit']}{' (dirty)' if d['git_dirty'] else ''}, "
         f"current config hash `{d['config_hash_current']}`.\n",
         "## 1. Discovery by source\n",
         _md_table(d["sources"], ["source", "channel", "sightings", "unique_apps", "eligible_apps", "excluded_sightings",
                                  "first_found", "last_found", "n_runs", "run_statuses"]),
         "\nDiscovery runs by status (includes sources that yielded nothing):\n",
         _md_table(d["discover_runs"], ["source", "status", "n", "first", "last"]),
         "\n## 2. Sampling frame\n",
         f"- Sightings (all sources, not deduplicated): **{d['sightings_total']}**",
         f"- Unique apps after deduplication by app identity: **{d['frame']['unique_apps']}** "
         f"({d['frame']['multi_source']} found by more than one source)",
         f"- Eligible: **{d['frame']['eligible']}** (vibe-coded {d['frame']['eligible_vibe']}, controls {d['frame']['controls']} total)",
         f"- Platforms: {d['frame']['n_platforms']}",
         f"- Discovery window: {d['discovery_first']} to {d['discovery_last']}\n",
         _md_table([{"platform": k, "eligible_apps": v} for k, v in d["frame"]["by_platform"].items()], ["platform", "eligible_apps"]),
         "\nPlatform attribution evidence:\n",
         _md_table([{"evidence": k, "apps": v} for k, v in d["frame"]["by_evidence"].items()], ["evidence", "apps"]),
         "\n## 3. Exclusions\n"]
    for lvl, title in (("sighting", "Sighting-level (recorded, not eligible)"), ("app", "App-level (frame)"),
                       ("run", "Run counters (kind:source:reason)")):
        L.append(f"**{title}**\n")
        L.append(_md_table([{"reason": k, "n": v} for k, v in d["exclusions"][lvl].items()], ["reason", "n"]))
    L.append("\n## 4. Samples\n")
    for name, s in d["samples"].items():
        L.append(f"### {name}\n")
        L.append(f"Seed {s['seed']}, design sha256 `{(s['design_sha256'] or '')[:12]}`, drawn {s['drawn_at']} "
                 f"(run `{s['sample_run_id']}`). {s['n']} apps, {s['n_counted']} counted toward the target.\n")
        rows = []
        for x in s["strata"]:
            oc = s["capture_outcome_by_stratum"].get(x["stratum"], {})
            rows.append({**x, "weight": f"{x['weight']:.2f}" if x["weight"] else "", **{st: oc.get(st, 0) for st in
                         ("ok", "partial", "dead", "blocked", "login_wall", "not_frontend", "error", "not_captured")}})
        L.append(_md_table(rows, ["stratum", "N_h", "n_h", "weight", "ok", "partial", "dead", "blocked", "login_wall", "not_frontend",
                                  "error", "not_captured"]))
        L.append(f"\nCapture outcome: {json.dumps(s['capture_outcome'])}; analysed (effort features): {s['analysed']}; "
                 f"captures {s['capture_first']} to {s['capture_last']}.\n")
    c = d["captures"]
    L += ["\n## 5. Captures\n", _md_table([{"status": k, "n": v} for k, v in c["by_status"].items()], ["status", "n"]),
          f"\nApps captured: {c['apps_captured']}; window {c['first']} to {c['last']}.\n",
          "Protocol versions: " + json.dumps(c["protocol_versions"]) + "  ",
          "Config hashes on captures: " + json.dumps(c["config_hashes"]) + "\n",
          "Most frequent non-ok status details:\n",
          _md_table([dict(zip(("status", "detail", "n"), x)) for x in c["status_detail_top"]], ["status", "detail", "n"]),
          "\n## 6. Tool versions (as recorded on captures)\n",
          _md_table([{"tool=version": k, "captures": v} for k, v in d["tool_versions"].items()], ["tool=version", "captures"]),
          "\nPinned in config: " + ", ".join(f"{k}={v}" for k, v in d["capture_config"].items()
                                             if k in ("browsertrix_image", "lighthouse_version", "axe_version", "chromium", "protocol_version")) + "\n",
          "\n## 7. Provenance\n", _md_table(d["runs"], ["kind", "status", "n", "first", "last"]),
          "\nConfig hashes across runs: " + json.dumps(d["config_hashes"]) + "  ",
          "Git commits across runs: " + json.dumps(d["git_commits"]) + "\n"]
    return "\n".join(L)


def flow(d: dict) -> dict:
    nodes, edges = [], []

    def node(i, label, n):
        nodes.append({"id": i, "label": label, "n": n})

    node("frame", "Unique apps (deduplicated)", d["frame"]["unique_apps"])
    for s in d["sources"]:
        sid = "src_" + _slug(s["source"])
        node(sid, f"{s['source']} sightings", s["sightings"])
        edges.append({"from": sid, "to": "frame", "n": s["unique_apps"]})
    node("eligible", "Eligible", d["frame"]["eligible"])
    edges.append({"from": "frame", "to": "eligible", "n": d["frame"]["eligible"]})
    node("excluded", "Excluded (frame)", sum(d["exclusions"]["app"].values()))
    edges.append({"from": "frame", "to": "excluded", "n": sum(d["exclusions"]["app"].values())})
    for name, s in d["samples"].items():
        k = _slug(name)
        node(f"{k}_sampled", f"Sampled: {name}", s["n"])
        edges.append({"from": "eligible", "to": f"{k}_sampled", "n": s["n"]})
        for st, c in sorted(s["capture_outcome"].items()):
            node(f"{k}_{st}", f"{name}: {st}", c)
            edges.append({"from": f"{k}_sampled", "to": f"{k}_{st}", "n": c})
        node(f"{k}_analysed", f"{name}: analysed", s["analysed"])
        for st in ("ok", "partial"):
            if st in s["capture_outcome"]:
                edges.append({"from": f"{k}_{st}", "to": f"{k}_analysed", "n": None})
    return {"generated_at": d["generated_at"], "nodes": nodes, "edges": edges}


def mermaid(fl: dict) -> str:
    L = ["flowchart TD"]
    for n in fl["nodes"]:
        L.append(f'  {n["id"]}["{n["label"]}<br/>n = {n["n"]}"]')
    for e in fl["edges"]:
        lab = f'|{e["n"]}|' if e["n"] is not None else ""
        L.append(f'  {e["from"]} -->{lab} {e["to"]}')
    return "\n".join(L) + "\n"


_SPAN = re.compile(r"<!--n:([a-zA-Z0-9_]+)-->(.*?)<!--/n-->", re.S)


def fill_methods(numbers: dict, path: Path | None = None) -> tuple[int, list[str]]:
    """Replace `<!--n:key-->old<!--/n-->` spans; unknown keys get 'n/a'. Returns (n filled, missing keys)."""
    p = Path(path or DOCS_DIR / "METHODS.md")
    if not p.exists():
        return 0, []
    text = p.read_text()
    missing: list[str] = []

    def sub(m):
        k = m.group(1)
        if k not in numbers or numbers[k] is None:
            missing.append(k)
            v = "n/a"
        else:
            v = numbers[k]
            v = f"{v:,}" if isinstance(v, int) and not isinstance(v, bool) and abs(v) >= 10000 and not k.endswith("seed") else v
        return f"<!--n:{k}-->{v}<!--/n-->"

    new, cnt = _SPAN.subn(sub, text)
    p.write_text(new)
    return cnt, sorted(set(missing))


def methods(out_dir: Path | None = None, *, fill: bool = True, methods_path: Path | None = None) -> dict:
    out = Path(out_dir or GEN_DIR)
    out.mkdir(parents=True, exist_ok=True)
    con = connect()
    try:
        d = collect(con)
    finally:
        con.close()
    nums = flat_numbers(d)
    fl = flow(d)
    (out / "methods_numbers.md").write_text(render_md(d))
    (out / "numbers.json").write_text(json.dumps(nums, indent=2, default=str))
    (out / "report.json").write_text(json.dumps(d, indent=2, default=str))
    (out / "flow.json").write_text(json.dumps(fl, indent=2))
    (out / "flow.mmd").write_text(mermaid(fl))
    res = {"out_dir": str(out), "numbers": len(nums)}
    if fill:
        res["filled"], res["missing_keys"] = fill_methods(nums, methods_path)
    return res
