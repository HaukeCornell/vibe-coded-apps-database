# User Interface Metrics (UIM) and the vibe dataset: compatibility

*2026-12-14. Checked against UIM 3.2.0 (github.com/M-Colley/user-interface-metrics, commit 869edde, MIT licence; author Mark Colley).*

## What UIM is

UIM computes 42 metrics from GUI screenshots and live pages. It is the successor of Aalto Interface Metrics (AIM; Oulasvirta et al., UIST '18 Adjunct, doi:10.1145/3266037.3266087).

- **Image metrics** (m1–m31, m42), computed on the first viewport: visual complexity, colour perception, layout aesthetics, saliency and NIMA aesthetics.
- **DOM metrics** (m32–m41), computed on UIM's own DOM snapshot of a live page: WCAG 2.2 target size, text size, text contrast, reflow and readability, plus icons, use of colour, component consistency, alignment and abbreviations.
- **Reference sets and percentiles.** UIM reports every value with its percentile in a reference set: 700 desktop and 700 mobile home pages drawn from the Tranco top 100k (December 2026, captured from London), or the AIM ALEXA_500 set (2023).

## What it cites

Its `docs/references.bib` has these groups:

- **Visual complexity and aesthetics:**
  - Miniukovich & De Angeli, AVI '14 (visual complexity) and CHI '15 (computation of interface aesthetics);
  - Tuch et al. 2009 (visual complexity of websites);
  - Zheng et al. CHI '09 (low-level image statistics and aesthetic judgements);
  - Reber et al. 2004 (perceptual fluency);
  - Rosenholtz et al. 2007 and van den Berg et al. 2009 (clutter);
  - Spehar et al. 2003 (fractals);
  - Ngo et al. 2000/2001 (layout aesthetics).
- **Colour:**
  - Hasler & Süsstrunk 2003 (colourfulness);
  - Palmer & Schloss 2010 (colour preference);
  - Cohen-Or et al. 2006 (colour harmony);
  - Machado et al. 2009 (colour-vision deficiency simulation).
- **Saliency and models:**
  - Fosco et al. UIST '20 (UMSI) and CVPR '20 (multi-duration saliency);
  - NIMA (Talebi & Milanfar 2018; idealo weights);
  - UIED (Xie et al. FSE '20) for element detection.
- **Accessibility and legibility:**
  - Parhi et al. 2006 (target size);
  - Rello et al. CHI '16 (font size);
  - Legge et al. 1987 (contrast);
  - Flesch 1948 (readability).
- **Icons and consistency:**
  - McDougall et al. 1999; Forsythe et al. 2003; Watson 2012; Byrne 1993 (icons);
  - Nielsen 1994; Tullis 1983; Ehrenreich 1985 (consistency and abbreviations).

**Not in its references, but used in our plan (PHASE2_PLAN 3a):**
- Reinecke et al. CHI '13, "Predicting users' first impressions of website aesthetics". Its colourfulness and complexity measures were validated against human ratings.
- Reinecke & Gajos CHI '14, "Quantifying visual preferences around the world". Preferences for complexity and colourfulness differ by country and demographic group. This is directly relevant to our aesthetic-injustice and global framing: a single "good" aesthetic default favours some audiences over others.

Both papers fit beside UIM's m4/m7/m8 (complexity) and m15 (colourfulness). We should cite them together.

## Compatibility with what we captured

| Item | Our capture | UIM expects | Compatible? |
|---|---|---|---|
| Desktop screenshot | `shot_desktop_viewport.png`, 1440 × 900, DPR 1 | 1280 × 800; any larger screenshot is scaled to cover it and cropped | **Yes.** Same 16:10 aspect, so UIM scales by 0.889 with no crop. Tested: `uim evaluate` runs on our files unchanged. One caveat: pages laid out at 1440 px can hit different responsive breakpoints than at 1280 px, so percentiles against the Tranco set are approximate (see below). |
| Mobile screenshot | `shot_mobile_viewport.png`, 390 × 844 | 390 × 844 | **Yes, exact.** Our mobile user agent is iOS Safari-like; UIM's is Android Chrome. |
| Motion | No reduced-motion setting, animations running. Screenshot taken after load, network idle (up to 15 s) and 4 s settle | `prefers-reduced-motion: reduce`, CSS animations stopped, load + network idle (up to 10 s) + 1.5 s | **Mostly.** Entrance animations have finished by our screenshot. Continuous animations (moving gradients, particles) are caught mid-motion, which adds noise to complexity metrics. |
| Overlays | Cookie banners captured as rendered | Same | Yes |
| DOM metrics (m32–m41) | We stored HTML (`dom_*.html.zst`), computed styles (`styles.json`), text boxes (`text_desktop.json`) and axe results, but **not** UIM's snapshot format | UIM's own `DOM_SNAPSHOT_JS` run on a rendered page | **Not directly.** We can run UIM's snapshot script against our WACZ archives replayed offline (no new visits to the live sites), or on a live recapture of a subsample. |
| Wrapped platforms (Rosebud, Spawn, Websim) | The app is in a cross-origin iframe; our DOM and network metrics describe the wrapper | — | **Image metrics help here.** Screenshots render the iframe, so UIM's image metrics describe what the visitor sees, including the app (inside the platform's frame). |

## Overlap with our metrics

| UIM | Ours | Use |
|---|---|---|
| m36 text contrast (DOM), m31 (image) | axe `color-contrast` | Cross-check of an important accessibility finding (H6) by an independent method |
| m32 target size (WCAG 2.5.8) | Lighthouse `target-size` audit (in the stored reports, not yet extracted) | Adds a mobile-usability measure we don't report yet |
| m33 text size, m34 reflow | not measured | New: legibility defaults |
| m37 icons (icon-only controls without a name or tooltip) | axe `button-name`, `link-name` | Cross-check of H2 and an explanation of it (icon libraries) |
| m38 use of colour | axe `link-in-text-block` | Cross-check |
| m23 colour-blindness simulation | — | New |
| m1–m8, m26–m29 complexity, symmetry, fractal dimension; m15 colourfulness; m20 harmony; m10 colour preference | Planned in 3a ("visual complexity", "colour") | **Replace our planned home-grown versions with UIM.** They are already validated, cited and versioned. |
| m18 / m42 NIMA | Planned "taste" predictor (optional) | Use only as a labelled descriptive feature. NIMA was trained on photographs (AVA), as UIM's own notes say. |
| m39 component consistency, m40 alignment | Planned "template defaults" | Useful descriptors of design-system defaults (number of button sizes, alignment near-misses); UIM states their thresholds are unvalidated |

## A reference point for the "human baseline"

We dropped a matched human-built comparison group (D-038), because building one properly is hard. UIM's Tranco reference sets are not a matched baseline: they are popular commercial home pages, not hobby apps. But they give every visual metric a ready-made reference point: "the median Lovable app is at the 80th percentile of visual complexity of popular websites". We can report this as context, with that caveat, without adding a comparison group to the tests.

## Plan

1. **After the regional pass** (it shares the CPU, and its timings would be skewed), run `uim batch` on the desktop and mobile viewport screenshots of all analysable apps.
   - Image metrics only, CPU, UIM 3.2.0 pinned.
   - Segmentation and the deep-learning metrics run as a second step, because they are slower.
   - Results go to `<CATALOG>/metrics_uim/`, with UIM's environment record.
2. Recapture about 200 apps at UIM's exact settings (1280 × 800, reduced motion, animations off) and compare them with the metrics from our 1440 × 900 screenshots. That quantifies the viewport and motion differences before we report any Tranco percentiles.
3. Run DOM metrics m32–m41 by replaying the WACZ archives offline with UIM's snapshot script.
4. Report the UIM metrics as descriptive platform defaults in RQ4. They are exploratory: none is in the pre-registered confirmatory family.
5. Cite UIM by version (Zenodo DOI), AIM (Oulasvirta et al. 2018), and each metric's source paper, as UIM asks.

**Licences:** m9, m18 and m30 use weights licensed for non-commercial use only. Academic research use is fine; note it in the paper.
