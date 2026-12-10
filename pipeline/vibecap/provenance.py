"""Provenance: every pipeline invocation is a 'run' recorded in the state DB and
appended to logs/runs.jsonl on the archive volume. The methods section of the
paper (flow diagram counts, dates, tool versions, exclusion reasons) is
generated from these records by `vibecap report methods`, never written by hand.
"""
from __future__ import annotations

import json
import traceback
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field

from . import config
from .ids import new_id
from .state import connect, now


@dataclass
class Run:
    run_id: str
    kind: str
    source: str | None
    params: dict
    counts: Counter = field(default_factory=Counter)
    excluded: Counter = field(default_factory=Counter)
    notes: list[str] = field(default_factory=list)

    def count(self, key: str, n: int = 1) -> None:
        self.counts[key] += n

    def exclude(self, reason: str, n: int = 1) -> None:
        self.excluded[reason] += n

    def note(self, text: str) -> None:
        self.notes.append(text)

    @property
    def sources_dir(self):
        """Where raw source snapshots (listing HTML/JSON, sitemaps, API pages) for
        this run are stored, so the discovery can be audited/re-parsed later."""
        d = config.SOURCES_DIR / (self.source or self.kind).replace(":", "_") / self.run_id
        d.mkdir(parents=True, exist_ok=True)
        return d


@contextmanager
def run(kind: str, source: str | None = None, **params):
    config.ensure_dirs()
    r = Run(run_id=new_id(), kind=kind, source=source, params=params)
    con = connect()
    con.execute(
        "INSERT INTO runs(run_id,kind,source,started_at,status,params_json,git_commit,git_dirty,config_hash) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (r.run_id, kind, source, now(), "running", json.dumps(params, default=str), config.git_commit(),
         int(config.git_dirty()), config.CONFIG_HASH))
    con.commit()
    status = "ok"
    try:
        yield r
    except KeyboardInterrupt:
        status = "partial"
        r.note("interrupted")
        raise
    except Exception:
        status = "failed"
        r.note(traceback.format_exc()[-2000:])
        raise
    finally:
        counts = dict(r.counts)
        if r.excluded:
            counts["excluded"] = dict(r.excluded)
        con.execute("UPDATE runs SET finished_at=?, status=?, counts_json=?, notes=? WHERE run_id=?",
                    (now(), status, json.dumps(counts), "\n".join(r.notes), r.run_id))
        con.commit()
        con.close()
        rec = {"run_id": r.run_id, "kind": kind, "source": source, "status": status, "params": params,
               "counts": counts, "notes": r.notes, "git_commit": config.git_commit(),
               "config_hash": config.CONFIG_HASH, "finished_at": now()}
        with open(config.LOGS_DIR / "runs.jsonl", "a") as f:
            f.write(json.dumps(rec, default=str) + "\n")
