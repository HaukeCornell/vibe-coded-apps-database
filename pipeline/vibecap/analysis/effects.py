"""Visual effects a page actually uses, from archived evidence (no recapture).

An effect counts when a CSS rule (inline <style> or a stylesheet in the WACZ) sets it AND the rule can apply
to the captured desktop DOM: its selector (pseudo-classes and pseudo-elements removed) matches an element.
Inline style attributes count too. Unused library CSS therefore does not count. Effects that exist only on
hover are kept apart. Script-driven motion is seen through library names in the archived JavaScript.
"""
from __future__ import annotations

import json
import re
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import lxml.html
import pandas as pd
import zstandard
from lxml.cssselect import CSSSelector

VERSION = "effects-2"
_RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_PSEUDO = re.compile(r"(?<!\\)::?(?:before|after|hover|link)(?![\w-])")       # still visible without interaction
_STATE = re.compile(r"(?<!\\):(?:focus|active|visited|target|checked|disabled|autofill)|(?<!\\)::?-?(?:webkit|moz|ms|placeholder|selection|backdrop)")
_CLS = re.compile(r"\.((?:\\.|[\w-])+)")
_PROPS = {
    "gradient": re.compile(r"(?:^|;)\s*background(?:-image)?\s*:[^;]*gradient\(", re.I),
    "gradient_text": re.compile(r"background-clip\s*:\s*text", re.I),
    "blur_glass": re.compile(r"(?:^|;)\s*(?:-webkit-)?backdrop-filter\s*:\s*(?!none)[^;]+", re.I),
    "animation": re.compile(r"(?:^|;)\s*(?:-webkit-)?animation(?:-name)?\s*:\s*(?!none|inherit|initial|unset)[^;]+", re.I),
    "shadow": re.compile(r"(?:^|;)\s*box-shadow\s*:\s*(?!none|inherit|0 0 #0000)[^;]+", re.I),
}
_LIBS = {"motion_lib": re.compile(rb"framer-motion|whileInView|whileHover|\bgsap\b|ScrollTrigger|data-aos|animejs|lottie"),
         "webgl": re.compile(rb"WebGLRenderer|react-three|particles\.js|tsparticles|vanta\.")}


def _dom(p: Path) -> str:
    with open(p, "rb") as f:
        return zstandard.ZstdDecompressor().stream_reader(f).read().decode("utf-8", "replace")


def one(arg) -> dict:
    cid, cdir = arg
    out = {"capture_id": cid, "effects_version": VERSION}
    try:
        from warcio.archiveiterator import ArchiveIterator
        d = Path(cdir)
        html = _dom(d / "derived" / "dom_desktop.html.zst")
        classes = {c for m in re.finditer(r'\bclass="([^"]*)"', html) for c in m.group(1).split()}
        css = re.findall(r"<style[^>]*>(.*?)</style>", html, re.S | re.I)
        libs = {k: bool(rx.search(html.encode())) for k, rx in _LIBS.items()}
        n_css = 0
        with zipfile.ZipFile(d / "capture.wacz") as z:
            for name in z.namelist():
                if not name.endswith((".warc.gz", ".warc")):
                    continue
                with z.open(name) as fh:
                    for rec in ArchiveIterator(fh):
                        if rec.rec_type != "response" or rec.http_headers is None:
                            continue
                        ct = (rec.http_headers.get_header("content-type") or "").lower()
                        if "css" in ct:
                            css.append(rec.content_stream().read().decode("utf-8", "replace")); n_css += 1
                        elif "javascript" in ct and not all(libs.values()):
                            b = rec.content_stream().read()
                            for k, rx in _LIBS.items():
                                libs[k] = libs[k] or bool(rx.search(b))
        tree = lxml.html.document_fromstring(html)
        memo: dict[str, bool] = {}

        def matches(q: str) -> bool:
            if q not in memo:
                cl = [re.sub(r"\\(.)", r"\1", c) for c in _CLS.findall(re.sub(r":not\([^)]*\)", "", q))]
                if _STATE.search(q) or not all(c in classes for c in cl):
                    memo[q] = False                                  # fast reject
                else:
                    try:
                        memo[q] = bool(CSSSelector(_PSEUDO.sub("", q) or "*", translator="html")(tree))
                    except Exception:  # noqa: BLE001  (selector syntax cssselect does not know)
                        memo[q] = False
            return memo[q]

        used = {k: False for k in _PROPS}
        hover = False
        for sheet in css:
            for sel, body in _RULE.findall(_COMMENT.sub("", sheet)):
                hits = [k for k, rx in _PROPS.items() if rx.search(body)]
                is_hover = ":hover" in sel
                if not hits and not (is_hover and "transform" in body):
                    continue
                for q in re.split(r"(?<!\\),(?![^(\[]*[)\]])", sel.split(";")[-1]):
                    q = q.strip()
                    if not q or q.endswith("%") or q in ("from", "to", "*") or q.startswith("@"):
                        continue
                    if not matches(q):
                        continue
                    if ":hover" in q:
                        hover = True
                    else:
                        for k in hits:
                            used[k] = True
        for st in re.findall(r'\bstyle="([^"]*)"', html):
            for k, rx in _PROPS.items():
                used[k] = used[k] or bool(rx.search(st))
        out.update({f"fx_{k}": v for k, v in used.items()})
        out.update({f"fx_{k}": v for k, v in libs.items()})
        out.update(fx_hover=hover, fx_canvas="<canvas" in html, n_css=n_css)
        pal = json.loads((d / "derived" / "styles.json").read_text())
        m = re.findall(r"[\d.]+", ((pal.get("elements") or {}).get("body") or {}).get("background-color") or "")
        p0 = (pal.get("palette_viewport_desktop") or [{}])[0].get("hex")
        if p0:
            r, g, b = (int(p0[i:i + 2], 16) for i in (1, 3, 5))
            out["dark_theme"] = (0.2126 * r + 0.7152 * g + 0.0722 * b) < 80
        out["body_bg"] = ",".join(m)
    except Exception as e:  # noqa: BLE001
        out["fx_error"] = f"{type(e).__name__}: {e}"[:160]
    return out


def build(caps: pd.DataFrame, path: Path, workers: int = 4, progress=print) -> pd.DataFrame:
    old = pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=["capture_id", "effects_version"])
    old = old[old["effects_version"] == VERSION]
    todo = caps[~caps["capture_id"].isin(old["capture_id"])]
    rows = []
    with ProcessPoolExecutor(workers) as ex:
        for i, r in enumerate(ex.map(one, list(todo[["capture_id", "capture_dir"]].itertuples(index=False, name=None)), chunksize=8), 1):
            rows.append(r)
            if i % 500 == 0:
                progress(f"  effects {i}/{len(todo)}")
    df = pd.concat([old, pd.DataFrame(rows)], ignore_index=True) if rows else old
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return df
