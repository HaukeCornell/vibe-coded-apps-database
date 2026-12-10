"""Replit gallery source.

Replit currently has NO public app gallery (checked 2026-12-09):
  * replit.com/gallery redirects to the homepage; /showcase and /templates are 404.
  * replit.com/community (community-hub.replit.app) lists member profiles,
    events and ambassador programs, not apps; the profile sitemaps
    (community/sitemap-profiles-*.xml) are people, so not used.
  * Replit sitemaps (/sitemaps/main.xml, marketing-sitemap, build/, discover/)
    are marketing, language and use-case pages.

The only public listing of Replit-built apps found is Replit-sponsored
hackathon galleries on Devpost, used here. Small (~200 projects), and
entries are not required to be built on Replit.
"""
from __future__ import annotations

from typing import Iterator

from .base import Discovery, DiscoveryContext
from .other_showcases_a import Hackathon, devpost_description, devpost_discover

REPLIT_HACKATHONS = [
    Hackathon("origin-weekend-fall-2026", "replit", "Origin Weekend Fall 2026 (x Replit)", "Sep 24 - 28, 2026", False),
    Hackathon("mtc-buildathon", "replit", "MTC x Replit x Manara West Buildathon", "Nov 06 - 07, 2026", False),
    Hackathon("replit-ug-hackathon", "replit", "REPLIT UG Hackathon", "Oct 24 - 25, 2026", False),
]

SOURCE = "gallery:devpost_replit"
CHANNEL = "gallery"
DESCRIPTION = devpost_description(REPLIT_HACKATHONS, "Replit") + (
    " Replit itself has no public app gallery any more (replit.com/gallery redirects home), so these "
    "sponsor-hackathon galleries are the only gallery-type listing of Replit apps found. Platform attribution "
    "relies on *.replit.app hosts or a 'replit' Built-with tag.")


def discover(ctx: DiscoveryContext, limit: int | None = None) -> Iterator[Discovery]:
    yield from devpost_discover(ctx, REPLIT_HACKATHONS, limit)


import sys as _sys  # noqa: E402

ADAPTERS = {SOURCE: _sys.modules[__name__]}
