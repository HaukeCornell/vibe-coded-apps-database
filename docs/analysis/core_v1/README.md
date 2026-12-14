# Core value metrics v1: between-platform comparison (exploration split)

*Generated 2026-12-14T16:11:55+00:00 by `vibecap analyze core` (git ed5a917, config add4d039290f). Do not edit by hand.*

**Read this first.**
- This is the **exploration split**: 30% of analysable apps, assigned by a salted hash. The other 70% is held back for the confirmatory run (docs/analysis/PREREGISTRATION.md).
- Only deterministic metrics are included: axe-core, Lighthouse accessibility, network logs, cookies, headers and the DOM. Lighthouse performance is excluded until it is re-calibrated (D-040).
- Every platform is an equal-probability sample of its discovery frame. Frames differ by channel: Google AI Studio comes from GitHub exports, most others from galleries or sitemaps.
- Groups with fewer than 60 apps in the split are shown in tables but not tested.
- **Rosebud, Spawn and Websim are not tested.** Their apps (mostly canvas games) run in a cross-origin iframe inside the platform's own page, so axe, network and header metrics describe the platform's wrapper, not the app. They are listed for reference until an inner-frame measurement pass exists.

## Groups

| Group | Analysable apps (split) | Tested |
|---|---|---|
| Spawn | 327 | no: wrapper page |
| Websim | 316 | no: wrapper page |
| DeepSite | 300 | yes |
| Manus | 298 | yes |
| Meku | 295 | yes |
| AnyCoder | 261 | yes |
| Google AI Studio | 250 | yes |
| Lovable | 249 | yes |
| Bolt | 242 | yes |
| Rosebud | 240 | no: wrapper page |
| v0 | 195 | yes |
| Base44 | 173 | yes |
| IDE agents | 69 | yes |
| Macaly | 43 | no: too few |
| Figma Make | 18 | no: too few |
| Floot | 16 | no: too few |
| Plotly Studio | 14 | no: too few |
| Anything | 11 | no: too few |
| Replit | 9 | no: too few |
| Berrry | 4 | no: too few |
| Chef | 2 | no: too few |

## Summary

Omnibus test: does the platform matter at all? The effect size is Cramér's V for binary metrics and ε² for the others (rough guide: V 0.1 small, 0.3 medium; ε² 0.01 small, 0.06 medium, 0.14 large).

| Family | Metric | All tested apps | Best | Worst | Omnibus p | Effect size |
|---|---|---|---|---|---|---|
| Accessibility | Any critical or serious axe violation | 75% | IDE agents 54% | DeepSite 87% | <0.001 | 0.178 |
| Accessibility | axe violated rules (desktop) | 2.5 (median of medians) | Google AI Studio 2.0 | Meku 4.0 | <0.001 | 0.087 |
| Accessibility | Lighthouse accessibility score (mobile) | 0.94 (median of medians) | Google AI Studio 0.96 | DeepSite 0.82 | <0.001 | 0.181 |
| Accessibility | Fails: low contrast text (color-contrast) | 59% | IDE agents 36% | Manus 69% | <0.001 | 0.162 |
| Accessibility | Fails: image without alt (image-alt) | 1% | Google AI Studio 0% | IDE agents 1% | 0.262 | 0.069 |
| Accessibility | Fails: form input without label (label) | 4% | Manus 1% | AnyCoder 11% | <0.001 | 0.159 |
| Accessibility | Fails: empty link (link-name) | 13% | Google AI Studio 0% | DeepSite 51% | <0.001 | 0.469 |
| Accessibility | Fails: empty button (button-name) | 18% | Google AI Studio 4% | DeepSite 36% | <0.001 | 0.276 |
| Accessibility | Fails: no document language (html-has-lang) | 1% | Google AI Studio 0% | DeepSite 4% | <0.001 | 0.134 |
| Sustainability | Page weight, first visit (KB, incl. skipped video) | 417 (median of medians) | AnyCoder 249 | Google AI Studio 1,283 | <0.001 | 0.199 |
| Sustainability | CO2e per first visit (g, SWD v4) | 0.063 (median of medians) | AnyCoder 0.038 | Google AI Studio 0.195 | <0.001 | 0.199 |
| Sustainability | Requests, first visit | 16 (median of medians) | AnyCoder 7.0 | Lovable 22 | <0.001 | 0.258 |
| Sustainability | JavaScript transferred (KB) | 181 (median of medians) | AnyCoder 0.0 | Lovable 320 | <0.001 | 0.274 |
| Privacy | Loads a tracker before any interaction | 11% | AnyCoder 0% | Manus 48% | <0.001 | 0.523 |
| Privacy | Loads an advertising tracker | 5% | AnyCoder 0% | Lovable 25% | <0.001 | 0.365 |
| Privacy | Loads session-replay script | 0% | Google AI Studio 0% | Lovable 3% | <0.001 | 0.153 |
| Privacy | Third-party cookie set before interaction | 6% | Manus 0% | Lovable 22% | <0.001 | 0.311 |
| Privacy | Tracker but no consent banner | 10% | AnyCoder 0% | Manus 48% | <0.001 | 0.520 |
| Privacy | Loads Google Fonts from Google (IP sent to Google) | 58% | v0 15% | Meku 95% | <0.001 | 0.496 |
| Security | No Content-Security-Policy header | 95% | Base44 60% | AnyCoder 100% | <0.001 | 0.468 |
| Security | No HSTS header | 15% | Google AI Studio 0% | Meku 100% | <0.001 | 0.926 |
| Robustness | JavaScript console error on load | 44% | AnyCoder 12% | Meku 100% | <0.001 | 0.512 |
| Robustness | Blank without JavaScript | 44% | AnyCoder 0% | Meku 98% | <0.001 | 0.717 |
| Robustness | Any failed request (4xx/5xx/network) | 57% | AnyCoder 14% | Meku 100% | <0.001 | 0.513 |
| Language defaults | No html lang attribute | 1% | Google AI Studio 0% | DeepSite 4% | <0.001 | 0.134 |
| Language defaults | html lang is English | 78% | Manus 34% | Meku 99% | <0.001 | 0.529 |
| Global access | Depends on services blocked in mainland China (exploratory) | 63% | v0 19% | Meku 95% | <0.001 | 0.481 |

## Pre-registered hypotheses (shown on a non-confirmatory split)

Frozen in docs/analysis/PREREGISTRATION.md. Two-sided tests, Holm across the 16 hypotheses. Supported = Holm p < .05 and the effect has the predicted sign.

| ID | Metric | A | B | Predicted | n A / n B | Effect A − B [95% CI] | p (Holm) | Supported |
|---|---|---|---|---|---|---|---|---|
| H1 | Any critical or serious axe violation | Google AI Studio | Lovable | A < B | 250 / 249 | -9.1 pp [-16.5, -1.6] | 0.031 | yes |
| H2 | Fails: empty button (button-name) | Google AI Studio | Lovable | A < B | 250 / 249 | -20.9 pp [-26.9, -15.0] | <0.001 | yes |
| H3 | Lighthouse accessibility score (mobile) | Google AI Studio | Lovable | A > B | 246 / 249 | +0.02 [0.01, 0.03] | <0.001 | yes |
| H4 | Any critical or serious axe violation | Lovable | Bolt | A > B | 249 / 242 | +15.0 pp [+7.2, +22.6] | <0.001 | yes |
| H5 | Any critical or serious axe violation | Hosted builders (pooled) | IDE agents | A > B | 2263 / 69 | +22.4 pp [+11.0, +34.2] | <0.001 | yes |
| H6 | Fails: low contrast text (color-contrast) | Hosted builders (pooled) | IDE agents | A > B | 2263 / 69 | +23.5 pp [+11.5, +34.0] | <0.001 | yes |
| H7 | Loads a tracker before any interaction | Lovable | Bolt | A > B | 249 / 242 | +19.1 pp [+12.8, +25.4] | <0.001 | yes |
| H8 | Loads an advertising tracker | Lovable | Bolt | A > B | 249 / 242 | +18.7 pp [+12.4, +25.0] | <0.001 | yes |
| H9 | Loads a tracker before any interaction | Google AI Studio | Lovable | A < B | 250 / 249 | -24.1 pp [-30.0, -18.5] | <0.001 | yes |
| H10 | Loads Google Fonts from Google (IP sent to Google) | Google AI Studio | Lovable | A > B | 250 / 249 | +37.4 pp [+29.8, +44.4] | <0.001 | yes |
| H11 | Page weight, first visit (KB, incl. skipped video) | Lovable | Bolt | A > B | 249 / 242 | +629 [471, 906] | <0.001 | yes |
| H12 | Page weight, first visit (KB, incl. skipped video) | Google AI Studio | Lovable | A > B | 250 / 249 | +403 [−11, 752] | 0.031 | yes |
| H13 | Blank without JavaScript | Google AI Studio | Lovable | A < B | 239 / 236 | -44.4 pp [-51.9, -35.9] | <0.001 | yes |
| H14 | Any failed request (4xx/5xx/network) | Google AI Studio | Lovable | A < B | 250 / 249 | -23.0 pp [-31.2, -14.3] | <0.001 | yes |
| H15 | Depends on services blocked in mainland China (exploratory) | Google AI Studio | Lovable | A > B | 250 / 249 | +26.9 pp [+19.7, +33.9] | <0.001 | yes |
| H16 | html lang is English | Google AI Studio | Lovable | A < B | 250 / 249 | -34.8 pp [-41.4, -27.8] | <0.001 | yes |

Omnibus (platform matters), Holm across six headline metrics:

| Metric | Test | p (Holm) | Effect size |
|---|---|---|---|
| Any critical or serious axe violation | chi2 | <0.001 | 0.178 |
| Page weight, first visit (KB, incl. skipped video) | kruskal | <0.001 | 0.199 |
| Loads a tracker before any interaction | chi2 | <0.001 | 0.523 |
| Loads Google Fonts from Google (IP sent to Google) | chi2 | <0.001 | 0.496 |
| Blank without JavaScript | chi2 | <0.001 | 0.717 |
| html lang is English | chi2 | <0.001 | 0.529 |

## Planned pairs, all metrics (exploratory)

Holm-corrected across all metrics × pairs. Effect = A − B (percentage points, or difference in medians), 95% CI.

| Metric | A | B | n A / n B | Effect A − B | p (Holm) |
|---|---|---|---|---|---|
| Any critical or serious axe violation | Google AI Studio | Lovable | 250 / 249 | -9.1 pp [-16.5, -1.6] | 0.702 |
| Any critical or serious axe violation | Lovable | Bolt | 249 / 242 | +15.0 pp [+7.2, +22.6] | 0.011 |
| Any critical or serious axe violation | Hosted builders (pooled) | IDE agents | 2263 / 69 | +22.4 pp [+11.0, +34.2] | 0.005 |
| axe violated rules (desktop) | Google AI Studio | Lovable | 250 / 249 | −1.0 [−1.0, 0.0] | <0.001 |
| axe violated rules (desktop) | Lovable | Bolt | 249 / 242 | +1.0 [0.0, 1.0] | 1.000 |
| axe violated rules (desktop) | Hosted builders (pooled) | IDE agents | 2263 / 69 | +1.0 [0.0, 1.0] | 0.051 |
| Lighthouse accessibility score (mobile) | Google AI Studio | Lovable | 246 / 249 | +0.02 [0.01, 0.03] | 0.002 |
| Lighthouse accessibility score (mobile) | Lovable | Bolt | 249 / 241 | +0.03 [0.01, 0.05] | 0.002 |
| Lighthouse accessibility score (mobile) | Hosted builders (pooled) | IDE agents | 2249 / 67 | −0.02 [−0.04, 0.01] | 0.840 |
| Fails: low contrast text (color-contrast) | Google AI Studio | Lovable | 250 / 249 | -6.3 pp [-14.7, +2.3] | 1.000 |
| Fails: low contrast text (color-contrast) | Lovable | Bolt | 249 / 242 | +16.4 pp [+7.6, +24.8] | 0.014 |
| Fails: low contrast text (color-contrast) | Hosted builders (pooled) | IDE agents | 2263 / 69 | +23.5 pp [+11.5, +34.0] | 0.008 |
| Fails: image without alt (image-alt) | Google AI Studio | Lovable | 250 / 249 | -0.8 pp [-2.9, +0.8] | 1.000 |
| Fails: image without alt (image-alt) | Lovable | Bolt | 249 / 242 | +0.8 pp [-0.9, +2.9] | 1.000 |
| Fails: image without alt (image-alt) | Hosted builders (pooled) | IDE agents | 2263 / 69 | -0.9 pp [-7.2, +0.3] | 1.000 |
| Fails: form input without label (label) | Google AI Studio | Lovable | 250 / 249 | +0.4 pp [-3.1, +3.9] | 1.000 |
| Fails: form input without label (label) | Lovable | Bolt | 249 / 242 | -1.3 pp [-5.1, +2.3] | 1.000 |
| Fails: form input without label (label) | Hosted builders (pooled) | IDE agents | 2263 / 69 | +1.3 pp [-5.9, +3.5] | 1.000 |
| Fails: empty link (link-name) | Google AI Studio | Lovable | 250 / 249 | -9.2 pp [-13.5, -5.9] | <0.001 |
| Fails: empty link (link-name) | Lovable | Bolt | 249 / 242 | +0.6 pp [-4.6, +5.7] | 1.000 |
| Fails: empty link (link-name) | Hosted builders (pooled) | IDE agents | 2263 / 69 | +10.2 pp [+3.0, +12.8] | 0.358 |
| Fails: empty button (button-name) | Google AI Studio | Lovable | 250 / 249 | -20.9 pp [-26.9, -15.0] | <0.001 |
| Fails: empty button (button-name) | Lovable | Bolt | 249 / 242 | +1.3 pp [-6.2, +8.9] | 1.000 |
| Fails: empty button (button-name) | Hosted builders (pooled) | IDE agents | 2263 / 69 | +12.7 pp [+4.4, +16.6] | 0.166 |
| Fails: no document language (html-has-lang) | Google AI Studio | Lovable | 250 / 249 | -0.4 pp [-2.2, +1.1] | 1.000 |
| Fails: no document language (html-has-lang) | Lovable | Bolt | 249 / 242 | -0.4 pp [-2.6, +1.5] | 1.000 |
| Fails: no document language (html-has-lang) | Hosted builders (pooled) | IDE agents | 2263 / 69 | -0.3 pp [-6.7, +1.0] | 1.000 |
| Page weight, first visit (KB, incl. skipped video) | Google AI Studio | Lovable | 250 / 249 | +403 [−13, 755] | 0.560 |
| Page weight, first visit (KB, incl. skipped video) | Lovable | Bolt | 249 / 242 | +629 [472, 896] | <0.001 |
| Page weight, first visit (KB, incl. skipped video) | Hosted builders (pooled) | IDE agents | 2263 / 69 | −39 [−176, 101] | 1.000 |
| CO2e per first visit (g, SWD v4) | Google AI Studio | Lovable | 250 / 249 | +0.061 [−0.003, 0.117] | 0.560 |
| CO2e per first visit (g, SWD v4) | Lovable | Bolt | 249 / 242 | +0.095 [0.072, 0.137] | <0.001 |
| CO2e per first visit (g, SWD v4) | Hosted builders (pooled) | IDE agents | 2263 / 69 | −0.006 [−0.026, 0.015] | 1.000 |
| Requests, first visit | Google AI Studio | Lovable | 250 / 249 | −9.0 [−13, −5.0] | <0.001 |
| Requests, first visit | Lovable | Bolt | 249 / 242 | +15 [12, 20] | <0.001 |
| Requests, first visit | Hosted builders (pooled) | IDE agents | 2263 / 69 | +0.0 [−6.0, 3.0] | 1.000 |
| JavaScript transferred (KB) | Google AI Studio | Lovable | 250 / 249 | −145 [−224, −79] | <0.001 |
| JavaScript transferred (KB) | Lovable | Bolt | 249 / 242 | +167 [115, 244] | <0.001 |
| JavaScript transferred (KB) | Hosted builders (pooled) | IDE agents | 2263 / 69 | −29 [−139, 5.9] | 1.000 |
| Loads a tracker before any interaction | Google AI Studio | Lovable | 250 / 249 | -24.1 pp [-30.0, -18.5] | <0.001 |
| Loads a tracker before any interaction | Lovable | Bolt | 249 / 242 | +19.1 pp [+12.8, +25.4] | <0.001 |
| Loads a tracker before any interaction | Hosted builders (pooled) | IDE agents | 2263 / 69 | -4.0 pp [-14.2, +2.6] | 1.000 |
| Loads an advertising tracker | Google AI Studio | Lovable | 250 / 249 | -23.7 pp [-29.5, -18.1] | <0.001 |
| Loads an advertising tracker | Lovable | Bolt | 249 / 242 | +18.7 pp [+12.4, +25.0] | <0.001 |
| Loads an advertising tracker | Hosted builders (pooled) | IDE agents | 2263 / 69 | -10.2 pp [-20.4, -3.7] | 0.046 |
| Loads session-replay script | Google AI Studio | Lovable | 250 / 249 | -3.2 pp [-6.2, -1.0] | 0.152 |
| Loads session-replay script | Lovable | Bolt | 249 / 242 | +2.8 pp [+0.3, +5.8] | 1.000 |
| Loads session-replay script | Hosted builders (pooled) | IDE agents | 2263 / 69 | -1.1 pp [-7.4, +0.2] | 1.000 |
| Third-party cookie set before interaction | Google AI Studio | Lovable | 250 / 249 | -17.7 pp [-23.5, -12.0] | <0.001 |
| Third-party cookie set before interaction | Lovable | Bolt | 249 / 242 | +5.6 pp [-1.4, +12.5] | 1.000 |
| Third-party cookie set before interaction | Hosted builders (pooled) | IDE agents | 2263 / 69 | -3.0 pp [-12.1, +1.7] | 1.000 |
| Tracker but no consent banner | Google AI Studio | Lovable | 250 / 249 | -20.5 pp [-26.1, -15.2] | <0.001 |
| Tracker but no consent banner | Lovable | Bolt | 249 / 242 | +15.5 pp [+9.4, +21.6] | <0.001 |
| Tracker but no consent banner | Hosted builders (pooled) | IDE agents | 2263 / 69 | -4.4 pp [-14.6, +2.2] | 1.000 |
| Loads Google Fonts from Google (IP sent to Google) | Google AI Studio | Lovable | 250 / 249 | +37.4 pp [+29.8, +44.4] | <0.001 |
| Loads Google Fonts from Google (IP sent to Google) | Lovable | Bolt | 249 / 242 | +22.9 pp [+14.3, +31.0] | <0.001 |
| Loads Google Fonts from Google (IP sent to Google) | Hosted builders (pooled) | IDE agents | 2263 / 69 | +28.4 pp [+16.6, +38.2] | <0.001 |
| No Content-Security-Policy header | Google AI Studio | Lovable | 250 / 249 | +4.4 pp [+1.0, +8.2] | 0.389 |
| No Content-Security-Policy header | Lovable | Bolt | 249 / 242 | -1.9 pp [-6.0, +2.2] | 1.000 |
| No Content-Security-Policy header | Hosted builders (pooled) | IDE agents | 2263 / 69 | +3.8 pp [-0.9, +12.9] | 1.000 |
| No HSTS header | Google AI Studio | Lovable | 250 / 249 | -5.2 pp [-8.7, -2.6] | 0.005 |
| No HSTS header | Lovable | Bolt | 249 / 242 | -0.2 pp [-4.3, +4.0] | 1.000 |
| No HSTS header | Hosted builders (pooled) | IDE agents | 2263 / 69 | -11.7 pp [-23.2, -2.7] | 0.521 |
| JavaScript console error on load | Google AI Studio | Lovable | 250 / 249 | -15.0 pp [-22.9, -6.7] | 0.020 |
| JavaScript console error on load | Lovable | Bolt | 249 / 242 | +12.9 pp [+4.5, +21.0] | 0.135 |
| JavaScript console error on load | Hosted builders (pooled) | IDE agents | 2263 / 69 | +10.8 pp [-1.1, +21.0] | 1.000 |
| Blank without JavaScript | Google AI Studio | Lovable | 239 / 236 | -44.4 pp [-51.9, -35.9] | <0.001 |
| Blank without JavaScript | Lovable | Bolt | 236 / 226 | -16.8 pp [-24.1, -9.3] | 0.001 |
| Any failed request (4xx/5xx/network) | Google AI Studio | Lovable | 250 / 249 | -23.0 pp [-31.2, -14.3] | <0.001 |
| Any failed request (4xx/5xx/network) | Lovable | Bolt | 249 / 242 | +20.2 pp [+11.4, +28.6] | <0.001 |
| Any failed request (4xx/5xx/network) | Hosted builders (pooled) | IDE agents | 2263 / 69 | -1.1 pp [-12.3, +10.8] | 1.000 |
| No html lang attribute | Google AI Studio | Lovable | 250 / 249 | -0.4 pp [-2.2, +1.1] | 1.000 |
| No html lang attribute | Lovable | Bolt | 249 / 242 | -0.4 pp [-2.6, +1.5] | 1.000 |
| No html lang attribute | Hosted builders (pooled) | IDE agents | 2263 / 69 | -0.3 pp [-6.7, +1.0] | 1.000 |
| html lang is English | Google AI Studio | Lovable | 250 / 249 | -34.8 pp [-41.4, -27.8] | <0.001 |
| html lang is English | Lovable | Bolt | 249 / 242 | -2.7 pp [-6.9, +1.3] | 1.000 |
| html lang is English | Hosted builders (pooled) | IDE agents | 2263 / 69 | -13.5 pp [-18.5, -4.3] | 0.279 |
| Depends on services blocked in mainland China (exploratory) | Google AI Studio | Lovable | 250 / 249 | +26.9 pp [+19.7, +33.9] | <0.001 |
| Depends on services blocked in mainland China (exploratory) | Lovable | Bolt | 249 / 242 | +28.3 pp [+19.6, +36.5] | <0.001 |
| Depends on services blocked in mainland China (exploratory) | Hosted builders (pooled) | IDE agents | 2263 / 69 | +20.3 pp [+8.4, +31.5] | 0.040 |

## Accessibility

### Any critical or serious axe violation

![Any critical or serious axe violation](fig/a11y_any_serious.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Spawn | 327 | 0% [0%, 1%] | – | – |
| Berrry | 4 | 25% [5%, 70%] | – | – |
| Chef | 2 | 50% [9%, 91%] | – | – |
| IDE agents | 69 | 54% [42%, 65%] | -22.4 pp [-34.2, -11.0] | <0.001 |
| Figma Make | 18 | 56% [34%, 75%] | – | – |
| Bolt | 242 | 66% [60%, 71%] | -10.8 pp [-17.2, -4.8] | 0.003 |
| Base44 | 173 | 69% [62%, 76%] | -6.5 pp [-13.9, +0.2] | 0.266 |
| AnyCoder | 261 | 70% [64%, 75%] | -5.9 pp [-12.0, -0.3] | 0.239 |
| Google AI Studio | 250 | 72% [66%, 77%] | -4.2 pp [-10.3, +1.4] | 0.486 |
| v0 | 195 | 73% [66%, 79%] | -2.8 pp [-9.6, +3.3] | 0.486 |
| Meku | 295 | 79% [74%, 83%] | +3.8 pp [-1.6, +8.5] | 0.486 |
| Lovable | 249 | 81% [75%, 85%] | +6.0 pp [+0.4, +10.8] | 0.239 |
| Manus | 298 | 81% [76%, 85%] | +6.7 pp [+1.6, +11.2] | 0.082 |
| DeepSite | 300 | 87% [83%, 91%] | +13.8 pp [+9.1, +17.6] | <0.001 |
| Replit | 9 | 89% [56%, 98%] | – | – |
| Macaly | 43 | 91% [78%, 96%] | – | – |
| Anything | 11 | 91% [62%, 98%] | – | – |
| Floot | 16 | 94% [72%, 99%] | – | – |
| Rosebud | 240 | 100% [98%, 100%] | – | – |
| Plotly Studio | 13 | 100% [77%, 100%] | – | – |
| Websim | 316 | 100% [99%, 100%] | – | – |

### axe violated rules (desktop)

![axe violated rules (desktop)](fig/axe_rules.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Chef | 2 | 1.0 [0.0, 2.0] | – | – |
| Google AI Studio | 250 | 2.0 [2.0, 2.0] | −1.0 [−1.0, −1.0] | <0.001 |
| Base44 | 173 | 2.0 [2.0, 3.0] | −1.0 [−1.0, 1.0] | 1.000 |
| Berrry | 4 | 2.0 [0.0, 3.0] | – | – |
| Bolt | 242 | 2.0 [2.0, 3.0] | −1.0 [−1.0, 0.0] | 0.646 |
| IDE agents | 69 | 2.0 [2.0, 2.0] | −1.0 [−1.0, 0.0] | 0.007 |
| Macaly | 43 | 2.0 [2.0, 3.0] | – | – |
| Spawn | 327 | 2.0 [2.0, 2.0] | – | – |
| v0 | 195 | 2.0 [1.0, 2.0] | −1.0 [−2.0, 0.0] | <0.001 |
| AnyCoder | 261 | 3.0 [2.0, 3.0] | +0.0 [−1.0, 1.0] | 1.000 |
| Anything | 11 | 3.0 [2.0, 3.0] | – | – |
| DeepSite | 300 | 3.0 [3.0, 3.0] | +1.0 [1.0, 1.0] | <0.001 |
| Figma Make | 18 | 3.0 [2.0, 3.5] | – | – |
| Floot | 16 | 3.0 [2.0, 3.0] | – | – |
| Lovable | 249 | 3.0 [2.0, 3.0] | +0.0 [−1.0, 1.0] | 0.646 |
| Manus | 298 | 3.0 [2.0, 3.0] | +0.0 [−1.0, 1.0] | 1.000 |
| Plotly Studio | 13 | 3.0 [3.0, 4.0] | – | – |
| Rosebud | 240 | 3.0 [3.0, 3.0] | – | – |
| Meku | 295 | 4.0 [3.0, 4.0] | +2.0 [0.0, 2.0] | <0.001 |
| Replit | 9 | 4.0 [2.0, 5.0] | – | – |
| Websim | 316 | 7.0 [7.0, 7.0] | – | – |

### Lighthouse accessibility score (mobile)

![Lighthouse accessibility score (mobile)](fig/lh_a11y_mobile.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Chef | 2 | 1.00 [1.00, 1.00] | – | – |
| Websim | 316 | 1.00 [1.00, 1.00] | – | – |
| Berrry | 4 | 0.97 [0.85, 1.00] | – | – |
| Google AI Studio | 246 | 0.96 [0.95, 0.96] | +0.04 [0.03, 0.04] | <0.001 |
| Figma Make | 18 | 0.96 [0.94, 0.98] | – | – |
| IDE agents | 67 | 0.95 [0.92, 0.96] | +0.02 [−0.01, 0.04] | 0.066 |
| Manus | 297 | 0.95 [0.94, 0.95] | +0.03 [0.02, 0.03] | <0.001 |
| v0 | 192 | 0.95 [0.94, 0.95] | +0.03 [0.01, 0.03] | <0.001 |
| Lovable | 249 | 0.94 [0.93, 0.94] | +0.01 [0.00, 0.02] | 0.007 |
| Meku | 292 | 0.94 [0.93, 0.95] | +0.02 [0.00, 0.03] | 0.066 |
| Base44 | 172 | 0.93 [0.92, 0.94] | +0.00 [−0.01, 0.02] | 0.080 |
| Macaly | 43 | 0.93 [0.92, 0.96] | – | – |
| Anything | 11 | 0.92 [0.89, 0.95] | – | – |
| Bolt | 241 | 0.91 [0.89, 0.92] | −0.02 [−0.04, −0.01] | 0.066 |
| Floot | 16 | 0.90 [0.89, 0.95] | – | – |
| Replit | 9 | 0.90 [0.82, 1.00] | – | – |
| Rosebud | 239 | 0.90 [0.90, 0.90] | – | – |
| AnyCoder | 260 | 0.89 [0.87, 0.90] | −0.04 [−0.06, −0.03] | <0.001 |
| Spawn | 327 | 0.89 [0.89, 0.89] | – | – |
| DeepSite | 300 | 0.82 [0.80, 0.83] | −0.12 [−0.13, −0.11] | <0.001 |
| Plotly Studio | 14 | 0.75 [0.73, 0.76] | – | – |

### Fails: low contrast text (color-contrast)

![Fails: low contrast text (color-contrast)](fig/wcag_color_contrast.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Berrry | 4 | 0% [0%, 49%] | – | – |
| Chef | 2 | 0% [0%, 66%] | – | – |
| Plotly Studio | 13 | 0% [0%, 23%] | – | – |
| Rosebud | 240 | 0% [0%, 2%] | – | – |
| Spawn | 327 | 0% [0%, 1%] | – | – |
| Figma Make | 18 | 28% [12%, 51%] | – | – |
| IDE agents | 69 | 36% [26%, 48%] | -23.5 pp [-34.0, -11.5] | 0.001 |
| Replit | 9 | 44% [19%, 73%] | – | – |
| Bolt | 242 | 47% [41%, 53%] | -13.7 pp [-20.3, -7.1] | <0.001 |
| AnyCoder | 261 | 52% [46%, 58%] | -8.2 pp [-14.6, -1.8] | 0.094 |
| Base44 | 173 | 53% [46%, 60%] | -6.3 pp [-14.0, +1.3] | 0.435 |
| Floot | 16 | 56% [33%, 77%] | – | – |
| Google AI Studio | 250 | 57% [51%, 63%] | -2.5 pp [-9.0, +3.9] | 0.455 |
| Lovable | 249 | 63% [57%, 69%] | +4.5 pp [-2.0, +10.7] | 0.435 |
| DeepSite | 300 | 63% [58%, 69%] | +5.0 pp [-1.0, +10.6] | 0.435 |
| Meku | 295 | 64% [58%, 69%] | +5.8 pp [-0.2, +11.5] | 0.342 |
| v0 | 195 | 66% [59%, 72%] | +7.2 pp [+0.0, +13.9] | 0.342 |
| Manus | 298 | 69% [63%, 74%] | +11.2 pp [+5.3, +16.7] | 0.002 |
| Macaly | 43 | 72% [57%, 83%] | – | – |
| Anything | 11 | 91% [62%, 98%] | – | – |
| Websim | 316 | 100% [98%, 100%] | – | – |

### Fails: image without alt (image-alt)

![Fails: image without alt (image-alt)](fig/wcag_image_alt.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Google AI Studio | 250 | 0% [0%, 2%] | -0.6 pp [-1.1, +0.9] | 1.000 |
| Anything | 11 | 0% [0%, 26%] | – | – |
| Base44 | 173 | 0% [0%, 2%] | -0.6 pp [-1.0, +1.6] | 1.000 |
| Berrry | 4 | 0% [0%, 49%] | – | – |
| Bolt | 242 | 0% [0%, 2%] | -0.6 pp [-1.1, +1.0] | 1.000 |
| Chef | 2 | 0% [0%, 66%] | – | – |
| Floot | 16 | 0% [0%, 19%] | – | – |
| Macaly | 43 | 0% [0%, 8%] | – | – |
| Meku | 295 | 0% [0%, 1%] | -0.6 pp [-1.1, +0.7] | 1.000 |
| Plotly Studio | 13 | 0% [0%, 23%] | – | – |
| Replit | 9 | 0% [0%, 30%] | – | – |
| Rosebud | 240 | 0% [0%, 2%] | – | – |
| Spawn | 327 | 0% [0%, 1%] | – | – |
| v0 | 195 | 1% [0%, 3%] | -0.0 pp [-0.6, +2.3] | 1.000 |
| AnyCoder | 261 | 1% [0%, 3%] | +0.2 pp [-0.5, +2.2] | 1.000 |
| Lovable | 249 | 1% [0%, 3%] | +0.3 pp [-0.4, +2.4] | 1.000 |
| Manus | 298 | 1% [0%, 3%] | +0.5 pp [-0.3, +2.4] | 1.000 |
| DeepSite | 300 | 1% [1%, 3%] | +0.9 pp [-0.0, +2.9] | 0.747 |
| IDE agents | 69 | 1% [0%, 8%] | +0.9 pp [-0.3, +7.2] | 1.000 |
| Figma Make | 18 | 6% [1%, 26%] | – | – |
| Websim | 316 | 100% [99%, 100%] | – | – |

### Fails: form input without label (label)

![Fails: form input without label (label)](fig/wcag_label.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Anything | 11 | 0% [0%, 26%] | – | – |
| Berrry | 4 | 0% [0%, 49%] | – | – |
| Chef | 2 | 0% [0%, 66%] | – | – |
| Figma Make | 18 | 0% [0%, 18%] | – | – |
| Floot | 16 | 0% [0%, 19%] | – | – |
| Rosebud | 240 | 0% [0%, 2%] | – | – |
| Spawn | 327 | 0% [0%, 1%] | – | – |
| Websim | 316 | 0% [0%, 1%] | – | – |
| Manus | 298 | 1% [0%, 2%] | -4.0 pp [-5.1, -2.0] | 0.004 |
| Meku | 295 | 2% [1%, 4%] | -2.4 pp [-3.9, +0.1] | 0.411 |
| v0 | 195 | 2% [1%, 5%] | -2.3 pp [-3.8, +0.9] | 1.000 |
| Macaly | 43 | 2% [0%, 12%] | – | – |
| IDE agents | 69 | 3% [1%, 10%] | -1.3 pp [-3.5, +5.9] | 1.000 |
| Lovable | 249 | 3% [2%, 6%] | -1.0 pp [-2.9, +2.1] | 1.000 |
| DeepSite | 300 | 3% [2%, 6%] | -0.9 pp [-2.7, +1.9] | 1.000 |
| Google AI Studio | 250 | 4% [2%, 7%] | -0.6 pp [-2.5, +2.6] | 1.000 |
| Bolt | 242 | 5% [3%, 8%] | +0.5 pp [-1.7, +4.0] | 1.000 |
| Base44 | 173 | 8% [5%, 13%] | +4.3 pp [+1.0, +9.4] | 0.116 |
| Replit | 9 | 11% [2%, 44%] | – | – |
| AnyCoder | 261 | 11% [8%, 16%] | +8.3 pp [+4.9, +12.8] | <0.001 |
| Plotly Studio | 13 | 15% [4%, 42%] | – | – |

### Fails: empty link (link-name)

![Fails: empty link (link-name)](fig/wcag_link_name.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Google AI Studio | 250 | 0% [0%, 2%] | -14.4 pp [-15.9, -12.3] | <0.001 |
| Anything | 11 | 0% [0%, 26%] | – | – |
| Berrry | 4 | 0% [0%, 49%] | – | – |
| Chef | 2 | 0% [0%, 66%] | – | – |
| Figma Make | 18 | 0% [0%, 18%] | – | – |
| Floot | 16 | 0% [0%, 19%] | – | – |
| Plotly Studio | 13 | 0% [0%, 23%] | – | – |
| Replit | 9 | 0% [0%, 30%] | – | – |
| Rosebud | 240 | 0% [0%, 2%] | – | – |
| Spawn | 327 | 0% [0%, 1%] | – | – |
| Manus | 298 | 1% [0%, 3%] | -13.5 pp [-15.3, -11.1] | <0.001 |
| v0 | 195 | 1% [0%, 4%] | -12.9 pp [-14.6, -9.9] | <0.001 |
| IDE agents | 69 | 3% [1%, 10%] | -10.2 pp [-12.8, -3.0] | 0.046 |
| AnyCoder | 261 | 8% [6%, 12%] | -4.9 pp [-8.1, -0.7] | 0.095 |
| Bolt | 242 | 9% [6%, 13%] | -4.6 pp [-7.9, -0.2] | 0.126 |
| Lovable | 249 | 9% [6%, 13%] | -4.0 pp [-7.4, +0.5] | 0.175 |
| Base44 | 173 | 10% [6%, 15%] | -3.2 pp [-7.1, +2.3] | 0.239 |
| Macaly | 43 | 12% [5%, 24%] | – | – |
| Meku | 295 | 19% [15%, 24%] | +7.4 pp [+3.1, +12.5] | 0.004 |
| Websim | 316 | 41% [36%, 47%] | – | – |
| DeepSite | 300 | 51% [45%, 56%] | +43.4 pp [+37.7, +49.1] | <0.001 |

### Fails: empty button (button-name)

![Fails: empty button (button-name)](fig/wcag_button_name.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Berrry | 4 | 0% [0%, 49%] | – | – |
| Chef | 2 | 0% [0%, 66%] | – | – |
| Figma Make | 18 | 0% [0%, 18%] | – | – |
| Plotly Studio | 13 | 0% [0%, 23%] | – | – |
| Rosebud | 240 | 0% [0%, 2%] | – | – |
| Spawn | 327 | 0% [0%, 1%] | – | – |
| Google AI Studio | 250 | 4% [2%, 7%] | -15.8 pp [-18.4, -12.2] | <0.001 |
| Manus | 298 | 4% [3%, 7%] | -15.8 pp [-18.3, -12.4] | <0.001 |
| Macaly | 43 | 5% [1%, 15%] | – | – |
| IDE agents | 69 | 6% [2%, 14%] | -12.7 pp [-16.6, -4.4] | 0.024 |
| v0 | 195 | 8% [5%, 13%] | -10.8 pp [-14.4, -5.9] | <0.001 |
| Anything | 11 | 9% [2%, 38%] | – | – |
| Floot | 16 | 12% [3%, 36%] | – | – |
| Meku | 295 | 17% [13%, 22%] | -1.0 pp [-5.2, +4.0] | 0.747 |
| AnyCoder | 261 | 23% [18%, 28%] | +5.0 pp [+0.1, +10.7] | 0.100 |
| Bolt | 242 | 24% [19%, 29%] | +6.0 pp [+0.9, +12.0] | 0.094 |
| Base44 | 173 | 25% [19%, 32%] | +7.3 pp [+1.2, +14.4] | 0.094 |
| Lovable | 249 | 25% [20%, 31%] | +7.6 pp [+2.3, +13.5] | 0.026 |
| Replit | 9 | 33% [12%, 65%] | – | – |
| DeepSite | 300 | 36% [31%, 42%] | +20.5 pp [+15.0, +26.3] | <0.001 |
| Websim | 316 | 89% [85%, 92%] | – | – |

### Fails: no document language (html-has-lang)

![Fails: no document language (html-has-lang)](fig/wcag_html_has_lang.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Google AI Studio | 250 | 0% [0%, 2%] | -1.2 pp [-1.8, +0.3] | 0.622 |
| Anything | 11 | 0% [0%, 26%] | – | – |
| Base44 | 173 | 0% [0%, 2%] | -1.2 pp [-1.8, +1.0] | 1.000 |
| Berrry | 4 | 0% [0%, 49%] | – | – |
| Chef | 2 | 0% [0%, 66%] | – | – |
| Figma Make | 18 | 0% [0%, 18%] | – | – |
| Macaly | 43 | 0% [0%, 8%] | – | – |
| Manus | 298 | 0% [0%, 1%] | -1.3 pp [-1.9, +0.1] | 0.534 |
| Meku | 295 | 0% [0%, 1%] | -1.3 pp [-1.9, +0.1] | 0.534 |
| Replit | 9 | 0% [0%, 30%] | – | – |
| Rosebud | 240 | 0% [0%, 2%] | – | – |
| Spawn | 327 | 0% [0%, 1%] | – | – |
| Websim | 316 | 0% [0%, 1%] | – | – |
| Lovable | 249 | 0% [0%, 2%] | -0.8 pp [-1.5, +1.1] | 1.000 |
| Bolt | 242 | 1% [0%, 3%] | -0.3 pp [-1.1, +1.8] | 1.000 |
| IDE agents | 69 | 1% [0%, 8%] | +0.3 pp [-1.0, +6.7] | 1.000 |
| v0 | 195 | 2% [1%, 4%] | +0.5 pp [-0.7, +3.4] | 1.000 |
| AnyCoder | 261 | 3% [1%, 5%] | +1.8 pp [+0.3, +4.5] | 0.185 |
| DeepSite | 300 | 4% [2%, 7%] | +3.3 pp [+1.6, +6.2] | <0.001 |
| Plotly Studio | 13 | 31% [13%, 58%] | – | – |
| Floot | 16 | 62% [39%, 82%] | – | – |


## Sustainability

### Page weight, first visit (KB, incl. skipped video)

![Page weight, first visit (KB, incl. skipped video)](fig/kb_transferred.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| AnyCoder | 261 | 249 [227, 272] | −186 [−217, −157] | <0.001 |
| Bolt | 242 | 251 [208, 284] | −170 [−216, −135] | <0.001 |
| DeepSite | 300 | 297 [270, 327] | −127 [−160, −92] | <0.001 |
| v0 | 195 | 386 [328, 442] | −22 [−86, 37] | 1.000 |
| Meku | 295 | 389 [369, 411] | −23 [−51, 11] | 1.000 |
| IDE agents | 69 | 444 [318, 580] | +39 [−99, 177] | 1.000 |
| Berrry | 4 | 451 [176, 490] | – | – |
| Base44 | 173 | 460 [396, 639] | +57 [−8.7, 242] | 0.008 |
| Manus | 298 | 599 [497, 769] | +213 [113, 365] | <0.001 |
| Figma Make | 18 | 793 [613, 917] | – | – |
| Anything | 11 | 870 [637, 1,043] | – | – |
| Lovable | 249 | 880 [732, 1,147] | +494 [338, 768] | <0.001 |
| Replit | 9 | 1,112 [400, 3,097] | – | – |
| Floot | 16 | 1,134 [561, 3,341] | – | – |
| Google AI Studio | 250 | 1,283 [954, 1,643] | +903 [575, 1,271] | <0.001 |
| Chef | 2 | 1,567 [1,072, 2,062] | – | – |
| Spawn | 327 | 1,934 [1,924, 1,948] | – | – |
| Macaly | 43 | 2,715 [1,302, 6,099] | – | – |
| Websim | 316 | 2,730 [2,537, 2,901] | – | – |
| Rosebud | 240 | 3,432 [2,978, 4,176] | – | – |
| Plotly Studio | 14 | 5,199 [2,082, 5,386] | – | – |

### CO2e per first visit (g, SWD v4)

![CO2e per first visit (g, SWD v4)](fig/co2_g.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| AnyCoder | 261 | 0.038 [0.034, 0.041] | −0.028 [−0.033, −0.024] | <0.001 |
| Bolt | 242 | 0.038 [0.031, 0.043] | −0.026 [−0.033, −0.021] | <0.001 |
| DeepSite | 300 | 0.045 [0.041, 0.050] | −0.019 [−0.025, −0.014] | <0.001 |
| v0 | 195 | 0.059 [0.050, 0.067] | −0.003 [−0.013, 0.005] | 1.000 |
| Meku | 295 | 0.059 [0.056, 0.063] | −0.003 [−0.008, 0.002] | 1.000 |
| IDE agents | 69 | 0.067 [0.048, 0.088] | +0.006 [−0.015, 0.027] | 1.000 |
| Berrry | 4 | 0.068 [0.027, 0.074] | – | – |
| Base44 | 173 | 0.070 [0.060, 0.097] | +0.009 [−0.001, 0.036] | 0.008 |
| Manus | 298 | 0.091 [0.075, 0.118] | +0.032 [0.018, 0.059] | <0.001 |
| Figma Make | 18 | 0.120 [0.093, 0.139] | – | – |
| Anything | 11 | 0.132 [0.097, 0.158] | – | – |
| Lovable | 249 | 0.134 [0.110, 0.175] | +0.075 [0.051, 0.116] | <0.001 |
| Replit | 9 | 0.169 [0.061, 1.250] | – | – |
| Floot | 16 | 0.172 [0.085, 0.508] | – | – |
| Google AI Studio | 250 | 0.195 [0.144, 0.251] | +0.137 [0.087, 0.192] | <0.001 |
| Chef | 2 | 0.238 [0.163, 0.313] | – | – |
| Spawn | 327 | 0.293 [0.292, 0.295] | – | – |
| Macaly | 43 | 0.412 [0.198, 0.880] | – | – |
| Websim | 316 | 0.414 [0.386, 0.440] | – | – |
| Rosebud | 240 | 0.521 [0.445, 0.635] | – | – |
| Plotly Studio | 14 | 0.789 [0.316, 0.820] | – | – |

### Requests, first visit

![Requests, first visit](fig/requests.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| AnyCoder | 261 | 7.0 [6.0, 7.0] | −9.0 [−10, −8.0] | <0.001 |
| Bolt | 242 | 7.0 [6.0, 8.0] | −9.0 [−10, −8.0] | <0.001 |
| Figma Make | 18 | 12 [9.5, 16] | – | – |
| Replit | 9 | 12 [9.0, 54] | – | – |
| Google AI Studio | 250 | 13 [13, 14] | −2.0 [−3.0, −1.0] | 1.000 |
| Berrry | 4 | 14 [9.0, 15] | – | – |
| DeepSite | 300 | 14 [14, 15] | −1.0 [−2.0, 0.0] | 0.275 |
| IDE agents | 69 | 15 [12, 20] | +0.0 [−3.0, 5.0] | 1.000 |
| Base44 | 173 | 16 [13, 17] | +1.0 [−2.0, 2.0] | 0.207 |
| Meku | 295 | 16 [15, 16] | +1.0 [0.0, 2.0] | 0.050 |
| Manus | 298 | 21 [20, 22] | +7.0 [6.0, 9.0] | <0.001 |
| Lovable | 249 | 22 [19, 26] | +7.0 [4.0, 12] | <0.001 |
| v0 | 195 | 22 [19, 26] | +8.0 [5.0, 12] | <0.001 |
| Macaly | 43 | 30 [27, 40] | – | – |
| Floot | 16 | 39 [22, 59] | – | – |
| Anything | 11 | 58 [50, 62] | – | – |
| Spawn | 327 | 81 [75, 82] | – | – |
| Chef | 2 | 128 [85, 171] | – | – |
| Rosebud | 240 | 140 [135, 148] | – | – |
| Plotly Studio | 14 | 144 [132, 168] | – | – |
| Websim | 316 | 150 [141, 164] | – | – |

### JavaScript transferred (KB)

![JavaScript transferred (KB)](fig/kb_js.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| AnyCoder | 261 | 0.0 [0.0, 0.0] | −185 [−191, −181] | <0.001 |
| Bolt | 242 | 153 [130, 174] | −22 [−46, −0.9] | 0.067 |
| Meku | 295 | 168 [164, 171] | −8.1 [−15, −3.3] | 0.508 |
| DeepSite | 300 | 171 [168, 173] | −8.7 [−16, −2.2] | 0.508 |
| Google AI Studio | 250 | 176 [151, 213] | +1.4 [−24, 39] | 0.508 |
| v0 | 195 | 187 [181, 208] | +13 [8.2, 34] | <0.001 |
| Manus | 298 | 197 [193, 202] | +24 [19, 31] | 0.013 |
| Macaly | 43 | 201 [182, 261] | – | – |
| IDE agents | 69 | 203 [170, 313] | +29 [−5.8, 140] | 0.272 |
| Floot | 16 | 211 [166, 331] | – | – |
| Base44 | 173 | 238 [219, 275] | +66 [46, 102] | <0.001 |
| Figma Make | 18 | 283 [206, 547] | – | – |
| Lovable | 249 | 320 [270, 399] | +149 [99, 229] | <0.001 |
| Berrry | 4 | 387 [130, 390] | – | – |
| Anything | 11 | 448 [446, 448] | – | – |
| Replit | 9 | 478 [152, 868] | – | – |
| Chef | 2 | 684 [523, 845] | – | – |
| Websim | 316 | 1,047 [1,047, 1,047] | – | – |
| Rosebud | 240 | 1,102 [1,046, 1,147] | – | – |
| Spawn | 327 | 1,583 [1,576, 1,617] | – | – |
| Plotly Studio | 14 | 3,138 [504, 3,166] | – | – |


## Privacy

### Loads a tracker before any interaction

![Loads a tracker before any interaction](fig/any_tracker.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| AnyCoder | 261 | 0% [0%, 1%] | -12.0 pp [-13.4, -10.0] | <0.001 |
| Berrry | 4 | 0% [0%, 49%] | – | – |
| Chef | 2 | 0% [0%, 66%] | – | – |
| Figma Make | 18 | 0% [0%, 18%] | – | – |
| Plotly Studio | 14 | 0% [0%, 22%] | – | – |
| Spawn | 327 | 0% [0%, 1%] | – | – |
| Websim | 316 | 0% [0%, 1%] | – | – |
| Meku | 295 | 1% [0%, 2%] | -11.4 pp [-13.0, -9.2] | <0.001 |
| DeepSite | 300 | 1% [0%, 3%] | -11.1 pp [-12.7, -8.7] | <0.001 |
| Base44 | 173 | 1% [0%, 4%] | -10.2 pp [-11.9, -7.0] | <0.001 |
| Google AI Studio | 250 | 2% [1%, 4%] | -10.1 pp [-11.9, -7.3] | <0.001 |
| v0 | 195 | 3% [1%, 6%] | -8.8 pp [-10.8, -5.3] | <0.001 |
| Bolt | 242 | 7% [4%, 10%] | -4.5 pp [-7.4, -0.4] | 0.071 |
| Replit | 9 | 11% [2%, 44%] | – | – |
| Macaly | 43 | 12% [5%, 24%] | – | – |
| Floot | 16 | 12% [3%, 36%] | – | – |
| IDE agents | 69 | 14% [8%, 25%] | +4.0 pp [-2.6, +14.2] | 0.318 |
| Lovable | 249 | 26% [21%, 31%] | +16.9 pp [+11.7, +22.8] | <0.001 |
| Manus | 298 | 48% [42%, 53%] | +42.4 pp [+36.7, +48.2] | <0.001 |
| Anything | 11 | 91% [62%, 98%] | – | – |
| Rosebud | 240 | 100% [98%, 100%] | – | – |

### Loads an advertising tracker

![Loads an advertising tracker](fig/ad_tracker.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| AnyCoder | 261 | 0% [0%, 1%] | -5.2 pp [-6.3, -3.5] | <0.001 |
| Berrry | 4 | 0% [0%, 49%] | – | – |
| Chef | 2 | 0% [0%, 66%] | – | – |
| Figma Make | 18 | 0% [0%, 18%] | – | – |
| Plotly Studio | 14 | 0% [0%, 22%] | – | – |
| Spawn | 327 | 0% [0%, 1%] | – | – |
| Websim | 316 | 0% [0%, 1%] | – | – |
| Meku | 295 | 1% [0%, 2%] | -4.5 pp [-5.7, -2.6] | <0.001 |
| DeepSite | 300 | 1% [0%, 3%] | -4.2 pp [-5.4, -2.1] | 0.002 |
| Manus | 298 | 1% [0%, 3%] | -4.2 pp [-5.4, -2.1] | 0.003 |
| Base44 | 173 | 1% [0%, 4%] | -3.8 pp [-5.1, -0.7] | 0.066 |
| Google AI Studio | 250 | 2% [1%, 4%] | -3.4 pp [-4.8, -0.8] | 0.043 |
| v0 | 195 | 3% [1%, 6%] | -2.3 pp [-4.0, +1.1] | 0.286 |
| Bolt | 242 | 7% [4%, 10%] | +2.2 pp [-0.5, +6.1] | 0.286 |
| Macaly | 43 | 9% [4%, 22%] | – | – |
| Replit | 9 | 11% [2%, 44%] | – | – |
| Floot | 16 | 12% [3%, 36%] | – | – |
| IDE agents | 69 | 14% [8%, 25%] | +10.2 pp [+3.7, +20.4] | 0.005 |
| Lovable | 249 | 25% [20%, 31%] | +23.1 pp [+18.1, +28.9] | <0.001 |
| Anything | 11 | 91% [62%, 98%] | – | – |
| Rosebud | 240 | 100% [98%, 100%] | – | – |

### Loads session-replay script

![Loads session-replay script](fig/session_replay.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Google AI Studio | 250 | 0% [0%, 2%] | -0.5 pp [-0.9, +1.0] | 1.000 |
| AnyCoder | 261 | 0% [0%, 1%] | -0.5 pp [-0.9, +1.0] | 1.000 |
| Anything | 11 | 0% [0%, 26%] | – | – |
| Base44 | 173 | 0% [0%, 2%] | -0.5 pp [-0.9, +1.7] | 1.000 |
| Berrry | 4 | 0% [0%, 49%] | – | – |
| Chef | 2 | 0% [0%, 66%] | – | – |
| DeepSite | 300 | 0% [0%, 1%] | -0.5 pp [-0.9, +0.8] | 1.000 |
| Figma Make | 18 | 0% [0%, 18%] | – | – |
| Floot | 16 | 0% [0%, 19%] | – | – |
| Manus | 298 | 0% [0%, 1%] | -0.5 pp [-0.9, +0.8] | 1.000 |
| Meku | 295 | 0% [0%, 1%] | -0.5 pp [-0.9, +0.8] | 1.000 |
| Plotly Studio | 14 | 0% [0%, 22%] | – | – |
| Replit | 9 | 0% [0%, 30%] | – | – |
| Spawn | 327 | 0% [0%, 1%] | – | – |
| v0 | 195 | 0% [0%, 2%] | -0.5 pp [-0.9, +1.5] | 1.000 |
| Websim | 316 | 0% [0%, 1%] | – | – |
| Bolt | 242 | 0% [0%, 2%] | -0.0 pp [-0.5, +1.9] | 1.000 |
| IDE agents | 69 | 1% [0%, 8%] | +1.1 pp [-0.2, +7.4] | 1.000 |
| Macaly | 43 | 2% [0%, 12%] | – | – |
| Lovable | 249 | 3% [2%, 6%] | +3.1 pp [+1.5, +6.1] | <0.001 |
| Rosebud | 240 | 8% [5%, 13%] | – | – |

### Third-party cookie set before interaction

![Third-party cookie set before interaction](fig/third_party_cookie.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Anything | 11 | 0% [0%, 26%] | – | – |
| Berrry | 4 | 0% [0%, 49%] | – | – |
| Chef | 2 | 0% [0%, 66%] | – | – |
| Figma Make | 18 | 0% [0%, 18%] | – | – |
| Floot | 16 | 0% [0%, 19%] | – | – |
| Plotly Studio | 14 | 0% [0%, 22%] | – | – |
| Spawn | 327 | 0% [0%, 1%] | – | – |
| Manus | 298 | 0% [0%, 2%] | -6.2 pp [-7.4, -4.4] | <0.001 |
| AnyCoder | 261 | 0% [0%, 2%] | -6.0 pp [-7.2, -4.0] | <0.001 |
| Meku | 295 | 1% [0%, 2%] | -5.8 pp [-7.1, -3.8] | <0.001 |
| DeepSite | 300 | 2% [1%, 4%] | -4.7 pp [-6.2, -2.3] | 0.002 |
| Rosebud | 240 | 2% [1%, 4%] | – | – |
| Base44 | 173 | 2% [1%, 5%] | -4.3 pp [-5.9, -1.0] | 0.064 |
| Google AI Studio | 250 | 4% [2%, 7%] | -2.0 pp [-4.1, +1.4] | 0.750 |
| v0 | 195 | 7% [4%, 11%] | +1.0 pp [-1.9, +5.5] | 0.750 |
| IDE agents | 69 | 9% [4%, 18%] | +3.0 pp [-1.7, +12.1] | 0.750 |
| Macaly | 43 | 14% [7%, 27%] | – | – |
| Bolt | 242 | 16% [12%, 21%] | +11.6 pp [+7.4, +16.8] | <0.001 |
| Lovable | 249 | 22% [17%, 27%] | +17.8 pp [+13.1, +23.4] | <0.001 |
| Replit | 9 | 33% [12%, 65%] | – | – |
| Websim | 316 | 38% [33%, 43%] | – | – |

### Tracker but no consent banner

![Tracker but no consent banner](fig/tracker_no_banner.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| AnyCoder | 261 | 0% [0%, 1%] | -11.5 pp [-13.0, -9.6] | <0.001 |
| Berrry | 4 | 0% [0%, 49%] | – | – |
| Chef | 2 | 0% [0%, 66%] | – | – |
| Figma Make | 18 | 0% [0%, 18%] | – | – |
| Plotly Studio | 14 | 0% [0%, 22%] | – | – |
| Replit | 9 | 0% [0%, 30%] | – | – |
| Spawn | 327 | 0% [0%, 1%] | – | – |
| Websim | 316 | 0% [0%, 1%] | – | – |
| Meku | 295 | 1% [0%, 2%] | -11.0 pp [-12.5, -8.8] | <0.001 |
| DeepSite | 300 | 1% [0%, 3%] | -10.6 pp [-12.2, -8.3] | <0.001 |
| Base44 | 173 | 1% [0%, 4%] | -9.8 pp [-11.4, -6.6] | <0.001 |
| Google AI Studio | 250 | 2% [1%, 4%] | -9.7 pp [-11.4, -6.9] | <0.001 |
| v0 | 195 | 3% [1%, 6%] | -8.4 pp [-10.4, -4.9] | <0.001 |
| Bolt | 242 | 7% [4%, 10%] | -4.1 pp [-6.9, -0.0] | 0.112 |
| Macaly | 43 | 12% [5%, 24%] | – | – |
| Floot | 16 | 12% [3%, 36%] | – | – |
| IDE agents | 69 | 14% [8%, 25%] | +4.4 pp [-2.2, +14.6] | 0.227 |
| Lovable | 249 | 22% [17%, 28%] | +13.3 pp [+8.4, +18.9] | <0.001 |
| Manus | 298 | 48% [42%, 53%] | +42.9 pp [+37.2, +48.6] | <0.001 |
| Anything | 11 | 91% [62%, 98%] | – | – |
| Rosebud | 240 | 100% [98%, 100%] | – | – |

### Loads Google Fonts from Google (IP sent to Google)

![Loads Google Fonts from Google (IP sent to Google)](fig/google_fonts.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Chef | 2 | 0% [0%, 66%] | – | – |
| Spawn | 327 | 0% [0%, 1%] | – | – |
| Websim | 316 | 0% [0%, 1%] | – | – |
| Figma Make | 18 | 6% [1%, 26%] | – | – |
| v0 | 195 | 15% [11%, 21%] | -46.5 pp [-51.3, -40.4] | <0.001 |
| Bolt | 242 | 29% [23%, 35%] | -32.9 pp [-38.6, -26.5] | <0.001 |
| IDE agents | 69 | 30% [21%, 42%] | -28.4 pp [-38.2, -16.6] | <0.001 |
| Floot | 16 | 31% [14%, 56%] | – | – |
| Base44 | 173 | 45% [38%, 53%] | -13.9 pp [-21.4, -6.2] | 0.002 |
| AnyCoder | 261 | 49% [43%, 55%] | -9.6 pp [-16.0, -3.2] | 0.010 |
| Lovable | 249 | 51% [45%, 58%] | -7.4 pp [-13.9, -0.9] | 0.059 |
| Macaly | 43 | 56% [41%, 70%] | – | – |
| DeepSite | 300 | 57% [52%, 63%] | -0.7 pp [-6.8, +5.1] | 0.851 |
| Replit | 9 | 67% [35%, 88%] | – | – |
| Rosebud | 240 | 71% [65%, 76%] | – | – |
| Manus | 298 | 75% [70%, 79%] | +19.3 pp [+13.7, +24.4] | <0.001 |
| Google AI Studio | 250 | 89% [84%, 92%] | +34.5 pp [+29.5, +38.5] | <0.001 |
| Anything | 11 | 91% [62%, 98%] | – | – |
| Meku | 295 | 95% [92%, 97%] | +42.3 pp [+38.5, +45.2] | <0.001 |
| Berrry | 4 | 100% [51%, 100%] | – | – |
| Plotly Studio | 14 | 100% [78%, 100%] | – | – |


## Security

### No Content-Security-Policy header

![No Content-Security-Policy header](fig/no_csp.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Floot | 16 | 0% [0%, 19%] | – | – |
| Rosebud | 240 | 0% [0%, 2%] | – | – |
| Websim | 316 | 0% [0%, 1%] | – | – |
| Chef | 2 | 50% [9%, 91%] | – | – |
| Base44 | 173 | 60% [53%, 67%] | -37.7 pp [-45.2, -30.7] | <0.001 |
| Spawn | 327 | 79% [74%, 83%] | – | – |
| Replit | 9 | 89% [56%, 98%] | – | – |
| Macaly | 43 | 91% [78%, 96%] | – | – |
| IDE agents | 69 | 91% [82%, 96%] | -3.8 pp [-12.9, +0.9] | 0.613 |
| Lovable | 249 | 94% [90%, 96%] | -1.2 pp [-4.9, +1.4] | 1.000 |
| v0 | 195 | 95% [91%, 97%] | -0.2 pp [-4.3, +2.4] | 1.000 |
| Bolt | 242 | 96% [93%, 98%] | +0.9 pp [-2.5, +3.1] | 1.000 |
| Google AI Studio | 250 | 98% [96%, 99%] | +3.8 pp [+1.2, +5.2] | 0.027 |
| Manus | 298 | 99% [98%, 100%] | +4.9 pp [+3.0, +6.1] | <0.001 |
| AnyCoder | 261 | 100% [99%, 100%] | +5.6 pp [+3.9, +6.7] | <0.001 |
| Anything | 11 | 100% [74%, 100%] | – | – |
| Berrry | 4 | 100% [51%, 100%] | – | – |
| DeepSite | 300 | 100% [99%, 100%] | +5.7 pp [+4.1, +6.8] | <0.001 |
| Figma Make | 18 | 100% [82%, 100%] | – | – |
| Meku | 295 | 100% [99%, 100%] | +5.7 pp [+4.1, +6.8] | <0.001 |
| Plotly Studio | 14 | 100% [78%, 100%] | – | – |

### No HSTS header

![No HSTS header](fig/no_hsts.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Google AI Studio | 250 | 0% [0%, 2%] | -16.5 pp [-18.1, -14.3] | <0.001 |
| AnyCoder | 261 | 0% [0%, 1%] | -16.6 pp [-18.2, -14.4] | <0.001 |
| Anything | 11 | 0% [0%, 26%] | – | – |
| Chef | 2 | 0% [0%, 66%] | – | – |
| DeepSite | 300 | 0% [0%, 1%] | -16.9 pp [-18.6, -14.9] | <0.001 |
| Figma Make | 18 | 0% [0%, 18%] | – | – |
| Floot | 16 | 0% [0%, 19%] | – | – |
| Macaly | 43 | 0% [0%, 8%] | – | – |
| Plotly Studio | 14 | 0% [0%, 22%] | – | – |
| Replit | 9 | 0% [0%, 30%] | – | – |
| Rosebud | 240 | 0% [0%, 2%] | – | – |
| Manus | 298 | 0% [0%, 2%] | -16.5 pp [-18.2, -14.3] | <0.001 |
| Base44 | 173 | 1% [0%, 3%] | -15.3 pp [-16.9, -12.3] | <0.001 |
| v0 | 195 | 1% [0%, 4%] | -14.9 pp [-16.7, -11.9] | <0.001 |
| Lovable | 249 | 5% [3%, 9%] | -10.6 pp [-13.3, -6.8] | <0.001 |
| Bolt | 242 | 5% [3%, 9%] | -10.4 pp [-13.2, -6.5] | <0.001 |
| IDE agents | 69 | 26% [17%, 38%] | +11.7 pp [+2.7, +23.2] | 0.014 |
| Spawn | 327 | 79% [74%, 83%] | – | – |
| Berrry | 4 | 100% [51%, 100%] | – | – |
| Meku | 295 | 100% [99%, 100%] | +97.6 pp [+96.2, +98.2] | <0.001 |
| Websim | 316 | 100% [99%, 100%] | – | – |


## Robustness

### JavaScript console error on load

![JavaScript console error on load](fig/console_error.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Berrry | 4 | 0% [0%, 49%] | – | – |
| Figma Make | 18 | 11% [3%, 33%] | – | – |
| AnyCoder | 261 | 12% [9%, 17%] | -35.5 pp [-39.6, -30.5] | <0.001 |
| Macaly | 43 | 14% [7%, 27%] | – | – |
| v0 | 195 | 25% [20%, 32%] | -20.4 pp [-26.3, -13.5] | <0.001 |
| Google AI Studio | 250 | 26% [21%, 31%] | -20.4 pp [-25.8, -14.2] | <0.001 |
| Bolt | 242 | 28% [22%, 34%] | -18.0 pp [-23.6, -11.6] | <0.001 |
| IDE agents | 69 | 33% [23%, 45%] | -10.8 pp [-21.0, +1.1] | 0.254 |
| Replit | 9 | 33% [12%, 65%] | – | – |
| DeepSite | 300 | 40% [35%, 46%] | -4.0 pp [-9.8, +2.1] | 0.425 |
| Lovable | 249 | 41% [35%, 47%] | -3.6 pp [-9.9, +2.9] | 0.425 |
| Chef | 2 | 50% [9%, 91%] | – | – |
| Base44 | 173 | 54% [46%, 61%] | +10.8 pp [+3.1, +18.3] | 0.027 |
| Floot | 16 | 56% [33%, 77%] | – | – |
| Manus | 298 | 59% [53%, 64%] | +17.5 pp [+11.5, +23.4] | <0.001 |
| Websim | 316 | 62% [57%, 68%] | – | – |
| Rosebud | 240 | 78% [72%, 82%] | – | – |
| Anything | 11 | 91% [62%, 98%] | – | – |
| Plotly Studio | 14 | 93% [69%, 99%] | – | – |
| Meku | 295 | 100% [99%, 100%] | +64.4 pp [+61.9, +66.4] | <0.001 |
| Spawn | 327 | 100% [99%, 100%] | – | – |

### Blank without JavaScript

![Blank without JavaScript](fig/jsoff_blank.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Berrry | 4 | 0% [0%, 49%] | – | – |
| Chef | 2 | 0% [0%, 66%] | – | – |
| Floot | 15 | 0% [0%, 20%] | – | – |
| Rosebud | 240 | 0% [0%, 2%] | – | – |
| Websim | 316 | 0% [0%, 1%] | – | – |
| AnyCoder | 219 | 0% [0%, 3%] | -48.2 pp [-50.4, -45.1] | <0.001 |
| DeepSite | 267 | 1% [0%, 3%] | -49.1 pp [-51.4, -46.1] | <0.001 |
| Macaly | 43 | 2% [0%, 12%] | – | – |
| Spawn | 325 | 3% [1%, 5%] | – | – |
| v0 | 182 | 10% [7%, 16%] | -36.4 pp [-40.6, -30.7] | <0.001 |
| Base44 | 153 | 22% [16%, 29%] | -23.2 pp [-29.4, -15.6] | <0.001 |
| Google AI Studio | 239 | 25% [20%, 31%] | -21.0 pp [-26.5, -14.7] | <0.001 |
| IDE agents | 58 | 33% [22%, 46%] | -11.3 pp [-22.2, +1.7] | 0.107 |
| Figma Make | 12 | 50% [25%, 75%] | – | – |
| Manus | 293 | 58% [52%, 64%] | +16.5 pp [+10.4, +22.5] | <0.001 |
| Replit | 9 | 67% [35%, 88%] | – | – |
| Lovable | 236 | 69% [63%, 75%] | +28.9 pp [+22.4, +34.8] | <0.001 |
| Bolt | 226 | 86% [81%, 90%] | +47.5 pp [+42.0, +51.9] | <0.001 |
| Meku | 287 | 98% [96%, 99%] | +62.5 pp [+59.2, +64.9] | <0.001 |
| Anything | 10 | 100% [72%, 100%] | – | – |
| Plotly Studio | 2 | 100% [34%, 100%] | – | – |

### Any failed request (4xx/5xx/network)

![Any failed request (4xx/5xx/network)](fig/failed_request.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Berrry | 4 | 0% [0%, 49%] | – | – |
| AnyCoder | 261 | 14% [10%, 19%] | -48.1 pp [-52.3, -42.9] | <0.001 |
| Google AI Studio | 250 | 35% [29%, 41%] | -24.7 pp [-30.7, -18.3] | <0.001 |
| Bolt | 242 | 38% [32%, 44%] | -21.5 pp [-27.7, -14.9] | <0.001 |
| DeepSite | 300 | 52% [46%, 58%] | -5.6 pp [-11.6, +0.4] | 0.282 |
| Replit | 9 | 56% [27%, 81%] | – | – |
| Lovable | 249 | 58% [52%, 64%] | +1.1 pp [-5.5, +7.4] | 1.000 |
| IDE agents | 69 | 58% [46%, 69%] | +1.1 pp [-10.8, +12.3] | 1.000 |
| Manus | 298 | 61% [56%, 67%] | +5.2 pp [-0.8, +11.0] | 0.282 |
| Base44 | 173 | 65% [58%, 72%] | +9.1 pp [+1.5, +16.1] | 0.103 |
| v0 | 195 | 92% [88%, 95%] | +38.7 pp [+33.6, +42.3] | <0.001 |
| Floot | 16 | 94% [72%, 99%] | – | – |
| Anything | 11 | 100% [74%, 100%] | – | – |
| Chef | 2 | 100% [34%, 100%] | – | – |
| Figma Make | 18 | 100% [82%, 100%] | – | – |
| Macaly | 43 | 100% [92%, 100%] | – | – |
| Meku | 295 | 100% [99%, 100%] | +49.4 pp [+46.9, +51.6] | <0.001 |
| Plotly Studio | 14 | 100% [78%, 100%] | – | – |
| Rosebud | 240 | 100% [98%, 100%] | – | – |
| Spawn | 327 | 100% [99%, 100%] | – | – |
| Websim | 316 | 100% [99%, 100%] | – | – |


## Language defaults

### No html lang attribute

![No html lang attribute](fig/lang_missing.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Google AI Studio | 250 | 0% [0%, 2%] | -1.2 pp [-1.8, +0.3] | 0.622 |
| Anything | 11 | 0% [0%, 26%] | – | – |
| Base44 | 173 | 0% [0%, 2%] | -1.2 pp [-1.8, +1.0] | 1.000 |
| Berrry | 4 | 0% [0%, 49%] | – | – |
| Chef | 2 | 0% [0%, 66%] | – | – |
| Figma Make | 18 | 0% [0%, 18%] | – | – |
| Macaly | 43 | 0% [0%, 8%] | – | – |
| Manus | 298 | 0% [0%, 1%] | -1.3 pp [-1.9, +0.1] | 0.534 |
| Meku | 295 | 0% [0%, 1%] | -1.3 pp [-1.9, +0.1] | 0.534 |
| Replit | 9 | 0% [0%, 30%] | – | – |
| Rosebud | 240 | 0% [0%, 2%] | – | – |
| Spawn | 327 | 0% [0%, 1%] | – | – |
| Websim | 316 | 0% [0%, 1%] | – | – |
| Lovable | 249 | 0% [0%, 2%] | -0.8 pp [-1.5, +1.1] | 1.000 |
| Bolt | 242 | 1% [0%, 3%] | -0.3 pp [-1.1, +1.8] | 1.000 |
| IDE agents | 69 | 1% [0%, 8%] | +0.3 pp [-1.0, +6.7] | 1.000 |
| v0 | 195 | 2% [1%, 4%] | +0.5 pp [-0.7, +3.4] | 1.000 |
| AnyCoder | 261 | 3% [1%, 5%] | +1.8 pp [+0.3, +4.5] | 0.185 |
| DeepSite | 300 | 4% [2%, 7%] | +3.3 pp [+1.6, +6.2] | <0.001 |
| Plotly Studio | 14 | 29% [12%, 55%] | – | – |
| Floot | 16 | 62% [39%, 82%] | – | – |

### html lang is English

![html lang is English](fig/lang_en.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Manus | 298 | 34% [29%, 40%] | -50.4 pp [-55.8, -44.6] | <0.001 |
| Floot | 16 | 38% [18%, 61%] | – | – |
| Macaly | 43 | 42% [28%, 57%] | – | – |
| Google AI Studio | 250 | 59% [53%, 65%] | -21.7 pp [-28.2, -15.6] | <0.001 |
| AnyCoder | 261 | 69% [63%, 74%] | -10.4 pp [-16.5, -4.8] | <0.001 |
| Plotly Studio | 14 | 71% [45%, 88%] | – | – |
| DeepSite | 300 | 72% [67%, 77%] | -6.8 pp [-12.3, -1.7] | 0.014 |
| IDE agents | 69 | 91% [82%, 96%] | +13.5 pp [+4.3, +18.5] | 0.014 |
| Lovable | 249 | 94% [90%, 96%] | +17.2 pp [+13.0, +20.3] | <0.001 |
| Bolt | 242 | 96% [93%, 98%] | +20.2 pp [+16.5, +22.7] | <0.001 |
| v0 | 195 | 96% [93%, 98%] | +19.9 pp [+15.8, +22.5] | <0.001 |
| Base44 | 173 | 98% [94%, 99%] | +21.0 pp [+17.1, +23.3] | <0.001 |
| Meku | 295 | 99% [97%, 100%] | +23.8 pp [+21.1, +25.8] | <0.001 |
| Anything | 11 | 100% [74%, 100%] | – | – |
| Berrry | 4 | 100% [51%, 100%] | – | – |
| Chef | 2 | 100% [34%, 100%] | – | – |
| Figma Make | 18 | 100% [82%, 100%] | – | – |
| Replit | 9 | 100% [70%, 100%] | – | – |
| Rosebud | 240 | 100% [98%, 100%] | – | – |
| Spawn | 327 | 100% [99%, 100%] | – | – |
| Websim | 316 | 100% [99%, 100%] | – | – |


## Global access

### Depends on services blocked in mainland China (exploratory)

![Depends on services blocked in mainland China (exploratory)](fig/cn_dependency.png)

| Group | n | Value [95% CI] | vs. rest | p (Holm) |
|---|---|---|---|---|
| Chef | 2 | 0% [0%, 66%] | – | – |
| Spawn | 327 | 0% [0%, 1%] | – | – |
| Figma Make | 18 | 11% [3%, 33%] | – | – |
| v0 | 195 | 19% [15%, 26%] | -47.7 pp [-53.0, -41.3] | <0.001 |
| Bolt | 242 | 35% [29%, 41%] | -31.8 pp [-37.9, -25.3] | <0.001 |
| IDE agents | 69 | 43% [32%, 55%] | -20.3 pp [-31.5, -8.4] | 0.002 |
| Floot | 16 | 44% [23%, 67%] | – | – |
| Base44 | 173 | 46% [38%, 53%] | -18.9 pp [-26.5, -11.2] | <0.001 |
| AnyCoder | 261 | 50% [44%, 56%] | -14.7 pp [-21.0, -8.3] | <0.001 |
| Macaly | 43 | 60% [46%, 74%] | – | – |
| Lovable | 249 | 63% [57%, 69%] | -0.2 pp [-6.7, +5.9] | 1.000 |
| Manus | 298 | 75% [70%, 80%] | +13.7 pp [+8.1, +18.8] | <0.001 |
| DeepSite | 300 | 75% [70%, 80%] | +13.9 pp [+8.3, +18.9] | <0.001 |
| Replit | 9 | 78% [45%, 94%] | – | – |
| Google AI Studio | 250 | 90% [86%, 93%] | +30.0 pp [+25.2, +33.8] | <0.001 |
| Anything | 11 | 91% [62%, 98%] | – | – |
| Meku | 295 | 95% [92%, 97%] | +36.3 pp [+32.5, +39.2] | <0.001 |
| Websim | 316 | 97% [95%, 98%] | – | – |
| Berrry | 4 | 100% [51%, 100%] | – | – |
| Plotly Studio | 14 | 100% [78%, 100%] | – | – |
| Rosebud | 240 | 100% [98%, 100%] | – | – |

## Method notes

- **Unit and sample:** the latest capture of each analysable app (INCLUSION.md) in the counted strata of `main-1` ∪ `main-1b`, plus `ide-agents-1`. Templates, controls, effort-ground-truth apps and unknown-builder apps are excluded.
- **Network metrics** use the desktop first visit only: empty cache, no interaction. Page weight includes the declared size of videos that were not downloaded.
- **CO2e** uses the Sustainable Web Design model v4 via CO2.js, with grey hosting and the global average grid intensity. It is a linear transform of page weight, so it is shown for interpretability, not as an independent finding.
- **Trackers:** DuckDuckGo Tracker Radar (extension-tds v6, pinned by sha256). A domain counts only if it has a tracking category (advertising, analytics, audience measurement, action pixels or session replay), and a request counts only if the list itself would block it: domains marked default-ignore, such as google.com, youtube.com and cloudflare.com, count only when a blocking URL rule matches (e.g. google.com/pagead/), so CDN and embed requests do not count. Google Fonts is reported separately. Requests to the app's own entity are not counted.
- **Consent banner:** the heuristic banner probe from capture. *Tracker but no consent banner* is a lower bound on consent problems.
- **Console errors and failed requests** include errors from scripts the platform injects. For example, every Meku app gets an HTTP 405 from a platform request, which is a platform default, not something the app's author did.
- **Blank without JavaScript:** under 50 visible characters with JavaScript off, among apps with at least 200 with JavaScript on.
- **China dependency (exploratory):** loads anything from Google, Meta, X/Twitter, YouTube or Hugging Face domains, which are widely documented as blocked in mainland China. This does not test the app's own hosting domain.
- **Statistics:** Wilson CIs for proportions; bootstrap CIs (2,000 resamples) for medians. Omnibus tests are chi-square and Kruskal–Wallis. Each group is compared with the pooled rest of the tested groups (Holm within metric). Exploratory all-pairs tables are in `results.json` (BH within metric).
