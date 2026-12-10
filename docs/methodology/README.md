# Methodology documentation

This folder records how the vibe-coded apps dataset was crawled, sampled, captured and
measured. It is written so that the paper's methods section, its supplementary tables and a
reviewer's audit can all be produced from it.

| File | What it is | Who writes it |
|---|---|---|
| [METHODS.md](METHODS.md) | Draft of the paper's methods section. Numbers sit in `<!-- n:name -->…<!-- /n -->` markers (no spaces in the real file) | Prose: humans. Numbers: `vibecap report methods` |
| [INCLUSION.md](INCLUSION.md) | Inclusion criteria IC1–IC5 (what counts as a vibe-coded, human-facing web artifact) and where each is enforced | Humans (PI-approved, D-032) |
| [DECISIONS.md](DECISIONS.md) | Dated, append-only decision log (D-xxx), with rationale and alternatives | Humans, at the time of each decision |
| [SOURCES.md](SOURCES.md) | One row per discovery source: URL, mechanism, ordering, fields, effort signals, robots, biases, date checked; plus skipped sources | Integrator, from `pipeline/notes/*.md` |
| `generated/methods_numbers.md` | Supplementary tables S1–S4: per-source yield, frame, exclusions, sample composition, capture outcomes, tool versions, config hashes, runs | Generated |
| `generated/flow.mmd`, `flow.json` | PRISMA-style flow: sources → unique apps → eligible → sampled → capture outcome → analysed | Generated |
| `generated/numbers.json` | Flat key → value map used to fill METHODS.md | Generated |
| `generated/report.json` | Everything `collect()` computed, for scripts | Generated |

## How to regenerate

```bash
cd pipeline
export PATH=$HOME/.local/bin:$PATH
.venv/bin/vibecap report methods   # reads the state DB; writes generated/ and fills METHODS.md
```

The numbers trace back to the `runs` table in the state DB and to
`<archive>/logs/runs.jsonl`. Every run records its parameters, counts, exclusion reasons, git
commit (plus a dirty flag) and configuration hash. The raw listing responses and every
robots.txt consulted are stored under `<archive>/sources/<source>/<run_id>/`. A sample's design
file, allocation and member list are stored under `<archive>/sources/sample/<run_id>/`.

## Rules

1. Never type a count into METHODS.md. Add a key to `vibecap/report.py:flat_numbers` and use a marker.
2. Any change to crawling, eligibility, sampling or capture needs a new dated DECISIONS.md entry before it is used in a production run.
3. A source that was considered and not used still gets a row in SOURCES.md, under "Skipped or failed sources".
