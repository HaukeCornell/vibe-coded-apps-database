# Pre-registration: platform defaults in vibe-coded web apps (core metrics, confirmatory run)

> **WITHDRAWN 2026-12-17, before any confirmation-split analysis.** The PI rejected the 16 pairwise hypotheses: they do not answer the research question, which is how platforms differ in the values they favour. They will not be tested. See `value_profiles/README.md` for the new direction. A new pre-registration will follow once the value dimensions are agreed. The text below is kept as a record. Part B (regional pass) is not affected.

**Status:** frozen on 2026-12-14, before any analysis of the confirmation split. This file and the code that implements it (`HYPOTHESES` and `OMNIBUS_CONFIRM` in `pipeline/vibecap/analysis/core.py`) are fixed by the git commit that adds them; that commit is tagged `prereg-core-v1`. Any later change is a deviation and is reported as one (section 8).

**Authors:** the Cornell vibe-dataset team. At the PI's request (2026-12-14), the hypotheses were chosen by an AI assistant from the exploration results. Until the confirmatory run starts, the PI can still change them, and any change is recorded in section 8.

---

## 1. Question

Hosted AI app builders ship defaults: templates, libraries, hosting, analytics and fonts. Do these defaults lead to measurable, systematic differences between platforms in accessibility, privacy, sustainability, robustness and global access? The question is about **platforms as sources of defaults**. It does not rank the quality of individual apps or their authors.

## 2. Data (already collected, frozen)

- **Apps:** the analysable apps (INCLUSION.md) in the counted strata of samples `main-1` and `main-1b` (equal-probability draws per platform from each platform's discovery frame), plus `ide-agents-1` (apps built with IDE coding agents, pooled as one group). Templates, controls, effort-ground-truth apps, unknown-builder apps and the one `_vercel_share` URL are excluded.
- **Captures:** one capture per app, already taken between 2026-12-09 and 2026-12-14 from a US (New York) vantage point. No new captures enter this analysis.
- **Catalog export:** 2026-12-14T14:31:26Z, git `a4cde37`, config `add4d039290f`.
- **Features:** `features.py` version `core-3`, DuckDuckGo Tracker Radar `extension-tds v6`, sha256 pinned per row. Feature cache sha256 starts `a6ecb597cddae81b`.
- **Split:** each app is assigned by `sha256("vibe-phase2-split-v1:" + app_id)`: 30% exploration, 70% confirmation. The split was fixed before any data were looked at.
  - The exploration split (3,332 apps) was analysed to choose these hypotheses (`docs/analysis/core_v1/`).
  - The confirmation split (7,767 apps) has only been counted, not analysed.

Confirmation-split sizes per group (counts only):

| Group | n | | Group | n |
|---|---|---|---|---|
| Manus | 698 | | Base44 | 511 |
| DeepSite | 674 | | v0 | 447 |
| Meku | 672 | | IDE agents | 135 |
| Bolt | 595 | | Macaly | 133 |
| Google AI Studio | 587 | | Websim, Spawn, Rosebud | 719, 708, 585 (not tested: wrapper page) |
| AnyCoder | 557 | | Others (< 60 each) | not tested |
| Lovable | 550 | | | |

## 3. Groups

- **Tested groups:** at least 60 analysable apps in the split, and not a wrapped platform.
- **Wrapped platforms** (Rosebud, Spawn, Websim) are excluded from all tests. Their apps run in a cross-origin iframe, so page-level metrics describe the platform's wrapper.
- **"Hosted builders (pooled)"** means all tested groups except IDE agents.

## 4. Confirmatory hypotheses

Each hypothesis compares two groups on one metric. Metric definitions are in the report's method notes and in `features.py` / `core.py`.

- **Test:** Fisher's exact test (binary) or Mann–Whitney U (continuous), two-sided.
- **Multiple testing:** Holm correction across the 16 hypotheses, family-wise α = .05.
- **Supported** means Holm-adjusted p < .05 **and** the effect has the predicted sign. A significant effect in the opposite direction counts as *not supported* and is reported as a reversal.
- **Effect sizes:** a difference in proportions (Newcombe 95% CI) or a difference in medians (bootstrap 95% CI, 2,000 resamples) is reported for every hypothesis, whatever its p-value.

| ID | Metric | A vs B | Prediction | Exploration effect (A − B) | Why we expect it |
|---|---|---|---|---|---|
| H1 | Any critical or serious axe violation | Google AI Studio vs Lovable | A < B | −9.1 pp | AI Studio's default template uses fewer custom interactive widgets |
| H2 | Empty button (axe `button-name`) | Google AI Studio vs Lovable | A < B | −20.9 pp | Lovable's component library yields icon-only buttons without labels |
| H3 | Lighthouse accessibility score (mobile) | Google AI Studio vs Lovable | A > B | +0.02 | as H1 |
| H4 | Any critical or serious axe violation | Lovable vs Bolt | A > B | +15.0 pp | Lovable's richer default UI has more failure points |
| H5 | Any critical or serious axe violation | Hosted builders vs IDE agents | A > B | +22.4 pp | IDE-agent apps start from developer scaffolds, not design-heavy templates |
| H6 | Low-contrast text (axe `color-contrast`) | Hosted builders vs IDE agents | A > B | +23.5 pp | builder templates favour low-contrast "aesthetic" palettes |
| H7 | Loads a tracker before any interaction | Lovable vs Bolt | A > B | +19.1 pp | Lovable projects often include Google tag / ads scripts |
| H8 | Loads an advertising tracker | Lovable vs Bolt | A > B | +18.7 pp | as H7 |
| H9 | Loads a tracker before any interaction | Google AI Studio vs Lovable | A < B | −24.1 pp | AI Studio exports are single-page demos without marketing tags |
| H10 | Loads Google Fonts from Google | Google AI Studio vs Lovable | A > B | +37.4 pp | AI Studio's template links Google Fonts by default |
| H11 | Page weight, first visit | Lovable vs Bolt | A > B | +629 KB (median) | bigger default bundles and images |
| H12 | Page weight, first visit | Google AI Studio vs Lovable | A > B | +403 KB (median) | in-browser transpilation and CDN imports in AI Studio apps |
| H13 | Blank without JavaScript | Google AI Studio vs Lovable | A < B | −44.4 pp | AI Studio's index.html carries visible static content |
| H14 | Any failed request (4xx/5xx/network) | Google AI Studio vs Lovable | A < B | −23.0 pp | fewer third-party calls |
| H15 | Depends on services blocked in mainland China | Google AI Studio vs Lovable | A > B | +26.9 pp | Google-hosted fonts, CDNs and Gemini API |
| H16 | html lang is English | Google AI Studio vs Lovable | A < B | −34.8 pp | AI Studio's user base is more international, and its template does not hard-code `lang="en"` |

The "why" column records our expectation. It is not part of the test. Mechanisms are examined separately (section 7).

**Power.** For this check we shrank each exploration effect by 25%, to allow for winner's curse, and used the most conservative Holm threshold (α = .05/16).
- Power is above 0.9 for H2 and H4–H16.
- **H1 is underpowered** (about 0.44). We keep it because it is the question the study was designed around ("is Google AI Studio more accessible than Lovable?"). A null result for H1 is not evidence of no difference: we will report its CI.

**Omnibus family.** Is platform associated with the metric at all? The test is chi-square (binary) or Kruskal–Wallis (continuous) across the tested groups, Holm across six headline metrics:
- any serious axe violation;
- any tracker;
- page weight;
- blank without JavaScript;
- Google Fonts;
- html lang English.

We predict all six to be significant.

## 5. What is not confirmatory

All of the following are exploratory and labelled as such, with BH or Holm corrections as stated in the report:
- every other metric × pair;
- the group-vs-rest contrasts;
- the all-pairs tables;
- the prevalence estimates.

Pooled prevalence estimates, such as "75% of apps have a serious accessibility violation", are descriptive. They are weighted by the equal-per-platform design, not by platform market share.

## 6. Analysis procedure

1. Tag the commit that adds this file `prereg-core-v1`, and push it.
2. Run `vibecap analyze core --split confirm` from that commit, writing to `docs/analysis/core_v1_confirm/`.
3. Commit the output unchanged.
4. Report every hypothesis as supported or not supported, with effect and CI.

Missing values: an app without a value for a metric drops out of that metric only. For example, blank-without-JavaScript is undefined when the JavaScript-on page has fewer than 200 visible characters.

## 7. Planned follow-ups (not part of the confirmatory test)

- **Mechanism checks** for H7–H10. Are the trackers and fonts present in the platform's starter template (a platform default) or added by the app's author? This is decided by looking at template apps from the `templates` stratum and at the most common script sources.
- **Inner-frame measurements** for Rosebud, Spawn and Websim. These are analysed as a separate, exploratory study.

## 8. Deviations

Any deviation from this plan is listed here, with its date and reason, before the confirmatory results are reported.

- 2026-12-14, before any confirmation-split analysis: the authorship line was corrected. The tagged version said "reviewed by the PI"; the PI delegated the choice of hypotheses and had not reviewed them. No hypothesis, test or data rule changed.
- 2026-12-17, before any confirmation-split analysis: the hypotheses in section 4 were withdrawn by the PI and replaced by a value-profile design.
- 2026-12-16 (Part B only): the first attempt at the regional pass collected no data from any Mullvad location (D-042). Only two US runs without a VPN exist. The design and expectations are unchanged, but the VPN traffic will be routed differently.

---

## Part B: regional reachability and performance (geo-1)

**Status:** data not yet collected when this was frozen. This part is mostly descriptive.

**Design.**
- **Sample:** 50 analysable apps per group with at least 50 apps; 17 groups, 850 apps. Wrapped platforms are included, because the wrapper is what a user anywhere actually loads.
- **Procedure:** one fresh, uncached desktop load per app from each vantage point.
- **Vantage points:**
  - US direct (no VPN);
  - Mullvad exit nodes in New York (US), Frankfurt (DE), Lagos (NG), Johannesburg (ZA), São Paulo (BR), Bogotá (CO), Jakarta (ID), Manila (PH) and Hong Kong (HK).
- **Tunnel correction:** each region records a tunnel baseline, the median cold HTTPS time to Cloudflare's nearest edge, at the start, every 100 apps and at the end. Corrected time = measured time − baseline.

**Expectations.**
- **G1 (reachability):** at least 95% of apps reachable from every region.
  - Bot challenges and 403s from Mullvad IP addresses are reported separately, as a measurement artefact.
  - Genuine geo-blocks (HTTP 451, or region-specific error pages) are expected to be rare (under 1%).
- **G2 (Global South penalty):** median tunnel-corrected time to first byte and LCP are higher from Lagos, Johannesburg, Jakarta, Manila, Bogotá and São Paulo than from Frankfurt and New York.
  - **Test:** Wilcoxon signed-rank test, paired by app, each region vs New York-Mullvad, Holm across the eight comparisons.
  - Because tunnel correction is imperfect, corrected and uncorrected results are both reported.
- **G3 (hosting defaults):** platforms whose responses mostly come from an in-region CDN edge show a smaller regional penalty than platforms served from a single origin.
  - Edge location is read from `cf-ray`, `x-vercel-id`, `x-amz-cf-pop` and similar headers.
  - The penalty is the ratio of median corrected TTFB in a region to New York.
  - With 17 platforms this is reported descriptively, with a Spearman correlation and no significance claim.
- **G4 (data cost, no VPN needed):** the cost of one median first visit as a share of local mobile-data prices per GB, per platform and country, from capture page weight and published price tables. Descriptive.

**Mainland China.** None of the available vantage points is in mainland China. We tested the DNS-injection probe from the US vantage point and could not validate it: even China-based public resolvers answered from servers outside China. China is therefore covered only by the dependency metric (H15). Measuring access from mainland China itself would need a real mainland vantage point.
