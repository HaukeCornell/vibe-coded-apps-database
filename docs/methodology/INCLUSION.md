# Inclusion criteria: vibe-coded web artifacts

Adopted 2026-12-10 (PI; decision D-032). These criteria apply to every source, sample and
analysis in the dataset. When a criterion is not checked automatically yet, the place where
it will be checked is given.

## Unit of analysis

The unit is a **deployed web artifact**: a website or web app at a public URL, identified by
its `app_id` (origin, or origin plus path on hosts that serve many apps by path; D-012).

## Inclusion criteria (all must hold)

**IC1. Vibe-coded.** The front end was generated mainly by an AI app builder from
natural-language instructions. There must be at least one piece of provenance evidence, and
the strongest one is recorded per app (`platform_basis`).

| Strength | Evidence |
|---|---|
| strong | hosted on the builder's own deploy domain (e.g. `*.lovable.app`, `*.manus.space`) |
| strong | listed in the builder's own gallery, community or template listing |
| strong | repository has the builder's default README text or its sync-bot commits |
| medium | hackathon whose rules require the builder, or a "built with" tag naming it |
| weak | a third-party showcase claims it was built with the builder |

Not IC1: code written with AI help in an IDE (Cursor, Copilot, Claude Code) with no builder
provenance; chat or artifact shares of general assistants (D-021).

**IC2. Human-facing front end.** The URL serves an HTML document that renders a visible
interface for a person using a browser: content, navigation or interactive controls. This
includes websites, landing pages, portfolios, web apps, tools, dashboards and browser games.
Excluded:

- back-end-only or fully automated services: APIs, webhooks, JSON/XML/plain-text endpoints,
  bots, cron jobs, agent or MCP servers, automation workflows;
- non-web outputs of AI agents: slide decks, documents, spreadsheets, images, audio, video
  and podcasts, even when they are hosted at a URL;
- agent task replays, chat transcripts, and editor or preview pages of a builder;
- native mobile builds, unless the same app is deployed on the web;
- repositories without a deployment.

**IC3. Public.** Anyone can reach the landing page without an account. Apps whose only
reachable page is a login screen stay in the frame with the outcome `login_wall`. They count
in the flow diagram and are excluded from value analyses beyond that screen (D-006: we never
log in).

**IC4. Made for a human requester.** The artifact was made because a person asked for it.
Platforms' own marketing pages are excluded. Templates the platform generated itself (e.g.
Rocket's ~19.7k) are kept only as a separate, uncounted reference stratum (D-017, D-024).

**IC5. Lawful and safe to analyse.** Suspected phishing, malware and sexual content
involving minors are quarantined and excluded (D-021). Adult content is flagged and
excluded from the main analyses.

## Comparison groups (not vibe-coded by IC1, collected for contrast)

- **Human-built controls:** GitHub repositories created before November 2022, with deployments (D-018).
- **Coding-agent builds:** apps built with coding agents in an IDE, such as Cursor, Claude Code, Codex or Kiro (D-035). They come from Vibe Jam, "vibe coding" Devpost events and AI-IDE hackathons, and form sample `ide-agents-1`. They must meet IC2–IC5, and only hosted apps are captured.

## Recorded, not excluded

- **Artifact type:** website/landing page, web app/tool, game, personal page, other. Games
  meet IC2, but they are compared within their type, because values such as accessibility
  or content defaults mean something different in a game.
- **Language, build effort, template origin, and platform evidence strength.**

## Where each criterion is applied

| Stage | What is checked | Status |
|---|---|---|
| Source admission | Before a source is used, we confirm that its listings are mostly IC1+IC2 deployed front ends (notes per source, `SOURCES.md`). Sources with mixed outputs are admitted only with a per-item output-type filter. | in place |
| Discovery | Deploy URL required; editor, chat and listing URLs excluded with a reason; platform basis recorded | in place |
| Capture | Non-HTML main document → `not_frontend` (IC2); `dead`, `login_wall`, `blocked` outcomes | in place from 2026-12-10 |
| Catalog | `inclusion` view: `analysable` vs. `empty_render` (page rendered nothing: ≤ 12 DOM nodes, < 5 visible words, no interactive elements, no images) vs. capture outcome | in place from 2026-12-10 |
| Phase 2 labelling | Artifact type; IC2 edge cases (e.g. a page that only documents an API); IC4; IC5 flags. LLM labels on screenshots and text, validated by stratified human coding | Phase 2 |

The flow diagram reports exclusions per criterion. Empty renders are vibe-coded front ends
that failed to render, which is itself a finding, so they are counted and reported, not
silently dropped.

## Source decisions under these criteria

| Source | IC1 basis | IC2 | Decision |
|---|---|---|---|
| Lovable, Bolt, v0, Base44, Replit, Meku, Macaly, Readdy, Floot, Anything, Figma Make, websim, Rocket showcases, Dyad/AI Studio (GitHub) | strong | websites and web apps | include |
| Devpost hackathons | medium (rules or tags) | mostly web apps; non-web entries excluded at discovery (`no_web_app_link`) | include |
| Manus (`*.manus.space`, directory) | strong (host or builder listing) | web pages built by the agent; personal pages are type "personal page" | include |
| Rosebud, Spawn | strong (builder listing) | browser games | include, type "game" |
| YouWare | mixed: some projects are user-uploaded HTML, not AI-built | live URLs redirect to a login/SSO page that robots.txt disallows, and only 24 items are listable within robots.txt | **excluded** (fails IC3; checked 2026-12-10 in a real browser) |
| Genspark | — | no public gallery of user-made sites; outputs are mostly slides, documents and media | **excluded** (no listing; IC2) |
| Hugging Face DeepSite, AnyCoder | strong (tag written by the builder) | HTML sites; AnyCoder apps that show only a stock Gradio/Streamlit interface are excluded (`stock_framework_ui`); adult clusters excluded (IC5) | include |
| vibeapps.dev, vibcod.dev directories | weak (directory claim) | websites and web apps | include, platform basis "claim" |
| Devpost builder-required hackathons (incl. Berrry "Single Shot", Plotly Vibe-a-Thon) | medium (rules) | web apps | include |
| Vibe Jam, "vibe coding" Devpost events, AI-IDE hackathons (Cursor, Claude Code, Kiro, Trae) | coding agents in an IDE, not a hosted builder | mostly web apps and games | comparison group (D-035) |
| itch.io "AI-assisted code" games | IDE-level AI help | games | not built (Cloudflare challenge, and same scope question) |
| Blink | strong | public pages lead only to owner-only previews (fails IC3) | excluded |
| Claude and ChatGPT shares | fails IC1 | | excluded (D-021) |
