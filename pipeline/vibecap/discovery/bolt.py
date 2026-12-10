"""Bolt (StackBlitz) gallery sources.

Module-level adapter: the Devpost gallery of "World's Largest Hackathon
presented by Bolt" (May 30 - Jun 30 2025; ~9.6k submitted projects; entries
had to be built primarily with Bolt.new).

Also in ADAPTERS:
  * gallery:madewithbolt -> third-party "Made with Bolt" directory (small, stale)

Dead/skipped (checked 2026-12-09):
  * bolt.new/gallery, /showcase, /community: 404.
  * bolt.new/~/explore exists (client-rendered) but robots.txt disallows /~ -> skipped.
  * bolt.new/templates redirects to login.
  * bolt.new/cms/sitemap.xml: marketing, glossary and 58 template articles, no app URLs.
  * builtwithbolt.com, boltshowcase.com: parked domains.
  * The old gallery's Supabase table (ksyayehmkytbjiphildq.supabase.co/rest/v1/gallery_projects)
    is a back-office table read with a frontend anon key (contains emails and
    rejected submissions): NOT used, per the ethics rules.
"""
from __future__ import annotations

import sys
from typing import Iterator

from .base import Discovery, DiscoveryContext
from .other_showcases_a import (CHECKED, Hackathon, SubAdapter, devpost_description, devpost_discover,
                                madewith_discover)

WLH = [Hackathon("worldslargesthackathon", "bolt", "World's Largest Hackathon presented by Bolt",
                 "May 30 - Jun 30, 2025", True)]

SOURCE = "gallery:devpost_bolt_wlh"
CHANNEL = "gallery"
DESCRIPTION = devpost_description(WLH, "Bolt.new") + (
    " Bolt's own gallery (bolt.new/gallery) is gone and its Explore page is robots-disallowed, so this "
    "hackathon gallery (~9,573 projects, 399 pages) is the largest public listing of Bolt-built apps. "
    "Entrants were required to build primarily with Bolt.new and show a 'Built with Bolt' badge.")


def discover(ctx: DiscoveryContext, limit: int | None = None) -> Iterator[Discovery]:
    yield from devpost_discover(ctx, WLH, limit)


MADEWITHBOLT = SubAdapter(
    "gallery:madewithbolt", "gallery",
    "Made with Bolt (https://madewithbolt.com), an independent self-submission directory of Bolt-built "
    "products on the same site software as madewithlovable.com. Enumerated via sitemap_projects.xml (29 "
    "projects on 2026-12-09; sitemap last updated 2025-07, i.e. stale). The live URL is the page's "
    f"'Visit website' link (mostly custom domains). robots.txt allows all. Checked {CHECKED}.",
    lambda ctx, limit: madewith_discover(ctx, "https://madewithbolt.com", "bolt", limit))

ADAPTERS = {
    SOURCE: sys.modules[__name__],
    MADEWITHBOLT.SOURCE: MADEWITHBOLT,
}
