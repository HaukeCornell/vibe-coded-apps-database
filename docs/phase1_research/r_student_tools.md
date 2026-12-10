# Student tools audit: Slop-Detector, slop-detector-backend, Lumen dark-pattern detector (+ Impeccable)

Date: 2026-12-09. Scope: decide how to reuse three student repositories in Phase 2 (value metrics) of the vibe-coded-apps dataset, and what Phase 1 capture must save so that they (or their successors) can run headless in batch on the Mac Mini without Docker.

Method. Each repo was cloned with `git clone --depth 50` into `/private/tmp/claude-502/s/453446472139/scratchpad/untrusted/<name>/`. Impeccable was also cloned (`--depth 1`) as the reference implementation. **No code was executed and nothing was installed.** All code statements below come from reading source files. Labels used:
- **VERIFIED** means I read it in the source or on the cited web page.
- **INFERRED** means it is my reasoning and has not been run or tested.

The local project repo (`~/Documents/Github/vibe-coded-apps-database`) was read only, not modified.

---

## 0. TL;DR

| | Slop-Detector | slop-detector-backend | Lumen (dark patterns) |
|---|---|---|---|
| Stack | Vanilla JS. Chrome MV3 extension plus Node CLI (cheerio). Optional Puppeteer and Claude API | Python 3.11 FastAPI, SQLite, Playwright, HF transformers (GPT-2, SuperAnnotate RoBERTa-large) | Vanilla JS Chrome MV3 extension only, with jsPDF |
| Measures | 46 "AI-slop" UI design tells: typography, colour, layout, motion, copy, imagery, quality | (a) "Is this text AI-written?" (b) "Was this site built by an AI builder?" (c) GitHub commit-burst heuristic (d) keyword site-category | 14 dark-pattern detectors mapped to India's CCPA 2023 guidelines |
| Method | Mostly rules. 35 static CSS/DOM rules, 5 layout rules, and 6 LLM yes/no rules (Claude `claude-sonnet-4-6` on one screenshot) | Mix. Rule-based fingerprint, heuristic stats, zero-shot GPT-2 perplexity, and one pretrained classifier (SuperAnnotate/ai-detector) | **Rules only.** Hardcoded phrase lists, regexes and DOM/computed-style checks. **No trained model**, despite the README |
| Uses our dataset? | **No** | **No**. It mentions "Pranav's dataset" for future calibration | **No** |
| Built on Impeccable? | **Yes.** It is an explicit independent re-implementation of an older Impeccable rule catalogue, with near-identical rule IDs | No | No |
| Input | Live page (extension) or a static HTML file (CLI) | URL (Playwright-rendered), text, file, or GitHub repo URL | Live page in Chrome, with cross-page state in `chrome.storage` |
| Output | Extension: popup list and red outlines. CLI: coloured console text. **No JSON** | JSON API response, SQLite rows, PDF report | Badge, side panel, PDF, heatmap overlay. Findings in memory |
| Tests / validation | One fixture HTML. No tests. No human-label validation | No tests. Code comments admit thresholds are unvalidated | Seven hand-made fixture HTML pages. No tests. No human-label validation |
| Commits | 2 (2026-07-20 to 07-24) | 5 (all on 2026-09-13) | 18 (2026-05-26 to 06-12, ten of them README edits) |
| License | `package.json` says ISC. **No LICENSE file** | **None** | **None** |
| Phase 2 verdict | Do not run as-is. Use **Impeccable 4.x itself** (Apache-2.0, 62 rules, JSON/SARIF, headless) and credit the student for the rule-to-taxonomy mapping and LLM-judge prompts | Do not use the AI-text detectors (circular for our dataset). Reuse `website_fingerprint` signals as **provenance/stack features** | Reuse as a **seed rule set**. Port it to a headless DOM evaluator, fix false-positive-prone rules, and validate against human coding and established datasets (Mathur 2019, ec-darkpattern) |

---

## 1. What "Impeccable" is (VERIFIED)

- **What it is.** Impeccable is an open-source design-quality tool by Paul Bakaus at https://github.com/pbakaus/impeccable, with its site at https://impeccable.style. Its tagline is "The design vocabulary for your coding agent". It bundles three things:
  - **agent skills/commands** (for example `/impeccable polish`, `audit`, `critique`), installed into about 20 coding agents including Claude Code, Cursor and Codex;
  - a **deterministic anti-pattern detector** (`npx impeccable detect`);
  - a Chrome extension, a VS Code extension and a Claude Code plugin.
- **Origin.** The README says it "started from Anthropic's frontend-design skill" (https://github.com/pbakaus/impeccable).
- **License.** Apache-2.0 (LICENSE file, VERIFIED).
- **Version at clone time.** HEAD `0e75bc0` dated 2026-12-08, npm package `impeccable` 4.13.1, `ENGINE_VERSION` 0.1.35. The engine is now a **Rust binary** (`crates/detect`, `crates/core`, `crates/foundation`). npm is only a launcher that fetches `@impeccable/cli-<os>-<arch>`, per `README.npm.md`. Node ≥18.19 is needed only for `npx`. `IMPECCABLE_BIN` can point to the binary directly.
- **Detector use.**
  - `impeccable detect <dir|file.html|URL>`.
  - Output flags: `--json`, `--sarif` (SARIF 2.1.0), `--github`, `--list-rules`.
  - Filtering flags: `--scope`, `--rule`, `--no-advisory`.
  - Rendering flags: `--viewport`, `--cdp <endpoint>` (attach to a running Chrome), `--no-consent-hiding`, `--no-overlay-hiding`.
  - Exit code 2 means findings. Exit code 1 means the scan failed.
  - "Rules that need a rendered page, such as low contrast and tiny text, run when you scan a URL." A URL scan uses the installed Chrome or Edge.
  - All of this is VERIFIED in README.md and `crates/detect/src/cli.rs`.
  - **No LLM and no API key are used in `detect`.** The old `--gpt`/`--gemini` flags are deprecated no-ops (cli.rs lines 736-737).
- **Rule catalogue (VERIFIED, `crates/foundation/src/registry.rs`).** There are 62 built-in rules, in two categories:
  - **slop**, i.e. generated-UI tells: `side-tab`, `border-accent-on-rounded`, `overused-font`, `flat-type-hierarchy`, `gradient-text`, `ai-color-palette`, `cream-palette`, `nested-cards`, `monotonous-spacing`, `bounce-easing`, `pulsing-dot`, `blinking-cursor`, `shape-assembled-illustration`, `dark-glow`, `radial-halo`, `radial-spotlight-glow`, `marquee`, `icon-tile-stack`, `italic-serif-display`, `hero-eyebrow-chip`, `kicker-above-heading`, `numbered-section-labels`, `em-dash-overuse`, `marketing-buzzword`, `aphoristic-cadence`, `oversized-h1`, `extreme-negative-tracking`, `gpt-thin-border-wide-shadow`, `repeating-stripes-gradient`, `codex-grid-background`, `theater-slop-phrase`, among others;
  - **quality**, i.e. general UI/accessibility hygiene: `organic-clip-path`, `buried-raster`, `hard-offset-shadow`, `broken-image`, `script-error`, `content-hidden-at-rest`, `edge-flush-cards`, `text-occlusion`, `first-viewport-column-overflow`, `gray-on-color`, `low-contrast`, `line-length`, `cramped-padding`, `body-text-viewport-edge`, `tight-leading`, `skipped-heading`, `heading-rhythm`, `justified-text`, `straggler`, `unbalanced-heading`, `tiny-text`, `undersized-ui-text`, `all-caps-body`, `wide-tracking`, `text-overflow`, `repeated-container-text`, `clipped-overflow-container`, and four `design-system-*` rules that apply only when a DESIGN.md exists.
  - Each rule carries a severity (`error`, `warning`, or `advisory`) and a link to a "skill section".
- **Rule counts differ across sources** because the project has grown. A third-party write-up reports 59 rules (https://botmonster.com/web-dev/impeccable-design-detector-rules-59-ai-design-tells/). An older catalogue page lists 37 to 38 rules, 25 deterministic and 12 to 13 LLM-only (https://2cd2d50e.impeccable-2rv.pages.dev/anti-patterns). The student cites "46 rules". **We must pin a version** (for example 4.13.1 / engine 0.1.35) and store `--list-rules --json` output with every run.
- **Validation.** I found no published precision/recall or human-label validation of the slop rules. The README and `docs/` mention no accuracy, precision, recall or benchmark (grep, VERIFIED). The rules are expert design opinion, i.e. practitioner heuristics. They are not psychometrically or empirically validated constructs.
- **Default behaviour matters for us.** `--no-consent-hiding` and `--no-overlay-hiding` exist, so (INFERRED from the flag names) **Impeccable hides consent banners and overlays by default**. For dark-pattern and consent analysis the banner must be measured by a separate pass. For aesthetics, the defaults are fine.

## 2. Repo 1: hayattcodes/Slop-Detector (VERIFIED unless marked)

**Stack and files.** The repo is flat; there is no `extension/` folder, although the README claims one. Files:
- `rules.js`: 46 rule objects;
- `engine.js` and `utils.js`: CLI, which uses cheerio and parses only `<style>` blocks and inline `style=""`;
- `cli.js`;
- `content.js`: the extension scanner, using `getComputedStyle` on every element;
- `background.js`: Claude calls;
- `popup.*`;
- `test-files/slop.html`, `test-files/browser-rule.js`, `test-files/llm-rules.js`.

`package.json` dependencies are cheerio, chalk and commander. Puppeteer is required by the code but not declared.

**Relationship to Impeccable.** The README says: "Bakaus, P. — Impeccable — the original 46-rule AI-slop catalog and CLI/extension/skill architecture this project was built to understand and re-implement independently." Rule IDs map almost one-to-one to Impeccable IDs, for example `side-tab-accent-border`→`side-tab`, `cream-beige-palette`→`cream-palette`, and `hero-eyebrow-pill`→`hero-eyebrow-chip`. **So it is a learning re-implementation of an older Impeccable catalogue. It contains no new constructs** apart from the 6 LLM prompts.

**Rules (46 total).** By type: 31 `cli` (static), 4 `opt-in` (static), 5 `browser` (layout), 6 `llm`.

| Category | Rules (student id) | How implemented |
|---|---|---|
| Visual details | border-accent-rounded, side-tab-accent-border, hairline-border-wide-shadow, repeating-gradient-stripes. LLM: glassmorphism, extreme-border-radius, amateurish-hand-drawn-svg | Border widths ≥3px together with radius>0. 1px border with shadow blur ≥20px. `repeating-*-gradient` |
| Typography | flat-type-hierarchy (adjacent size ratio <1.15), icon-tile-above-heading (class contains icon/tile), italic-serif-headline, hero-eyebrow-pill (UPPERCASE text <30 chars before h1/h2), repeated-section-kickers (≥3), oversized-hero-headline (h1 >60px and >6 words), crushed-letter-spacing (≤-0.03em), overused-font (Inter, Geist, Space Grotesk, Instrument Serif), single-font-everything, all-caps-body-text | Computed style, or regex over parsed CSS |
| Color & contrast | ai-color-palette (`b>180 && 100<r<200 && g<120`), dark-mode-glowing-accents, gradient-text (`background-clip:text`), gray-text-colored-bg (<4.5:1), cream-beige-palette (4 hexes / RGB box) | RGB thresholds and the WCAG luminance formula |
| Layout | monotonous-spacing, nested-cards (`[class*=card]` inside another), numbered-section-markers (`01`, `02`). Browser: line-length-too-long (width/(0.5·font-size) > 90), content-overflow, positioned-child-clipped. LLM: hero-metric-layout, identical-card-grids | DOM, bounding rects |
| Motion | bounce-elastic-easing, layout-property-animation, image-hover-transform | Timing-function regex |
| Copy | em-dash-overuse (>2 per page), marketing-buzzword (11 words: streamline, empower, supercharge, world-class, enterprise-grade, next-generation, cutting-edge, seamless, revolutionize, game-changing, unlock), theater-framing-copy. LLM: aphoristic-cadence-copy | Regex over `innerText` |
| Imagery | broken-placeholder-image (empty `src` or "placeholder" in src) | DOM |
| General quality | justified-text, low-contrast-text, skipped-heading-level, tight-line-height (<1.3), tiny-body-text (<12px), wide-letter-spacing-body (>0.05). Browser: cramped-padding (<8px on card/box), body-text-touching-edge (<5px) | Computed style |

**LLM part.** `background.js` and `test-files/llm-rules.js` send **one viewport screenshot** (1280×900 in the CLI, not the full page) to `claude-sonnet-4-6` with one yes/no question per rule. Example: "Is there excessive glassmorphism…? Respond ONLY with JSON {flagged, reason}". These are six separate calls per page, with no temperature setting, no rubric, no examples, and a silent `flagged:false` fallback on parse errors.

**Maturity: README claims compared with the code (VERIFIED).**
- `cli.js --full` requires `./browser-rules` and `./llm-rules`. The files actually live at `test-files/browser-rule.js` (singular) and `test-files/llm-rules.js`, so `--full` throws on the first require, which is outside any try.
- `browser-rule.js` contains a stray token `ai` inside `page.evaluate`, which would throw a ReferenceError at runtime (INFERRED, not run).
- The CLI `low-contrast-text` rule is a stub that returns `[]`.
- The CLI parses only inline `<style>` and `style=""`. It ignores external stylesheets and Tailwind utility classes, so on typical Vite + Tailwind vibe-coded apps it would see almost nothing (INFERRED).
- The extension's `content.js` **mutates the page**: it adds red outlines and event listeners. Run it after screenshots, or not at all.
- Counts are per element and not normalised. For example, `overused-font` fires once for every element that inherits Inter, which can mean thousands of findings. The README's "9+ flags = heavily templated" threshold is therefore meaningless across pages (INFERRED).
- There are no tests and no validation, only one fixture.

**Our dataset.** It is not used. There are no references to Lovable, Bolt, v0 data, CSVs, or HaukeCornell (grep, VERIFIED).

## 3. Repo 2: hayattcodes/slop-detector-backend (VERIFIED unless marked)

**Stack.** FastAPI, SQLAlchemy/SQLite, JWT auth, Playwright (Chromium), requests, BeautifulSoup/lxml, torch, transformers, nltk, pypdf, python-docx, reportlab. The Dockerfile additionally installs `generated_text_detector@v1.1.0` from GitHub, which is not in `requirements.txt`. Deployment targets were Render or Cloud Run. The README is outdated: it lists 2 engines, while the code registers 5. It refers to "Repo 1–6" (other GitHub projects it adapted) and a future "Cornell server" deep-scan.

**What it measures.** This is *not* a UI-design slop detector. It is an "AI content and AI-builder website" detector with five engines:

1. **`website_fingerprint`** (rule-based, 0 to 100 points). Inputs are the URL, the Playwright-rendered HTML, and the raw pre-JS HTML. Signals:
   - hosting domain on an AI-builder list (`lovable.app`, `lovableproject.com`, `bolt.new`, `bolt.host`, `v0.dev`, `v0.app`, `vercel.app`*, `netlify.app`*, `webcontainer-api.io`, `replit.app/.dev`, `repl.co`, `webflow.io`, `framer.website/.app`; *weaker), 25 points;
   - signature phrases ("generated by lovable", "built with bolt", …), 20;
   - placeholder text ("lorem ipsum", "edit this text", …), 10;
   - library regexes (tailwind, shadcn/cva, radix, next, vite), 15;
   - Tailwind class density (>0.6 or >0.35), 15;
   - generic or hashed asset filenames, 10;
   - `<meta name=generator>`, 5;
   - exposed sourcemaps, 5;
   - few CSS custom properties, 5.
2. **`perplexity_burstiness`**. Zero-shot GPT-2 perplexity per sentence: max <60 scores 85, <80 scores 60, otherwise 25, adjusted ±10 by a word-repetition ratio. Weight 0.25. The comment admits the thresholds come from other repos and are "not yet validated".
3. **`statistical_linguistic`** (heuristics). Lexical diversity (<0.35 or <0.5), coefficient of variation of sentence length, 23 "AI-cliché" phrases ("delve into", "rich tapestry", …), em-dash rate, transition-word rate.
4. **`transformer_classifier`**. `SuperAnnotate/ai-detector`, a RoBERTa-large binary detector, with sigmoid probability on the first 512 tokens. The model card reports an average RAID accuracy of 0.852 but **only 0.731 on human text**, i.e. about 27% of human text is misclassified. Training data is about 44k pairs from Wikipedia, ELI5 and science text. The license is SAIPL, not OSI (https://huggingface.co/SuperAnnotate/ai-detector).
5. **`github_commit_pattern`**. Calls the GitHub API for the last 50 commits and scores the share of generic messages and "≥3 commits in the same minute" bursts.

Plus a `site_category` keyword counter over 6 classes, normalised to a "distribution". Its docstring calls this a "real ML classifier feel", but there is no learning. `scoring.py` combines the scores as 0.8 × transformer + 0.2 × heuristic average, with a "skepticism" penalty.

**Maturity.** 5 commits in one day. No tests, no license. The only validation is the comment "will be re-tuned once we have a labeled dataset". The report exporter itself says the engines "have not yet been validated against an independently labeled dataset" (`report_exporter.py`).

**Our dataset.** Not used. The only mention is "Once Pranav's dataset is available…".

**Relevance to Phase 2 (INFERRED).**
- **Hosting-domain and signature signals are circular for our dataset.** Every app is sampled *because* it is on a builder domain.
- **AI-text detection answers a question we already know the answer to.** The apps are AI-generated by construction, and the detector is weakest exactly where we would need contrast: human-written text, short UI copy, non-English text.
- **Useful parts.** The fingerprint signals are good **stack/provenance features**: Tailwind density, shadcn/radix presence, Vite/Next scaffold, sourcemap exposure, meta generator, CSS custom-property count, placeholder text. They describe "hidden defaults" and support analyses such as "default shadcn theme left unchanged" or "lorem ipsum shipped to production".
- **Exposed sourcemaps** are also a security/privacy collateral value.
- **The cliché lexicon** could be reused as a descriptive copy feature, but not as a detector.

## 4. Repo 3: hayattcodes/lumen_dark_pattern_detector (VERIFIED unless marked)

**Stack.** Chrome MV3 extension in vanilla JS (`content.js`, about 1,250 lines), with background service worker, popup, side panel, jsPDF report and heatmap. It runs on every page through `content_scripts <all_urls>` and re-runs after a 2 s debounce on any DOM mutation. Comments mix Hindi and English. It targets **Indian e-commerce** and labels findings with India's CCPA 2023 guideline rules.

**Detectors (14) and exact mechanics.**

| Module | Mechanism | Severity / confidence |
|---|---|---|
| scanBasicPatterns | `innerText` substring list: "only 1/2/3 left"→SCARCITY; "hurry", "offer ends in", "limited time"→FAKE_URGENCY; "people (are) viewing", "last purchased"→SOCIAL_PROOF; **"free trial"→HIDDEN_SUB (7)**; "convenience fee", "handling charge"→HIDDEN_COST (8) | conf 0.7 |
| Trick questions | Label text of checkbox/radio (for, wrapping label, aria-labelledby, aria-label). ≥2 negation substrings ("not", "no ", "without", "never", "uncheck", "opt-out", "remove", "decline", "unsubscribe", …) are flagged. Pre-checked inputs with opt-out wording are flagged | 6–7 |
| Hidden costs | Price from `meta[itemprop=price]`, then JSON-LD, then CSS fallbacks such as `[class*=price]`, `[class*=total]`, `.a-price`. Stored per domain in chrome.storage. A checkout page (URL contains /checkout, /cart, … or `[class*=payment]`) with a price >5% above the stored price is flagged | 9 / 0.95 |
| Asymmetric consent | CMP selectors (OneTrust, Cookiebot, TrustArc, Quantcast, Usercentrics, generic cookie-banner) or a `[role=dialog]` containing "cookie", "consent" or "privacy". Accept and reject buttons are found by word lists. Flags: no reject button; reject area/accept area < 0.6; reject inside a `display:none` or `[hidden]` ancestor | 7–9 |
| Countdown timers | `[class*=countdown/timer/clock]` or leaf text matching `\d{1,2}:\d{2}`. Polls every 500 ms for up to 10 min. Flags a timer that resets after 00:00, or an offer that is unchanged 3 s after expiry | 7–8 |
| Nagging | MutationObserver for fixed/sticky elements with z>100 and a button. Appearances and dismissals are counted per heading fingerprint across visits | 4 |
| Confirm shaming | Exact substring match on 34 English phrases ("no thanks, i don't want", "i'll pay full price", "i don't need help", …) in buttons and links of 5 to 120 characters | 5 / 0.9 |
| Hidden subscription | On checkout pages only: trial-phrase font size minus billing-phrase font size > 4 px | 8 |
| Social proof | 11 regexes such as `\d+ people viewing`, `selling fast`, `only \d+ left` | 4 |
| Basket sneaking | Pre-checked checkbox whose label contains insurance, donate, warranty, membership, express delivery, …. Also flags a mere mention on a checkout page | 7–9 |
| Forced action | 15 phrases: app-download gate, forced registration, share-to-unlock, forced permission | 8 |
| SaaS billing | On checkout pages: "auto-renew", "billed annually", **"cancel anytime"**, … in text <13 px is severity 8; otherwise severity 5 | 5–8 |
| Hindi | 13 Devanagari phrases | 4–8 |
| Third-party services | Substring match on 17 vendor names in script src or inline JS (optinmonster, sumo, privy, justuno, wheelio, sleeknote, provesource, fomo, useproof, nudgify, trustpulse, hurrify, countdown-timer, exitbee, picreel, recart, klaviyo) | 6 / 0.95 |

Page score = max severity + ⌊log2(n findings)⌋, capped at 10.

**README claims compared with the code (VERIFIED).**
- The README says a "rule-based NLP classifier trained on Princeton's labelled dark pattern dataset" and "Training corpus: yamanalab/ec-darkpattern (2,356) + Mathur (1,818)". **No training code, model, weights or data exist in the repo.** Confirm-shaming detection is a hardcoded list of 34 phrases.
- The README says "Third-Party Services: 22 providers" and also "17". The code lists 17.
- The taxonomy cited as "AidUI unified 27-class taxonomy (Gray et al. 2024)" conflates two works:
  - **AidUI** is Mansur, Salma, Awofisayo & Moran, ICSE 2023: screenshot-based detection of 10 UI dark patterns, the ContextDP dataset of 501 screenshots, overall F1 about 0.65 (https://arxiv.org/abs/2303.06782).
  - **Gray et al. 2024** is the CHI 2024 ontology of 64 types across high, meso and low levels (https://arxiv.org/abs/2309.09640, DOI 10.1145/3613904.3642436).
- CCPA rule numbering in the code (for example "Rule 2 — Scarcity", "Rule 3 — Social Proof") does not appear to match the official list. The official list includes false urgency, basket sneaking, confirm shaming, forced action, subscription trap, interface interference, bait and switch, drip pricing, disguised advertisement, nagging, trick question, SaaS billing and rogue malware. False popularity and overstated scarcity are illustrations under false urgency (PIB release https://pib.gov.in/PressReleasePage.aspx?PRID=1983994; summary via the search results). The exact numbering is INFERRED; check Annexure 1.
- `manifest.json` loads `config.js` as a content script, but `config.js` is gitignored ("Hide config file with secret token") and never committed. Unpacked loading will therefore fail until a stub is created (INFERRED from Chrome behaviour). `content.js` never references any config or token.
- The demo video link is a bare `https://youtu.be`. The README's clone URL points to a differently named repo. Test pages are in `extension/`, not `extension/test-pages/`.
- `CCPA_MAPPING` defines `FAKE_URGENCY` twice.

**False-positive risks for *our* corpus (INFERRED).** Vibe-coded apps are mostly SaaS-style landing pages and prototypes, not real stores. Several rules will fire on benign text:
- "free trial" leads to HIDDEN_SUB severity 7.
- "cancel anytime" counts as a dark pattern, although it is a consumer-friendly disclosure.
- "remove" or "no " substrings inflate trick-question negation counts ("no " matches inside "no thanks" or "know ").
- `\d{1,2}:\d{2}` matches any clock or time display.
- `[class*=price]` grabs the first matching element.
- Vendor substrings "sumo", "fomo" and "privy" can match unrelated script names.
- `isCheckoutPage` is true whenever any `[class*=payment]` or `[class*=checkout]` exists, which is common in Stripe-styled pricing sections.

**Our dataset.** Not used.

## 5. Mapping to established taxonomies

### 5.1 Lumen detectors, mapped to Mathur 2019, Gray 2018 and Gray 2024

Background on the three taxonomies:
- **Mathur et al. 2019 (CSCW)**: about 53K product pages from about 11K shopping sites, 1,818 instances, **15 types in 7 categories**: Sneaking, Urgency, Misdirection, Social Proof, Scarcity, Obstruction, Forced Action. It also found 22 third-party entities offering dark patterns as turnkey solutions (https://arxiv.org/abs/1907.07032).
- **Gray et al. 2018 (CHI)**: 5 strategies: Nagging, Obstruction, Sneaking, Interface Interference, Forced Action (https://dl.acm.org/doi/10.1145/3173574.3174108; the strategy names come from my knowledge of the paper, not re-fetched).
- **Gray et al. 2024 (CHI)**: 64 types at high, meso and low levels, harmonising 10 taxonomies (https://arxiv.org/abs/2309.09640). The high-level names below are from my knowledge of the paper: Sneaking, Obstruction, Interface Interference, Forced Action, Social Engineering. Low-level placement is INFERRED and must be checked against the paper's tables.

| Lumen type | Mathur 2019 (category → type) | Gray 2018 | Gray 2024 (high → meso) | Status for Phase 2 |
|---|---|---|---|---|
| FAKE_URGENCY, FAKE_TIMER | Urgency → Countdown timer, Limited-time message | (not explicit) | Social Engineering → Urgency | Phrase rules: weak. Timer-reset behaviour: defensible method (mirrors Mathur's observation) but needs two timed snapshots |
| SCARCITY | Scarcity → Low-stock / High-demand | n/a | Social Engineering → Scarcity / popularity claims | Need truth check: in a static prototype every stock claim is fabricated. This is an interesting value signal |
| SOCIAL_PROOF | Social Proof → Activity notification, Testimonials | n/a | Social Engineering → Social proof | Extend to "Trusted by 10,000+ teams", invented testimonials and ratings, which are very common in generated landing pages |
| BASKET_SNEAKING, HIDDEN_COST, HIDDEN_SUB, SAAS_BILLING | Sneaking → Sneak into basket, Hidden costs, Hidden subscription | Sneaking | Sneaking | Need interaction flows (cart and checkout). Rarely applicable to our corpus. Keep low priority |
| TRICK_QUESTION (double negation, pre-checked opt-out) | Misdirection → Trick questions; pre-selection | Interface Interference | Interface Interference | Pre-checked consent and newsletter boxes are an important *hidden default*. The detection is simple and defensible (`input.checked` plus label). The negation heuristic needs validation |
| CONFIRM_SHAMING | Misdirection → Confirmshaming | Interface Interference | Interface Interference → emotional manipulation | Replace the phrase list with a classifier (ec-darkpattern-trained RoBERTa, or an LLM) and validate |
| ASYMMETRIC_CONSENT | Misdirection → Visual interference | Interface Interference | Interface Interference → false hierarchy | The area ratio is a defensible measurable proxy. Combine it with pre-consent tracker firing from the HAR |
| NAGGING | n/a | Nagging | (Forced Action or Obstruction: INFERRED, check) | Needs a time series or interaction. Low priority |
| FORCED_ACTION | Forced Action → Forced enrollment | Forced Action | Forced Action | Phrase rules OK as candidate generator. Measure forced sign-up walls structurally (login wall before content) |
| THIRD_PARTY_SERVICE | §Third-party entities (22 providers) | n/a | n/a (provenance) | Factual presence is defensible. Use the full Mathur list plus tracker lists from HAR, not substring matching |
| Not covered | Obstruction (hard to cancel), Disguised ads, Bait and switch, privacy-specific patterns | Obstruction | Obstruction; much of Interface Interference | Gap |

Relevant validated resources:
- **ec-darkpattern** (Yada et al., IEEE BigData 2022): text dataset built from Mathur's 1,818 dark-pattern texts plus non-dark e-commerce texts. Reported accuracy: RoBERTa-large 0.975, BERT-base 0.972, gradient boosting 0.962. Apache-2.0 repo (https://github.com/yamanalab/ec-darkpattern). This is a usable **pretrained-baseline route** for text-level dark-pattern classification. Domain shift to SaaS landing pages must be re-validated.
- **AidUI** (ICSE 2023): screenshot-based, 10 patterns, replication package on Zenodo (https://zenodo.org/records/7644939). It is a candidate for screenshot-level checks. Reported overall F1 is about 0.65 (https://arxiv.org/abs/2303.06782).

### 5.2 Slop / design signals

- **No accepted scientific taxonomy of "AI slop" UI exists that I could find.** Impeccable's catalogue is the de-facto practitioner reference: expert-authored, versioned, Apache-2.0, no published validation.
- Several "quality" rules **do** coincide with established standards and should be measured with the standard tool instead:
  - low-contrast, gray-on-color, tiny-text: WCAG 2.x SC 1.4.3 contrast (the student's formula is the WCAG relative-luminance formula). Use axe-core or Lighthouse accessibility audits for the canonical measure.
  - skipped-heading: axe `heading-order` (a best-practice rule).
  - line-length (about 45–90 characters) and tight-leading: typographic guidance and WCAG 1.4.12 text spacing. Defensible as descriptive measures.
  - broken-image and script-error: Lighthouse "errors in console" and image audits.
- **"Slop" rules** such as purple palette, Inter font, gradient text, nested cards, eyebrow chips, em-dashes and buzzwords should be treated as **descriptive style features**, i.e. hidden-default *prevalence*, not as quality judgements. Reframe "ai-color-palette flagged" as "share of painted pixels or elements in hue band X". For the paper, report distributions per platform and compare them to a human-made baseline corpus (for example a random sample of Tranco sites, or curated design galleries). Thresholds such as "Inter is overused" are the hypothesis, not the instrument.
- **LLM-judged rules** (glassmorphism, identical card grids, hero metric row, aphoristic cadence, amateur SVG, extreme radius) need a rubric, few-shot anchors, multiple samples, and a human-coded stratified subset reporting Cohen's κ or Krippendorff's α before use.

### 5.3 Defensibility summary

| Bucket | Signals |
|---|---|
| **Defensible as-is (factual or standard)** | Presence of pre-checked checkboxes. Presence and identity of third-party scripts and trackers (from HAR). CMP present, reject button present on first layer, accept/reject size ratio (reported as a continuous measure). Meta generator, sourcemap exposure, framework/library fingerprints, Tailwind density, CSS custom-property count. Font families used. Colour statistics. Heading-order and contrast **via axe or Lighthouse**. Impeccable rule hits **as counts at a pinned version** (an instrument, not ground truth) |
| **Needs validation (human coding with κ, or comparison to an established dataset)** | All Impeccable "slop" rules interpreted as "AI-ness" or "low quality". Confirm shaming, urgency, scarcity, social-proof text rules (use ec-darkpattern or Mathur labels for recall, and our own stratified sample for precision). Trick-question negation heuristic. Fake-timer behaviour. All LLM yes/no judgements |
| **Do not use for Phase 2 claims** | Backend AI-text detectors (circular, high false-positive rate on human text). Hosting-domain score (circular). Keyword "site category" softmax (replace with an LLM classification of app purpose, validated by human coding). Lumen severity scores and CCPA mappings (legal mapping is out of scope and the numbering looks wrong). Slop-Detector raw flag totals (unnormalised) |

## 6. Running headless in batch on the Mac without Docker (INFERRED plan; tool facts cited)

Prerequisites:
- `brew install node`, needed only for `npx impeccable`. Alternatively set `IMPECCABLE_BIN` to the darwin-arm64 binary.
- `python3 -m pip install playwright pywb`, then `playwright install chromium`. Use a Python 3.11+ venv from Homebrew, not system 3.9, because the backend code uses `X | None` and `removesuffix`, which need 3.10+ and 3.9+ respectively.
- Do not install the students' extensions. Port them instead.

Pipeline:

1. **Replay archived captures locally.** Option A: serve each capture's WARC/WACZ through `pywb` (`wb-manager init vd; wb-manager add vd <file>; wayback -p 8080`; WACZ support in recent pywb is INFERRED, otherwise add the WARCs). Option B: serve the SingleFile or rendered snapshot directory with `python3 -m http.server`. Replay keeps the original JS, so computed styles, timers and modals re-render. A static HTML snapshot is enough for Impeccable's static rules but not its rendered rules.
2. **Impeccable.** Launch one headless Chrome with `--remote-debugging-port=9222`, then for each replay URL run `impeccable detect --cdp http://127.0.0.1:9222 --viewport 1440x900 --json <url>`, and again at a mobile viewport. Store JSON plus `--list-rules --json` and the engine version. Run once with default settings (aesthetics) and once with `--no-consent-hiding --no-overlay-hiding` if overlay-related rules are wanted. Parallelise with N Chrome instances; the engine is a native binary.
3. **Lumen-derived dark-pattern pass.** Rewrite the detectors as a single pure function `detect(document) → findings[]` and run it with Playwright `page.evaluate`. Before injection, remove `chrome.*` calls, `highlightElement`, the MutationObserver and the jsPDF code. Use static modules only: basic phrases, trick questions/pre-checked, consent asymmetry, confirm shaming, social proof, forced action, Hindi, third-party (better done on the HAR). For timers, take DOM snapshots at t0 and t0+15 s, or let the evaluator poll for 15 s. Skip hidden cost, basket sneaking and nagging unless scripted flows exist.
4. **Slop-Detector.** Supersede it with Impeccable. If the student's own runs are needed for credit, inject `content.js` via `page.add_init_script` with a stub `window.chrome={storage:{local:{set:o=>window.__slop=o}}}`, after screenshots are taken, because the script outlines elements. Its 6 LLM prompts can be reused as a starting rubric for an offline batch LLM-judge over stored screenshots (for example via the Anthropic Message Batches API), but only with a validated rubric.
5. **Backend fingerprint.** `WebsiteFingerprintEngine().run(html=rendered, raw_html_before_js=raw, url=url)` is a pure Python function, and it plus `statistical_linguistic` can be imported and run over stored files directly (python `-I`, isolated). Drop the `hosting_domain` component. Store the sub-signals, not the composite score.
6. **Standard instruments alongside.** Lighthouse (`npx lighthouse <replay-url> --output=json --chrome-flags=--headless`) and axe-core injected through Playwright, both over the same replay URL and viewport.

## 7. What Phase 1 capture must save for these tools (INFERRED, prioritised)

| Artifact | Needed by | Note |
|---|---|---|
| **Replayable archive** (WARC/WACZ with all JS, CSS, fonts, images, no video) | Impeccable rendered rules, Lighthouse, axe, Lumen timers and modals | The single most important item, because it lets us re-run new detector versions later |
| **Raw HTML (pre-JS response)** | Backend fingerprint (signature comments, meta generator), SPA-shell detection | Cheap |
| **Rendered DOM snapshot after settle** (for example load + 3 s), plus a **second snapshot at +15 s** | Lumen text and DOM rules, fingerprint, timer and modal behaviour, nagging-on-load | Save `document.documentElement.outerHTML` and `innerText` |
| **Screenshots**: full-page and above-fold, desktop (1440×900) and mobile (390×844), before any overlay injection | LLM-judge rules, AidUI-style screenshot models, aesthetics/colour analysis, human coding | PNG or WebP. Taken with the consent banner visible (first visit) **and** after dismissing it, if feasible |
| **HAR / network log** (URLs, initiator, type, size, timing; no bodies for media) | Third-party and tracker detection, pre-consent tracking, performance, Mathur provider list | Gives the privacy collateral-value measures |
| **Cookies and localStorage set before any interaction** | Consent-default analysis | |
| **Console errors** | Impeccable `script-error`, quality | |
| **Optional: accessibility tree snapshot, computed styles of text nodes** | Re-derivable from the archive; optional | |
| **Optional: scripted micro-flows** (click primary CTA, open pricing, attempt sign-up, click "reject" in the cookie banner) | Forced action and registration walls, consent obstruction depth | Only for a stratified subsample. Phase 1 should record selectors, not perform purchases |

## 8. Recommendations

1. **Credit the students, but build Phase 2 on pinned, citable instruments.**
   - Impeccable 4.x (Apache-2.0) for design tells.
   - Lighthouse and axe for accessibility and performance.
   - Mathur's taxonomy and provider list, the Gray 2024 ontology for labels, and ec-darkpattern/AidUI as validated baselines.
   - The student repos contribute: the Lumen rule seeds and consent-asymmetry metric, the LLM-judge prompt seeds, the website-fingerprint stack features, and the conceptual mapping. The paper should describe them as "student-developed heuristic detectors, validated in this work".
2. **Validation protocol (Phase 2).**
   - Draw a stratified sample by platform × detector decision, about 300 to 600 pages.
   - Two human coders work from screenshots and DOM, using a codebook derived from the Gray 2024 ontology. Report κ/α.
   - Report per-detector precision and recall against the human labels.
   - Use LLM labelling only after it reaches human-level agreement on that sample.
3. **Fix the license gap.** Ask the student to add a LICENSE (MIT or Apache-2.0) to all three repos before we vendor or port any code.
4. **Add value-relevant detectors the students did not cover**, aimed at generated apps:
   - fabricated social proof and metrics ("10,000+ users", fake testimonials and logos);
   - placeholder or "lorem" content shipped;
   - pre-consent tracking;
   - missing privacy policy or imprint;
   - default-theme retention (shadcn default tokens);
   - exposed sourcemaps and API keys in bundles (security collateral);
   - gendered or culturally specific stock imagery (representation, needs screenshots plus human coding).
