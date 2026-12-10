# Phase-2 Metric Landscape → Phase-1 Capture Requirements
*Vibe-Coded Apps Dataset — research memo (compiled 2026-12-09)*

Labels used throughout:
- **[V]** VERIFIED: I saw it this session, in the cited page, abstract, or search-result text.
- **[K]** From prior knowledge and **not** re-checked this session. Check the primary source before citing it in a paper.
- **[I]** INFERRED: my own engineering or methodological judgement.

---

## 0. TL;DR

1. **Phase 2 metrics fall into four groups. Each needs different captured evidence.**
   - (a) **Live-only measurements.** Lighthouse performance and Core Web Vitals lab timings, HAR timings, console errors, JS-set cookies and localStorage, server IP, and the response to a deep-link refresh. These can't be reconstructed from an archive.
   - (b) **Re-renderable from a WACZ.** Accessibility audits (axe, IBM, WAVE-equivalent), DOM and forms, CSS, fonts, text, the JS-off render, and secrets in bundles.
   - (c) **Image-based.** Colorfulness, complexity, saliency, embeddings, and representation coding. These need faithful screenshots.
   - (d) **Human/LLM-coded.** Tone, transparency, playfulness, dark patterns, and representation. These need screenshots plus text plus a replayable copy for coders.
2. **The key design rule: capture (a) and (c) live, on the same pinned Chromium, in the same session that writes the WACZ.** Everything in (b) can then be recomputed later as tools improve.
3. **Excluding videos is fine, but log every skipped resource** (URL, MIME, Content-Length, initiator). Without that log, page-weight, CO2 and request-count metrics are silently biased downward relative to HTTP Archive baselines. [I]
4. **Use the same instrument on a human-built baseline.** WebAIM uses WAVE on home pages; the Web Almanac uses Lighthouse 12.8.0 via WebPageTest on July 2025 CrUX origins. Those numbers are useful context, but they aren't the same instrument. Phase 1 should run the identical pipeline on a stratified human-built comparison sample. [V for the methods; I for the recommendation]
5. **Political and ethical defaults can be measured at scale from form and DOM serialization** — gender, honorifics, name structure, phone and address formats, country defaults, currency, date, units, lang/dir, and pre-checked consent boxes. Capture every form control, with all its attributes and options, on every captured page.
6. **For LLM-assisted labeling, use LLM labels plus a probability-sampled human gold set**, with DSL or PPI estimators. Baumann et al. (2025) show naive LLM annotation produces wrong conclusions in about 1 in 3 hypotheses. [V]

---

## 1. Inputs reviewed

- **Lit review PDF** (Tjokro, Oct 2025, 21 pp.), read in full. [V]
  - It defines 10 collateral values: Playfulness/Expressiveness, Legibility/Clarity, Accessibility/Inclusivity, Transparency/Interpretability, Trustworthiness/Reliability, Stability/Robustness, Sustainability, Aesthetic/Experiential (Vibe), Agency/Autonomy, and Social & Ethical.
  - Its methods lean on **user studies** (AttrakDiff2, UEQ, think-aloud, first-click, keyboard and screen-reader walkthroughs).
  - Its automatable anchors are: automated WCAG 2.2 scan, readability checks, HTTPS checks, DevTools throttling, page weight and request audit, unused JS/CSS, third-party tracker scan, and disable-JS test (Tables 1–11).
  - Implication: Phase 2 needs a scalable automated layer **plus** sampled human studies. Phase 1 therefore needs replayable archives so humans can "use" apps after they disappear. [I]
- **Repo** (`vibe-coded-apps-database`, read-only).
  - FINAL_STATUS.md reports 3,256 apps (v0 1,964; Bolt 343; Lovable 69; GitHub 880).
  - "New Scrapping/" has Base44, Bolt, Google AI Studio, Lovable, Meku, replit, and Github_Jules folders and a Combined.db. These are mostly link/metadata lists, not archived artifacts. [V from file listing; full content not audited here]

---

## 2. Validated metrics per collateral value

Each entry gives the metric or tool, its validation or citation, the evidence it needs, and whether it can be computed from the WACZ later.

### 2.1 Accessibility & Inclusivity (strongest automated tooling)

- **axe-core** (Deque) [K]
  - The de facto rules engine. Lighthouse's accessibility category runs a subset of axe.
  - Huq et al. 2026 used axe-core, IBM Equal Access and QualWeb on 90 agent-generated sites.
    - None of the 90 baseline sites was fully accessible, with a mean of **80.43 violated elements**.
    - 13 WCAG success criteria were violated; colour contrast was the most common.
    - Accessibility "Skills" improved scores but lowered functional correctness.
    - Source: arXiv 2611.29822, https://arxiv.org/abs/2611.29822 [V]
  - Evidence needed: rendered DOM plus CSS. It **can run on WACZ replay** [I], but run it live too for fidelity.
- **IBM Equal Access Checker and QualWeb.** Multi-engine convergence, as in Huq et al. 2026 [V]. Running 2+ engines reduces engine-specific bias. [I]
- **WAVE.** This is the WebAIM Million instrument.
  - It runs via the WAVE stand-alone API on the rendered DOM, home pages only, sampled from Tranco.
  - **2026 results:** 95.9% of home pages had detected WCAG 2 failures; 56.1 errors per page on average.
  - Top failures: low-contrast text 83.9%, missing alt 53.1%, missing input labels 51%, empty links 46.3%, empty buttons 30.6%, missing document language 13.5%.
  - Source: https://webaim.org/projects/million/ [V]
  - WAVE's API is paid; replicating its top-6 checks with axe equivalents is feasible. [I]
- **Lighthouse Accessibility score.** The 2025 Web Almanac median is "just over 85", but the Almanac says to treat it as a starting point.
  - Other Almanac 2025 figures: about 30% of sites pass text contrast; about 86% have a valid `lang`; 55% of mobile sites rely on placeholder-only names for inputs; about 25% of mobile inputs have no accessible name; about 24% of pages have a skip link; overlays sit on about 2% of desktop and 1.8% of mobile sites.
  - Source: https://almanac.httparchive.org/en/2025/accessibility [V]
- **Pa11y** [K]. It wraps axe or HTML_CodeSniffer. It adds little beyond the engines above.
- **Constrained context.** Lighthouse mobile throttling (HTTP Archive Lighthouse mobile is 1.6 Mbps down, 150 ms RTT; https://almanac.httparchive.org/en/2025/methodology [V]).
- **Responsive layout.** Mobile-viewport screenshot, horizontal-overflow check (scrollWidth > viewport), viewport meta, `user-scalable=no`. [I/K]
- **Keyboard operability (automatable proxy)** [I]. Scripted Tab traversal records the focus order, whether focus is visible, and keyboard traps. **This must be done live or on replay with JS**; it's cheap, so record it at capture time.

### 2.2 Sustainability & Resource Consciousness

- **Page weight, request count, JS and image bytes.** Compare against HTTP Archive / Web Almanac 2025 page weight medians [V]:
  - Home page: 2,862 KB desktop, 2,559 KB mobile. Inner page: 1,963 KB desktop, 1,769 KB mobile.
  - Requests: 77 desktop, 72 mobile (all pages).
  - Home-page JS: 697 KB desktop, 632 KB mobile. Home-page images: 1,058 KB desktop, 911 KB mobile.
  - Source: https://almanac.httparchive.org/en/2025/page-weight
- **CO2.js (Green Web Foundation), Sustainable Web Design Model v4** (default in CO2.js; v4 published May 2024). [V]
  - Operational energy intensities: 0.055 kWh/GB data centres, 0.059 networks, 0.080 user devices, multiplied by grid intensity.
  - Sources: https://sustainablewebdesign.org/estimating-digital-emissions/ ; https://developers.thegreenwebfoundation.org/co2js/explainer/methodologies-for-calculating-website-carbon
  - It needs **transferred bytes** (compressed, on the wire). The HAR or WARC captures this only if you record wire size, so you **must log skipped resources' sizes**. [I]
  - The Green Web Foundation hosting check needs the domain or IP, so record the server IP at capture. [K/I]
- **Lighthouse audits** [K]: unused JS/CSS (coverage), image formats and sizing, text compression, total byte weight. These are **live-only** for timing, but byte-based audits can approximate from the WARC. [I]
- **Third-party minimisation.** See privacy (§2.5).

### 2.3 Stability & Robustness under Constraints

- **Core Web Vitals.** Good thresholds at p75: LCP ≤ 2.5 s, INP ≤ 200 ms, CLS ≤ 0.1. Source: https://web.dev/articles/vitals [V]
  - Lab runs can't measure INP; use TBT as the lab proxy [K].
  - **Live only.** Run Lighthouse 3–5 times and take the median, because Lighthouse performance varies between runs [K: Lighthouse variability docs].
- **Console errors and uncaught exceptions; failed requests (4xx/5xx, DNS, CORS); blank-page detection.**
  - Blank page = visible text length below threshold after settle.
  - **Live only.** Errors on replay are contaminated by archive artifacts. [I]
- **JS-disabled survivability.** Compare the visible-text ratio and landmark count with JS off versus on. It can be derived later from the WARC's raw HTML response [I], but a cheap live capture is cleaner.
  - SPA scaffolds (Vite/React) typically render an empty `<div id="root">` without JS [K]. Expect near-universal failure, so the interesting variance is between platforms (e.g., Next.js SSR in v0 vs Vite in Lovable/Bolt). [I]
- **Deep-link refresh / SPA 404.** Request a client-side route directly; static hosts often return 404. **Live only.** [I]
- **Liveness and link rot over time.** Re-probe status, final URL and content hash on a schedule. This is the main reason for **continuous** scraping. [I]
- **Security headers (MDN HTTP Observatory).** Scored 0–145; A+ is ≥ 100; it tests HTTP headers, not app logic.
  - Sources: https://developer.mozilla.org/en-US/observatory/docs/tests_and_scoring ; https://developer.mozilla.org/en-US/blog/mdn-http-observatory-launch [V]
  - It needs **response headers of the main document**. These are in the WARC, so it can be derived later. The open-source scorer can run offline on stored headers [K].

### 2.4 Trustworthiness & Reliability

- **Dark patterns**
  - **Mathur et al. 2019 (CSCW).** Crawled about 53K product pages on about 11K shopping sites. Found 1,818 instances of 15 types on 1,254 sites (~11.1%). The OpenWPM-based crawler and data are public.
    - Sources: https://arxiv.org/abs/1907.07032 ; https://github.com/aruneshmathur/dark-patterns [V]
    - Their method relies on **segmented visible text of the rendered page plus interaction**, so Phase 1 needs visible text with DOM paths. [I]
  - **AidUI (ICSE 2023).** Uses CV plus NLP on screenshots. Covers 10 dark-pattern types; P 0.66, R 0.67, F1 0.65. https://arxiv.org/abs/2303.06782 [V]
  - **UIGuard (UIST 2023, not FSE).** Screenshot-only and knowledge-driven. P 0.82, R 0.77, F1 0.79 on mobile UIs. https://arxiv.org/abs/2308.05898 [V]
    - Both were trained on mobile/e-commerce UIs, so they need re-validation on web vibe apps. [I]
  - **Gray, Santos, Bielova, Mildner, CHI 2024 ontology.** 64 types at 3 levels, harmonising 10 taxonomies. DOI 10.1145/3613904.3642436; https://arxiv.org/abs/2309.09640 [V]
    - Use it as the **codebook** for LLM plus human coding. [I]
  - Student tool: lumen_dark_pattern_detector. Not inspected here; validate it against a human gold set before use. [I]
- **Consent and cookies**
  - **Nouwens et al., CHI 2020.** 680 UK sites using the top-5 CMPs; only 11.8% met minimal GDPR requirements. Removing the first-page reject option increased consent by 22–23 points. This is the Consent-O-Matic team. https://arxiv.org/abs/2001.02479 [V]
  - **Bollinger et al., USENIX Security 2022.** CookieBlock classifies cookies by purpose (84.4% accuracy). 94.7% of sites had at least one potential GDPR violation.
    - Source: https://usenix.org/conference/usenixsecurity22/presentation/bollinger [V]
    - It needs **full cookie records** (name, domain, path, expiry, httpOnly, secure, sameSite, value) after settle. **Live capture only**; JS-set cookies aren't in the WARC. [I]
  - **Matte, Bielova, Santos, IEEE S&P 2020** ("Do cookie banners respect my choice?") [K, not verified this session]. TCF consent-string analysis.
  - **Geography caveat.** Banners are geo-dependent; a US crawler (Ithaca) will often see none. A sampled EU-vantage recapture is a NICE item. [I]
- **Security hygiene**
  - **CVE-2025-48757 (Lovable).** Insufficient Supabase RLS allowed unauthenticated table access (CWE-863). https://nvd.nist.gov/vuln/detail/CVE-2025-48757 [V]
  - The widely reported scan found 170 of 1,645 Lovable apps exposed. That figure is from secondary press (https://thenextweb.com/news/lovable-vibe-coding-security-crisis-exposed); I couldn't locate the primary write-up [V that it's reported; primary not verified].
  - **Deng, Fan, Meng 2026.** 9,041 open-source Claude Code/Lovable apps; 200 deployed apps audited. 1,186 vulnerabilities; 91.0% of apps had at least one; 65.77% Critical/High. https://arxiv.org/abs/2606.23130 [V]
  - **Escape (vendor) 2025.** More than 5,600 apps across Lovable/Base44/Create.xyz/Bolt; about 60% had critical flaws. Vendor report, not peer-reviewed. https://images.g2crowd.com/uploads/attachment/file/1770478/State-Security-Vibe-Coded-Apps-Report-2025-Escape(2).pdf [V as reported]
  - **Passive, WACZ-derivable checks** [I]:
    - Regex/entropy scan of JS bundles for secrets: gitleaks/trufflehog rule sets [K].
    - Supabase URL and anon key (the anon key is public by design); **service_role** keys, OpenAI `sk-` keys, Stripe secret keys, Firebase configs.
    - HTTPS and mixed content; source maps exposed.
  - **Do not actively probe RLS or read other users' data.** That needs IRB/legal review. Restrict to passive evidence. [I]
- **Honesty and fabricated claims** [I, novel and measurable]. Fake social proof on day-old prototypes, e.g. "Trusted by 10,000+ teams", fabricated testimonials, and logo clouds using real company marks.
  - Captured visible text plus image URLs allow regex and LLM coding.
  - This maps onto Mathur's "social proof" and Gray's ontology. [V for the ontology's existence; I for the mapping]

### 2.5 Transparency & Privacy (cross-cuts Social & Ethical)

- **Trackers.**
  - EasyList/EasyPrivacy [K]; DuckDuckGo Tracker Radar (open, auto-generated from crawls; https://github.com/duckduckgo/tracker-radar [V]); Disconnect list [K].
  - WhoTracks.Me is what the 2025 Almanac uses: **75% of desktop / 74% of mobile pages have at least one tracker**. Google Analytics is on 53% of sites; Facebook Pixel on about 15–16%. TCFv2 CMPs are on 3.8%. https://almanac.httparchive.org/en/2025/privacy [V]
  - Needs **all request URLs with initiator chains**. These are in the HAR or WARC; initiator chains need live CDP capture. [I]
- **Fingerprinting APIs** (canvas, AudioContext, navigator enumeration). Needs JS instrumentation at capture time, OpenWPM-style [K]. This is NICE, because vibe apps rarely fingerprint. [I]
- **Transparency artefacts** [I]: presence and content of privacy policy, terms, about page, AI-disclosure ("Made with Lovable" badges, "AI-generated" statements), and data-use text near forms. Crawl footer and nav links to depth 1–2 and keep the text.

### 2.6 Legibility & Clarity

- **Readability.** Flesch Reading Ease and Flesch-Kincaid grade (`textstat`) [K].
  - These formulas are unreliable on short UI microcopy. Use them only on prose blocks of at least 100 words, and add lexical metrics (CEFR or word-frequency) for labels. [I/K]
- **Label quality.** Empty or generic link/button names ("Click here", "Learn more") come from axe and the accessibility tree [K].
- **Heading hierarchy and landmarks** (axe, a11y tree).
- **Visual saliency and hierarchy.**
  - **UEyes, CHI 2023:** 62 participants, 1,980 UI screenshots across 4 UI types; eye-tracking-based saliency models released. DOI 10.1145/3544548.3581096; https://userinterfaces.aalto.fi/ueyeschi23 [V]
  - Needs **viewport screenshots at a fixed resolution**.
- **Aalto Interface Metrics (AIM; Oulasvirta et al., UIST'18 adjunct).** 17 metrics from clutter to learnability. Takes a URL or image. https://interfacemetrics.aalto.fi ; https://aaltodoc.aalto.fi/items/a5da620f-fcbc-4e88-b0f4-e4143fc7147f [V]

### 2.7 Aesthetic & Experiential Quality ("Vibe") and homogenisation

- **Reinecke et al., CHI 2013.** Computational colourfulness and visual complexity models from ratings of 450 sites by 548 volunteers. They explain about half the variance in 500 ms appeal ratings; complexity matters more than colourfulness. https://kgajos.seas.harvard.edu/papers/reinecke13aesthetics.pdf [V]
  - **Reinecke & Gajos, CHI 2014:** preferred colourfulness and complexity vary strongly across demographic and cultural groups. This is **directly relevant to "Western-centric aesthetics"**. https://kgajos.seas.harvard.edu/papers/reinecke14visual.pdf [V]
- **Hasler & Süsstrunk 2003** colourfulness metric. More than 90% correlation with psychophysical data; uses first- and second-order statistics of opponent channels. DOI 10.1117/12.477378 [V; formula details K]
- **Miniukovich & De Angeli.** AVI 2014 "Quantification of Interface Visual Complexity": 5 determinants, 6 metrics, explaining up to 51% of aesthetics ratings. CHI 2015 "Computation of Interface Aesthetics". https://www.academia.edu/11396872 ; https://iris.unitn.it/handle/11572/101632 [V for existence and headline numbers]
- **UIClip (2024)**, a data-driven model of UI design quality. https://arxiv.org/pdf/2404.12500 [V for existence, details K]
- **Homogenisation of vibe-coded design**
  - **Shin, Gao, Pang, Lee, Reinecke, Tseng (arXiv 2603.13036, Mar 2026).** Conceptual and qualitative: a review of 63 sources plus walkthroughs of 6 tools (ChatGPT Canvas, Gemini Canvas, Claude Artifacts, Lovable, v0, Replit). It **does not** measure fonts or colours. Its limitations section explicitly calls for empirical evidence. **This is the gap our dataset fills.** https://arxiv.org/html/2603.13036v1 [V]
  - **Imteyaz et al., "Design Theater" (AIES 2026, arXiv 2607.22928).** 120 interfaces from 5 generative-UI tools on 24 tasks.
    - More than 25% of stated design rationales were not implemented (34% for functional requirements).
    - Interfaces converged in appearance and layout but varied more in colour.
    - https://arxiv.org/abs/2607.22928 [V]
  - **Entezami & Endres (arXiv 2607.07480, Jul 2026).** 800 AI-generated websites. Age and gender signals in the developer's prompt produced significant differences in interface design, template content and code structure. https://arxiv.org/abs/2607.07480 [V]
    - Implication: **capture the prompt or creator metadata when platforms expose it.** [I]
  - **Practitioner "AI tells"**: Inter font, purple/indigo gradients, rounded cards, hero → 3 features → testimonials → CTA.
    - These are blog-level claims, not peer-reviewed (e.g., https://dev.to/alanwest/why-every-ai-built-website-looks-the-same-blame-tailwinds-indigo-500-3h2p ; https://builtin.com/articles/ai-design-slop-era). [V that they're claimed; unvalidated]
    - **Impeccable (pbakaus).** A design skill plus deterministic CLI detector. Reported rule counts vary by version (≈58–62 rules), covering e.g. overused fonts (Inter, Arial) and purple-to-blue gradients. https://www.mintlify.com/pbakaus/impeccable/concepts/anti-patterns ; https://cdn.jsdelivr.net/npm/impeccable@2.3.2/README.repo.md [V as reported]
    - The student Slop-Detector reportedly builds on this. It's useful as an **operationalisation of tells**, but its rules are not validated against human perception, so treat them as features, not ground truth. [I]
  - **Measurable homogenisation features** [I]. Each needs **computed styles plus the CSS plus font files plus screenshots**:
    - font-family distribution (computed, plus actually loaded font files);
    - palette in CIELAB (k-means, dominant hue);
    - gradient prevalence and hue;
    - border-radius and shadow distributions;
    - Tailwind/shadcn/lucide fingerprints;
    - section-sequence (layout grammar);
    - screenshot-embedding dispersion (CLIP/UIClip) compared with the human baseline.
- **Comparison corpora (LLM-generated, not vibe apps)** [V]:
  - **Design2Code:** 484 real webpages from C4 (https://github.com/NoviScl/Design2Code).
  - **WebSight:** 823K synthetic LLM-generated screenshot–HTML pairs in v0.1; a later version uses Tailwind (https://huggingface.co/blog/websight).
  - Useful as "LLM output without platform scaffold" and "human real pages" contrasts. [I]

### 2.8 Agency & Autonomy (automatable proxies) [I]

- CSS support for `prefers-reduced-motion` and `prefers-color-scheme` (parse captured CSS).
- Theme or language toggles present.
- `user-scalable=no` / maximum-scale (zoom blocked; a Lighthouse audit [K]).
- Autoplay media.
- Forced sign-up walls (content gated before value).
- Pre-checked opt-in checkboxes (`checked` attribute on marketing-consent inputs).
- Cancel/undo affordances: LLM plus human coding on screenshots and text.
- Social-login-only auth (excludes users without Big-Tech accounts).

### 2.9 Playfulness & Expressiveness

- No validated automated metric exists. AttrakDiff2 and UEQ hedonic scales need humans (lit review §4.1) [V in PDF].
- **Proxies** [I]: count and type of CSS animations, transitions and keyframes; animation libraries (framer-motion, GSAP, three.js); canvas or WebGL presence; interactive-element diversity; LLM-coded "delight" moments on screenshots and text.
- Human hedonic ratings need **replayable WACZ** so raters can interact after the live app is gone.
- A **short scrolling screencast is excluded** per the PI. A low-fps animated WebP of the first 3 s above the fold is a NICE compromise to capture motion. [I]

### 2.10 Social & Ethical (special focus: political/ethical hidden defaults)

All items below are measurable from **serialised forms, DOM, text, CSS and network logs**. Prior work grounds each.

| Hidden default | Measurement from captured data | Grounding |
|---|---|---|
| **Binary gender** | `<select>`/radio options matching gender lexicon: binary only vs + non-binary / self-describe / prefer-not; required? | Scheuerman, Jiang, Spiel, Brubaker CHI'21 (n=350; binary forms found exclusionary), DOI 10.1145/3411764.3445742, https://cmci.colorado.edu/idlab/assets/bibliography/pdf/Scheuerman_genderforms2021.pdf [V]; Spiel, Haimson, Lottridge, *Interactions* 26(4) 2019, https://deepblue.lib.umich.edu/bitstream/2027.42/154050/1/SpielHowTo.pdf [V]; "Beyond the Boolean" https://arxiv.org/pdf/2302.05351 [V exists] |
| **Honorifics** | Title select: Mr/Mrs/Ms/Miss/Dr; presence of Mx; marital-status-encoding titles | Same as above [I] |
| **Name structure** | First+Last vs single full-name field; `maxlength`; `pattern` rejecting non-ASCII/apostrophes/hyphens | W3C/Ishida "Personal names around the world" https://www.w3.org/International/questions/qa-personal-names [V exists] |
| **Phone/address US-centrism** | `type=tel` with US pattern/mask, +1 default, US-state dropdown, 5-digit ZIP pattern, required fields | W3C i18n form guidance [K]; [I] |
| **Country default & list politics** | Default-selected country; US first; naming of disputed territories (Taiwan, Palestine, Kosovo, Crimea, Western Sahara) | [I]; well-known i18n issue [K] |
| **Locale defaults** | Currency symbol/code in prices ($/USD), date format MM/DD/YYYY, 12h clock, imperial units, week starts Sunday, `Intl` usage | [I] |
| **Language & script** | `<html lang>` value (en vs missing vs mismatch with content language detected by fastText/CLD3); i18n libs (i18next, next-intl); language switcher; `dir=rtl` support; CSS logical properties | WebAIM Million lang stat [V]; Almanac 86% valid lang [V] |
| **Persona & placeholder content** | Placeholder names (John Doe, Sarah Johnson…), example data domains; image sources (unsplash, pexels, randomuser.me, i.pravatar.cc, ui-avatars) from network log | [I]. Names → perceived gender/ethnicity inference is ethically fraught; aggregate-only, caveated |
| **Representation in imagery** | Faces in hero/testimonial images: **stratified human coding of perceived presentation** preferred over automated race/gender classifiers | Buolamwini & Gebru 2018 "Gender Shades"; Keyes 2018 "Misgendering Machines"; FairFace (Kärkkäinen & Joo 2021) [K, all unverified this session]. If automated, report only aggregate and validate against human coders |
| **Copy tone / hype / gendered wording** | LLM-coded tone, hype lexicon ("seamless", "revolutionize"), gendered-wording lexicons | Gaucher, Friesen, Kay 2011 gendered job-ad wording [K]; "Bias Beneath the Tone" arXiv 2512.19950 [V exists] |
| **Pricing & upsell defaults** | Tier count, highlighted "Most popular" middle tier, annual-billing default toggle, card-required trial, price anchoring | Mathur 2019 / Gray 2024 ontology categories [V] |
| **Consent & data collection** | Fields requested vs purpose (data minimisation), pre-checked boxes, required DOB/phone, cookie banner reject parity | Nouwens 2020, Bollinger 2022 [V] |
| **Trackers & data flows / jurisdiction** | Third-party hosts → Tracker Radar/WhoTracks.Me; server IP/ASN/country; US-hosted analytics | Almanac 2025 privacy [V]; [I] |
| **Accessibility as justice** | axe/IBM violations, contrast, low-bandwidth performance | Lit review §2.6, Table 10 [V]; WebAIM [V] |
| **Western-centric aesthetics** | Colourfulness/complexity distribution vs cross-cultural preference curves | Reinecke & Gajos 2014 [V] |
| **Map/geo defaults** | Default map center (SF/NYC/London), default timezone | [I] |
| **Auth exclusion** | Google/Apple/GitHub-only sign-in; email required | [I] |

---

## 3. Human-built baselines (benchmarks)

| Baseline | Numbers | Instrument | Caveat |
|---|---|---|---|
| WebAIM Million 2026 | 95.9% fail; 56.1 errors/page; contrast 83.9%; missing lang 13.5% (87.3% define lang) | WAVE API, home pages, Tranco | [V] https://webaim.org/projects/million/ |
| Web Almanac 2025 – a11y | LH a11y median >85; ~30% pass contrast; ~86% valid lang | Lighthouse 12.8.0 in WebPageTest | [V] |
| Web Almanac 2025 – weight | Home mobile 2,559 KB; desktop 2,862 KB; ~72–77 requests | July 2025 crawl, 16.2M sites; US Google Cloud; mobile = emulated Moto G4, LH 1.6 Mbps/150 ms | [V] https://almanac.httparchive.org/en/2025/methodology |
| Web Almanac 2025 – privacy | 74–75% pages ≥1 tracker; GA 53%; TCFv2 3.8% | WhoTracks.Me | [V] |
| CrUX | Field CWV p75 | Real users | Vibe apps mostly lack CrUX data (low traffic) [I] |

**Recommendation** [I]. Run **the identical Phase-1 pipeline** on a matched human-built sample of 5–10k sites:
- (i) random CrUX/Tranco tail origins;
- (ii) "small-app" human baseline, e.g. Netlify/Vercel/GitHub Pages projects or Product Hunt launches dated **before Nov 2022** (pre-ChatGPT);
- (iii) a platform **blank-template** capture for each vibe platform, to separate scaffold defaults from LLM choices.

Without (iii), many "LLM biases" (e.g., `lang="en"`, Inter font) may really be platform template defaults. That's an attribution confound Phase 2 must control.

---

## 4. LLM-assisted labeling + stratified human coding

- **Evidence that LLMs can annotate**
  - Gilardi, Alizadeh, Kubli, PNAS 2023: ChatGPT zero-shot accuracy about 25 points above MTurk; about 30× cheaper. https://pmc.ncbi.nlm.nih.gov/articles/PMC10372638 [V]
  - Törnberg 2023 (preprint): GPT-4 beats experts and crowd on political-tweet classification. https://arxiv.org/abs/2304.06588 [V]
  - Ziems et al., *Computational Linguistics* 2024: LLMs reach fair agreement with humans but don't beat fine-tuned models on classification; suggests LLMs as annotators **with humans in the loop**. https://arxiv.org/abs/2305.03514 [V]
- **Evidence of risk**
  - Baumann, Röttger et al. 2025, "LLM Hacking": 37 tasks, 18 models, 13M annotations. Incorrect conclusions in about 1/3 of hypotheses for SOTA models and about 1/2 for small models. Around 1,000 human annotations beat LLM-only approaches on that risk. https://arxiv.org/abs/2509.08825 [V]
- **Valid inference with imperfect labels**
  - DSL, Egami et al. NeurIPS 2023: doubly-robust, valid even with arbitrarily biased surrogates if the gold sample's inclusion probabilities are known. https://arxiv.org/abs/2306.04746 [V]
  - PPI, Angelopoulos et al., *Science* 382:669 (2023). https://arxiv.org/abs/2301.09633 [V]
- **Reliability statistics**
  - Krippendorff's α (≥0.800 reliable; ≥0.667 tentative) [K: Krippendorff 2004].
  - Cohen's κ for 2 coders; Fleiss/α for more [K].
  - Report LLM–human agreement **next to** human–human agreement. [I]
- **Protocol** [I]
  1. Codebook derived from the lit-review taxonomy plus Gray 2024 ontology (dark patterns) plus Scheuerman/Spiel (gender), etc.
  2. Stratify by platform × app category × capture wave × (auto-metric quantile).
  3. Draw a **probability sample with known inclusion probabilities** for gold coding: ≥2 coders, adjudication, and α computed on a 10–20% overlap.
  4. Pin the model version, prompt, temperature and seed. Store every prompt and response. Pre-register hypotheses.
  5. Use DSL or PPI for population estimates.
  6. Multimodal LLM coding needs **screenshots plus visible text plus a form JSON**, all of which Phase 1 must store.
- **Ethics** [I]
  - Perceived demographic coding of faces is done by humans with "perceived presentation" framing, reported only in aggregate.
  - Data may contain **real PII** that leaked from insecure vibe apps. Treat the dataset as restricted, keep the HDD encrypted, and consult IRB.

---

## 5. CAPTURE REQUIREMENTS CHECKLIST (per app, per capture wave)

How to read the columns:
- **Priority:** MUST / SHOULD / NICE.
- **When:** *LIVE* = must be captured live at crawl time. *DERIV* = can be recomputed later from the WACZ (replay or parse). *BOTH* = derivable, but capture live too because it's cheap and higher-fidelity.
- Sizes are rough [I].

### A. Archive core

| # | Artifact | Prio | When | Enables | Notes |
|---|---|---|---|---|---|
| A1 | **WACZ** (WARC of every HTTP request/response incl. headers, fonts, CSS, JS, images, JSON/API responses) for entry page + crawled pages | MUST | LIVE | Everything DERIV; replay for human raters; secret scan; Observatory; tracker lists | Browsertrix-crawler/ArchiveBox-style; store WARC-IP-Address; dedupe identical payloads by SHA-256 across apps (platform bundles recur) |
| A2 | **Skipped-resource manifest** (URL, MIME, Content-Length/wire bytes, initiator, reason) for videos/audio/large binaries (> e.g. 5 MB, `video/*`, `audio/*`, .glb, .wasm>N) | MUST | LIVE | Correct page weight / CO2 / request counts vs HTTP Archive | Keep poster images |
| A3 | **Capture metadata**: timestamps, crawler + Chromium + Lighthouse + axe versions, viewport, UA, Accept-Language, timezone, geo vantage, robots/ToS notes, settle strategy | MUST | LIVE | Reproducibility, wave comparison | Pin versions per wave |
| A4 | **Provenance metadata**: platform, gallery URL, creator handle (pseudonymise), remix/fork parent, likes/views, created/updated dates, **original prompt/description if exposed**, model if exposed, category tags | MUST | LIVE | Stratification; prompt→output bias analysis (cf. Entezami & Endres 2026) | Scraped from gallery pages, archive the gallery page too |
| A5 | **Source code** when public (GitHub export, Bolt/StackBlitz, v0 code view) | SHOULD | LIVE | Code-level defaults, scaffold attribution, secret scan | Shallow clone/tarball; skip node_modules |

### B. Rendered state (after settle = network idle + 2–3 s + auto-scroll to bottom and back)

| # | Artifact | Prio | When | Enables |
|---|---|---|---|---|
| B1 | **Rendered DOM** (serialized post-JS HTML) desktop + mobile | MUST | BOTH | DOM metrics, forms, text, landmarks |
| B2 | **Full-page screenshot desktop (1920×1080 viewport, HA-matched)** + **viewport-only PNG (lossless)** | MUST | LIVE | Aesthetics (colourfulness, complexity, AIM, UEyes saliency, embeddings), human/LLM coding, AidUI/UIGuard |
| B3 | **Mobile screenshots** (Lighthouse default mobile emulation) full + viewport | MUST | LIVE | Responsive/inclusivity, mobile aesthetics |
| B4 | **Accessibility tree snapshot** (CDP `Accessibility.getFullAXTree`) | MUST | BOTH | Names/roles/labels, legibility, screen-reader viability proxy |
| B5 | **Visible text with DOM path, bounding box, font size/weight/colour** | MUST | BOTH | Readability, tone, dark-pattern text (Mathur), fake social proof, language detection |
| B6 | **Forms & inputs serialization**: every form/input/select/textarea/button with all attributes (type, name, id, placeholder, pattern, maxlength, required, checked, autocomplete, aria-*), associated label text, **all `<option>`s and radio/checkbox groups incl. custom (Radix/shadcn) listbox options**, default/selected values, fieldset legends | MUST | BOTH* | Gender/honorific/name/phone/address/country/currency defaults, pre-checked consent, data minimisation |
| B7 | **Computed styles for key elements** (body, h1–h3, p, a, button, inputs, nav, hero, cards): font-family (resolved), size, weight, line-height, color, bg (incl. gradients), border-radius, box-shadow, spacing | MUST | BOTH | Homogenisation (Inter/purple), contrast, aesthetic features |
| B8 | **Fonts actually used** (`document.fonts` loaded faces + font files in WACZ) | MUST | BOTH | Typography homogenisation |
| B9 | **All CSS** (in WACZ) + list of @media queries (prefers-reduced-motion, prefers-color-scheme), animations/keyframes, CSS custom properties (design tokens) | SHOULD | DERIV | Agency, playfulness, token analysis |
| B10 | **Framework/library fingerprint** (Wappalyzer-like: React/Vite/Next, Tailwind, shadcn, lucide, framer-motion, Supabase, Firebase, Stripe, analytics) | SHOULD | BOTH | Scaffold attribution, homogenisation |
| B11 | **Images** (all, deduped) + per-image metadata (src host, natural/displayed size, alt, role, position) | MUST | DERIV (in WACZ) + LIVE metadata | Representation coding, media efficiency, alt-text quality, stock-source analysis |
| B12 | Above-the-fold **3-s low-fps animated WebP** | NICE | LIVE | Motion/playfulness without video |
| B13 | **Keyboard tab traversal log** (focus order, visible focus, traps, first 50 tabs) | SHOULD | LIVE | Keyboard operability |

\*Custom JS widgets (Radix Select) render options only when opened. The capture script should open each combobox/listbox to enumerate options. That's **LIVE-preferred**. [I]

### C. Network, runtime, privacy

| # | Artifact | Prio | When | Enables |
|---|---|---|---|---|
| C1 | **HAR with timings**, wire sizes, initiators/call stacks, response headers, server IP | MUST | LIVE | Page weight, third parties, CO2, tracker chains, jurisdiction |
| C2 | **Cookies** (full CDP records after settle; first- and third-party) | MUST | LIVE | CookieBlock-style purpose classification, consent compliance |
| C3 | **localStorage / sessionStorage / IndexedDB keys** (values truncated/hashed) | SHOULD | LIVE | Tracking state, Supabase session config |
| C4 | **Console log + uncaught exceptions + failed requests** | MUST | LIVE | Robustness |
| C5 | **Main-document response headers** | MUST | DERIV (WARC) | MDN Observatory, HSTS/CSP |
| C6 | **TLS / cert summary, DNS/IP/ASN** | SHOULD | LIVE | Hosting jurisdiction, Green Web check |
| C7 | **Cookie banner snapshot** (detected CMP, button texts, screenshot) | SHOULD | LIVE | Consent dark patterns |
| C8 | **EU-vantage recapture** (sample) | NICE | LIVE | GDPR consent behaviour |
| C9 | JS API instrumentation (fingerprinting calls, OpenWPM-style) | NICE | LIVE | Fingerprinting |

### D. Audits run at capture time

| # | Artifact | Prio | When | Notes |
|---|---|---|---|---|
| D1 | **Lighthouse JSON** (mobile + desktop; all categories; ≥3 runs for performance, keep median + all) | MUST | LIVE (perf) | Pin LH version; mirror HTTP Archive settings for comparability |
| D2 | **axe-core JSON** (full results incl. incomplete) | MUST | BOTH | Also re-runnable on replay |
| D3 | IBM Equal Access / QualWeb JSON | SHOULD | DERIV | Multi-engine convergence (Huq 2026) |
| D4 | **JS-disabled render**: raw HTML + screenshot + visible-text length | MUST | BOTH | Progressive enhancement |
| D5 | **Deep-link refresh probe** (load one internal route directly) | SHOULD | LIVE | SPA robustness |
| D6 | Secret/key scan of JS bundles | SHOULD | DERIV | Passive security (no active RLS probing) |
| D7 | Impeccable/slop-detector rule output | NICE | DERIV | Student tool, as features |

### E. Navigation scope

| # | Artifact | Prio | When |
|---|---|---|---|
| E1 | **Link/route graph**: internal hrefs + router links + nav/button-triggered routes, to depth 2 (cap ~10–20 pages/app) | MUST | LIVE |
| E2 | Capture B/C/D for **entry page + pages containing forms + pricing/about/privacy/terms/signup/login** (keyword-prioritised) | MUST | LIVE |
| E3 | Do **not** submit forms, log in, or create accounts | MUST (ethics) | — |

### F. Longitudinal

| # | Artifact | Prio | When |
|---|---|---|---|
| F1 | **Liveness probe** (status, final URL, DOM hash, title) weekly/monthly for all known apps | MUST | LIVE |
| F2 | **Full recapture** when DOM hash changes or on a quarterly wave for a stratified panel | SHOULD | LIVE |
| F3 | New-app discovery from galleries (continuous) | MUST | LIVE |

**One-term vs continuous** [I]:
- Galleries, discover feeds and liveness are **continuous**, because apps are ephemeral and platforms evolve (e.g., Lovable reportedly changed RLS defaults after the CVE; unverified).
- Static benchmarks (human baseline, blank-template captures per platform version, WebSight/Design2Code comparisons) are **one-time per wave**.

### G. Storage estimate [I, rough]

- WACZ without video: about 2–10 MB/app with depth-2 crawl and dedup.
- Screenshots: about 3–8 MB (PNG viewport + WebP full-page at q90).
- JSON audits and DOM: about 1–3 MB.
- **Total ≈ 6–20 MB/app.** 100k apps ≈ 0.6–2 TB, which fits within the 2.7 TB free only with cross-app payload dedup. Monitor this and plan a second drive for multi-wave recaptures.
- Store the metrics layer as **Parquet** (one table per artifact type, keyed by app_id/capture_id) for easy analysis with DuckDB.

### H. Fixed capture settings [I]

- Pinned Chromium.
- Desktop 1920×1080 at 1× (matches HTTP Archive).
- Mobile = Lighthouse default emulation.
- Accept-Language `en-US` and timezone recorded. NICE: a second locale (de-DE or ar) on a sample, to test i18n responsiveness.
- Same settle algorithm for all apps.
- Fixed US vantage, recorded.

---

## 6. Gaps & cautions

- **Lighthouse and axe need Node.** The Mac Mini currently has no Node; install via Homebrew.
- **Lab Lighthouse on home internet is noisy.** Use CPU throttling calibration and multiple runs; compare **within** our dataset with care. [K/I]
- **Automated a11y tools find only a subset of WCAG issues.** WebAIM says "absence of detected errors does not indicate that a page is accessible." [V]
- **Dark-pattern detectors (AidUI/UIGuard) target mobile apps and e-commerce.** Validate them on vibe web apps. [I]
- **Several recent vibe-coding papers (2026) are arXiv preprints and not peer-reviewed.** [V dates]
- **Not verified this session:** Matte et al. 2020 S&P details, Gender Shades/FairFace/Keyes, Krippendorff thresholds, Gaucher et al., the primary source of the 170/1,645 Lovable scan.
