"""Seeded, stratified sampling from the app frame (``apps`` table).

Design (see samples/pilot-500.yaml for the parameters and DECISIONS.md for the
rationale):

* Every eligible app is assigned to exactly ONE family (first match in YAML
  order), then to one substratum inside it (platform, source or ground-truth).
* Counted families share ``target`` by quota; unfilled quota is reallocated
  deterministically (D'Hondt on the family shares, ties by list order).
* Within a substratum apps are ranked by ``sha256(f"{seed}:{app_id}")`` and the
  first n_h are drawn. This is simple random sampling without replacement that
  does not depend on database row order, so the same frame + seed + YAML
  always gives the same sample.
* weight = N_h / n_h (inverse inclusion probability relative to the discovered
  frame, not to the unknown population of all vibe-coded apps).
"""
from __future__ import annotations

import csv
import fnmatch
import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import config
from .provenance import run
from .state import connect

GROUND_TRUTH_KEYS = ("n_user_prompts", "n_bot_commits", "n_human_commits")
SAMPLES_DIR = config.PIPELINE_DIR / "samples"


# Platforms whose GitHub sync-bot commits are generic sync batches ("Update files
# from Figma Make", "Latest code updated"), not prompts (notes/github_legacy.md).
SYNC_ONLY_BOT_PLATFORMS = {"figma_make", "rocket"}


def is_ground_truth(m: dict) -> bool:
    """Effort ground truth present in one discovery's meta.

    * a prompt count from the source (v0 chats, websim one-revision projects), or
    * a platform-synced GitHub repo with >= 1 platform-bot commit from a bot
      whose commits track prompts. A repo with 0 platform-bot commits was
      exported/pushed by the user, and Figma Make / Rocket bot commits are sync
      batches, so neither says anything about prompting (review 2026-12-09)."""
    if m.get("n_user_prompts") is not None:
        return True
    if (m.get("n_bot_commits") or 0) <= 0:
        return False
    plats = set(m.get("gh_bot_platforms") or [])
    return not plats or not plats <= SYNC_ONLY_BOT_PLATFORMS


# --------------------------------------------------------------------------- frame
@dataclass
class FrameApp:
    app_id: str
    url: str
    host: str
    platform: str
    sources: list[str]
    channels: list[str]
    is_control: bool
    has_ground_truth: bool = False


def load_frame(con) -> tuple[list[FrameApp], Counter]:
    """Eligible apps plus a Counter of frame-level exclusions."""
    excluded: Counter = Counter()
    gt = set()
    for (aid, meta) in con.execute("SELECT app_id, meta_json FROM discoveries WHERE meta_json IS NOT NULL "
                                   "AND (meta_json LIKE '%n_user_prompts%' OR meta_json LIKE '%n_bot_commits%' "
                                   "OR meta_json LIKE '%n_human_commits%')"):
        try:
            m = json.loads(meta)
        except Exception:
            continue
        if is_ground_truth(m):
            gt.add(aid)
    apps = []
    for r in con.execute("SELECT * FROM apps ORDER BY app_id"):
        if not r["eligible"]:
            excluded[f"frame:{r['excluded_reason'] or 'ineligible'}"] += 1
            continue
        apps.append(FrameApp(app_id=r["app_id"], url=r["url"], host=r["host"], platform=r["platform"] or "unknown",
                             sources=json.loads(r["sources"] or "[]"), channels=json.loads(r["channels"] or "[]"),
                             is_control=bool(r["is_control"]), has_ground_truth=r["app_id"] in gt))
    return apps, excluded


# --------------------------------------------------------------------------- design
def load_design(path: str | Path) -> tuple[dict, str]:
    p = Path(path)
    if not p.exists():
        p = SAMPLES_DIR / f"{path}.yaml"
    raw = p.read_bytes()
    return yaml.safe_load(raw), hashlib.sha256(raw).hexdigest()


def _matches(app: FrameApp, match: dict) -> bool:
    if "is_control" in match and bool(match["is_control"]) != app.is_control:
        return False
    if not match.get("is_control") and app.is_control and "is_control" not in match:
        return False  # controls are never pulled into a vibe stratum by accident
    if "channels" in match and not set(match["channels"]) & set(app.channels):
        return False
    if "platforms" in match and app.platform not in match["platforms"]:
        return False
    if "sources" in match and not any(fnmatch.fnmatch(s, g) for s in app.sources for g in match["sources"]):
        return False
    return True


def _require_fail(app: FrameApp, req: dict) -> str | None:
    if not req:
        return None
    if app.host in set(req.get("exclude_hosts", [])):
        return "no_deploy_url"
    if req.get("has_ground_truth") and not app.has_ground_truth:
        return "no_ground_truth"
    return None


def _substratum(app: FrameApp, how: str | None, family: dict | None = None) -> str:
    if how in (None, "none"):
        return "all"
    if how == "platform":
        return app.platform
    if how == "source":
        # prefer a source the family matched on (an app also seen by other channels keeps its
        # stratum in this family's sources); otherwise the alphabetically first source
        globs = ((family or {}).get("match") or {}).get("sources") or []
        matched = sorted(s for s in app.sources if any(fnmatch.fnmatch(s, g) for g in globs))
        pool = matched or sorted(app.sources)
        return pool[0] if pool else "unknown"
    if how == "ground_truth":
        return "with_ground_truth" if app.has_ground_truth else "no_ground_truth"
    raise ValueError(f"unknown substrata: {how}")


def _rank_key(seed: int, app_id: str) -> str:
    return hashlib.sha256(f"{seed}:{app_id}".encode()).hexdigest()


# --------------------------------------------------------------------------- allocation
def _dhondt(n: int, weights: dict[str, float], caps: dict[str, int], order: list[str]) -> dict[str, int]:
    """Give n units one at a time to the unit with the highest weight/(alloc+1),
    respecting caps; ties broken by `order`. Deterministic."""
    alloc = {k: 0 for k in order}
    for _ in range(n):
        best, best_q = None, -1.0
        for k in order:
            if alloc[k] >= caps[k] or weights[k] <= 0:
                continue
            q = weights[k] / (alloc[k] + 1)
            if q > best_q:
                best, best_q = k, q
        if best is None:
            break
        alloc[best] += 1
    return alloc


def _round_robin(n: int, caps: dict[str, int], order: list[str]) -> dict[str, int]:
    alloc = {k: 0 for k in order}
    while n > 0:
        moved = False
        for k in order:
            if n == 0:
                break
            if alloc[k] < caps[k]:
                alloc[k] += 1
                n -= 1
                moved = True
        if not moved:
            break
    return alloc


def allocate_substrata(n: int, sizes: dict[str, int], fam: dict) -> dict[str, int]:
    cap = fam.get("cap_per_substratum")
    caps = {k: min(v, cap) if cap is not None else v for k, v in sizes.items()}
    how = fam.get("allocation", "equal")
    order = sorted(sizes)
    if how == "priority":
        pri = [k for k in fam.get("priority_order", []) if k in sizes] + [k for k in order if k not in fam.get("priority_order", [])]
        alloc, left = {}, n
        for k in pri:
            alloc[k] = min(left, caps[k])
            left -= alloc[k]
        return alloc
    if how == "proportional":
        return _dhondt(n, {k: float(v) for k, v in sizes.items()}, caps, order)
    return _round_robin(n, caps, order)


def family_capacity(sizes: dict[str, int], fam: dict) -> int:
    cap = fam.get("cap_per_substratum")
    return sum(min(v, cap) if cap is not None else v for v in sizes.values())


def allocate_families(target: int, fams: list[dict], capacity: dict[str, int]) -> tuple[dict[str, int], dict[str, int]]:
    """Initial quotas by largest remainder, then reallocation of unfilled quota.
    Returns (final quotas, initial quotas)."""
    names = [f["name"] for f in fams]
    shares = {f["name"]: float(f.get("share", 0)) for f in fams}
    tot = sum(shares.values()) or 1.0
    exact = {k: target * shares[k] / tot for k in names}
    init = {k: int(exact[k]) for k in names}
    rem = target - sum(init.values())
    for k in sorted(names, key=lambda k: (-(exact[k] - init[k]), names.index(k)))[:rem]:
        init[k] += 1
    final = {k: min(init[k], capacity[k]) for k in names}
    deficit = sum(init.values()) - sum(final.values())
    if deficit:
        # D'Hondt on shares, seeded with current quotas, until deficit spent or no capacity left
        for _ in range(deficit):
            best, best_q = None, -1.0
            for k in names:
                if final[k] >= capacity[k] or shares[k] <= 0:
                    continue
                q = shares[k] / (final[k] + 1)
                if q > best_q:
                    best, best_q = k, q
            if best is None:
                break
            final[best] += 1
    return final, init


# --------------------------------------------------------------------------- draw
@dataclass
class Plan:
    name: str
    seed: int
    target: int
    design_sha256: str
    rows: list[dict] = field(default_factory=list)            # sampled apps
    strata: list[dict] = field(default_factory=list)          # composition table
    families: list[dict] = field(default_factory=list)
    excluded: Counter = field(default_factory=Counter)
    frame_size: int = 0


def draw(con, design: dict, design_sha: str, *, seed: int | None = None, name: str | None = None) -> Plan:
    seed = int(seed if seed is not None else design["seed"])
    plan = Plan(name=name or design["name"], seed=seed, target=int(design["target"]), design_sha256=design_sha)
    apps, plan.excluded = load_frame(con)
    plan.frame_size = len(apps)
    fams = design["families"]

    # 1. assign apps to families / substrata
    members: dict[str, dict[str, list[FrameApp]]] = {f["name"]: defaultdict(list) for f in fams}
    for a in apps:
        for f in fams:
            if _matches(a, f.get("match", {})):
                why = _require_fail(a, f.get("require", {}))
                if why:
                    plan.excluded[f"{f['name']}:{why}"] += 1
                else:
                    members[f["name"]][_substratum(a, f.get("substrata"), f)].append(a)
                break
        else:
            plan.excluded["no_family_matched"] += 1

    sizes = {f["name"]: {k: len(v) for k, v in members[f["name"]].items()} for f in fams}
    counted = [f for f in fams if f.get("counted", True)]
    capacity = {f["name"]: family_capacity(sizes[f["name"]], f) for f in counted}
    quotas, init = allocate_families(plan.target, counted, capacity)

    for f in fams:
        fn = f["name"]
        if f.get("take_all"):
            n_f = sum(sizes[fn].values())
        elif f.get("counted", True):
            n_f = quotas[fn]
        else:
            n_f = min(int(f.get("n", 0)), family_capacity(sizes[fn], f))
        sub_alloc = allocate_substrata(n_f, sizes[fn], f) if not f.get("take_all") else dict(sizes[fn])
        plan.families.append({"family": fn, "counted": bool(f.get("counted", True)),
                              "initial_quota": init.get(fn), "final_quota": n_f,
                              "frame_N": sum(sizes[fn].values()), "capacity": capacity.get(fn)})
        for sub in sorted(sizes[fn]):
            pool = sorted(members[fn][sub], key=lambda a: _rank_key(seed, a.app_id))
            n_h, N_h = sub_alloc.get(sub, 0), len(pool)
            stratum = f"{fn}/{sub}"
            plan.strata.append({"stratum": stratum, "family": fn, "substratum": sub, "counted": bool(f.get("counted", True)),
                                "N_h": N_h, "n_h": n_h, "inclusion_prob": (n_h / N_h) if N_h else 0.0,
                                "weight": (N_h / n_h) if n_h else None})
            for a in pool[:n_h]:
                plan.rows.append({"app_id": a.app_id, "url": a.url, "platform": a.platform, "stratum": stratum,
                                  "family": fn, "counted": bool(f.get("counted", True)), "weight": N_h / n_h,
                                  "has_ground_truth": a.has_ground_truth, "sources": a.sources})
    # global draw order: hash rank (lets a capture run take a random prefix)
    plan.rows.sort(key=lambda r: _rank_key(seed, r["app_id"]))
    for i, r in enumerate(plan.rows, 1):
        r["draw_rank"] = i
    return plan


def summary_table(plan: Plan) -> str:
    lines = [f"sample {plan.name}  seed={plan.seed}  target={plan.target}  frame(eligible)={plan.frame_size}  "
             f"design_sha256={plan.design_sha256[:12]}", "",
             f"{'family':16} {'counted':7} {'init':>5} {'final':>5} {'frame N':>8}"]
    for f in plan.families:
        lines.append(f"{f['family']:16} {str(f['counted']):7} {str(f['initial_quota'] or '-'):>5} {f['final_quota']:>5} {f['frame_N']:>8}")
    lines += ["", f"{'stratum':40} {'N_h':>6} {'n_h':>5} {'weight':>8}"]
    for s in plan.strata:
        w = f"{s['weight']:.2f}" if s["weight"] else "-"
        lines.append(f"{s['stratum'][:40]:40} {s['N_h']:>6} {s['n_h']:>5} {w:>8}")
    n_counted = sum(1 for r in plan.rows if r["counted"])
    lines += ["", f"drawn: {len(plan.rows)} ({n_counted} counted toward target, {len(plan.rows) - n_counted} extra strata)"]
    if plan.excluded:
        lines.append("excluded: " + ", ".join(f"{k}={v}" for k, v in sorted(plan.excluded.items())))
    return "\n".join(lines)


def sample(design_path: str | Path = "pilot-500", *, name: str | None = None, seed: int | None = None,
           dry_run: bool = False, replace: bool = False) -> Plan:
    design, sha = load_design(design_path)
    seed = int(seed if seed is not None else design["seed"])
    name = name or design["name"]
    con = connect()
    try:
        if dry_run:
            return draw(con, design, sha, seed=seed, name=name)
        existing = con.execute("SELECT COUNT(*) FROM samples WHERE sample_name=?", (name,)).fetchone()[0]
        if existing and not replace:
            raise RuntimeError(f"sample '{name}' already has {existing} rows; use --replace to redraw")
    finally:
        con.close()

    with run("sample", None, sample_name=name, seed=seed, design=str(design_path), design_sha256=sha,
             design_yaml=design, replace=replace) as r:
        con = connect()
        try:
            plan = draw(con, design, sha, seed=seed, name=name)
            if replace:
                n_old = con.execute("DELETE FROM samples WHERE sample_name=?", (name,)).rowcount
                r.note(f"replaced {n_old} existing rows of sample {name}")
            con.executemany("INSERT INTO samples(sample_name,app_id,stratum,weight,draw_rank,run_id) VALUES (?,?,?,?,?,?)",
                            [(name, x["app_id"], x["stratum"], x["weight"], x["draw_rank"], r.run_id) for x in plan.rows])
            con.commit()
        finally:
            con.close()
        r.count("frame_eligible", plan.frame_size)
        r.count("sampled", len(plan.rows))
        r.count("sampled_counted", sum(1 for x in plan.rows if x["counted"]))
        for s in plan.strata:
            if s["n_h"]:
                r.count(f"stratum:{s['stratum']}", s["n_h"])
        for k, v in plan.excluded.items():
            r.exclude(k, v)
        # audit files: allocation + membership
        d = r.sources_dir
        (d / "design.yaml").write_text(yaml.safe_dump(design, sort_keys=False))
        (d / "allocation.json").write_text(json.dumps({"families": plan.families, "strata": plan.strata,
                                                       "excluded": dict(plan.excluded), "seed": seed,
                                                       "design_sha256": sha, "frame_size": plan.frame_size}, indent=2))
        with open(d / "members.csv", "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["draw_rank", "app_id", "url", "platform", "stratum", "weight", "has_ground_truth"],
                               extrasaction="ignore")
            w.writeheader()
            w.writerows(plan.rows)
        r.note(summary_table(plan))
        if sum(1 for x in plan.rows if x["counted"]) < plan.target:
            r.note("SHORTFALL: frame too small to reach target")
        return plan
