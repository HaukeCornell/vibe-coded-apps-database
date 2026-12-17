# The value tree: from values to measures

*Draft 1, 2026-12-17, for discussion. Nothing here is fixed until the PI signs it off and it is pre-registered.*

![Value tree](value_tree.png)

Every number we report about a platform has to trace back to a value. The tree has three levels:

1. **Value:** why it matters. Example: *Privacy*.
2. **Norm:** what an app should do or be for the sake of that value. Example: *Does not track before asking*.
3. **Measures:** what we observe on the page. Example: *a tracker loads before any interaction*.

## Where this comes from

| Step | Source | What we take from it |
|---|---|---|
| Levels | van de Poel's values hierarchy: values, norms, design requirements | The three levels. He uses it to design things. We audit finished things, so the lowest level is a measure instead of a requirement |
| Links | His "for the sake of" relation | Each norm records how it serves its value: as a means, by contributing, by enabling, or by removing an obstacle |
| Direction | Van de Poel: a hierarchy can be built top-down or bottom-up | Top-down from value lists; bottom-up by asking of each metric "for the sake of what?" |
| Why defaults carry values | Flanagan, Howe & Nissenbaum: *collateral* values are absent from a system's functional definition and arise from the detailed alternatives designers choose between | The subject of the paper: in vibe coding, the platform makes many of those choices |
| Process | Their three activities: discovery, translation (which includes operationalisation), verification | The order of work below |
| Candidate values | Value Sensitive Design list (Friedman, Kahn & Borning); W3C Ethical Web Principles (2024); our group's literature review (Tjokro 2025) | Seven of the eight values |
| Checking measures | Jacobs & Wallach, *Measurement and Fairness*: construct validity | The verification step |

**Possible contribution.** Values hierarchies are normally used to design one system. Here one is used in reverse, to audit the defaults of many systems at scale, with each link stated and tested. We have not yet searched systematically for earlier work that does this, so the novelty claim is open.

## Rules

1. **One home per measure.** A measure serves one norm only, so nothing is counted twice. The script enforces this.
2. **Report norms, not one score per value.** Averaging "accessible" and "fast" into one usability score would hide the trade-offs that we want to show.
3. **Aesthetic norms have no good direction.** Clean and flashy are rival schools of taste. They are coloured differently and never summed.
4. **Choose measures for meaning, not for results.** The feasibility scan for new measures printed only overall rates, never rates per platform. Norms that do not separate platforms stay in.
5. **Mark what the host decides.** Speed and security headers mostly reflect hosting.

Rule 4 has a limit. The eleven measured norms were drafted after we had seen the first platform profiles. The untouched 70% of the data is what guards against tuning.

## Choices to debate

| Choice | Proposal | Alternative |
|---|---|---|
| "China-safe" | **Cosmopolitanism**, norm "Reachable from every country". W3C: "People in one location should be able to view web pages from anywhere that is connected to the web" | *Internationalism* suggests relations between states. *Universal access* overlaps with universal usability |
| Performance | A norm under universal usability, because speed matters for the sake of people with slow connections | Its own value, "Efficiency" |
| Page weight | Environmental sustainability | Universal usability (data costs money). JavaScript size sits there instead, because it burdens weak devices |
| Robustness | Split into "Runs without errors" and "Works on basic devices and browsers" | Its own value |
| Security | A norm under privacy; it enables privacy rather than being part of it | Its own value |
| Honesty | One value for claims, responsibility and AI disclosure | Separate *Trust* and *Accountability*, as in the VSD list |
| Aesthetics as a value | Yes. It is van de Poel's own example | Keep it apart as "style" |

**Left out for now:** calmness (a state of mind; we only see the page), playfulness and legibility (need user studies), ownership and lock-in (not visible on the page; a strong candidate for a platform-terms analysis).

## What the checks changed

Three of the first-version measures did not measure what their label said. The profiles of 2026-12-17 are corrected accordingly.

| First version | Problem | Now |
|---|---|---|
| Failed requests and console errors ("Robustness") | Counted analytics beacons, aborted calls, third-party failures and videos our own crawler blocked. Meku's 100% was mostly a Cloudflare analytics beacon | Only failures of the app's own server and uncaught script errors. These no longer separate platforms |
| Services blocked in China | Mostly Google Fonts, which GreatFire lists as not blocked (tested 2026-11-18); other sources report unreliable access | Google Fonts left out. Google AI Studio falls from 90% to 18% of apps, Meku from 95% to 0%. DeepSite is highest at 49%, mostly through Hugging Face |
| "Robustness" as one score | Working without JavaScript is unrelated to the error measures (rank correlations -0.05 and -0.14) | Two norms |

Per-platform rates: `audit.csv`.

## What can be measured

Overall rates in 2,263 exploration apps from hosted builders, each builder weighted equally. The text patterns are rough and not validated.

| Measure | Apps | Consequence |
|---|---|---|
| Gender field on the home page | 2 apps | Gender options in forms **cannot** be studied from home pages |
| First/last name split; country field | 7; 8 apps | The same |
| Cookie banner | 37 apps (1.7%) | Too few to study banner design. The finding is tracking *without* a banner |
| Urgency; scarcity wording | 1.0%; 0.2% | Classic shop-style dark patterns are rare on home pages; human coding should confirm this |
| User-count claims; testimonials; stock names | 5.5%; 6.0%; 6.3% | Enough for "Makes no invented claims"; a person must judge whether a claim is invented |
| Link to a privacy policy; terms | 22%; 19% | Good measure for "Says who is responsible" |
| Says it was built with AI or a builder | 12.5% | Good measure, but the builder often adds the badge |
| Dollar prices; other currencies | 17%; 5% | Usable for "Treats no single country as the default" |

Full list: `feasibility.csv`.

## Preview: profiles with every column under a value

![Profiles by value](value_profiles_by_value.png)

Exploration split only. It shows the format of the final figure, not final results. Scores with intervals: `scores.csv`.

## Next steps

1. **Agree** on values, norms and their names.
2. **Build** the eight detectors marked with an open circle.
3. **Verify** each norm: do its measures agree with each other, stay distinct from other norms, and match human judgement? The two coder-days fit best on "clean", "flashy", dark patterns and invented claims.
4. **Expert check** of the links: ask a few outside researchers to sort measures under norms and norms under values, and report their agreement.
5. **Pre-register** the tree, then run it once on the untouched 70%.

## References

Read in full text or in the relevant parts:
- van de Poel, I. (2024). Design for values. *Handbook of Technology Assessment*. [doi](https://doi.org/10.4337/9781035310685.00043)
- Aizenberg, E. & van den Hoven, J. (2020). Designing for human rights in AI. [arXiv](https://arxiv.org/abs/2005.04949)
- Flanagan, M., Howe, D. & Nissenbaum, H. (2005 draft). Values in design: theory and practice. [PDF](https://nissenbaum.tech.cornell.edu/papers/values_in_design.pdf)
- Friedman, B., Kahn, P. & Borning, A. Value Sensitive Design and information systems, Table 1. [PDF](https://vsd.ccs.neu.edu/introduction/resources.files/Value_Sensitive_Design.pdf)
- Jacobs, A. & Wallach, H. (2021). Measurement and fairness. [arXiv](https://arxiv.org/abs/1912.05511)
- W3C (2024). [Ethical Web Principles](https://www.w3.org/TR/ethical-web-principles/)
- Mathur, A., Mayer, J. & Kshirsagar, M. (2021). What makes a dark pattern... dark? [arXiv](https://arxiv.org/abs/2101.04843)
- Gray, C. et al. (2024). An ontology of dark patterns knowledge. [arXiv](https://arxiv.org/abs/2309.09640)
- Stanford Encyclopedia of Philosophy. [Cosmopolitanism](https://plato.stanford.edu/entries/cosmopolitanism/)
- GreatFire. [fonts.googleapis.com](https://en.greatfire.org/https/fonts.googleapis.com) (search summary only)

**Still to read before citing** (known so far from abstracts or other papers):
- van de Poel, I. (2013). [Translating values into design requirements](https://link.springer.com/doi/10.1007/978-94-007-7762-0_20)
- Flanagan, M. & Nissenbaum, H. (2014). *Values at Play in Digital Games*. MIT Press
- Lavie, T. & Tractinsky, N. (2004), and Moshagen, M. & Thielsch, M. (2010), on website aesthetics
- Hasler, D. & Süsstrunk, S. (2003), on colourfulness
- Friedman, B. & Nissenbaum, H. (1996), on bias in computer systems

Files: `value_tree.yaml` (the tree; edit this and both figures follow). Code: `pipeline/tools/value_tree.py`, `value_tree_audit.py`, `value_tree_feasibility.py`.
