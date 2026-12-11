# Methods (living draft)

*This is the paper's methods section, kept next to the code. Every number in it
sits inside an HTML-comment marker pair (`<!-- n:name -->` … `<!-- /n -->`, written without the spaces) and is rewritten by
`vibecap report methods` from the state database. Do not type numbers by hand;
change the prose around them. The per-source detail is in
[SOURCES.md](SOURCES.md), the rationale for each choice in
[DECISIONS.md](DECISIONS.md) (cited as D-xxx), and the full generated tables in
[generated/methods_numbers.md](generated/methods_numbers.md).
Numbers last generated: <!--n:generated_at-->2026-12-10T15:21:07+00:00<!--/n--> (pipeline commit <!--n:git_commit-->2cf20e3<!--/n-->,
configuration hash <!--n:config_hash-->add4d039290f<!--/n-->).*

---

## 1. Data sources and discovery

We use "vibe-coded app" to mean a web application generated mainly from
natural-language prompts on a hosted AI app builder (Lovable, Bolt, v0, Base44,
Replit, websim, Rocket, Meku, Figma Make, Readdy, Anything and similar) and
deployed at a public URL. No single list of such apps exists, so we combined
several *discovery channels*. Each channel has a different bias, and we keep
track of which channels found each app.

1. **Platform galleries and showcases.** These are public pages where a platform
   or its community lists published apps, such as launch boards, "made with"
   showcases, community pages and template galleries. We read only what the
   public listing shows. When a listing is served by an API, we use it only if
   the listing page itself calls that API anonymously; we never use back-office
   or administrative endpoints (D-009). Galleries over-represent popular and
   polished apps, so they form their own sampling stratum (D-016).
2. **Platform sitemaps.** Public `sitemap.xml` files that list chats, projects
   or templates (v0 chats, websim projects, platform template catalogues).
3. **GitHub repositories.** Several builders write a fixed default README into
   the repositories they export. We searched the GitHub repository search API
   for these default phrases, sliced by creation date, and kept repositories
   whose `homepage` field (or README) gives a deploy URL. These repositories
   also give us source code and commit history (Section 5).
4. **Legacy seed lists.** These are URLs collected by our lab in 2025 and early
   2026 (Bolt, Lovable, v0, Base44, Meku and Replit). We re-checked them for
   liveness and captured the ones that survived. Personal data in those files,
   including author e-mail addresses, was never used (D-008).
5. **Comparison groups.** These are human-built sites on the same generic hosts
   from before November 2022, plus a popularity-ranked sample. They are treated
   as controls (Section 3).

Each discovery adapter runs as a recorded *run*. A run stores its parameters,
the raw listing responses, every `robots.txt` it consulted, its counts, the git
commit and a configuration hash. All requests sent an identifying user agent
with a contact URL, obeyed `robots.txt`, and were spaced at least
<!--n:discovery_min_interval_s-->1.0<!--/n--> s apart per host (D-013).

Across <!--n:n_sources-->37<!--/n--> sources, discovery between
<!--n:discovery_first-->2026-12-09<!--/n--> and <!--n:discovery_last-->2026-12-10<!--/n-->
recorded <!--n:n_sightings-->250,879<!--/n--> sightings. Deduplication left
<!--n:n_unique_apps-->249,473<!--/n--> unique apps across
<!--n:n_platforms-->26<!--/n--> platform labels, of which
<!--n:n_multi_source-->1140<!--/n--> were found by more than one source. The
per-source counts are in Table S1 (`generated/methods_numbers.md` §1).

**App identity and platform attribution.** We normalised URLs (https, lower-case
host, no `www.`, no fragment, no tracking parameters). An app is identified by
its origin. On hosts that serve many apps under paths (e.g. `websim.com/@user/project`),
the path is kept as part of the identity (D-012). We attributed each app to a
platform by (i) the platform's deploy domain (e.g. `*.lovable.app`), (ii) the
discovery source, or (iii) an HTML or network fingerprint (generator meta tags,
platform badges and scripts) when the app is on a custom or generic domain. The
evidence type is stored per app.

## 2. Eligibility and exclusion

Inclusion criteria are in `INCLUSION.md` (D-032). In short, an app was included if:
- (IC1) there was evidence that an AI app builder generated it (builder deploy domain,
  builder listing, builder README or sync-bot commits, or a hackathon rule or tag);
- (IC2) its URL served an HTML front end for human visitors, not a back-end service or a
  non-web agent output;
- (IC3) it was public;
- (IC4) it was made for a human requester rather than being a platform's own marketing page
  (platform-generated templates form a separate reference stratum);
- (IC5) it was safe to analyse (no phishing or illegal content, D-021).

At discovery, an app also needed a deploy URL rather than only an editor or chat page.
Sightings that failed a criterion were still recorded, with a reason, so that every
exclusion can be counted. After capture, non-HTML endpoints (`not_frontend`) and pages that
rendered nothing (`empty_render`) were counted but not analysed.

<!--n:n_eligible-->237,854<!--/n--> apps were eligible
(<!--n:n_eligible_vibe-->237,658<!--/n--> vibe-coded, plus
<!--n:n_controls-->196<!--/n--> comparison apps).
<!--n:n_excluded_apps-->11,619<!--/n--> apps were excluded at the frame level, and
<!--n:n_excluded_sightings-->11,645<!--/n--> individual sightings were marked
ineligible. The reasons are listed in Table S2 (`generated/methods_numbers.md` §3).

## 3. Sampling

The pilot sample (*pilot-500*) was drawn on <!--n:pilot_500_drawn_at-->2026-12-09<!--/n-->
with seed <!--n:pilot_500_seed-->20261209<!--/n-->. The design is in
`pipeline/samples/pilot-500.yaml`, and its SHA-256 is stored with the sample.
Each eligible app was assigned to exactly one *family* in a fixed priority order:
templates, controls, effort ground truth, platforms. Within its family it was
assigned to a substratum: platform for the two counted families and source for
controls.

The 500 vibe-coded apps were split by quota (D-031):
- platforms 90%: every app found through galleries, sitemaps or the 2025 legacy
  data, stratified by platform with equal allocation and at most 60 apps per
  platform, so that each platform contributes about the same number of apps;
- effort ground truth 10%: apps found through GitHub, admitted only when their
  repository or chat gives build-effort ground truth (D-EFF-4), equal across
  platforms. GitHub apps without ground truth are excluded, which keeps
  repository-hosted apps (more often built by developers) from dominating the sample.

When a family had fewer eligible apps than its quota, the unfilled quota was
passed to the other families in proportion to their shares (D'Hondt method,
deterministic). Within each substratum, apps were ranked by
SHA-256(seed ‖ app_id) and the top *n_h* were taken. This is equivalent to
simple random sampling without replacement and does not depend on database
order. Every sampled app carries its stratum and a design weight *N_h / n_h*,
relative to the discovered frame (D-016). An app that matched a family but
failed its requirement (e.g. a GitHub app without effort ground truth) is excluded from
the sample frame rather than passed to a later family, so the weights refer to
the eligible frame minus these exclusions. Up to 60 platform-made templates
(equal across platforms, D-024) and about 50 comparison apps were drawn as
additional strata that do not count toward the 500; blank starter projects
were captured separately as the template-similarity baseline. Design weights
are not adjusted for capture failure; analyses either treat `dead` as an
outcome or re-weight by *N_h / r_h* (*r_h* = analysable apps in the stratum),
and we report the Kish design effect of the weights.

The realised sample has <!--n:pilot_500_n_counted-->500<!--/n--> vibe-coded apps:
- platforms (galleries, sitemaps, legacy) <!--n:pilot_500_platforms-->450<!--/n-->
- effort ground truth (GitHub) <!--n:pilot_500_effort_ground_truth-->50<!--/n-->

It also has <!--n:pilot_500_templates-->60<!--/n--> template apps and
<!--n:pilot_500_controls-->50<!--/n--> controls, for
<!--n:pilot_500_n-->610<!--/n--> apps in total. The composition by stratum is
in Table S3.

## 4. Capture protocol

Each app was captured with protocol <!--n:protocol_version-->pilot-0.1<!--/n--> in two
visits a few seconds apart (D-004):

1. **Archival visit.** Webrecorder browsertrix-crawler
   (<!--n:browsertrix_image-->webrecorder/browsertrix-crawler:1.15.5<!--/n-->, image pinned by digest) wrote a
   WACZ/WARC archive of the entry page plus up to
   <!--n:max_pages_per_app-->6<!--/n--> pages in total. The extra pages were
   same-origin pages with high priority: pricing, sign-up or forms, about and
   privacy. Each capture was limited to
   <!--n:size_limit_mb-->30<!--/n--> MB and <!--n:time_limit_s-->180<!--/n--> s.
   Video and audio were blocked by URL pattern, and every blocked request was
   logged (D-005).
2. **Instrumented visit.** Playwright (<!--n:chromium-->playwright-1.58 chromium 145<!--/n-->) loaded the
   live URL at desktop (<!--n:viewport_desktop-->1440x900<!--/n-->) and mobile
   (<!--n:viewport_mobile-->390x844<!--/n-->) viewports and waited
   <!--n:post_load_wait_s-->4<!--/n--> s for the page to settle. It then
   recorded:
   - the pre-JavaScript HTML and the rendered DOM, plus a second DOM snapshot
     <!--n:second_snapshot_delay_s-->15<!--/n--> s later;
   - a render with JavaScript disabled;
   - viewport and full-page screenshots;
   - the accessibility tree;
   - a full serialisation of every form control;
   - the network log, cookies and storage keys before any interaction (cookie
     values were not stored);
   - console errors;
   - cookie-banner geometry;
   - platform and technology-stack fingerprints.

The crawler sent a current Chrome user agent extended with a research contact
token. One reason is that some platform scripts behave differently for
automation user agents (D-013). We never submitted a form, logged in, or called
an application's backend (D-006).

Every capture was classified as `ok`, `partial`, `dead` (DNS failure, 404/410, or
a platform "not found" or "unpublished" page), `login_wall`, `blocked` (bot
challenge) or `error` (our failure). Evidence was kept for every status.
Captures ran between <!--n:capture_first-->2026-12-09<!--/n--> and
<!--n:capture_last-->2026-12-10<!--/n-->. Outcomes for the pilot were:

| Outcome | Apps |
|---|---|
| ok | <!--n:pilot_500_ok-->448<!--/n--> |
| partial | <!--n:pilot_500_partial-->n/a<!--/n--> |
| dead | <!--n:pilot_500_dead-->92<!--/n--> |
| login_wall | <!--n:pilot_500_login_wall-->42<!--/n--> |
| blocked | <!--n:pilot_500_blocked-->24<!--/n--> |
| error | <!--n:pilot_500_error-->4<!--/n--> |

## 5. Build-effort operationalisation

To separate one-shot or few-shot apps from heavily iterated ones, we measure
*build effort*: how much prompting and editing went into an app. It is measured
in two layers (D-EFF-1 to D-EFF-4).

**(i) Ground truth, where a source exposes it.**
- Public v0 chats: the number of human-typed prompts on the chat's active
  branch. Messages v0 sends on the user's behalf (auto-fix and "fix with v0"
  requests, the canned preview-crash fix text, agent timeout continuations,
  answered-question forms, hidden messages) are counted separately, not as
  prompts.
- Platform-synced GitHub repositories (Lovable, v0, Dyad): a prompt estimate
  from the platform sync identity's commits. Raw sync-bot commit counts
  overstate prompts 3–10× for Lovable (one edit produces several interim
  commits), so we use the number of distinct Lovable edit IDs
  (`X-Lovable-Edit-ID` commit trailer) where present, and otherwise the number
  of sync-bot commits after removing generic interim, sync, plan and
  visual-edit messages. Repositories whose history contains no platform-bot
  commit (exported or user-pushed code) and Figma Make and Rocket repositories
  (whose bot commits are generic sync batches) carry no ground truth. We also
  record commits by humans and the active span of the history, excluding
  template commits, whose dates are placeholders.
- websim: one-revision projects are recorded as one prompt; projects with more
  revisions have a revision count (prompts plus manual edits), not a prompt
  count.
- Gallery metadata: whether an app was remixed from a template.

The bot identities and commit grammar were checked on 10 public repositories
per platform (two creation windows, 2025 and 2026), and the v0 prompt count
against the rendered chat on 8 public chats (pipeline/notes/review_effort.md).
The ground-truth units differ by source (typed prompts on v0, agent edits on
Lovable, file-writing turns on Dyad), so calibration is stratified by source
and the bins are reported per source.

**(ii) Proxy features, computed from every capture:**
- number of routes and pages;
- JavaScript bytes and number of chunks;
- DOM size and depth;
- visible word count;
- number of sections, forms and interactive elements;
- use of a backend or authentication;
- platform defaults left unchanged (default title, favicon, meta description,
  placeholder text);
- whether the app is on a custom domain;
- similarity to the platform's blank template.

Feature, fingerprint and template-similarity code is versioned
(`effort-features-0.1`, `fp-0.1`, `tmpl-0.1`) and the version is stored on every
row. Several proxies encode platform identity (platform badges, platform
default titles and favicons, platform upload paths, the platform host), and
the ground truth comes mostly from Lovable and v0. To keep the proxy model
from learning "platform" instead of "effort", platform is entered as a
covariate, default-left-unchanged indicators are expressed relative to the
defaults checkable for that platform, size features are standardised within
platform, and performance is reported per platform and with
leave-one-platform-out validation. We calibrate the proxies against the
ground truth on the subset that has both, and we validate them on a
human-coded sample. The bins were fixed in our internal decision log before
any effort data were analysed (D-EFF-1): **one/few-shot** (≤ 3 prompts), **moderate** (4–20) and **complex**
(> 20). In the pilot, <!--n:pilot_500_analysed-->448<!--/n--> captured apps had
proxy features computed.

## 6. Measurement instruments

- **Accessibility:** axe-core <!--n:axe_version-->4.14.1<!--/n--> on the rendered
  page at both viewports, with all rules on and WCAG 2.2 A/AA tags recorded.
- **Lighthouse <!--n:lighthouse_version-->13.7.0<!--/n-->:** the accessibility,
  best-practices and SEO categories run for every app. Performance runs live,
  strictly one at a time, on a stratified subsample, with repeat runs used to
  estimate variance. We report lab LCP, CLS and TBT, but not INP (D-007).
- **Page weight and network:** request and byte totals by resource type and
  third-party share come from the network log. Skipped media is added back from
  the skipped-media log, so that totals stay comparable with HTTP Archive.
- **Privacy:** cookies (and storage) set before any interaction, third-party
  requests, and cookie-banner presence and accept/reject asymmetry.
- **Stack:** platform and stack fingerprints, including platform-injected
  analytics, which we treat as a finding rather than noise (D-023).

All tool versions are recorded on each capture (Table S4).

## 7. Ethics and data governance

- **Scope.** We collected only content that platforms present as public and
  that an anonymous browser can see. We obeyed `robots.txt` during discovery and
  crawled at low request rates.
- **No intrusion.** We did not log in, submit forms, probe APIs or databases,
  or use credentials exposed in front-end code (D-006, D-009).
- **Personal data.** No author contact data was stored. For effort ground
  truth we store public commit messages (with identity trailers and e-mail
  addresses removed) and the first prompt of public v0 chats (e-mail
  addresses masked, at most 4,000 characters); these texts can still contain
  names or project details and are kept in the internal tier only. Public author handles
  were stored only as salted hashes, and cookie values were never recorded.
  Pre-existing lab files that contained e-mail addresses were sealed and kept
  out of the pipeline (D-008).
- **Approvals.** Scaling beyond the pilot was made conditional on a Cornell IRB
  determination and on contact with the platforms (D-022).
- **Release.** Release is tiered: derived metrics are open, screenshots and HTML
  are available under a data-use agreement, and raw WARC files stay internal.
  A takedown channel is set up before release, and captures are scanned for
  secrets before any sharing. We never publish which apps are vulnerable (D-025).

## 8. Limitations

- **Unknown population.** The frame is the union of what our channels can see.
  Galleries favour popular and polished apps. GitHub favours users who export
  their code, and only a minority of fingerprinted repositories have a live
  deployment. Legacy lists favour apps that survived to be re-captured. The
  weights correct for unequal sampling *within the frame*, not for the frame's
  coverage of all vibe-coded apps.
- **Two visits.** The archival and instrumented visits are seconds apart.
  Dynamic content may differ between them, and live-only measures describe the
  second visit.
- **Single vantage point.** All captures came from one US-based network. Pages
  that vary by location, consent regime or bot detection may look different
  elsewhere.
- **Platform attribution.** Apps on custom domains depend on fingerprints and
  may be missed or misattributed.
- **Build-effort proxies.** These are calibrated on sources that expose ground
  truth (v0 chats and synced repositories), which may not represent apps that
  were never exported or shared. Synced repositories skew strongly toward
  heavy iteration (in our check, most Lovable repositories had hundreds to
  thousands of commits). Most public v0 chats expose no deployment, so their
  prompt counts cannot be joined to a capture and calibrate only the
  prompt-count distribution, not the proxies. websim contributes ground truth
  only for one-revision projects, i.e. only in the lowest bin.
- **What a prompt count misses.** Chat-mode prompts that make no code change
  leave no commit, v0 visual and code edits create versions without prompts,
  and repositories can be squashed or rewritten. Repository histories also
  keep growing. They are read at discovery time, before the capture (target
  ≤ 72 h, D-027), so the count can miss edits made between discovery and
  capture; a re-count with a cut-off at the capture time (`enrich(...,
  until=...)`) is used when the gap is large.
- **Liveness.** Apps disappear quickly, so the sample describes apps that were
  still alive at capture time.
