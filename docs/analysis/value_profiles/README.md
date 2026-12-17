# Value profiles of vibe-coding platforms (first version)

*2026-12-17. Exploration split only: 2,332 apps, 10 groups. The other 70% of the data has not been analysed. Exploratory: no hypothesis was fixed in advance.*

> **Superseded on 2026-12-17 by the [value tree](../value_tree/README.md).** Two columns here are wrong and should not be quoted:
> - **Robustness** counted analytics beacons, aborted calls and videos our own crawler blocked. With a strict definition, errors do not separate platforms.
> - **China-safe services** mostly counted Google Fonts, which GreatFire lists as not blocked in China. The statements below about Google AI Studio, Meku, Bolt and v0 on this measure do not hold.

![Value profiles](value_profiles.png)

## What each platform favours and neglects

Scores in brackets. 50 is typical; only clear differences are listed.

| Platform | More than typical | Less than typical |
|---|---|---|
| Google AI Studio | Speed (79), Accessibility (61), Robustness (60) | Avoids China-blocked services (34), Clean, calm look (39), Lightweight (42) |
| Lovable | – | Speed (26), Lightweight (32), Privacy (41), Robustness (45) |
| Bolt | Lightweight (66), Avoids China-blocked services (65), Colourful (60) | – |
| v0 | Speed (74), Avoids China-blocked services (73), Clean, calm look (63), Accessibility (58) | Colourful (32), Lightweight (42) |
| Base44 | Security headers (63), Avoids China-blocked services (59) | Speed (23), Lightweight (40) |
| Manus | – | Speed (11), Lightweight (39), Privacy (41), Avoids China-blocked services (42), Robustness (43) |
| Meku | – | Robustness (21), Security headers (24), Avoids China-blocked services (31), Speed (42) |
| DeepSite | Speed (74), Robustness (59), Lightweight (57), Colourful (57) | Accessibility (33), Avoids China-blocked services (42) |
| AnyCoder | Lightweight (82), Speed (78), Robustness (71), Avoids China-blocked services (56) | – |
| IDE agents | Accessibility (60), Avoids China-blocked services (59) | Colourful (37) |

## What stands out

- **Google AI Studio: accessible, robust, visually dense.** It also depends most on services blocked in China after Meku, mainly Google's own. Its speed is not Google's: 47 of the 50 timed apps run on Vercel.
- **v0: restrained.** The cleanest and least colourful look, above typical on accessibility, and the fewest China-blocked services. It is not flashy.
- **Lovable: heavy, with more tracking.** Its look is typical on all three style measures. On individual effects it uses CSS animation more than most.
- **Bolt: light and colourful.**
- **DeepSite: light, but the least accessible.**
- **Flashiness hardly separates platforms.** Every score is between 45 and 55. Gradients, glass blur and animation are common everywhere, which looks more like a shared style than a platform signature.

## Visual effects: share of apps using each

| Platform | Gradients | Gradient text | Glass blur | CSS animation | Motion library | 3D / canvas |
|---|---|---|---|---|---|---|
| Google AI Studio | 72% | 9% | 65% | 35% | 35% | 24% |
| Lovable | 74% | 37% | 67% | 66% | 29% | 9% |
| Bolt | 88% | 46% | 60% | 51% | 26% | 10% |
| v0 | 55% | 15% | 61% | 46% | 22% | 11% |
| Base44 | 78% | 24% | 64% | 40% | 66% | 19% |
| Manus | 84% | 4% | 55% | 38% | 9% | 7% |
| Meku | 71% | 15% | 44% | 20% | 61% | 1% |
| DeepSite | 67% | 19% | 34% | 34% | 5% | 28% |
| AnyCoder | 78% | 33% | 62% | 65% | 2% | 21% |
| IDE agents | 65% | 16% | 45% | 46% | 23% | 29% |

## How to read the score

The score is the chance that a random app from the platform has more of the value than a random app from another hosted builder. Ties count half and the other builders weigh equally. A value with several measures is their average. A difference is clear if it is at least 5 points from 50 and p < .05 after false-discovery correction.

| Value | Measures |
|---|---|
| Lightweight | page weight, requests, JavaScript size |
| Accessibility | Lighthouse accessibility score, axe rules violated, any serious violation |
| Privacy | tracker before interaction, third-party cookie |
| Robustness | console error, failed request, blank without JavaScript |
| China-safe services (avoids China-blocked services) | loads nothing from Google, Meta, X, YouTube or Hugging Face |
| Speed | time to first byte and largest contentful paint; 50 apps per platform, two loads from the US |
| Security headers | Content-Security-Policy, HSTS |
| Clean, calm look | contour density and JPEG size (UIM 3.2.0), adjusted for amount of visible text |
| Flashy effects | the six effects in the table above, counted only if the CSS matches an element on the page |
| Colourful | Hasler & Süsstrunk colourfulness (UIM 3.2.0) |

## Limits

- **Platform or people?** A score mixes the builder's defaults with what its users make and where they host it. Template apps and app-type labels are needed to separate these.
- **Speed follows the host.** On Vercel the median first byte is 122–124 ms for Google AI Studio, v0, Bolt, Lovable and IDE-agent apps alike (only 3–4 timed apps each for Lovable and Bolt).
- **Speed uses apps from both splits,** so a confirmatory speed test needs newly sampled apps.
- **"Clean" and "flashy" are our operational definitions.** They have not been checked against human judgement.
- **IDE agents is not a pure group.** Some of its apps are hosted on builder domains such as lovable.app. It is also the smallest group (69).
- Equal weight for each measure is a choice; other weights would move scores.

Files: `scores.csv` (all scores with intervals). Code: `pipeline/vibecap/analysis/profiles.py`, `effects.py`, `pipeline/tools/value_profiles*.py`.
