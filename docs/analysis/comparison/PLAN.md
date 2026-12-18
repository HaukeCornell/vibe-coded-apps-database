# Human-made comparison samples: plan and pilot

*Draft, 2026-12-18. Owner of the tools: `pipeline/tools/comparison_wayback_discover.py`, `pipeline/tools/comparison_wayback_pilot.py`. Working data: `~/vibe-dataset-work/comparison/` (nothing is written to the catalog).*

## Purpose

Most vibe-coded apps share some traits: box shadows (86%), hover effects (67%), gradients, a few fonts, centred hero layouts, low visual complexity. Shared traits cannot tell platforms apart, but they can still be **AI defaults**. That is only true if human-made pages use them less. Our archive holds no human-made pages beyond 196 pre-ChatGPT GitHub controls (D-018, D-038), so we cannot tell "AI default" from "how the web looks".

The PI approved two comparison samples:

- **(a) the UIM reference set**: 700 popular home pages (Tranco), measured by UIM;
- **(b) Wayback Machine copies of small hobby web apps from 2019–2021**, on the same kind of free hosts our apps use, before AI coding tools.

Neither is a matched control. (a) is professional and popular; (b) is from another era. They fail in opposite directions, so a trait that is more common in vibe-coded apps than in **both** is a stronger candidate for an AI default than either comparison alone could show. This stays descriptive (D-038: no human-built baseline in the confirmatory tests).

## (a) The UIM reference set

**What it is** (checked in the installed package `user-interface-metrics` 3.2.0, `uim/data/reference/`, and in the GitHub repository `M-Colley/user-interface-metrics`, `scripts/build_corpus.py` and `docs/methods.md`):

| | |
|---|---|
| Datasets | `tranco-2026-12-desktop` (700 rows, 1280 × 800) and `tranco-2026-12-mobile` (700 rows, 390 × 844); also `alexa500` (427 rows, AIM's ALEXA_500 screenshots, "popular desktop websites of 2023" per UIM's docs) |
| Sample | Tranco list 8PNVV (11 Nov–10 Dec 2026, pay-level domains, Dowdall combination of CrUX, Farsight, Majestic, Radar, Umbrella). 400 domains drawn at random from each rank band 1–1k, 1k–10k, 10k–100k (seed 2026), so 1,200 sampled; the top band weighs more than its share of the list |
| Capture | `https://<domain>/`, 11 Dec 2026, from the United Kingdom, Chrome 159 UA, reduced motion, animations off |
| Exclusions (desktop) | robots.txt disallowed 31, **robots.txt unreachable 318**, HTTP error 94, capture failed 7, timeout 8, bot challenge 6, parked 3, no content 15, duplicate final URL 18 → 700 rows (212 / 228 / 260 per band) |
| Contents | per page: domain, rank band, final URL (no query or fragment), capture and evaluation dates, and the numeric values of every UIM metric, image (m1–m31, m42) **and DOM (m32–m41)** |
| Not included | screenshots and DOM snapshots ("captures of third-party sites are not redistributed"), exact ranks (Cloudflare Radar data are CC BY-NC 4.0), text results |
| Where | in the package (`src/uim/data/reference/<name>/{results.csv, quantiles.csv, provenance.json}`, about 1.1 MB per dataset); the Zenodo record 10.5281/zenodo.25124569 holds only the source snapshot `user-interface-metrics-v3.2.0.zip` (37.3 MB), which has the same files. Nothing larger is needed |
| Built with | UIM 3.1.0, commit 45e8d34 (Windows 11, CPU) |
| Licence | MIT for code and data files. Weights for m9, m18, m30 are non-commercial |

**Correction to our earlier assumption.** The set is not "captured years later": it was captured on 11 December 2026, the same month as our captures. It differs from our apps in **kind** (popular, professional, multi-page commercial sites), not in era.

**What we can do with it.**

1. **UIM metrics, at no extra cost.** We already have UIM 3.2.0 image metrics m2, m4, m15 on the 2,332 explore apps (`~/vibe-dataset-work/uim/explore_out/`). Pooled comparison (explore split, all platforms together, our 1440 × 900 screenshots scaled by UIM to 1280 × 800):

   | Metric | Vibe-coded (n = 2,332) median [IQR] | Tranco desktop (n = 700) | ALEXA_500 (n = 427) | Vibe median as Tranco percentile |
   |---|---|---|---|---|
   | m2 JPEG size (bytes) | 60,080 [46,610–74,230] | 94,090 [76,850–115,100] | 106,500 | 9 |
   | m4 contour density | 0.0166 [0.0110–0.0231] | 0.0329 [0.0249–0.0414] | 0.0398 | 8 |
   | m15 colourfulness | 25.0 [15.9–37.4] | 39.8 [28.4–58.2] | 38.8 | 18 |

   **Explore only, pooled, descriptive.** On these three metrics the median vibe-coded home page is simpler and less colourful than the median popular website. The comparison is not like for like, and the differences in capture settings all push our values in the same direction as the gap:

   - **Viewport.** Tranco pages were laid out at 1280 × 800; ours at 1440 × 900 and scaled down by UIM (factor 0.889, no crop). Downscaling smooths fine detail, which lowers JPEG size (m2) and the number of contour pixels (m4). Centred layouts with a fixed maximum width get wider empty side margins at 1440 px, so content fills less of the frame: lower m2 and m4, and a slightly lower mean colourfulness (m15) when the margins are plain background.
   - **Motion.** Tranco was captured with `prefers-reduced-motion: reduce` and CSS animations stopped, i.e. in the final, fully shown state. Ours runs animations: entrance animations have usually finished after our 4 s settle, but elements that fade in on scroll or after a delay can still be transparent, which lowers all three metrics; continuous animations add noise in either direction.
   - **Size of the bias: unknown.** We expect it to be smaller than the gap (m2 60,080 vs 94,090; vibe medians at Tranco's 8th–18th percentile), but have not measured it. The planned 200-app recapture at UIM's settings (UIM_COMPATIBILITY.md, step 2) measures it on our side; until then the percentiles probably overstate how much plainer vibe-coded pages are.
   - The Wayback screenshots (b) are taken with our settings (1440 × 900, animations running; most archived pages run little JS), so vibe-coded vs Wayback is like for like on viewport.

   The DOM metrics m32–m41 are comparable once we run UIM's snapshot script on our offline replays (UIM_COMPATIBILITY.md, plan step 3).

   **Recapture the 700 Tranco URLs with our pipeline? (PI decision; not done.)** Recommendation: yes, but after the 200-app recapture. It is the only way to get our own measures (shadows, hover, gradients, fonts, axe) for popular sites and like-for-like screenshots in both directions. Cost: 700 live home pages (one visit each, robots.txt re-checked, public home page only, generic User-Agent, no logins), a few hours of capture at our usual load (not timed). Risk: the sites change between 11 Dec 2026 and our visit, so UIM values from the two captures will differ for reasons other than settings; we would report our recapture, not UIM's values, for the non-UIM measures.
2. **Our own measures (shadows, hover, gradients, fonts, axe, trackers, cookies), only by capturing the 700 final URLs with our pipeline.** The URL list is in `results.csv`. This is a new crawl of live third-party sites: robots.txt applies (UIM already dropped disallowed domains, but robots files change), public home page only, no logins. Not done; it needs a PI decision (open question 1). Note that UIM's capture turned animations off; ours does not, so recapturing is also the only way to get like-for-like screenshots.
3. **UIM image metrics on the Wayback sample (b)** (screenshots only), so all three groups share m2/m4/m15 and the other image metrics.

## (b) Wayback copies of hobby web apps, 2019–2021

### Frame

Unit: one site. A host (`name.netlify.app`) on every host type except GitHub Pages, where the unit is host + first path segment (`user.github.io/project/`), because project sites live in subpaths.

Host types (the free hosts of hobby front ends before AI builders; netlify.app and vercel.app replaced netlify.com and now.sh during 2020):

`netlify.app`, `netlify.com`, `vercel.app`, `now.sh`, `github.io`, `herokuapp.com`, `glitch.me`, `surge.sh`.

Source: the Wayback CDX server (`web.archive.org/cdx/search/cdx`, documented in the `internetarchive/wayback` repository, `wayback-cdx-server/README.md`). Query per host type: `url=<host type>&matchType=domain&from=2019&to=2021&filter=statuscode:200&filter=mimetype:text/html&filter=urlkey:<home page regex>&page=<i>`. The regex keeps only home pages (`/` or `/index.html`; on github.io also `/<project>/`).

**Sampling the frame.** The index is split into pages (ZipNum blocks of up to 3,000 lines, sorted by SURT key, i.e. by host name). We draw pages in a seeded random order (`seed:host type`) and keep every unit whose home page is on a drawn page. Each page is equally likely, and a unit's home-page lines usually sit on one page, so every unit has **approximately** the same inclusion probability (pages fetched ÷ pages in the index). A unit whose home-page lines (`/`, `/index.html`, many captures) span a page boundary is slightly more likely to be drawn; we do not correct for this. The full frame size is estimated as units found × pages ÷ pages fetched. We do not use `collapse=urlkey`: it makes the large indexes answer 503; duplicates are removed locally, keeping the earliest home-page capture in the window.

Name-based exclusions (`exclusion` column, applied before sampling):

- the platform's own hosts (www, app, docs, community, ...);
- deploy previews and branch deploys (`x--site.netlify.app` on netlify; `--`, `-git-` and 9-character hash suffixes only on vercel.app and now.sh, because netlify names carry no hash suffix: the first rule wrongly excluded `epic-nft311989.netlify.app`, fixed 18 Dec);
- starter and template names (`gatsby-starter-blog`, `nextjs-template`, `create-react-app`, `hello-world`, ...);
- one unit per large name family: ≥ 5 units sharing their first 10 letters (SEO spam farms such as `hurmaninvesterar*.netlify.app`, preview families) contribute one unit, which carries weight = family size.

Sample: equal allocation across host types, seeded (2026); a host type with fewer eligible units than its share gives the rest to the others.

**Design weights** (stored per unit in `sample.csv`). Inclusion probability ≈ p_page × (n_t ÷ M_t) × (1 ÷ family size), where p_page = pages fetched ÷ pages total for host type t, M_t = eligible frame units of type t after collapsing name families and n_t = units sampled from type t. Columns: `p_page`, `frame_units_type`, `n_sampled_type`, `family_weight`, `design_weight` (= family size × M_t ÷ n_t ÷ p_page, an estimate of how many 2019–21 sites the unit stands for) and `hb_weight` (host-balanced: each host type sums to 1). Equal allocation makes the weights very unequal: one github.io unit stands for about 42,000 sites, one surge.sh unit for about 80; github.io carries about 87% of the estimated frame (1.3 of 1.5 million units).

**Which estimate we report.** Pooled Wayback prevalences are **weighted by `design_weight`** (estimated frame size per host type), because that is the population "hobby sites on free hosts, 2019–21". This is effectively a github.io estimate, so we also report the **host-balanced** estimate (`hb_weight`: every host type counts equally) as the main sensitivity analysis, and the unweighted share for transparency. With the 30-page pilot the weighted estimate rests on a handful of github.io pages and is shown only for illustration.

### Inclusion criteria after replay (parallel to INCLUSION.md)

A candidate is **usable** if its replay meets the same criteria as our apps:

| Ours | Wayback sample |
|---|---|
| IC1 vibe-coded | replaced by: captured 2019–2021 (before GitHub Copilot's preview, June 2021, for most; see threats), on a free host |
| IC2 human-facing front end | same: the replay renders a visible interface, not an API/JSON/plain text page. For replays the empty rule drops the node count (`empty_replay`: < 5 visible words, no visible image, no visible control), because Wayback's injected scripts lift blank pages above our ≤ 12-node threshold (run 1: blank SPAs had 19–24 nodes) |
| IC3 public | same (archived pages are public by construction); login-only pages kept with outcome `login_wall` |
| IC4 made for a person | same: not the platform's own page, not an unmodified framework starter (default CRA/Next/Gatsby/Vite text such as "Edit src/App.js and save to reload"), not a parked or "site not found" page (Netlify "Page not found", Heroku "There's nothing here, yet", Vercel `404: NOT_FOUND`, Glitch "project isn't running", GitHub "There isn't a GitHub Pages site here") |
| IC5 safe | same: spam, phishing, gambling SEO pages and adult content excluded |
| Language | recorded, not excluded (as ours) |
| Artifact type | recorded (website, web app/tool, game, personal page, other), as in Phase-2 labelling |
| Replay quality | new, automatic (`visual_ok_auto`): not the archive's error page (`replay_failed`: HTTP ≥ 400, title 'Wayback Machine' or offline notice), no document, stylesheet or script, and no image, font or fetch/xhr of the site, still throttled after retries (`replay_incomplete`: replayed again later, never coded), no failed stylesheet from the site's own host (`own_css_failed`), not empty (`empty_replay`: < 5 words, no visible image, no visible control). Pages failing it are excluded from visual measures but kept for the flow diagram; a person then codes the remaining screenshots |

"Plausible hobby app" is judged on the screenshot by a person (two coders on a subsample, as in our human validation), with the same artifact-type codes.

### Pilot

Frame and run 1 on 18 December 2026 (`comparison_wayback_discover.py frame --pages 8`, `sample --n 200`, `comparison_wayback_pilot.py --k 30 --id-k 6`). After the review of the same day, the frame was rebuilt from the cached CDX answers (no new requests) with the corrected deploy-preview rule, the sample redrawn with design weights (26 of the first 30 units are the same as in run 1), and the replay pilot rerun with the corrected tool (run 2, below). Run 1 data are kept in `pilot_run1/`; its numbers are superseded.

**Frame pilot (8 random CDX pages per host type, 105 CDX requests, about 80 minutes; the CDX server answered 503/504 often and needed retries).**

| Host type | CDX pages | Units found | Eligible by name | Estimated frame size (2019–21 home pages) |
|---|---|---|---|---|
| netlify.app | 8 / 9,735 | 89 | 89 | ~108,000 |
| netlify.com | 8 / 766 | 79 | 63 | ~6,000 |
| vercel.app | 8 / 5,744 | 22 | 19 | ~14,000 |
| now.sh | 8 / 654 | 56 | 48 | ~3,900 |
| github.io | 8 / 72,012 | 145 | 145 | ~1.3 million (user and project sites) |
| herokuapp.com | 8 / 17,532 | 4 | 4 | ~8,800 |
| glitch.me | 8 / 15,399 | 25 | 25 | ~48,000 |
| surge.sh | 8 / 72 | 346 | 345 | ~3,100 |

Estimates from 8 pages are rough (the cluster sizes vary a lot). Name exclusions removed 28 units: 27 deploy previews (all netlify `--` branch deploys or vercel/now hash and `-git-` names; spot-checked), 1 template name. Not caught by name: now.sh deployment names whose random suffix has no digit (`policy-oypeeyluei.now.sh`); the replay screening catches those. The 200-candidate sample has 38 surge.sh, 31 github.io, 29 netlify.app, 28 netlify.com, 26 now.sh, 25 glitch.me, 19 vercel.app and 4 herokuapp.com (herokuapp and vercel had fewer than their share of 25). Capture years: 2019 53, 2020 85, 2021 62.

**Replay pilot, run 2 (first 30 candidates of the redrawn sample, `if_` only; run 1 showed `id_` fails on root-relative paths: median 75% failing subresources against 29% with `if_` on 6 pages, and no toolbar in either mode).**

How the corrected tool replays (`comparison_wayback_pilot.py`):

- **The browser never touches the network.** Chromium starts with `vibecap.replay.launch_kwargs()` (dead proxy, host resolution off), WebSockets are mocked and service workers blocked. Every request is answered by the route, which fetches it in Python with redirects followed **by hand**: each hop is host-checked (`archive.org` or `*.archive.org`, else aborted), waits for **one process-wide rate limiter** (≥ 1 s between any two archive requests, across pages; the gap doubles after each 429/503, up to 10 s, and shrinks back by 10% per normal answer), is counted and is retried on 429/503 (twice, after 8 and 16 s). Run 1 let the browser follow redirects, which bypassed the throttle, the counter, the retry and the host check (found in review).
- **Throttling is never coded as a result.** A document, stylesheet or script, or an image, font or fetch/xhr of the site (the archive's own assets excluded), still throttled after retries marks the replay `replay_incomplete` (images and fonts added after the second review: a missing hero image changes the screenshot and UIM); it is not counted as done and is replayed again after 5 minutes (up to 2 passes).
- **Subresource dates.** Every served subresource's capture timestamp is recorded (`subres/<id>_if.json`); CSS/JS captured after 2021 is kept out of the effects input.
- **E-mail addresses** are masked before anything is written (text, title, failure list, DOM, styles, fingerprints, subresource lists, CSS/JS bodies). A scan of `~/vibe-dataset-work/comparison` (all files but screenshots, WACZ bodies included) finds no address; the only matches of the broad pattern are npm `package@version` strings. Screenshots: since the second review the tool masks addresses in the rendered page right before the screenshot (every frame: text, input values and placeholders, alt/title/aria-label; also `%40`, `&#64;`, `\u0040` written as text) and does not write the screenshot if any address remains. The stored screenshots could not be re-rendered offline (images and fonts were never stored), so the 5 run-2 screenshots whose page text had held an address (wb0002, wb0010, wb0011, wb0019, wb0027; only wb0011's showed it) were deleted and marked `shot_removed` in `pilot.csv`, with the same 6 in `pilot_run1/` and two contact sheets. An offline re-render of every remaining page's stored DOM finds no address and no masked address in its visible text, input values or alt text.

Results (30 pages; all pooled, no per-host statistics):

- **Containment.** The browser's proxy pointed at a counting listener (`--leak-test`): **0 connection attempts escaped** on all 30 pages; 0 requests to non-archive hosts, 0 WebSockets. An offline self-test (local server standing in for the archive: a redirect hop that answers 503 once, a redirect off the archive, a WebSocket and a `fetch` to live hosts) confirmed that hops are throttled (gaps ≥ 1.0 s), counted and retried, the off-archive hop is aborted, and nothing escapes.
- **Rate and cost.** Minimum gap between two archive requests 1.002 s. 784 archive requests for the 30 final replays (231 redirect hops, 176 retries; median 11.5 requests per page). The archive throttled us heavily even at ≤ 1 request/s: 23% of answers in the last session were 429/503, so the adaptive gap pushed the effective rate to about **0.1 request/s**. Median 121 s per page, mean 243 s (one page took 18 minutes: 120 requests). After retries, 6 site subresources stayed throttled (4 images, 1 web font, 1 fetch) on 5 pages. Under the original rule no replay stayed incomplete (one needed a second pass); under the corrected rule these 5 replays are incomplete. The numbers below apply the corrected rule to the stored subresource records (`subres/`); the 5 pages were not replayed again.
- **Failed subresources** (unique subresource URLs, the archive's own replay assets excluded): median 23% per page. Mostly not archived (404): JS bundles, web fonts, `kit.fontawesome.com`.
- **Subresource dates.** 15 of 216 served subresources (6.9%) came from captures outside 2019–2021, on 5 pages; 9 CSS/JS files captured after 2021 were dropped from the effects input. Page timestamps were never shifted.
- **Automatic replay screen.** 1 Wayback error page, 10 pages whose own stylesheet failed, 5 empty, 5 incomplete (throttled image, font or fetch); **13 of 30 pass** (18 under the original rule). It agreed with the screenshot coding: all 3 partial renders and 4 of 6 blank pages were caught. Every page coded as a fully rendered hobby site passed the original screen; 5 of these 14 are now incomplete.
- **Screenshot coding** (I viewed all 30; `pilot/coding.csv`):

| Code | n | Pages |
|---|---|---|
| Hobby app or small site, renders fully | 14 | portfolios (5), a workshop site, a CSS experiment, a CSS background generator, an OpenType playground, an AR toy, a back/forward-cache test tool, a Slack poll app landing page, a children's club page, a link list |
| Renders partly (own CSS not archived) | 3 | Airbnb clone, portfolio/blog, app landing page |
| Not a hobby app | 4 | 2 privacy/support pages, 1 Datasette default UI, 1 Jekyll theme demo |
| Unsafe (IC5) | 2 | pirated-software blog, adult quiz |
| Blank | 6 | single-page apps without their JS or CSS, one canvas page (black), one page with one word |
| Archive error | 1 | "The Wayback Machine has not archived that URL" |

  **Usable for visual measures: 9 of 30 (30%, Wilson 95% CI 17–48%)** = passes the automatic screen and coded as a fully rendered hobby site. This is a lower bound: in a full run the 5 incomplete pages would be replayed again in a later pass, so the yield after passes lies between 30% and 47% (the 14 of 30 of the original rule). Usable for DOM and text measures (partial renders kept): 17 of 30 (57%, 39–73%). Run 1 reported 12 of 30 (40%), but two of its 12 had their own stylesheet throttled (one of them, `sammymohammed.github.io`, renders styled in run 2). **Retries on every hop do raise the yield**; run 1's conclusion that they do not was wrong, because its retries never reached the redirect hops.
- **Measures run unchanged.** `effects.one()` ran on all 30 mini capture dirs; axe on all 30 (median 4 violated rules); UIM 3.2.0 (m2, m4, m15) on the 14 screenshots usable under the original rule; the numbers below use the 9 that stay usable.
- **First numbers (n = 9 usable pages; orientation only, explore-style, pooled).**

| | Wayback 2019–21, unweighted (95% CI) | host-balanced | design-weighted | Vibe-coded (explore, pooled) |
|---|---|---|---|---|
| Box shadow | 0/9 = 0% (0–30%) | 0% | 0% | 86% |
| Hover effect | 0/9 = 0% (0–30%) | 0% | 0% | 67% |
| Gradient | 1/9 = 11% (2–44%) | 10% | 31% | |
| UIM m2 JPEG size, median [IQR] | 31,810 [28,770–58,370] | | | 60,080 |
| UIM m4 contour density | 0.0085 [0.0049–0.0194] | | | 0.0166 |
| UIM m15 colourfulness | 20.1 [8.1–23.8] | | | 25.0 |

  Shadows and hover effects are much rarer on the 2019–21 hobby pages than on vibe-coded apps; the upper CI bounds (30%) are far below 86% and 67%. **Caution:** the 5 pages dropped as incomplete included all 3 pages with shadows and both with hover effects (under the original rule: shadow 3/14, hover 2/14, upper bounds 48% and 40%). Pages with many images and fonts are more likely to be throttled, so dropping incomplete pages without replaying them again biases the sample towards plainer pages; the full run must replay them in later passes. On the UIM metrics the Wayback medians are lower than the vibe-coded medians, but the bootstrap 95% CIs of the differences (5,000 resamples of both groups, seed 0) all include zero (m2 −28,270 [−34,110 to +19,270]; m4 −0.0081 [−0.0126 to +0.0079]; m15 −4.9 [−20.6 to +32.9]), so **we make no claim** that hobby pages are plainer or busier than vibe-coded ones. The design-weighted column rests on 3 github.io pages and is shown only to illustrate the weighting; it is not an estimate. Missing third-party CSS (CDN Bootstrap, web fonts) can still push effects down on pages that pass the screen.

### Feasibility for about 1,000 usable apps

- **Candidates needed:** about 2,100 to 3,300 (visual yield 30% if throttled pages are never recovered, CI 17–48%; 47% if later passes recover them all), drawn in waves of 500 until 1,000 usable pages are reached.
- **Discovery:** about 380 CDX pages for 7 host types, **about 5 hours** at the observed 45 s per page (unchanged; see run 1). herokuapp.com yields 0.5 units per page (8 more hours for 330 units) and its sites are mostly back ends. **Recommendation: drop herokuapp.com, or keep the few units found without topping up.**
- **Replay:** the archive's throttling, not our limit, sets the pace. At the pilot's mean of 243 s per page, 2,100 to 3,300 pages take about **140 to 220 hours (6 to 9 days) of single-threaded replay**, plus the later passes for incomplete pages; one page at a time, no parallel browsers (they would only be throttled harder). Savings: the archive's own replay assets are now fetched once per run (5 requests per page saved), and a page could be stopped after a request budget (e.g. 60 requests) and kept for DOM/text only. Running at night alongside light jobs is fine.
- **Screening:** the automatic screen removes about 40% (original rule) to 57% (corrected rule, before later passes) of pages; a swipe-labelling task (contract B, "What is this page?": app/small site, not a site, broken) on the rest takes about 1.5 hours per coder for about 1,300 to 1,400 screenshots. Two coders on a 300-page subsample for agreement.
- **Total:** about one to one and a half weeks of machine time, mostly waiting on the archive.

## Which measures are comparable

| Measure | Vibe-coded (ours) | UIM Tranco (a) | Wayback (b) |
|---|---|---|---|
| UIM image metrics (complexity m1–m8, colour m10–m17, layout m26–m29) | yes | yes (values only) | yes, on replay screenshots (if the page rendered with its CSS) |
| UIM DOM metrics (m32–m41) | after offline replay | yes (values only) | yes, UIM snapshot script on the replay |
| CSS effects: shadow, gradient, gradient text, glass blur, animation, hover transform (`effects.one`) | yes | only after recapture | **yes**, if the stylesheets were archived: the pilot writes a mini capture dir and runs `effects.one` unchanged |
| Fonts, palette, dark theme (`styles.json`) | yes | only after recapture | yes, but web fonts that were not archived fall back to system fonts: use the declared `font-family`, not the rendered one |
| Motion libraries, WebGL (JS signatures) | yes | after recapture | partly: only archived JS |
| axe accessibility | yes | m36/m37 overlap only | yes on the replay, with caveats: Wayback's injected scripts and missing images change some rules (`frame-title`, `image-alt` on broken images) |
| Text measures (tone, AI-disclosure, dark-pattern sentences) | yes | no | yes (text is in the archived HTML) |
| Click test (`dead_controls`) | yes | no | **no**: links point into the archive, JS is often missing, and clicks would trigger more Wayback requests |
| Performance (Lighthouse), page weight, CO2 | yes | no | **no**: timings measure the archive, not the site |
| Cookies, trackers, network, security headers | yes | no | **no**: Wayback strips or rewrites headers, third-party requests are blocked or served from other captures |

## Threats to validity

- **Era.** 2019–2021 design fashion (flat design, early Tailwind 1–2, Bootstrap 4, Material UI) is not 2025–2026 fashion. A trait that is rarer in 2019–21 may simply be newer, not AI-made: shadcn/ui (2023) and Tailwind 3 defaults drive many "vibe" looks and are also used by humans today. Mitigation: report (b) next to (a), which is from December 2026; when both differ in the same direction, say so; when only (b) differs, call it "newer or AI" and do not claim an AI default.
- **Survivorship in the archive.** The Wayback Machine captures what is linked or submitted: popular, linked or self-submitted sites are over-represented; short-lived hobby apps that nobody linked are missing. Our vibe-coded sample comes from galleries and search, which has its own popularity bias. Neither is a random draw of all sites.
- **Replay artifacts.** Missing subresources (JS chunks and web fonts are often not archived), the replay script (`if_` mode injects Wayback's rewriting script), substitute captures from other dates, and SPAs that render nothing without their JS. These bias towards simpler, server-rendered pages and towards fallback fonts. We record failed-subresource shares and exclude visibly broken replays from visual measures.
- **Hosts differ in user population.** github.io is students and developers' portfolios; herokuapp and glitch are back-end-capable toys and bots; netlify/vercel are front-end developers. Host mix differs from the vibe-coded host mix (lovable.app, bolt.host, ...). We report by host type as a sensitivity check (not by vibe platform).
- **Builders differ.** 2019–21 hobby sites were built by people who could code; vibe-coded apps often by people who cannot. A difference can reflect the population, not the tool.
- **AI assistance before 2022.** GitHub Copilot's technical preview started in June 2021 and Tabnine earlier; a few 2021 sites may have had AI completion. This is negligible for page design; a sensitivity analysis can restrict to captures before July 2021.
- **UIM set specifics.** Robots-unreachable domains (318 of 1,200) were excluded, and the top 1,000 band is over-weighted; percentiles describe that sample, not "the web".

## Reporting

- Only **pooled** vibe-coded apps (all platforms together) against each comparison sample; no per-platform comparison with human-made sites, in line with the screening rule for new measures.
- Only measures computed the **same way** in both groups (the table above). For the Wayback sample, effects and fonts only for replays that pass the automatic screen (`visual_ok_auto`, which requires the site's own stylesheets) and the screenshot coding, and only from CSS captured in 2019–2021.
- Wayback prevalences are **weighted by `design_weight`** (the population of 2019–21 free-host hobby sites, dominated by github.io), with the **host-balanced** estimate (`hb_weight`) as the main sensitivity analysis and the unweighted share alongside; CIs for weighted shares by bootstrap over units within host type.
- Prevalence with 95% CIs (Wilson) per group, the difference with its CI, and the same for UIM medians (bootstrap). No significance tests in the confirmatory family (D-038).
- Wording: "more common in vibe-coded apps than in hobby sites of 2019–21 and than in popular sites of 2026" is the strongest claim; never "caused by AI".
- The confirmation split stays sealed: the comparison uses the explore split first; the confirm split is compared once, at the end, with the same code.

## Sources opened for this plan

- Colley, M. (2026). User Interface Metrics (UIM) 3.2.0. Zenodo record 10.5281/zenodo.25124569 (API record read: one file, `user-interface-metrics-v3.2.0.zip`, 37,270,564 bytes, MIT). GitHub `M-Colley/user-interface-metrics`: `scripts/build_corpus.py`, `scripts/update_reference.py`, `docs/methods.md`; package files `uim/data/reference/*/provenance.json`, `results.csv`.
- Internet Archive, Wayback CDX Server API, `internetarchive/wayback`, `wayback-cdx-server/README.md` (filtering, collapsing, pagination).
- Le Pochat, V. et al. (2019). Tranco. NDSS. doi:10.14722/ndss.2019.23386 (as cited in UIM's docs; not opened).
- Oulasvirta, A. et al. (2018). Aalto Interface Metrics (AIM). UIST '18 Adjunct. doi:10.1145/3266037.3266087 (as cited in UIM; not opened).
