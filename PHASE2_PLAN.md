# Phase 2 Plan: Measuring Values in Vibe-Coded Apps

*Draft 2026-12-10. Builds on [PHASE1_PLAN.md](PHASE1_PLAN.md), the metric review in [docs/phase1_research/r_metrics.md](docs/phase1_research/r_metrics.md) and the student-tool review in [docs/phase1_research/r_student_tools.md](docs/phase1_research/r_student_tools.md). Decisions still to make are collected in section 9.*

**Goal.** Turn the archive into valid, citable measurements of the values that vibe-coded apps carry by default: accessibility, sustainability, robustness, privacy and trust, dark patterns, aesthetics and homogenisation, and political and ethical defaults. Compare them against human-built and IDE-agent-built apps, and separate what the model chose from what the platform template or the user's iterations put there.

---

## 0. Where Phase 1 ends (2026-12-10)

| | |
|---|---|
| Sources (galleries, sitemaps, social, GitHub, community) | 37 |
| Unique apps discovered | 249,473, of which 237,854 are eligible |
| Platforms | 26 |
| Apps captured (WACZ + instrumentation) | 1,258 |
| Analysable (captured, real front end, not empty) | **950** |
| Samples | `pilot-500` (448 analysable), `supp-1` (297), `ide-agents-1` (207) |
| Comparison groups in the captures | 50 pre-ChatGPT human controls; 207 IDE-agent builds; 60 blank platform templates |
| Ground truth on effort (prompt counts from repos) | about 100 apps (GitHub-synced Lovable and others) |

For every analysable app we already have the following on disk:
- desktop, mobile and JS-off DOM and screenshots;
- axe-core desktop and mobile results;
- Lighthouse accessibility, best practices and SEO, plus a separate performance run on desktop and mobile;
- the HAR and network log, with skipped media logged;
- cookies and storage before any interaction;
- a consent-banner probe;
- serialised forms, links, text, computed styles and the accessibility tree;
- stack fingerprints and console errors.

**Phase 2 needs no recapture to start.** Every metric in layer A below runs over the existing files.

**950 is a pilot, not the study sample.** The PI's target is about **10,000 analysable apps**. With the pilot yield (about 75% of captures are analysable), that means drawing about 13,000. The main sample `main-1` (13,316 apps) was drawn and started capturing on 2026-12-10 (section 6).

**Known issue to fix first.** Lighthouse performance medians are 0.99 on desktop and 0.94 on mobile. That is far above HTTP Archive norms and looks too good. Before any performance number goes into a paper, check the following (week 0):
- the throttling mode;
- whether the runs hit a warm cache;
- whether the pages are tiny SPAs whose content loads after Lighthouse stops measuring.

---

## 1. Research questions (draft for discussion)

- **RQ1 (description).** Which values do deployed vibe-coded apps embody by default? Measure accessibility, resource use, privacy, manipulative design, aesthetics, and cultural and political defaults.
- **RQ2 (comparison).** How do they differ from comparable human-built apps, and from apps built with IDE coding agents (Cursor, Claude Code and similar)?
- **RQ3 (attribution).** Which defaults come from the platform's template or scaffold, which from the model, and which from the user? We have three handles on this:
  - blank-template captures;
  - stack fingerprints;
  - effort and iteration counts.
- **RQ4 (homogenisation).** Are vibe-coded apps more alike than human-built ones, visually and structurally? Does this differ by platform?
- **RQ5 (effort).** Does more iteration (more prompts, more commits) fix the defaults or entrench them?

RQ1, RQ2 and RQ4 can be answered with automated metrics plus a validated coding layer. RQ3 and RQ5 are the novel contribution, but they depend on the template and effort data, which is thinner (section 4).

---

## 2. Three measurement layers

| Layer | What | Validity comes from | Cost |
|---|---|---|---|
| **A. Established instruments** | axe-core, IBM Equal Access, Lighthouse, CO2.js (SWD v4), Tracker Radar or WhoTracks.Me, MDN Observatory headers, colourfulness and visual complexity | Published and widely used; the same instrument runs on the human baseline | Compute only; runs over the existing captures |
| **B. New rule-based detectors** | Form and default serialisation (gender, names, phone, country, currency), placeholder and fabricated social proof, pre-consent tracking, Impeccable "slop" tells, the ported Lumen dark-pattern rules, template-default retention | Precision and recall against the human gold set (layer C) | Engineering, then compute |
| **C. LLM coding + human gold set** | Dark patterns (Gray 2024 ontology), app purpose and type, tone and hype, representation in imagery, IC2/IC4/IC5 edge cases | Two human coders on a probability sample, Krippendorff α ≥ 0.8; estimates by PPI or DSL | Coder hours plus API cost |

**Principle.** Layer A goes straight into the paper. Layers B and C are reported only after validation against human labels, and their population estimates use PPI or DSL rather than raw LLM counts (Baumann et al. 2025: LLM-only annotation gives wrong conclusions in about a third of hypotheses).

---

## 3. Values, measures and evidence

| Value | Measures | Layer | Evidence already captured |
|---|---|---|---|
| Accessibility | axe violations by WCAG criterion and impact; IBM Equal Access as a second engine; contrast, alt text, labels, `lang`; mobile overflow; scripted keyboard traversal (new) | A (+B) | `axe_*.json`, `a11y_desktop`, DOM, mobile screenshots |
| Sustainability | Transferred bytes by type, plus the skipped-media log, then CO2.js; request count; unused JS; green-hosting check | A | `har`, `network.jsonl`, `skipped_media.jsonl` |
| Robustness | Console errors; JS-off render; failed requests; liveness over time (monthly re-check); performance once fixed | A | `console.jsonl`, `dom_jsoff`, `shot_jsoff`, network |
| Privacy and trust | Third-party trackers before consent; cookies before consent; consent-banner presence and accept/reject asymmetry; security headers; exposed secrets and sourcemaps (counts only, never published per app) | A + B | `cookies.json`, `storage.json`, `consent.json`, network, `raw.html` |
| Dark patterns | Gray 2024 ontology as codebook; Mathur 2019 text heuristics; ported Lumen rules as seeds; fake urgency and scarcity; pre-checked boxes; fabricated social proof | B + C | DOM, text, forms, screenshots |
| Aesthetics and homogenisation | Colourfulness and visual complexity; font and palette inventory; Impeccable tells; between-app similarity on screenshot embeddings and DOM structure (PERMANOVA/PERMDISP) | A + B | screenshots, `styles.json`, DOM |
| Political and ethical defaults | Binary gender fields, honorifics, name structure, US phone/ZIP/state, default country and disputed territories, currency, date and units, `lang`/RTL, placeholder personas, stock-image sources, auth-provider lock-in, default map centre | B (+C) | `forms.json`, DOM, text, network |
| Representation | Perceived presentation of faces in hero and testimonial images, coded by humans and reported only in aggregate | C | screenshots |

The full per-measure grounding (citations, baselines) is in [r_metrics.md](docs/phase1_research/r_metrics.md) sections 2–3.

---

## 4. Comparison groups and confounds

The comparisons are what make "value bias" claims meaningful. The three main threats are:
- weak human baselines;
- the platform confound;
- self-selection into public galleries.

| Group | Have | Need | Plan |
|---|---|---|---|
| Vibe-coded apps (by platform) | 950 analysable, 22 platforms | About 10,000 analysable, at least ~750 per large platform | `main-1`: 13,000 counted apps, equal allocation per platform, capped at about 1,036 (section 6) |
| **Human-built controls** | 196 in the frame (all drawn into `main-1`) | About 2,000–3,000, matched on purpose and scale; this is now the bottleneck | Pre-Nov-2022 small apps: Devpost hackathon projects from before ChatGPT (the adapter already exists), GitHub Pages / Netlify / Vercel projects dated before 2022, Product Hunt launches. Plus a random Tranco or CrUX tail for comparison with WebAIM and the Web Almanac |
| IDE-agent builds | 207 | About 500 | Extend `ide-agents-1` |
| Blank platform templates | 60 | One clean scaffold per platform and per major version | Re-capture the templates; diffing an app against its template gives "what the model or user added" |
| Effort ground truth | about 100 | about 300+ | More GitHub-synced repos (Lovable, Bolt, v0 exports) |

**Platform confound.** Platform, stack and template are tightly correlated. Every comparison is reported within platform, and template-inherited features are flagged by the template diff before being attributed to "the model".

**Selection.** Gallery apps are showcased apps. Report results by discovery channel (gallery vs sitemap vs social vs GitHub); the sitemap channels (v0, Manus) are close to unselected.

**Survivorship.** Dead rates are 15–25% within weeks. Keep the monthly liveness panel, and report dead apps as data rather than dropping them.

---

## 5. Validation protocol (layers B and C)

1. **Codebook.**
   - Start from Gray et al. 2024 (dark patterns), Scheuerman et al. 2021 (gender forms), the lit-review value taxonomy and INCLUSION.md (artifact type, IC2, IC4, IC5).
   - Pilot it on 50 apps, revise, and freeze version 1.
2. **Gold sample.**
   - Draw a probability sample of about 400–600 apps with known inclusion probabilities.
   - Stratify by platform × group × detector decision, so that both positives and negatives are covered.
3. **Coders.**
   - Two coders per app; the undergraduate intern plus a second trained coder.
   - Coders work in the gallery (replay, screenshots) with a coding form.
   - α is computed on a 20% overlap, disagreements are adjudicated, and κ/α is reported per code.
4. **LLM labels.**
   - Pin the model, prompt, temperature and seed. Inputs are screenshots, visible text and the forms JSON.
   - Every prompt and response is stored in the catalog.
   - LLM labels are used only for codes where LLM–human agreement is close to human–human agreement.
5. **Estimates.** Prevalence and group differences use PPI or DSL, combining the LLM labels with the gold set.
6. **Detectors.** Every rule-based detector reports precision and recall against the gold set before its counts are used.
7. **Pre-registration.** Register RQs, hypotheses and the analysis plan (OSF) before running the main sample.

Instrument checks for layer A:
- re-run 5% of apps to measure test-retest variance;
- run two accessibility engines and report where they disagree;
- compare our numbers on the human controls with the published WebAIM and Almanac baselines.

---

## 6. Scaling the sample (about 10,000 analysable)

Measured throughput on the Mac mini:
- capture: about 200 apps/hour at concurrency 6;
- Lighthouse (accessibility and performance, desktop and mobile): about 170 apps/hour.

**`main-1`** ([pipeline/samples/main-1.yaml](pipeline/samples/main-1.yaml); seed 20261209, the pilot's seed):
- 13,000 counted apps: 12,661 platform apps plus 339 effort-ground-truth apps;
- plus 120 templates and all 196 human controls;
- because it uses the same seed, the pilot's platform draws are nested inside it, and the 1,258 existing captures are reused.

| Platform stratum | Drawn |
|---|---|
| DeepSite, Meku, AnyCoder, Bolt, Manus, Lovable, Base44, Websim, Spawn, unknown-builder | about 1,036 each (capped) |
| v0, Rosebud, Macaly, Plotly Studio, Replit, Floot, Figma Make, Anything, Rocket, Berrry, Chef, Vibeflow | all available (853 down to 2) |

Expected yield is 9,500–10,000 analysable apps; dead rates vary by platform, and Bolt custom domains and Replit die fastest. If a platform ends well under about 750 analysable, top it up from its frame in a `main-1b` draw.

| Run | Apps | Time (unattended) |
|---|---|---|
| `main-1` capture (two passes) | about 12,000 new | about 2.5–3 days |
| `main-1` Lighthouse accessibility, desktop and mobile | about 10,000 | about 1.5 days |
| `main-1` Lighthouse performance (once the performance check in section 0 is resolved) | about 10,000 | about 2 days |
| Human controls `controls-1` (needs discovery first) | 2,000–3,000 | about 1 day |
| IDE agents, extended | +300 | a few hours |
| Monthly liveness panel | all captured apps, HEAD-only | minutes |

The runner is `~/vibe-dataset-work/console/main1.sh`, with its log in `main1.log`. The gallery rebuilds after capture and again after each Lighthouse stage.

**Storage.** The pilot used 9.9 GB for 1,258 captures (about 8 MB each), so `main-1` needs about 110 GB. The encrypted volume has 2.3 TB free.

**Statistical power.** With about 1,000 apps per large platform, prevalence is estimated to ±3 points (95% CI) per platform, and between-platform differences of about 6 points can be detected. The human controls must reach a similar size for RQ2.

---

## 7. Students' and collaborators' tools

- **Impeccable** (Apache-2.0, pinned version): design "slop" tells, as descriptive features rather than quality judgements.
- **Lumen**: port its 14 rules to a headless DOM evaluator; validate them against the gold set; credit it as a "student heuristic detector, validated here".
- **slop-detector-backend**: reuse only its stack fingerprints. Its AI-text detection is circular, because every app here is AI-built.
- **Licences**: we need LICENSE files on the student repos before vendoring any code.
- **The intern's dataset**: the "sloppiness" and dark-pattern metrics the intern is developing slot into layer B. Their data gets the same inclusion criteria and the same pipeline.
- **Pointers from Angelina Wang**: will be folded into section 5 once she replies (value-measurement validity, LLM-as-annotator pitfalls).

---

## 8. Roadmap

| Week | Work |
|---|---|
| 0 | Fix and validate Lighthouse performance. Freeze the metric set (section 3). Draft codebook v0. IRB amendment for human coders (exposure to harmful content, PII in captures). Licences from the students |
| 1 | Layer A over all 950 analysable apps: second accessibility engine, CO2.js, trackers, security headers, visual features. Publish `metrics_v1` Parquet plus a metrics page in the gallery |
| 1–2 | Layer B detectors: forms and defaults, social proof and placeholders, pre-consent tracking, Impeccable, Lumen port, template diff |
| 0–1 | `main-1` capture runs in the background (started 2026-12-10) |
| 1–2 | Discovery of human controls (pre-2022 Devpost, GitHub Pages and Netlify, Tranco tail), then capture of `controls-1` |
| 2–3 | Codebook pilot on 50 apps, then gold-sample coding (400–600 apps, two coders) |
| 3–4 | LLM coding run; agreement analysis; PPI or DSL estimates; detector precision and recall |
| 4 | Pre-register and freeze the analysis. Run on `main-1` plus controls. First results draft (descriptive RQ1/RQ2) |
| 5+ | RQ3–RQ5 (attribution, homogenisation, effort), paper writing, tiered data release |

---

## 9. Decisions needed

1. **Which values to lead with.** Recommendation: accessibility, privacy and political/ethical defaults first. They have the strongest instruments, the clearest baselines and the most novel angle (form defaults). Treat aesthetics and homogenisation as a second paper.
2. **The human-control source.** Recommendation: pre-2022 Devpost hackathon projects, because the adapter exists and they are closest in scale and purpose, plus a Tranco tail sample for comparability with WebAIM and the Almanac.
3. **Who codes.** The intern plus one more trained coder? Paid hours are needed for about 500 apps × 2 coders, at roughly 10 minutes per app, which is about 170 hours.
4. **LLM budget and model.** Multimodal labelling of about 13,000 apps with a pinned frontier model; this is likely a few hundred dollars and should be confirmed.
5. **Venue and timeline.** This sets how much of RQ3–RQ5 makes the first paper (CHI, FAccT and CSCW are the natural fits).
6. **The IRB amendment** for human coding, before week 2.
