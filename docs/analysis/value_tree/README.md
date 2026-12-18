# The value tree: from values to measures

*Draft 4, 2026-12-18. The PI agreed on the values; measures are still open. Nothing here is fixed until the PI signs it off and it is pre-registered.*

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

**Value groups (draft 5).** To keep the tree readable, values sit in five light groups, by whose interest they protect (direct and indirect stakeholders, as in value sensitive design; Friedman, Kahn & Borning 2003): *Access* (Universality, Universal usability, Freedom from bias), *Respect for the person* (Informed consent, Privacy, Autonomy), *Trust and responsibility* (Transparency; Safety and Accountability are being added), *Beyond the visitor* (Ownership and property for creators, Environmental sustainability for everyone else) and *Style* (Aesthetics). The groups only organise the figures: scores are never pooled within a group.

Counts (draft 7): 10 established, 19 adapted, 14 new; 43 norms under 12 values. Of the 21 norms measured now, 9 are established, 6 adapted and 6 new (flashy effects, says it is AI-made, controls work, runs without the platform, well crafted, distinctive). The new ones are marked † in the profile figure until coders have checked them.

**UEEQ ratings by an LLM** go into a separate norm, "Feels fair to use", labelled new. The two coders rate the same apps with the UEEQ items, and the LLM's ratings count only if they agree with the coders. The UEEQ was built for people who have used a product; an LLM reads only the page text. The questionnaire is the PI's own (Rhomberg & Sandhaus 2024), which the paper should state.

## Added in draft 7: sloppiness, craft, human validation, comparison samples

**Sloppiness and craft (Impeccable × Hayatt).** Impeccable 4.13.1 (engine 0.1.35) runs over the offline replay of each app at 1440x900 and fires design rules. Two counts come from it (D-050):
- **slop_rules**, the number of distinct stock "AI-generated" patterns on the page (purple or neon palettes, icon tiles above headings, eyebrow chips, kickers, nested cards, glow, buzzwords...), with categories after Hayatt's Slop-Detector. Gradient text is left out because it is already counted under "Expressive and flashy" (agreement 0.987). Explore, pooled: mean 2.03, median 2; 21% of apps show none.
- **craft_rules**, the number of distinct quality problems (line length, tiny text, unbalanced headings, overlapping text, overflow, cramped padding...), leaving out what axe or the console already measure. Mean 1.23; correlation with slop_rules 0.47.

Sloppiness measures "Distinctive" and craft measures "Well crafted", both under Aesthetics. Sloppiness is reported as a style, like the rest of Aesthetics: a stock pattern is not a defect. Both are new and not yet checked against what people see.

**Human validation.** A swipe labeler at `/label/` in the signed-in gallery (D-052): one question per card, yes / no / unsure, made for a phone on a bad connection. It buffers items and screenshots on the phone, keeps answers in an outbox when offline, and syncs later. Each item goes to 2 coders, and the detector's verdict is never shown. First tasks: `click_test` (100 clicks, 60 called dead and 40 called working by the detector, with screenshots before and after) and `slop_rules_v2` (60 items, a pattern fired or not, matched on page height). Only pooled agreement is reported.

**Human-made comparison samples** (D-053, `docs/analysis/comparison/PLAN.md`).
- (a) UIM's Tranco reference set (700 popular home pages): vibe-coded medians sit at Tranco's 8th–18th percentile on contour density, JPEG size and colourfulness. Capture settings differ, which probably overstates the gap.
- (b) Wayback copies of 2019–21 hobby sites on free hosts. In a 30-page pilot, 9 replays were complete enough for visual measures. Pages that lost images or fonts to Wayback's rate limit are replayed again, never coded, because the dropped pages held all the shadows and hover effects. The pilot supports no claim yet; the full run needs about 2,100–3,300 candidates for 1,000 usable pages.

## Added in draft 6: Safety and Accountability

Jakesch, Buçinca, Amershi & Olteanu (FAccT 2022) asked three US groups to rank responsible-AI values. The representative sample (n = 516 after checks) put **safety** first (76% chose it in their top five), and more than 60% chose performance, privacy and accountability. AI practitioners (n = 140) picked fairness, inclusiveness, dignity and solidarity more often and safety and performance less often (p. 8), and in concrete scenarios rated most values lower than the public, fairness included (Table 1, p. 11). Our tree covered privacy fully and fairness through Freedom from bias plus Universal usability, but safety and accountability only in scattered pieces. They are now values of their own, in the group *Trust and responsibility*. The contrast is useful for the paper: the platforms are built by practitioners, but their apps are commissioned by lay creators and used by the public, and our profiles show which values the platforms' defaults encode. No ranking or weighting of our values follows from the survey ("no normative 'ought' can be derived from a descriptive 'is'", p. 14).

**Safety, measured as security hygiene** (pilot: 300 random exploration apps, offline, pooled; 95% intervals):
- *Known-vulnerable libraries* (retire.js 5.7.0, repository of 2026-12-18): 3.3% [1.8, 6.0] of apps ship at least one library with a published vulnerability (DOMPurify, pdf.js, old React, jQuery, moment, Vue 2). This is a lower bound: retire.js knows 80 libraries and modern bundles hide most versions, which is also why Lighthouse dropped its version of this audit in 2023. Lauinger et al. (NDSS 2017) found 37% on the general web with the same method, before bundling was common.
- *Secrets in the browser:* 1.0% [0.3, 2.9] of apps carry a secret-type key in their own code (all three: a Gemini key next to Gemini calls); no Supabase service-role key, AWS, OpenAI or Stripe live secret was found. Public-by-design keys (Supabase anon keys in 13%, Firebase) are not counted. No key was printed, tested or stored; only pooled rates are ever reported. The archive itself holds these keys, so it stays under controlled access or the keys are redacted before any release.
- *Headers (Mozilla HTTP Observatory tests, entry page):* 96% send no Content-Security-Policy, 95% have no clickjacking protection, 70% no `nosniff`; of apps that load outside scripts, 97% load at least one without an integrity check. "Protects data from attack" moves from Privacy to Safety and will add these.
- Harm from content (health or money advice without caveats, scams) needs coders.

**Accountability: who answers for a harmful or wrong app?** A vibe-coded app passes through at least five hands: the model provider, the platform (which sets the defaults and often adds its badge), the host (often the same company), the creator (who prompts but may never read the code) and the visitor. Each disclaims the one before. Every platform's terms we could read make the creator responsible for the generated app and ship the output without warranty; six (Lovable, Bolt, v0, Base44, Hugging Face, and Google through its API terms) also make the creator indemnify the platform; Meku has neither clause (Manus could not be read). As hosts, the platforms are shielded under the EU Digital Services Act while they do not know of illegal content (Art. 6) and must offer an easy notice channel (Art. 16); most run one. This is Nissenbaum's (1996) "ownership without liability" turned around: the creator owns the output and carries the liability but often cannot check it; the platform shapes the output and carries neither. In Bovens's (2007) terms, accountability needs a forum that can reach an actor, and the visitor is a forum with no address. Across all 2,332 exploration apps (pooled): 0.9% carry a legal notice; 27% offer any working way to reach the operator; 0.5% offer a way to report a problem; 0.1% link to the platform's report page; and 46% of privacy links and 49% of terms links go nowhere. The responsibility gap that van de Poel et al. (2012) call the problem of many hands shows up in the app's own interface, where it can be measured. Caveat: an address on the page is not a real operator; generated sites invent brand addresses, so coders judge whether the named party is real. The terms reading needs a second reader (and a legal co-author for the Section 230 question: a platform that generates an app's content may count as a partial creator of it).

## Added in draft 4: three detectors built and checked

Rates are pooled over the 2,263 exploration apps from hosted builders, as for every new measure (rule 4).

**Says it was made with AI** (now measured; new). The rule looks for a visible badge or statement that names the AI builder in the home page's visible text: "Built with anycoder", "Made with DeepSite", "Built with ❤️ by Meku.dev", "Built with Bolt.new", and Lovable's "Edit with" badge. A bare "AI" counts only in explicit forms such as "this site was generated by AI". Other phrasings, such as "Every song created with AI Song Maker" or "Your shop, built by AI", described the product rather than how the site was made. Statements about what the app runs on ("powered by Gemini") and machine-only signals (a `generator` meta tag) are not counted. **21.9% of apps** say so. Check so far: we read every rare wording (all correct, except one "AI-generated with Claude" credit for an image) and 45 random non-matching mentions of a builder or an AI tool. That surfaced one missed form ("Built with 🔥 Bolt.new"), now fixed. The badge is usually the builder's default, so the norm is marked as decided by the host (*).

**Buttons and links do something** (click test; new). Each app's home page is replayed offline from its archived copy. Every request is answered from the archive or blocked, so no click reaches a live server and forms cannot send anything. Up to 12 visible controls per app are drawn at random and clicked one at a time. A click counts as working if any of these follow: the address changes; a tab or dialog opens; the page scrolls (except a bare `#` jumping to the top); a request is sent; the DOM changes; or more than 0.2% of the screen changes. DOM and screen changes count only outside the regions that were already moving before the click, and outside the control itself. External links, links to the page already shown, and controls covered by something else are not clicked. **Checking screenshots caught errors twice, all fixed before any per-platform look.** Version 1 missed canvas games, whose screen changes the DOM check could not see, and discarded changes to parent elements of anything already moving. Version 2 clicked beside controls that hover effects lift by 20–50 px, so it counted working anchors as dead, and it counted a bare `#` jumping to the top as working. Version 3 locates the control again just before the click, ignores the jump after a bare `#`, and reloads the page after any jump.

**Results (version 4, exploration split, pooled).** 2,331 apps; 2,111 had at least one testable control; 17,758 clicks. 24% of clicks did nothing; 53% of apps have at least one dead control; 8% of apps have only dead ones (median share per app 8%). Of the dead clicks, 46% are bare `#` placeholder links, 6% named anchors whose target is missing, and 48% buttons and other controls. Version 4 replays fully offline (shared replay module, D-049, D-050); it agrees with version 3 on 98.5% of apps (r = .998). 15 apps still fail to load because their start page is not in the archive. Controls covered by something (cookie banners, overlays, loading screens) were skipped. A rerun of 120 apps changed 5 of 1,013 verdicts, all small DOM changes that come and go between runs: the click test has a little run-to-run noise.

**Precision, from before/after screenshots** (30 dead and 20 working clicks, random): 25 of 30 dead verdicts were right. Three were controls that cannot fail where they are (an already selected tab, a `#top` link on a page already at the top), one was a filter whose data was blocked offline, and one was a game-mode card whose thin selection border was too small for the screen check. All 20 working verdicts were right (three were navigation to a page not in the archive, which counts as doing something). So roughly one dead verdict in six is not a broken control; this norm stays marked † until the coders' check.

**Does not pressure or trick people: the published detector does not transfer.** Yada et al. release code and data but no trained model, so we retrained their best model (RoBERTa-large) with their settings. In their 5-fold check, three folds trained at the first seed (accuracy 0.970–0.972). Two folds failed to train, a known instability of large models on small data (Mosbach et al. 2021); with a second seed they trained (0.964 and 0.958). Over the five folds, accuracy is 0.967 (they report 0.975) and AUC 0.995 (they report 0.995). The reproduction holds. The final model fits its training data at 0.996 and scores hand-written examples sensibly ("Only 3 left in stock!" 1.00; "Contact us" 0.001). On our apps it fails. It flags at least one sentence on 59% of apps, mostly prices, times, dates and non-English text ("$17.600/lb", "20 mins ago", "ETA 14 min"). It seems to have learned that short text with numbers looks like shop urgency. Among 50 sampled English sentences of five or more words scoring 0.9 or above, about 5 to 8 are dark patterns ("10 of 10 spots left this week"; "131+ verified reviews from satisfied customers"). One was "UPGRADE ANYTIME — NO LOCK-IN, NO DARK PATTERNS." The norm therefore stays with the coders, who judge against Gray et al. (2024). The classifier only shortlists sentences for them, and the shortlist misses an unknown share.

**Asks before it tracks** now counts cookies instead of a yes/no: all cookies set before any interaction, and third-party cookies separately (cookies set by a site other than the app's own). 11.6% of apps set at least one cookie without asking; 5.7% set a third-party cookie.

**Runs without the platform** (now measured; new). Did the app fetch data or stored files from the builder's own servers during the visit? Base44's data API and image storage count. Badges and analytics scripts do not (they count as third parties), and neither does the builder's CDN serving the app's own code (Meku). 20.2% of apps do; all of them are Base44 apps. Hosting on the builder's domain is not used, because it mostly reflects how we sampled. The platform-level side, whether code and data can be exported at all, is in the table further down.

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
| Shadows, hover effects | On 86% and 67% of apps: too common to tell the builders apart. They may still separate AI-made from human-made sites; that needs a human-made comparison sample (see Still open) |
| Other UIM screenshot metrics (symmetry, white space, grid, colour harmony) | Candidates for "Well crafted" and "Clean and simple" once a person has checked them |

## Still open

- **A human-made comparison sample.** Shadows (86%) and hover effects (67%) are on most AI-made apps, so they cannot compare builders, but they could be AI defaults if human-made sites use them less. Both samples are now set up (draft 7): UIM's Tranco set, and Wayback copies of 2019–21 hobby sites (pilot done; full run pending the PI's go).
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

## Can creators take the code out? (official docs, read 2026-12-17)

Owning an app means little if it cannot leave the platform. That is two questions: can the code leave, and does it still run once it has left? First reading by one reader, from each platform's own docs, pricing page or source code. A second reader must check it before we report it.

| Platform | Download as zip | Sync to GitHub | Does exported code still need the platform? | Data export |
|---|---|---|---|---|
| Lovable | Paid plans only | All plans | Only if it used Lovable Cloud; leaving means hosting your own Supabase ("a standalone PostgreSQL database is not sufficient") | Manual database dump |
| Bolt.new | Yes, plan not stated | Two-way, plan not stated | Not stated; the Bolt database can be "claimed" into Supabase | Rows can be exported |
| v0 | Not found | Free plan | No: databases are third-party accounts in the creator's name | With each provider |
| **Base44** | **Builder plan or higher** | **Builder plan or higher** | **Yes: "The exported code still relies on Base44 to run, so a ZIP is a copy of your code, not a way to move your app off Base44."** App users and secrets stay in Base44 | CSV per table |
| Manus | Yes ("the entire codebase … frontend and backend"), plan not stated | Two-way, plan not stated | Not stated; managed projects use Manus hosting, database, login and AI | Not found |
| Meku | Pricing page contradicts itself (listed under Free; FAQ says paid only) | All plans | Optional (the creator's own Supabase) | Not found |
| DeepSite | Zip endpoint in its source code; the app is a Hugging Face Space the creator can clone | Git through Hugging Face | No: static HTML | Nothing to export |
| AnyCoder | Git clone through Hugging Face | Git through Hugging Face | No | Nothing to export |
| Google AI Studio | Yes, not restricted on the free tier | Two-way, not restricted | No: a standard Cloud Run app; needs the creator's own Gemini key | Not found |

What keeps people on a platform:
- **Base44:** export is paid, and even exported code calls Base44 for data, logins and functions.
- **Lovable:** the zip is paid; GitHub sync is free.
- **Free-plan addresses:** Lovable, Bolt and AI Studio put free apps on their own subdomains; custom domains cost money.
- **Bolt:** free-plan sites are always public.
- **DeepSite and AnyCoder:** the opposite problem. The code is public and anyone can copy it unless the creator pays to hide it.

The archive confirms the Base44 lock-in at app level: 97% of Base44 apps fetched data or stored files from Base44's servers during our visit, and no other builder's apps did ("Runs without the platform"). Sources: docs.lovable.dev/integrations/github and /integrations/cloud; support.bolt.new (projects-files, git, bolt-cloud/database); v0.app/pricing and /docs/faqs; docs.base44.com (developer-tools, github, managing-your-app-data); manus.im/docs/website-builder (code-control, github-integration, build-locally); meku.dev/pricing; github.com/enzostvs/deepsite source code; huggingface.co/docs/hub/spaces-overview; aistudio.google.com/docs/aistudio-build-mode.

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
2. **Validate the new measures** with the coders in the swipe labeler: clicks (`click_test`) and stock patterns (`slop_rules_v2`) are ready; AI statements and dark-pattern candidates (against Gray et al. 2024) are next.
3. **Run the Wayback comparison sample in full** and decide whether to recapture the Tranco pages with our pipeline.
4. **Read the terms and export docs** of every platform with a second reader, for the three ownership norms.
5. **Verify** each norm: do its measures agree with each other, stay distinct from other norms, and match human judgement?
6. **Expert check** of the links: ask a few outside researchers to sort measures under norms and norms under values, and report their agreement.
7. **Pre-register** the tree, then run it once on the untouched 70%.

## Where each measure comes from

Tools as run, with versions. Cite the tool and the paper that defines the measure.

| Norm | Measure | Tool or source |
|---|---|---|
| Loads fast | Time to first byte; largest contentful paint | Google Lighthouse 13.7.0; Core Web Vitals definitions (web.dev) |
| Labelled; Readable; Structured | Button, link, field or image without a name; low contrast; heading order; main landmark | axe-core 4.14.1 (Deque), rules mapped to WCAG 2.2 (W3C 2023) |
| Readable; Easy to hit; Protected | Zoom blocked; touch targets; HTTPS | Lighthouse 13.7.0 audits `meta-viewport`, `target-size`, `is-on-https` |
| No waste | Uncompressed text; old image formats | Lighthouse's rules (`uses-text-compression`, `modern-image-formats`) applied to our network log |
| Protected | CSP and HSTS headers | Mozilla HTTP Observatory header set |
| Asks before tracking; Few third parties | Trackers; owners of domains | DuckDuckGo Tracker Radar; tracker and cookie measurement after Englehardt & Narayanan (2016) |
| Asks before tracking | Cookies set before any interaction (all; third-party) | Our browser log; method after Englehardt & Narayanan (2016) |
| Clean | JPEG size; contour density | UIM 3.2.0 metrics m2 and m4 (Colley 2026), from AIM (Oulasvirta et al. 2018); defined by Miniukovich & De Angeli (2014, 2015) |
| Colourful | Colourfulness | UIM 3.2.0 metric m15; Hasler & Süsstrunk (2003) |
| No dark patterns | Sentences the classifier flags | Yada et al. (2022), RoBERTa-large retrained with their code and data; data from Mathur et al. (2019); coders check against Gray et al. (2024) |
| Feels fair | UEEQ items rated by an LLM | UEEQ (Rhomberg & Sandhaus 2024; ueeq.org) |
| Controls work; Says it is AI-made; Independent; Flashy | Click test; badge or statement; builder backend; CSS effects | Our own (new), validated against human coding before use |

## References

- Jakesch, M., Buçinca, Z., Amershi, S. & Olteanu, A. (2022). How different groups prioritize ethical values for responsible AI. FAccT '22. https://doi.org/10.1145/3531146.3533097
- Bovens, M. (2007). Analysing and assessing accountability: a conceptual framework. European Law Journal 13(4), 447–468.
- Nissenbaum, H. (1996). Accountability in a computerized society. Science and Engineering Ethics 2(1), 25–42. https://doi.org/10.1007/BF02639315
- Cooper, A. F., Moss, E., Laufer, B. & Nissenbaum, H. (2022). Accountability in an algorithmic society. FAccT '22. https://arxiv.org/abs/2202.05338
- van de Poel, I., Nihlén Fahlquist, J., Doorn, N., Zwart, S. & Royakkers, L. (2012). The problem of many hands: climate change as an example. Science and Engineering Ethics 18, 49–67.
- Lauinger, T., Chaabane, A., Arshad, S., Robertson, W., Wilson, C. & Kirda, E. (2017). Thou shalt not depend on me: analysing the use of outdated JavaScript libraries on the web. NDSS. https://arxiv.org/abs/1811.00918
- Meli, M., McNiece, M. R. & Reaves, B. (2019). How bad can it git? Characterizing secret leakage in public GitHub repositories. NDSS.
- retire.js 5.7.0 and its vulnerability repository (2026-12-18). https://github.com/RetireJS/retire.js
- Mozilla HTTP Observatory, tests and scoring. https://developer.mozilla.org/en-US/observatory/docs/tests_and_scoring
- Regulation (EU) 2022/2065 (Digital Services Act), Arts. 6 and 16; German Digitale-Dienste-Gesetz §5.
- Bakaus, P. Impeccable, version 4.13.1 (engine 0.1.35), design-quality rules. https://github.com/pbakaus/impeccable
- Hayatt. Slop-Detector (categories only; the repository has no licence). https://github.com/hayattcodes/Slop-Detector

**Tools and the measures they implement** (cite these for the measures):
- Google. Lighthouse, version 13.7.0. https://github.com/GoogleChrome/lighthouse
- Deque Systems. axe-core, version 4.14.1. https://github.com/dequelabs/axe-core
- W3C (2023). Web Content Accessibility Guidelines (WCAG) 2.2. https://www.w3.org/TR/WCAG22/
- DuckDuckGo. Tracker Radar. https://github.com/duckduckgo/tracker-radar
- Colley, M. (2026). User Interface Metrics (UIM), version 3.2.0. Zenodo. https://doi.org/10.5281/zenodo.25124569
- Oulasvirta, A. et al. (2018). Aalto Interface Metrics (AIM): a service and codebase for computational GUI evaluation. UIST '18 Adjunct, 16–19. https://doi.org/10.1145/3266037.3266087
- Miniukovich, A. & De Angeli, A. (2015). Computation of interface aesthetics. CHI '15, 1163–1172. https://doi.org/10.1145/2702123.2702575 (defines UIM m2 and m4, with their 2014 NordiCHI and AVI papers)
- Hasler, D. & Süsstrunk, S. (2003). Measuring colorfulness in natural images. Human Vision and Electronic Imaging VIII, SPIE 5007, 87–95. https://doi.org/10.1117/12.477378 (UIM m15)
- Yada, Y., Feng, J., Matsumoto, T., Fukushima, N., Kido, F. & Yamana, H. (2022). Dark patterns in e-commerce: a dataset and its baseline evaluations. IEEE BigData. https://arxiv.org/abs/2211.06543; code and data https://github.com/yamanalab/ec-darkpattern (Apache-2.0)
- Mathur, A. et al. (2019). Dark patterns at scale: findings from a crawl of 11K shopping websites. CSCW. https://arxiv.org/abs/1907.07032
- Rhomberg, D. & Sandhaus, H. (2024). Towards quantifying ethical user experience. CHI 2024 workshop, CEUR Vol-3720, paper 11. https://ceur-ws.org/Vol-3720/paper11.pdf; questionnaire at https://ueeq.org/
- Englehardt, S. & Narayanan, A. (2016). Online tracking: a 1-million-site measurement and analysis. CCS. https://doi.org/10.1145/2976749.2978313
- Mosbach, M., Andriushchenko, M. & Klakow, D. (2021). On the stability of fine-tuning BERT. ICLR. https://arxiv.org/abs/2006.04884 (why two of our five reproduction folds failed)

Bibliographic details of the tool papers were taken from the tools' own documentation and arXiv; the papers marked below as read were read in full or in the relevant parts.

**Theory, read in full or in the relevant parts:**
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
- Liesenfeld, A. & Dingemanse, M. (2024). [Open-washing and the EU AI Act](https://dl.acm.org/doi/10.1145/3630106.3659005). FAccT. For "Built from open parts"
- Shneiderman, B. (2000). [Universal usability](https://www.cs.umd.edu/users/ben/papers/Shneiderman2000Universal.pdf). *Communications of the ACM*
- van de Poel, I. (2013). [Translating values into design requirements](https://link.springer.com/doi/10.1007/978-94-007-7762-0_20)
- Flanagan, M. & Nissenbaum, H. (2014). *Values at Play in Digital Games*. MIT Press
- Lavie, T. & Tractinsky, N. (2004), and Moshagen, M. & Thielsch, M. (2010), on website aesthetics
- Friedman, B. & Nissenbaum, H. (1996), on bias in computer systems

Files: `value_tree.yaml` (the tree; edit this and both figures follow). Code: `pipeline/tools/value_tree.py`, `value_tree_audit.py`, `value_tree_feasibility.py`, `value_tree_feasibility2.py`, `value_tree_detectors.py` (AI statement, cookies, builder backend), `dead_controls.py` and `dead_controls_check.py` (click test and its screenshots), `darkpattern_train.py` and `darkpattern_apply.py` (Yada et al. reproduction).
