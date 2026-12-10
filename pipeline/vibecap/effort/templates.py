"""Similarity of an app to its platform's blank starter / gallery templates.

An app that is structurally and visually close to a platform starter or to a
published template is evidence of low build effort (or of a remix). Two
measures, both cheap and dependency-light (Pillow + numpy only):

* **DOM structure**: the element tag sequence of the rendered desktop DOM
  (document order, ``tag`` plus a coarse class signature is NOT used, to stay
  robust to Tailwind class churn), cut into k-shingles (k=4). We report the
  Jaccard similarity of shingle *sets* and the Hamming distance of 64-bit
  SimHashes of the shingle multiset (Charikar 2002; Manku et al. 2007 use
  SimHash for near-duplicate web pages).
* **Visual**: 64-bit perceptual hash (pHash: 32x32 greyscale, 2-D DCT-II,
  top-left 8x8 low-frequency block without DC, median threshold) of the
  above-the-fold desktop and mobile screenshots; Hamming distance 0-64.
  Distances <= ~10 usually mean "same layout, minor edits". pHash is unstable
  on near-uniform images (blank starters): there we also report the mean
  absolute difference of 16x16 grey thumbnails and a low-contrast flag, and the
  DOM measures carry the comparison.

Template captures are ordinary capture directories whose ``meta.json`` has
``"is_template": true`` (and ``platform``, optionally ``template_id``), e.g.
captures of each platform's blank starter and of gallery templates that apps
are remixed from. ``TemplateLibrary.from_captures_dir`` finds them.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

import numpy as np

from .features import _read_json, _read_text

TEMPLATES_VERSION = "tmpl-0.1"
SHINGLE_K = 4
_SKIP = {"script", "style", "noscript", "template", "link", "meta", "head", "title", "br", "wbr"}


# --------------------------------------------------------------------------
# DOM structure
# --------------------------------------------------------------------------

def tag_sequence(html: str, collapse_svg: bool = True) -> list[str]:
    """Element tags in document order under <body>; SVG internals collapsed to
    one 'svg' token (icon libraries would otherwise dominate)."""
    from selectolax.lexbor import LexborHTMLParser
    tree = LexborHTMLParser(html)
    root = tree.body or tree.root
    out: list[str] = []
    if root is None:
        return out
    stack = [root]
    while stack:
        node = stack.pop()
        tag = node.tag or ""
        if tag.startswith("-") or tag in _SKIP:
            continue
        out.append(tag)
        if collapse_svg and tag == "svg":
            continue
        kids = []
        c = node.child
        while c is not None:
            kids.append(c)
            c = c.next
        stack.extend(reversed(kids))
    return out


def shingles(seq: list[str], k: int = SHINGLE_K) -> list[int]:
    if len(seq) < k:
        seq = seq + ["<pad>"] * (k - len(seq)) if seq else []
    return [int.from_bytes(hashlib.blake2b(" ".join(seq[i:i + k]).encode(), digest_size=8).digest(), "big")
            for i in range(0, max(0, len(seq) - k + 1))]


def jaccard(a: Iterable[int], b: Iterable[int]) -> float | None:
    a, b = set(a), set(b)
    if not a and not b:
        return None
    return len(a & b) / len(a | b)


def simhash(features: Iterable[int], bits: int = 64) -> int:
    v = np.zeros(bits, dtype=np.int64)
    n = 0
    for h in features:
        n += 1
        for i in range(bits):
            v[i] += 1 if (h >> i) & 1 else -1
    if n == 0:
        return 0
    out = 0
    for i in range(bits):
        if v[i] > 0:
            out |= 1 << i
    return out


def hamming(a: int, b: int) -> int:
    return bin(a ^ b).count("1")


# --------------------------------------------------------------------------
# Perceptual hash
# --------------------------------------------------------------------------

def _dct_matrix(n: int) -> np.ndarray:
    k = np.arange(n)[:, None]
    i = np.arange(n)[None, :]
    m = np.cos(np.pi * (2 * i + 1) * k / (2 * n)) * np.sqrt(2.0 / n)
    m[0, :] = np.sqrt(1.0 / n)
    return m


_DCT32 = _dct_matrix(32)


def _load_grey(image_path, crop_top_px, size):
    from PIL import Image
    with Image.open(image_path) as im:
        im = im.convert("L")
        if crop_top_px and im.height > crop_top_px:
            im = im.crop((0, 0, im.width, crop_top_px))
        return np.asarray(im.resize((size, size), Image.Resampling.LANCZOS), dtype=np.float64)


def thumb(image_path: str | Path, crop_top_px: int | None = None, size: int = 16) -> np.ndarray | None:
    """size x size greyscale thumbnail (0-255). Used for a mean-absolute-difference
    distance that, unlike pHash, stays meaningful for near-uniform pages (a
    blank starter is mostly flat background, where DCT signs are noise)."""
    try:
        return _load_grey(image_path, crop_top_px, size)
    except Exception:
        return None


def phash(image_path: str | Path, crop_top_px: int | None = None) -> int | None:
    """64-bit DCT pHash. ``crop_top_px`` optionally crops to the top N px first
    (use for full-page shots so only the above-the-fold area is compared)."""
    try:
        from PIL import Image
        with Image.open(image_path) as im:
            im = im.convert("L")
            if crop_top_px and im.height > crop_top_px:
                im = im.crop((0, 0, im.width, crop_top_px))
            im = im.resize((32, 32), Image.Resampling.LANCZOS)
            a = np.asarray(im, dtype=np.float64)
    except Exception:
        return None
    d = _DCT32 @ a @ _DCT32.T
    low = d[:8, :8].flatten()
    med = np.median(low[1:])
    out = 0
    for i, v in enumerate(low):
        if v > med:
            out |= 1 << i
    return out


# --------------------------------------------------------------------------
# Signatures and library
# --------------------------------------------------------------------------

@dataclass
class Signature:
    capture_dir: str
    platform: str | None = None
    template_id: str | None = None
    shingle_set: frozenset = field(default_factory=frozenset)
    simhash: int | None = None
    n_tags: int = 0
    phash_desktop: int | None = None
    phash_mobile: int | None = None
    thumb_desktop: object = None        # np.ndarray 16x16
    thumb_mobile: object = None
    lowcontrast_desktop: bool | None = None
    title: str | None = None
    favicon_sha256: str | None = None


def signature(capture_dir: str | Path) -> Signature:
    cdir = Path(capture_dir)
    d = cdir / "derived"
    meta = _read_json(cdir / "meta.json") or {}
    sig = Signature(capture_dir=str(cdir), platform=meta.get("platform"),
                    template_id=meta.get("template_id") or meta.get("app_id"))
    html = _read_text(d / "dom_desktop.html.zst")
    if html:
        seq = tag_sequence(html)
        sh = shingles(seq)
        sig.shingle_set = frozenset(sh)
        sig.simhash = simhash(sh) if sh else None
        sig.n_tags = len(seq)
    for vp in ("desktop", "mobile"):
        p = d / f"shot_{vp}_viewport.png"
        src, crop = (p, None) if p.exists() else (d / f"shot_{vp}_full.webp", 900 if vp == "desktop" else 844)
        if src.exists():
            setattr(sig, f"phash_{vp}", phash(src, crop_top_px=crop))
            t = thumb(src, crop_top_px=crop)
            setattr(sig, f"thumb_{vp}", t)
            if vp == "desktop" and t is not None:
                sig.lowcontrast_desktop = bool(t.std() < 12)
    return sig


def compare(app: Signature, tmpl: Signature) -> dict:
    return {
        "dom_jaccard": jaccard(app.shingle_set, tmpl.shingle_set),
        "dom_simhash_dist": hamming(app.simhash, tmpl.simhash) if app.simhash is not None and tmpl.simhash is not None else None,
        "phash_desktop_dist": hamming(app.phash_desktop, tmpl.phash_desktop)
        if app.phash_desktop is not None and tmpl.phash_desktop is not None else None,
        "phash_mobile_dist": hamming(app.phash_mobile, tmpl.phash_mobile)
        if app.phash_mobile is not None and tmpl.phash_mobile is not None else None,
        "thumb_desktop_mad": float(np.abs(app.thumb_desktop - tmpl.thumb_desktop).mean() / 255)
        if app.thumb_desktop is not None and tmpl.thumb_desktop is not None else None,
        "tag_count_ratio": (app.n_tags / tmpl.n_tags) if tmpl.n_tags else None,
    }


class TemplateLibrary:
    def __init__(self, templates: Iterable[Signature] = ()):
        self.templates: list[Signature] = list(templates)

    @classmethod
    def from_dirs(cls, dirs: Iterable[str | Path]) -> "TemplateLibrary":
        return cls(signature(d) for d in dirs)

    @classmethod
    def from_captures_dir(cls, captures_dir: str | Path | None = None) -> "TemplateLibrary":
        """Scan for capture dirs whose meta.json has is_template=true."""
        if captures_dir is None:
            from .. import config
            captures_dir = config.CAPTURES_DIR
        dirs = []
        for m in Path(captures_dir).rglob("meta.json"):
            meta = _read_json(m) or {}
            if meta.get("is_template") and meta.get("status", "ok") in ("ok", "partial"):
                dirs.append(m.parent)
        return cls.from_dirs(dirs)

    def for_platform(self, platform: str | None) -> list[Signature]:
        return [t for t in self.templates if platform is None or t.platform == platform]

    def similarity(self, capture_dir: str | Path, platform: str | None = None,
                   any_platform: bool = False) -> dict:
        """Nearest-template similarity row for one capture.

        Restricts to templates of ``platform`` (from meta.json if not given)
        unless ``any_platform``. Returns maxima/minima over templates and the
        id of the nearest template (by DOM Jaccard, ties by pHash)."""
        app = signature(capture_dir)
        plat = platform or app.platform
        cands = [t for t in (self.templates if any_platform else self.for_platform(plat))
                 if Path(t.capture_dir).resolve() != Path(capture_dir).resolve()]
        row = {"templates_version": TEMPLATES_VERSION, "tmpl_platform": None if any_platform else plat,
               "tmpl_n_candidates": len(cands), "tmpl_nearest_id": None, "tmpl_dom_jaccard_max": None,
               "tmpl_dom_simhash_dist_min": None, "tmpl_phash_desktop_dist_min": None,
               "tmpl_phash_mobile_dist_min": None, "tmpl_thumb_desktop_mad_min": None,
               "tmpl_nearest_tag_count_ratio": None, "app_lowcontrast_desktop": app.lowcontrast_desktop}
        best_key = None
        for t in cands:
            c = compare(app, t)
            for key, agg, col in (("dom_jaccard", max, "tmpl_dom_jaccard_max"),
                                  ("dom_simhash_dist", min, "tmpl_dom_simhash_dist_min"),
                                  ("phash_desktop_dist", min, "tmpl_phash_desktop_dist_min"),
                                  ("phash_mobile_dist", min, "tmpl_phash_mobile_dist_min"),
                                  ("thumb_desktop_mad", min, "tmpl_thumb_desktop_mad_min")):
                if c[key] is not None:
                    row[col] = c[key] if row[col] is None else agg(row[col], c[key])
            k = (c["dom_jaccard"] or 0.0, -(c["phash_desktop_dist"] if c["phash_desktop_dist"] is not None else 64))
            if best_key is None or k > best_key:
                best_key = k
                row["tmpl_nearest_id"] = t.template_id
                row["tmpl_nearest_tag_count_ratio"] = c["tag_count_ratio"]
        return row


def learn_template_defaults(library: TemplateLibrary) -> dict:
    """Collect titles, meta descriptions and favicon hashes that templates ship,
    to extend features.DEFAULT_TITLES / DEFAULT_FAVICON_SHA256 (review by hand
    before adding: a gallery template's title is not necessarily a default)."""
    from .features import compute_features
    out: dict[str, dict[str, str]] = {"titles": {}, "favicon_sha256": {}}
    for t in library.templates:
        f = compute_features(t.capture_dir)
        if f.get("title"):
            out["titles"][f["title"].strip().lower()] = t.platform or "unknown"
        if f.get("favicon_sha256"):
            out["favicon_sha256"][f["favicon_sha256"]] = f"{t.platform}_template"
    return out


if __name__ == "__main__":  # quick manual check: python -m vibecap.effort.templates <tmpl_dir>... -- <app_dir>
    import sys
    args = sys.argv[1:]
    sep = args.index("--")
    lib = TemplateLibrary.from_dirs(args[:sep])
    for a in args[sep + 1:]:
        print(json.dumps(lib.similarity(a, any_platform=True)))
