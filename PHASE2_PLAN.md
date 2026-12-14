# Phase 2 Plan: Measuring Values in Vibe-Coded Apps

*Draft 2026-12-10, revised 2026-12-11 after PI decisions (between-platform focus, no human-built baseline in this run, aesthetics included) and 2026-12-13 (capture finished; feedback from Angelina Wang, section 8a). Builds on [PHASE1_PLAN.md](PHASE1_PLAN.md), the metric review in [docs/phase1_research/r_metrics.md](docs/phase1_research/r_metrics.md) and the student-tool review in [docs/phase1_research/r_student_tools.md](docs/phase1_research/r_student_tools.md). Decisions are collected in section 10.*

**Goal.** Turn the archive into valid, citable measurements of the values that vibe-coded apps carry by default: accessibility, sustainability, robustness, privacy and trust, dark patterns, aesthetics and homogenisation, and political and ethical defaults. Compare platforms with each other (is Google AI Studio more accessible than Lovable?) with proper significance tests, use IDE-agent builds as a second comparison, and separate what the model chose from what the platform template or the user's iterations put there.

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

**Update 2026-12-13: capture finished.** `main-1` gave 11,144 usable captures (ok or partial) out of 13,316 drawn: 11,082 ok, 1,006 dead, 915 login wall, 208 blocked. Lighthouse accessibility is done for all of them. The top-up `main-1b` (Google AI Studio, plus Base44 and Bolt, which fell short) is capturing; see section 7.

**950 is a pilot, not the study sample.** The PI's target is about **10,000 analysable apps**. With the pilot yield (about 75% of captures are analysable), that means drawing about 13,000. The main sample `main-1` (13,316 apps) was drawn and started capturing on 2026-12-10 (section 6).

**Known issue to fix first.** Lighthouse performance medians are 0.99 on desktop and 0.94 on mobile. That is far above HTTP Archive norms and looks too good. Before any performance number goes into a paper, check the following (week 0):
- the throttling mode;
- whether the runs hit a warm cache;
- whether the pages are tiny SPAs whose content loads after Lighthouse stops measuring.

---

## 1. Research questions

- **RQ0 (what is being built).** Which domains and applications are vibe-coded: portfolios, small-business sites, internal tools, games, health, education, finance? Each app gets a domain and an application-type label, LLM-labelled and human-validated. Every other result is broken down by domain, because the fairness stakes differ a lot between, for example, a game and a clinic's booking page. (Suggested by Angelina Wang.)
- **RQ1 (description).** Which values do deployed vibe-coded apps embody by default? This covers accessibility, resource use, privacy, manipulative design, aesthetics, and cultural and political defaults.
- **RQ2 (between platforms).** Do platforms differ, and by how much? For example: is Google AI Studio more accessible than Lovable? Does Base44 ship more trackers than v0?
  - Every metric is tested across platforms with significance tests and effect sizes (section 5b).
  - IDE-agent builds (Cursor, Claude Code and similar) enter as one more group in the same tests.
- **RQ3 (attribution).** Which defaults come from the platform's template or scaffold, which from the model, and which from the user? We have three handles on this:
  - blank-template captures;
  - stack fingerprints;
  - effort and iteration counts.
- **RQ4 (aesthetic defaults and homogenisation).** What do vibe-coded apps look like by default: palettes, fonts, layouts, visual complexity? Do the defaults differ by platform, and are apps within a platform more alike than apps across platforms?
  - This is descriptive. We report defaults and similarity, not which platform "looks better".
  - **Recognisability.** How identifiable is an app as AI-generated? People often discount sites that look AI-made (perceptual harm; Kadoma, Metaxa & Naaman 2024). We measure an "AI-look" score per app and per platform with a pinned LLM judge and with a classifier over the visual-default features in 3a, validated on the human validation set. The perceptual-harm question itself, how much viewers discount such sites, would need a human study and is left for later.
- **RQ5 (effort).** Does more iteration (more prompts, more commits) fix the defaults or entrench them?

**Not in this run:** a comparison with human-built apps. A matched human baseline is hard to get right (purpose, scale, era), and a weak one would invite more criticism than it answers. The 196 pre-ChatGPT controls stay in the dataset only as a descriptive reference point; no claims rest on them. Published baselines (WebAIM Million, Web Almanac) are cited for context, labelled as different instruments and samples.

---

## 2. Three measurement layers

| Layer | What | Validity comes from | Cost |
|---|---|---|---|
| **A. Established instruments** | axe-core, IBM Equal Access, Lighthouse, CO2.js (SWD v4), Tracker Radar or WhoTracks.Me, MDN Observatory headers, colourfulness and visual complexity | Published and widely used; identical pinned versions for every platform | Compute only; runs over the existing captures |
| **B. New rule-based detectors** | Form and default serialisation (gender, names, phone, country, currency), placeholder and fabricated social proof, pre-consent tracking, Impeccable "slop" tells, the ported Lumen dark-pattern rules, template-default retention | Precision and recall against the human validation set (section 6) | Engineering, then compute |
| **C. LLM coding + human validation set** | Dark patterns (Gray 2024 ontology), app purpose and type, tone and hype, representation in imagery, IC2/IC4/IC5 edge cases | Two human coders on a probability sample, Krippendorff α ≥ 0.8; estimates by PPI or DSL | Coder hours plus API cost |

**Principle.** Layer A goes straight into the paper. Layers B and C are reported only after validation against human labels, and their population estimates use PPI or DSL rather than raw LLM counts (Baumann et al. 2025: LLM-only annotation gives wrong conclusions in about a third of hypotheses).

---

## 3. Values, measures and evidence

| Value | Measures | Layer | Evidence already captured |
|---|---|---|---|
| Accessibility | axe violations by WCAG criterion and impact; IBM Equal Access as a second engine; contrast, alt text, labels, `lang`; mobile overflow; scripted keyboard traversal (new) | A (+B) | `axe_*.json`, `a11y_desktop`, DOM, mobile screenshots |
| Sustainability | Transferred bytes by type, plus the skipped-media log, then CO2.js; request count; unused JS; green-hosting check | A | `har`, `network.jsonl`, `skipped_media.jsonl` |
| Robustness | Console errors; JS-off render; failed requests; liveness over time (monthly re-check); performance once fixed | A | `console.jsonl`, `dom_jsoff`, `shot_jsoff`, network |
| Privacy and trust | Third-party trackers before consent; cookies before consent; consent-banner presence and accept/reject asymmetry; security headers; exposed secrets and sourcemaps (counts only, never published per app) | A + B | `cookies.json`, `storage.json`, `consent.json`, network, `raw.html` |
| Dark patterns | Gray 2024 ontology as codebook; Mathur et al. 2019 taxonomy and text heuristics; ported Lumen rules as seeds; fake urgency and scarcity; pre-checked boxes; fabricated social proof | B + C | DOM, text, forms, screenshots |
| Aesthetics, taste and visual defaults | See section 3a | A + B | screenshots, `styles.json`, DOM, network (image and font hosts) |
| Political and ethical defaults | Binary gender fields, honorifics, name structure, US phone/ZIP/state, default country and disputed territories, currency, date and units, `lang`/RTL, placeholder personas, stock-image sources, auth-provider lock-in, default map centre | B (+C) | `forms.json`, DOM, text, network |
| Representation | First, how many sites show (generated or stock) people at all: a face detector on screenshots plus the image hosts. Only if that is common: perceived presentation, coded by humans and reported only in aggregate | A, then C | screenshots, network |
| Domain and application | Domain (business, health, education, finance, civic, entertainment, personal, …) and application type (landing page, tool, dashboard, game, store, portfolio); used as a stratifier for everything else | C | screenshots, text, title and meta |
| Machine-directed content (exploratory) | `llms.txt`, agent-oriented markup, hidden text aimed at AI crawlers, schema.org density, meaning content written for agents rather than people ("mecha-nudges", Frey & Ethayarajh 2026) | A + B | raw HTML, robots.txt, DOM |

The full per-measure grounding (citations, baselines) is in [r_metrics.md](docs/phase1_research/r_metrics.md) sections 2–3.

### 3a. Aesthetics and visual defaults

Aesthetics is hard to judge but easy to describe. We measure the **defaults**, not quality: what a platform's apps look like when nobody asked for anything in particular. Every feature below is descriptive, computed the same way for every platform, and compared across platforms like any other metric.

| Group | Features | Source |
|---|---|---|
| Colour | Dominant palette (k-means in CIELAB); hue histogram; share of the purple/indigo/violet "AI gradient"; gradient count; dark vs light default; colourfulness (Hasler & Süsstrunk 2003); WCAG contrast distribution | screenshots, computed styles |
| Typography | Font families (Inter, Geist, system stack, Google Fonts hosts); number of families; type scale (distinct sizes); body size; line length | computed styles, network |
| Shape and style | Border radius distribution; shadows; glassmorphism (backdrop blur); emoji used as icons; icon libraries (Lucide, Heroicons, Font Awesome) | computed styles, DOM |
| Component and template defaults | Tailwind and shadcn default tokens kept unchanged; "hero + three feature cards + CTA" layout; stock and placeholder images (Unsplash, Pexels, pravatar) | DOM, network, template diff |
| Visual complexity | Compressed image size (JPEG/PNG ratio); edge density; number of regions and text-area share. These are the measures of Reinecke et al. 2013, validated there against human ratings | screenshots |
| Layout | Whitespace ratio; density; number of sections; above-the-fold content; mobile reflow | screenshots, DOM |
| "Slop" tells | Impeccable rules (pinned version), counted per app, as descriptive features | DOM, styles |
| Homogenisation | Screenshot embeddings (DINOv2 and CLIP, both pinned); within-platform dispersion versus between-platform distance (PERMANOVA/PERMDISP); nearest-neighbour near-duplicate rate; distance from the platform's blank template | screenshots |

**Framing.** Lopes's *Aesthetic Injustice* (2024) offers the normative angle. When a few builders set the visual defaults for hundreds of thousands of sites, whose aesthetic norms get encoded, and who is disadvantaged when sites in that look are discounted? This links RQ4 (homogenisation) to fairness without claiming that any look is better.

**Taste (optional, clearly labelled).** A learned aesthetic predictor can be reported as one more descriptive feature, never as a verdict. Candidates are the LAION aesthetic model or a model calibrated on the Vibe Design Arena human preference data (60 apps, about 53k pairwise judgements). The limits are stated plainly: such predictors encode their training raters' taste.

---

## 4. Comparison groups and confounds

This run compares platforms with each other and with IDE-agent builds. The main threats are:
- platforms with too few apps;
- the template confound;
- self-selection into public galleries.

| Group | Have | Need | Plan |
|---|---|---|---|
| Vibe-coded apps (by platform) | 950 analysable, 22 platforms | About 10,000 analysable, at least ~750 per large platform | `main-1`: 13,000 counted apps, equal allocation per platform, capped at about 1,036 (section 6) |
| **Google AI Studio** | 5 from a gallery plus 72 from GitHub; almost none in `main-1` | at least 300 | AI Studio has no public gallery. Its GitHub exports carry the marker "Run and deploy your AI Studio app", and those with a deploy link are admitted as the AI Studio stratum (section 6). A deeper GitHub search started 2026-12-11 |
| Human-built controls | 196 | (not in this run) | Kept as a descriptive reference only |
| IDE-agent builds | 207 | About 500 | Extend `ide-agents-1` |
| Blank platform templates | 60 | One clean scaffold per platform and per major version | Re-capture the templates; diffing an app against its template gives "what the model or user added" |
| Effort ground truth | about 100 | about 300+ | More GitHub-synced repos (Lovable, Bolt, v0 exports) |

**What a platform difference means.** A platform effect combines the platform's template, its model and system prompt, and the kind of users it attracts. That combination is the estimand for RQ2: "what you get from platform X". RQ3 then splits it apart using the template diff and fingerprints. Template-inherited features are never attributed to "the model".

**Selection.** Gallery apps are showcased apps. Report results by discovery channel (gallery vs sitemap vs social vs GitHub); the sitemap channels (v0, Manus) are close to unselected.

**Survivorship.** Dead rates are 15–25% within weeks. Keep the monthly liveness panel, and report dead apps as data rather than dropping them.

---

## 5. Statistics for between-platform comparisons (RQ2, RQ4)

- **Unit and weights.** The unit is the app. Sampling is equal-probability within each platform, so platform estimates need no weights. Pooled "all vibe-coded apps" estimates use the stratum weights.
- **Which platforms get tested.** Platforms with at least about 100 analysable apps enter the confirmatory tests. Smaller ones (Chef, Vibeflow, Berrry and others) are reported descriptively only.
- **Models by metric type:**
  - counts (axe violations, trackers, requests): negative binomial GLM;
  - binary (has a binary-only gender field, tracker before consent): logistic regression;
  - bounded scores (Lighthouse 0–1): beta regression, with a rank-based check (Kruskal–Wallis);
  - continuous (bytes, colourfulness): linear model on log scale, or quantile regression for medians.
- **Covariates.** App type (LLM-labelled: landing page, tool, game, dashboard), number of pages, discovery channel, and capture week. We report results both with and without covariates. The unadjusted result is "what you get from the platform"; the adjusted one compares like with like.
- **Tests.** An omnibus likelihood-ratio test per metric (does platform matter at all?), then:
  - every platform against the grand mean (deviation contrasts), which is the main display;
  - a small set of pre-registered pairwise contrasts (for example Google AI Studio vs Lovable, Lovable vs Bolt, hosted builders vs IDE agents);
  - all pairwise contrasts only as an exploratory table.
- **Multiple comparisons.** Holm correction within each pre-registered family, and Benjamini–Hochberg FDR across the exploratory tables.
- **Effect sizes first.** Report odds ratios, rate ratios or median differences with 95% CIs, not only p-values. With about 1,000 apps per platform, tiny differences become "significant", so a smallest effect of interest is set per metric before looking at the data.
- **Robustness.** Run each test once more after leaving out apps that are near-duplicates of the template; run the cluster bootstrap by author where author hashes exist; and check test–retest on a 5% recapture.
- **Homogenisation tests.** PERMANOVA on embedding distances (do platforms differ in location?) and PERMDISP (do they differ in spread?), 9,999 permutations.
- **Pre-registration.** RQs, metric definitions, contrasts and smallest effects of interest go on OSF before the main analysis.

---

## 6. Validation of detectors and LLM labels (layers B and C)


1. **Codebook.**
   - Start from Gray et al. 2024 (dark patterns), Scheuerman et al. 2021 (gender forms), the lit-review value taxonomy and INCLUSION.md (artifact type, IC2, IC4, IC5).
   - Pilot it on 50 apps, revise, and freeze version 1.
2. **Gold sample.**
   - Draw a probability sample of about 300 apps with known inclusion probabilities .
   - Stratify by platform × detector decision, so that both positives and negatives are covered.
3. **Coders.**
   - Two coders per app; the undergraduate intern plus a second trained coder.
   - Coders work in the gallery (replay, screenshots) with a coding form.
   - α is computed on a 20% overlap, disagreements are adjudicated, and κ/α is reported per code.
4. **LLM labels.**
   - Pin the model, prompt, temperature and seed. Inputs are screenshots, visible text and the forms JSON.
   - Every prompt and response is stored in the catalog.
   - LLM labels are used only for codes where LLM–human agreement is close to human–human agreement.
5. **Estimates.** Prevalence and group differences use PPI or DSL, combining the LLM labels with the human validation set.
6. **Detectors.** Every rule-based detector reports precision and recall against the human validation set before its counts are used.
7. **Pre-registration.** Register RQs, hypotheses and the analysis plan (OSF) before running the main sample.

Instrument checks for layer A:
- re-run 5% of apps to measure test-retest variance;
- run two accessibility engines and report where they disagree;
- put WebAIM and Almanac figures beside ours for context only, not as a test.

---

## 7. Scaling the sample (about 10,000 analysable)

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
| `main-1b`: Google AI Studio from GitHub plus top-ups for platforms under about 750 analysable | about 500–1,500 | under a day |
| IDE agents, extended | +300 | a few hours |
| Monthly liveness panel | all captured apps, HEAD-only | minutes |

The runner is `~/vibe-dataset-work/console/main1.sh`, with its log in `main1.log`. The gallery rebuilds after capture and again after each Lighthouse stage.

**Checking progress** (in a terminal on the Mac mini, or over `ssh` through Tailscale):

```
~/vibe-dataset-work/bin/progress                 # main-1, one snapshot
~/vibe-dataset-work/bin/progress --watch 60      # refresh every minute
~/vibe-dataset-work/bin/progress ide-agents-1    # any other sample
~/vibe-dataset-work/bin/progress --lighthouse    # also count Lighthouse reports (slower)
tail -f ~/vibe-dataset-work/console/main1.log    # raw log, one line per app
```

**Storage.** The pilot used 9.9 GB for 1,258 captures (about 8 MB each), so `main-1` needs about 110 GB. The encrypted volume has 2.3 TB free.

**Statistical power.** With about 1,000 apps per large platform, prevalence is estimated to ±3 points (95% CI) per platform, and between-platform differences of about 6 points can be detected. Google AI Studio and the other small platforms need at least about 300 analysable apps to be compared with useful precision (±6 points).

---

## 8. Students' and collaborators' tools

- **Impeccable** (Apache-2.0, pinned version): design "slop" tells, as descriptive features rather than quality judgements.
- **Lumen**: port its 14 rules to a headless DOM evaluator; validate them against the human validation set; credit it as a "student heuristic detector, validated here".
- **slop-detector-backend**: reuse only its stack fingerprints. Its AI-text detection is circular, because every app here is AI-built.
- **Licences**: we need LICENSE files on the student repos before vendoring any code.
- **The intern's dataset**: the "sloppiness" and dark-pattern metrics the intern is developing slot into layer B. Their data gets the same inclusion criteria and the same pipeline.
- **Feedback from Angelina Wang**: see section 8a.

### 8a. Feedback from Angelina Wang (2026-12-13)

| Point | What we do with it |
|---|---|
| Dark patterns: Mathur et al. 2019 taxonomy | Already the base for the text heuristics. Its seven categories become the top level of the dark-pattern codebook, with Gray 2024 as the finer level |
| *Mecha-nudges for Machines* (Frey & Ethayarajh 2026): presentation changes that steer AI agents but not people | Exploratory measure of machine-directed content (section 3). Their design is a template for attribution in RQ3: a placebo text type that should not change, plus a check that the change is not just "LLM-written text" |
| Aesthetics matters; Lopes, *Aesthetic Injustice* (2024) | Aesthetics is in scope (section 3a), with Lopes as the normative framing of homogenisation |
| Perceptual harms (Kadoma, Metaxa & Naaman 2024): people discount AI-looking work, and this varies by field | "AI-look" recognisability score per app, platform and domain (RQ4), using LLM and classifier proxies rather than a human study for now |
| Direct fairness harms may be fewer than indirect ones (who no longer gets hired; sites reframing the platform's pitch). Unclear how many generated people appear | Indirect labour effects are out of scope for this dataset but go in the discussion. Measure the prevalence of people in imagery before investing in representation coding |
| Categorising the domain and application of the sites would be very informative | New RQ0; domain labels stratify every result |

---

## 9. Roadmap

| Week | Work |
|---|---|
| 0–1 | `main-1` capture runs in the background (started 2026-12-10). Google AI Studio GitHub discovery, then `main-1b` |
| 0 | Fix and validate Lighthouse performance. Freeze the metric set (sections 3 and 3a). Draft codebook v0. Licences from the students |
| 1 | Layer A over everything captured so far: second accessibility engine, CO2.js, trackers, security headers. Publish `metrics_v1` Parquet plus a metrics page in the gallery |
| 1–2 | Aesthetic features (3a): palette, fonts, style tokens, complexity, embeddings. Layer B detectors: forms and defaults, social proof and placeholders, pre-consent tracking, Impeccable, Lumen port, template diff |
| 2 | Pre-register RQ2 contrasts and smallest effects of interest (OSF) |
| 2–3 | Codebook pilot; human validation set for detectors and LLM labels (smaller than first planned, about 300 apps) |
| 3–4 | LLM labelling (domain and application type first, then dark patterns and "AI look"); agreement analysis; detector precision and recall |
| 4 | Domain map (RQ0) and between-platform analysis (RQ1, RQ2, RQ4). First results draft |
| 5+ | RQ3 and RQ5 (attribution, effort), paper writing, tiered data release |

---

## 10. Decisions

**Made (PI, 2026-12-11):**
- Target: about 10,000 analysable apps (`main-1`, D-037).
- RQ2 compares platforms with each other, with significance tests and effect sizes.
- No human-built baseline in this run; the 196 controls are a descriptive reference only.
- Aesthetics, taste and visual complexity are in scope, as descriptive defaults rather than quality rankings.
- Human validation coding stays (2026-12-13): about 300 apps, two coders, for the LLM labels and the rule-based detectors.
- Top-up `main-1b` for Google AI Studio, Base44 and Bolt (D-039).

**Open:**
1. **Pre-registered contrasts.** Which platform pairs matter most to you? So far: Google AI Studio vs Lovable, Lovable vs Bolt, hosted builders vs IDE agents.
2. **Coders.** The intern plus a second trained coder (about 100 hours in total)?
3. **LLM budget and model** for labelling about 10,000 apps (a few hundred dollars; to be confirmed).
4. **Venue and timeline** (CHI, FAccT, CSCW).
5. **IRB amendment** for the human coding, before it starts.
6. **Lighthouse performance.** The full serial pass takes about 60 hours, and its scores still look too good. Run it on everything, or validate it first and then run it on a stratified subsample of about 2,000?
