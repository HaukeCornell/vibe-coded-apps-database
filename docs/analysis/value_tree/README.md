# The value tree: from values to measures

*Draft 3, 2026-12-17. The PI agreed on the values; measures are still open. Nothing here is fixed until the PI signs it off and it is pre-registered.*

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
| Seven values | Value Sensitive Design, Table 1 (Friedman, Kahn & Borning, draft of June 2003) | Universal usability, informed consent, privacy, ownership and property, autonomy, freedom from bias, environmental sustainability |
| One value from the Web itself | Berners-Lee (2010), *Long Live the Web*; also his 1989 proposal and the W3C Ethical Web Principles | Universality |
| One value from AI ethics | Jakesch et al. (FAccT 2022), drawing on Jobin et al. | Transparency |
| One value from design | van de Poel (2024) | Aesthetics |
| Checking measures | Jacobs & Wallach, *Measurement and Fairness*: construct validity | The verification step |

**Possible contribution.** Values hierarchies are normally used to design one system. Here one is used in reverse, to audit the defaults of many systems at scale, with each link stated and tested. A first web search found no earlier large-scale audit of this kind. It was not systematic, so the novelty claim is open.

## Rules

1. **One home per measure.** A measure serves one norm only, so nothing is counted twice. The script enforces this.
2. **Report norms, not one score per value.** Averaging "accessible" and "fast" into one usability score would hide the trade-offs that we want to show.
3. **Aesthetic norms have no good direction.** Clean and flashy are rival schools of taste. They are coloured differently and never summed.
4. **Choose measures for meaning, not for results.** The feasibility scan for new measures printed only overall rates, never rates per platform. Norms that do not separate platforms stay in.
5. **Mark what the host decides.** Speed and security headers mostly reflect hosting.

Rule 4 has a limit. The first measured norms were drafted after we had seen the first platform profiles. The untouched 70% of the data is what guards against tuning.

## What changed in draft 2

| Draft 1 | Draft 2 | Why |
|---|---|---|
| Cosmopolitanism | **Universality** | It is the Web's own founding value. Berners-Lee calls it "the primary design principle underlying the Web's usefulness and growth": people must be able to use the Web "no matter what computer they have, software they use or human language they speak and regardless of whether they have a wired or wireless Internet connection" |
| Speed under universal usability | Under **universality** | Same quotation: speed and basic devices decide who can get in at all |
| One "accessible" norm (overall scores) | Five norms: labelled, readable, easy to hit, clear structure, controls that work | More concrete. The overall Lighthouse and axe scores are dropped because they would count the same failures twice |
| Honesty | **Transparency** | Easier to observe. Jakesch et al. also left out "trust" because it overlapped with transparency and accountability |
| Tracking under privacy | **Informed consent**, its own value | Friedman lists it separately, and browser cookies are the paper's own case study. Transparency covers only the "informed" half; consent also needs a free choice |
| Ownership left out | **Ownership and property** | Friedman's list. It concerns the creator, not the visitor |

**Universality or universal usability?** Universality: can you get to it? Universal usability: can you use it once you are there? Berners-Lee includes disability under universality; we place it under usability, so that each measure has one home.

## How established each measure is (draft 3)

Every norm carries one of three labels, shown in both figures:

| Label | Meaning | Example |
|---|---|---|
| **established** | A published tool or standard, used as published | axe, Lighthouse, DuckDuckGo Tracker Radar, Mozilla's security-header set, colourfulness (Hasler & Süsstrunk) |
| **adapted** | An established definition applied by us, or our own rule checked against one | Lighthouse's compression rule applied to our network log; the China blocklist |
| **new** | Our own measure or an LLM judgement. Reported only after it agrees with human coding | Links that lead nowhere, flashy effects, UEEQ ratings by an LLM |

Counts: 9 established, 15 adapted, 14 new. Of the 16 norms measured now, 9 are established, 6 adapted and 1 new (flashy effects).

**Dark patterns use other people's detector.** The plan is the text classifier of Yada et al. (2022; [code](https://github.com/yamanalab/ec-darkpattern), Apache-2.0). It is trained on the shopping-site texts of Mathur et al. (2019) and reaches 0.975 accuracy within that data. Vibe-coded apps are not shops, so our coders check it on our own sample. Screenshot detectors (UIGuard, AidUI) are built mainly for mobile apps, and we did not find their code. Pattern wording is rare on home pages: urgency 1.0%, scarcity 0.2%.

**UEEQ ratings by an LLM** go into a separate norm, "Feels fair to use", labelled new. The two coders rate the same apps with the UEEQ items, and the LLM's ratings count only if they agree with the coders. The UEEQ was built for people who have used a product; an LLM reads only the page text. The questionnaire is the PI's own (Rhomberg & Sandhaus 2024), which the paper should state.

## Added in draft 3: established audits already in our data

| Measure | Apps | Norm |
|---|---|---|
| Zooming blocked (Lighthouse `meta-viewport`) | 6.3% | Text is readable |
| Something loaded without HTTPS (Lighthouse `is-on-https`) | 5.3% | Protects data from attack |
| Text files sent uncompressed | 24% | Wastes nothing it sends (now measured) |
| Images only in old formats, among apps with images | 57% | Wastes nothing it sends (now measured) |

**Measured, but left out on purpose:**

| Measure | Why |
|---|---|
| Asks for location or notifications on load; blocks pasting | 0.1–0.5% of apps: too rare |
| Language declared on the page | 1% missing: too rare. The useful test is whether it matches the text |
| Google Fonts | Already counted as a company in "Few third parties". It loads in China (PI's test, no VPN) |
| CO2 estimate | Computed from page weight, so it would count the same thing twice. Usable as a unit when reporting |
| Ad trackers, session recording | Already part of "Asks before it tracks" |
| Shadows, hover effects | On 87% and 67% of apps: too common to tell apps apart |
| Other UIM screenshot metrics (symmetry, white space, grid, colour harmony) | Candidates for "Well crafted" and "Clean and simple" once a person has checked them |

## Still open

- **Friedman's other five values.** Accountability is a norm under transparency; calmness is partly covered by "Respects people's attention". Human welfare, trust and identity are left out because a page alone does not show them.
- **Values that conflict.** A "Made with ..." badge serves transparency but takes space the creator may want to own. We count it under transparency only.
- **Ownership mixes two kinds of evidence.** Three norms come from the terms (one answer per platform), two from the apps. They need their own table beside the profile chart.
- **Takedown risk cannot be read from web addresses.** We found most apps through the builder's own domain, so 82% being hosted there reflects our sampling.

## First look at the platform terms

Public terms, read 2026-12-17. Not legal advice; a second reader should check them.

| Platform | Who owns the output | Can it be taken down? |
|---|---|---|
| [Lovable](https://lovable.dev/terms) (updated 2026-08-28) | The user ("you also own any AI Output") | Lovable "retains all ownership rights in the lovable.app domain and all subdomains" and may reclaim one "at any time and for any reason", generally with 7 days' notice |
| [Bolt / StackBlitz](https://stackblitz.com/terms-of-service) (updated 2026-12-02) | Assigned to the user. Unless users opt out, StackBlitz may train on eligible content and license datasets made from it; EEA, UK and Swiss accounts and organisation accounts are excluded | Access can end "for no reason, with or without prior notice"; usually 30 days to export if not for cause |
| [Base44](https://base44.com/terms-of-service) (updated 2026-06-22) | The user, as far as the law allows | "Immediately, without prior notice or liability, for any reason" |
| [Vercel](https://vercel.com/legal/terms) (hosts v0 apps) | v0's own terms not read yet | Free plan: may shut down deployments "without notice for any reason or no reason" |
| [Meku](https://meku.dev/terms) | Not found in the terms | "For any other reason at our discretion, with prior notice where feasible" |
| [Hugging Face](https://huggingface.co/terms-of-service) (hosts DeepSite and AnyCoder apps; effective 2022-09-15) | The user owns content they create | May end access "with or without cause", "with or without notice" |
| [Google Gemini API](https://ai.google.dev/gemini-api/terms) (effective 2026-03-23) | Google "won't claim ownership" | Not covered there; hosting terms not read yet |
| Manus | Page could not be read automatically | Not read yet |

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

**Added for draft 2** (`feasibility2.csv`; same apps and weighting; each rate is among apps that have such an element):

| Measure | Apps | Consequence |
|---|---|---|
| A button without a name; a link without a name | 30%; 17% | Good measures |
| A form field without a label; an image without a description | 11%; 0.8% | Missing image descriptions are rare |
| Some text with too little contrast | 61% | Common everywhere |
| Touch targets too small | 5.8% | Rare |
| At least one link to nowhere (`#` or empty) | 28% | Needs checking: a script may still handle the click |
| Loads something from a vibe-coding builder's servers | 31% | Must be tested: a badge is not a dependency |
| Tracks with no consent banner | 9.3% (of 9.7% that track) | Almost nobody asks first |
| Source maps; link to source code | 13%; 1.8% | Usable for "Lets people inspect how it works" |

One measure was corrected after the first profile run: "outside companies" first counted websites, so a company with several domains counted several times. Domains are now grouped by owner.

## Preview: profiles with every column under a value

![Profiles by value](value_profiles_by_value.png)

Exploration split only. It shows the format of the final figure, not final results. Scores with intervals: `scores.csv`.

## Next steps

1. **Agreed** with the PI: the ten values, informed consent as its own value, and "enough buttons" meaning easy to hit and working.
2. **Build or validate** the detectors marked with an open circle, starting with the dark-pattern classifier, links that lead nowhere, and "Says it is AI-made".
3. **Read the terms** of every platform with two readers, for the three ownership norms.
4. **Verify** each norm: do its measures agree with each other, stay distinct from other norms, and match human judgement? The two coder-days fit best on "clean", "flashy", dark patterns and invented content.
5. **Expert check** of the links: ask a few outside researchers to sort measures under norms and norms under values, and report their agreement.
6. **Pre-register** the tree, then run it once on the untouched 70%.

## References

Read in full text or in the relevant parts:
- van de Poel, I. (2024). Design for values. *Handbook of Technology Assessment*. [doi](https://doi.org/10.4337/9781035310685.00043)
- Aizenberg, E. & van den Hoven, J. (2020). Designing for human rights in AI. [arXiv](https://arxiv.org/abs/2005.04949)
- Flanagan, M., Howe, D. & Nissenbaum, H. (2005 draft). Values in design: theory and practice. [PDF](https://nissenbaum.tech.cornell.edu/papers/values_in_design.pdf)
- Friedman, B., Kahn, P. & Borning, A. (draft of June 2003). Value Sensitive Design: theory and methods, Table 1 and section 4.1. [PDF](https://research.cs.vt.edu/ns/cs5724papers/6.theoriesofuse.cwaandvsd.friedman.vsd.pdf)
- Berners-Lee, T. (2010). Long live the Web. *Scientific American*. [PDF](https://www.cs.virginia.edu/~robins/Long_Live_the_Web.pdf)
- Berners-Lee, T. (1989). Information management: a proposal. [W3C](https://www.w3.org/History/1989/proposal.html). Requires remote access across networks, different types of system, and no central control
- Berners-Lee, T. (1998). Principles of design. [W3C](https://www.w3.org/DesignIssues/Principles.html)
- Jakesch, M. et al. (2022). How different groups prioritize ethical values for responsible AI. FAccT. [arXiv](https://arxiv.org/abs/2205.07722)
- Jacobs, A. & Wallach, H. (2021). Measurement and fairness. [arXiv](https://arxiv.org/abs/1912.05511)
- W3C (2024). [Ethical Web Principles](https://www.w3.org/TR/ethical-web-principles/)
- Mathur, A., Mayer, J. & Kshirsagar, M. (2021). What makes a dark pattern... dark? [arXiv](https://arxiv.org/abs/2101.04843)
- Gray, C. et al. (2024). An ontology of dark patterns knowledge. [arXiv](https://arxiv.org/abs/2309.09640)
- Stanford Encyclopedia of Philosophy. [Cosmopolitanism](https://plato.stanford.edu/entries/cosmopolitanism/)
- GreatFire. [fonts.googleapis.com](https://en.greatfire.org/https/fonts.googleapis.com) (search summary only)

**Still to read before citing** (known so far from abstracts or other papers):
- Birhane, A. et al. (2022). [The values encoded in machine learning research](https://arxiv.org/abs/2106.15590). FAccT. Annotates 100 papers for values; the nearest model for our audit, but of texts
- Chen, Z. et al. (2026). [Deception at scale](https://arxiv.org/abs/2502.13499). CHI. 55.8% of 1,296 LLM-generated shop components had a deceptive design
- Krauß, V. et al. (2024). ["Create a fear of missing out"](https://arxiv.org/abs/2411.03108). All 20 websites made with ChatGPT had one
- Yada, Y. et al. (2022). [Dark patterns in e-commerce: a dataset and its baseline evaluations](https://arxiv.org/abs/2211.06543). IEEE BigData
- Rhomberg, D. & Sandhaus, H. (2024). [Towards quantifying ethical user experience](https://ceur-ws.org/Vol-3720/paper11.pdf). CHI workshop. The UEEQ; see [ueeq.org](https://ueeq.org/)
- Liesenfeld, A. & Dingemanse, M. (2024). [Open-washing and the EU AI Act](https://dl.acm.org/doi/10.1145/3630106.3659005). FAccT. For "Built from open parts"
- Shneiderman, B. (2000). [Universal usability](https://www.cs.umd.edu/users/ben/papers/Shneiderman2000Universal.pdf). *Communications of the ACM*
- van de Poel, I. (2013). [Translating values into design requirements](https://link.springer.com/doi/10.1007/978-94-007-7762-0_20)
- Flanagan, M. & Nissenbaum, H. (2014). *Values at Play in Digital Games*. MIT Press
- Lavie, T. & Tractinsky, N. (2004), and Moshagen, M. & Thielsch, M. (2010), on website aesthetics
- Hasler, D. & Süsstrunk, S. (2003), on colourfulness
- Friedman, B. & Nissenbaum, H. (1996), on bias in computer systems

Files: `value_tree.yaml` (the tree; edit this and both figures follow). Code: `pipeline/tools/value_tree.py`, `value_tree_audit.py`, `value_tree_feasibility.py`, `value_tree_feasibility2.py`.
