"""Safety pilot: can website safety be measured offline from the archived copies? (pooled rates only)

Everything is read from each app's capture.wacz. No request goes to any app, backend or other server;
no key found is ever tested, printed or stored (only its type and an 8-character SHA-256 prefix, to count distinct keys).

Per app, from every archived HTTP response of the visit:
  (a) JavaScript libraries with known vulnerabilities. Scripts are written to a scratch folder and scanned with retire.js
      (CLI, --path, local copy of the published jsrepository.json); retire's 'uri' extractors are also applied here to the
      script URLs (retire itself applies them only in the browser). Each detection is labelled first-party (same registrable
      domain as the app's final URL, ICANN suffixes, tldextract's bundled list) or third-party.
  (b) Subresource Integrity, as in Mozilla HTTP Observatory: <script src> tags in the entry page's archived HTML whose host is
      a different registrable domain, with or without an integrity attribute. Also the rendered DOM (scripts injected later).
  (c) Source maps: archived .map responses that parse as a source map (with / without sourcesContent), and first-party scripts
      that reference one (//# sourceMappingURL= or SourceMap header), inline data: maps counted apart.
  (d) Client-side secrets: well-known key formats in first-party JS/HTML/JSON bodies, counted by type.
      Supabase JWTs are decoded (payload only, no verification) to read the role claim: anon vs service_role.
  (e) Observatory-style header checks on the entry document (CSP, HSTS, X-Content-Type-Options, X-Frame-Options,
      Referrer-Policy) and mixed content (any archived subresource fetched over http:// from an https page).

Run from pipeline/:
  PYTHONPATH=. .venv/bin/python tools/safety_pilot.py --n 300 --seed 20261218 --workers 2 \
      --repo <scratch>/retire_repo/jsrepository.json --retire <scratch>/retire_tool/node_modules/.bin/retire --out <scratch>/safety_out
"""
import argparse
import base64
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import zipfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import pandas as pd
import tldextract

CATALOG = Path(os.environ.get("VIBECAP_CATALOG", "/Volumes/VibeArchive/vibe-dataset/catalog"))
_tld = tldextract.TLDExtract(suffix_list_urls=())

# ---- key formats (type -> regex). Public-by-design formats are kept apart from secret ones. ----
KEY_PATTERNS = {
    "aws_access_key_id": (re.compile(rb"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "secret"),
    "stripe_secret_live": (re.compile(rb"\b[sr]k_live_[0-9A-Za-z]{20,}\b"), "secret"),
    "stripe_secret_test": (re.compile(rb"\b[sr]k_test_[0-9A-Za-z]{20,}\b"), "secret_test"),
    "stripe_publishable_live": (re.compile(rb"\bpk_live_[0-9A-Za-z]{20,}\b"), "public"),
    "openai_key": (re.compile(rb"\bsk-(?:proj|svcacct|admin)-[A-Za-z0-9_\-]{20,}|\bsk-[A-Za-z0-9]{20}T3BlbkFJ[A-Za-z0-9]{20}\b"), "secret"),
    "anthropic_key": (re.compile(rb"\bsk-ant-(?:api|admin)\d\d-[A-Za-z0-9_\-]{20,}"), "secret"),
    "google_api_key_AIza": (re.compile(rb"\bAIza[0-9A-Za-z_\-]{35}\b"), "ambiguous"),
    "github_token": (re.compile(rb"\b(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]{36}\b|\bgithub_pat_[A-Za-z0-9_]{22,}"), "secret"),
    "slack_token": (re.compile(rb"\bxox[abprs]-[A-Za-z0-9\-]{10,}"), "secret"),
    "sendgrid_key": (re.compile(rb"\bSG\.[A-Za-z0-9_\-]{22}\.[A-Za-z0-9_\-]{43}\b"), "secret"),
    "supabase_secret_new": (re.compile(rb"\bsb_secret_[A-Za-z0-9_\-]{20,}"), "secret"),
    "supabase_publishable_new": (re.compile(rb"\bsb_publishable_[A-Za-z0-9_\-]{20,}"), "public"),
    "private_key_block": (re.compile(rb"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----"), "secret"),
}
JWT_RE = re.compile(rb"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}")
SMAP_RE = re.compile(rb"[#@]\s*sourceMappingURL\s*=\s*(\S+)")
VER = r"[0-9][0-9.a-z_\-]+"


def reg(host):
    if not host:
        return ""
    e = _tld(host)
    return getattr(e, "top_domain_under_public_suffix", None) or e.registered_domain or host


def hpref(b):
    return hashlib.sha256(b).hexdigest()[:8]


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"),) * 3
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0, c - h), min(1, c + h)


def is_js(url, ctype):
    p = urlsplit(url).path.lower()
    return "javascript" in ctype or "ecmascript" in ctype or p.endswith((".js", ".mjs", ".cjs"))


def decode_jwt_payload(tok):
    try:
        part = tok.split(b".")[1]
        part += b"=" * (-len(part) % 4)
        return json.loads(base64.urlsafe_b64decode(part))
    except Exception:
        return None


def redact(b):
    for rx, _ in KEY_PATTERNS.values():
        b = rx.sub(b"[REDACTED]", b)
    return JWT_RE.sub(b"[REDACTED-JWT]", b)


def scan_secrets(body, origin, found):
    for typ, (rx, kind) in KEY_PATTERNS.items():
        for m in rx.finditer(body):
            t2, k2 = typ, kind
            if typ == "google_api_key_AIza":  # context decides: Firebase/Maps keys are public by design, Gemini keys are not
                win = body[max(0, m.start() - 400):m.end() + 400].lower()
                if any(w in win for w in (b"generativelanguage", b"googlegenerativeai", b"googlegenai", b"gemini")):
                    t2, k2 = "google_key_gemini_context", "secret"
                elif b"authdomain" in win or b"firebase" in win:
                    t2, k2 = "google_key_firebase_context", "public"
                elif b"maps" in win:
                    t2, k2 = "google_key_maps_context", "public"
            found.add((t2, k2, origin, hpref(m.group(0))))
    for m in JWT_RE.finditer(body):
        pl = decode_jwt_payload(m.group(0))
        if not isinstance(pl, dict):
            continue
        role = str(pl.get("role", ""))
        iss = str(pl.get("iss", ""))
        if role in ("anon", "service_role") or "supabase" in iss:
            typ = f"supabase_jwt_{role or 'other'}"
            kind = "secret" if role == "service_role" else "public"
        else:
            typ, kind = "jwt_other", "unknown"
        found.add((typ, kind, origin, hpref(m.group(0))))


def analyse(args):
    cid, cdir, jsroot = args
    from selectolax.lexbor import LexborHTMLParser as HTMLParser
    from warcio.archiveiterator import ArchiveIterator
    out = {"capture_id": cid, "ok": False}
    try:
        meta = json.loads((Path(cdir) / "meta.json").read_text())
        url = meta.get("final_url") or meta.get("url")
        app_host = urlsplit(url).hostname or ""
        app_reg = reg(app_host)
        out["app_reg"] = app_reg
        resp = {}
        with zipfile.ZipFile(Path(cdir) / "capture.wacz") as z:
            for name in z.namelist():
                if not name.endswith((".warc.gz", ".warc")) or "screenshots" in name:
                    continue
                with z.open(name) as fh:
                    for rec in ArchiveIterator(fh):
                        if rec.rec_type != "response" or rec.http_headers is None:
                            continue
                        u = rec.rec_headers.get_header("WARC-Target-URI")
                        if not u or u in resp or not u.startswith("http"):
                            continue
                        try:
                            body = rec.content_stream().read()
                        except Exception:
                            continue
                        st = int(rec.http_headers.get_statuscode() or 0)
                        hd = {k.lower(): v for k, v in rec.http_headers.headers}
                        resp[u] = (st, hd, body)
        out["n_responses"] = len(resp)
        appdir = Path(jsroot) / cid
        appdir.mkdir(parents=True, exist_ok=True)
        js_index = {}
        secrets = set()
        uri_hits = []
        smap = {"map_archived": 0, "map_archived_with_sources": 0, "fp_js_ref_map": 0, "fp_js_ref_map_archived": 0,
                "fp_js_inline_map": 0}
        mixed = 0
        n_js = n_fp_js = 0
        for i, (u, (st, hd, body)) in enumerate(resp.items()):
            ctype = hd.get("content-type", "").lower()
            s = urlsplit(u)
            fp = reg(s.hostname) == app_reg
            origin = "first" if fp else "third"
            if s.scheme == "http" and urlsplit(url).scheme == "https" and u != meta.get("url"):
                if not (300 <= st < 400):
                    mixed += 1
            if st != 200 or not body:
                continue
            if s.path.endswith(".map"):
                try:
                    j = json.loads(body)
                    if isinstance(j, dict) and "mappings" in j:
                        smap["map_archived"] += 1
                        if any(j.get("sourcesContent") or []):
                            smap["map_archived_with_sources"] += 1
                except Exception:
                    pass
                continue
            if is_js(u, ctype):
                n_js += 1
                base = re.sub(r"[^A-Za-z0-9._@\-]", "_", Path(s.path).name or "index.js")[:120]
                if not base.endswith((".js", ".mjs", ".cjs")):
                    base += ".js"
                d = appdir / str(i)
                d.mkdir(exist_ok=True)
                (d / base).write_bytes(body)
                js_index[str(d / base)] = (u, origin)
                uri_hits.append(u)
                if fp:
                    n_fp_js += 1
                    tail = body[-600:]
                    m = SMAP_RE.search(tail)
                    ref = m.group(1).decode("utf-8", "replace") if m else (hd.get("sourcemap") or hd.get("x-sourcemap"))
                    if ref:
                        if ref.startswith("data:"):
                            smap["fp_js_inline_map"] += 1
                        else:
                            smap["fp_js_ref_map"] += 1
                            mu = urljoin(u, ref)
                            r2 = resp.get(mu)
                            if r2 and r2[0] == 200 and b"mappings" in r2[2][:5000]:
                                smap["fp_js_ref_map_archived"] += 1
                    scan_secrets(body, origin, secrets)
            elif fp and ("html" in ctype or "json" in ctype):
                scan_secrets(body, origin + ("_html" if "html" in ctype else "_json"), secrets)
        out.update(n_js=n_js, n_fp_js=n_fp_js, mixed_content_n=mixed, **smap)
        out["secrets"] = json.dumps(sorted(secrets))
        out["script_urls"] = json.dumps(uri_hits)
        out["js_index"] = json.dumps(js_index)
        # SRI and headers on the entry document
        ent = resp.get(url) or resp.get(meta.get("url"))
        if ent is None:
            for u, v in resp.items():
                if v[0] == 200 and "html" in v[1].get("content-type", "") and reg(urlsplit(u).hostname) == app_reg:
                    ent = v
                    break
        if ent is not None:
            st, hd, body = ent
            out["entry_found"] = True
            tree = HTMLParser(body.decode("utf-8", "replace"))
            ext = ext_sri = ext_http = 0
            for sc in tree.css("script[src]"):
                su = urljoin(url, sc.attributes.get("src") or "")
                h = urlsplit(su)
                if h.hostname and reg(h.hostname) != app_reg:
                    ext += 1
                    if sc.attributes.get("integrity"):
                        ext_sri += 1
                    if h.scheme == "http":
                        ext_http += 1
            out.update(ext_scripts_html=ext, ext_scripts_html_sri=ext_sri, ext_scripts_html_http=ext_http)
            csp = hd.get("content-security-policy", "")
            out["csp"] = bool(csp)
            sp = re.search(r"script-src([^;]*)", csp) or re.search(r"default-src([^;]*)", csp)
            out["csp_unsafe_inline_script"] = bool(sp and "'unsafe-inline'" in sp.group(1) and "nonce-" not in sp.group(1)
                                                   and "sha256-" not in sp.group(1))
            out["csp_frame_ancestors"] = "frame-ancestors" in csp
            hsts = hd.get("strict-transport-security", "")
            ma = re.search(r"max-age=(\d+)", hsts)
            out["hsts_maxage"] = int(ma.group(1)) if ma else -1
            out["xcto"] = hd.get("x-content-type-options", "").strip().lower() == "nosniff"
            out["xfo"] = hd.get("x-frame-options", "").strip().upper() in ("DENY", "SAMEORIGIN")
            out["refpol"] = hd.get("referrer-policy", "").strip().lower()
        else:
            out["entry_found"] = False
        dom = Path(cdir) / "derived" / "dom_desktop.html.zst"
        if dom.exists():
            import zstandard
            html = zstandard.ZstdDecompressor().decompressobj().decompress(dom.read_bytes()).decode("utf-8", "replace")
            t2 = HTMLParser(html)
            e2 = s2 = 0
            for sc in t2.css("script[src]"):
                su = urljoin(url, sc.attributes.get("src") or "")
                h = urlsplit(su)
                if h.hostname and reg(h.hostname) != app_reg:
                    e2 += 1
                    s2 += bool(sc.attributes.get("integrity"))
            out.update(ext_scripts_dom=e2, ext_scripts_dom_sri=s2)
        out["ok"] = True
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"[:300]
    return out


# ---- retire.js version semantics (simplified port of retire's isAtOrAbove) ----
def _vparts(v):
    out = []
    for p in re.split(r"[.\-]", v):
        out.append((0, int(p), "") if p.isdigit() else (1, 0, p))
    return out


def vcmp(a, b):
    pa, pb = _vparts(a), _vparts(b)
    for x, y in zip(pa, pb):
        if x != y:
            if x[0] == 0 and y[0] == 0:
                return (x[1] > y[1]) - (x[1] < y[1])
            if x[0] != y[0]:
                return 1 if x[0] == 0 else -1  # number > prerelease tag
            return (x[2] > y[2]) - (x[2] < y[2])
    if len(pa) != len(pb):
        longer = pa if len(pa) > len(pb) else pb
        nxt = longer[min(len(pa), len(pb))]
        r = -1 if nxt[0] == 1 else 1  # 1.0.0-beta < 1.0.0 ; 1.0.0.1 > 1.0.0
        return r if longer is pa else -r
    return 0


def vulns_for(repo, comp, ver):
    res = []
    for v in repo.get(comp, {}).get("vulnerabilities", []):
        if "below" in v and vcmp(ver, v["below"]) >= 0:
            continue
        if "atOrAbove" in v and vcmp(ver, v["atOrAbove"]) < 0:
            continue
        res.append({"severity": v.get("severity", "unknown"), "id": (v.get("identifiers") or {}).get("summary", "")[:80]})
    return res


def uri_detect(repo, url):
    hits = []
    for comp, spec in repo.items():
        for pat in (spec.get("extractors") or {}).get("uri", []):
            rx = pat.replace("§§version§§", r"(" + VER + r")")
            try:
                m = re.search(rx, url)
            except re.error:
                continue
            if m and m.groups():
                hits.append((comp, m.group(1)))
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=20261218)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--retire", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--batch", type=int, default=50)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    jsroot = out / "js"
    cd = pd.read_parquet(CATALOG / "metrics_effects" / "capture_dirs.parquet")
    sample = cd.sample(n=min(a.n, len(cd)), random_state=a.seed).reset_index(drop=True)
    repo = json.loads(Path(a.repo).read_text())
    rows, libs = [], []
    env = dict(os.environ, PATH=str(Path.home() / ".local/bin") + ":" + os.environ.get("PATH", ""))
    for b0 in range(0, len(sample), a.batch):
        chunk = sample.iloc[b0:b0 + a.batch]
        with ProcessPoolExecutor(a.workers) as ex:
            res = list(ex.map(analyse, [(r.capture_id, r.capture_dir, str(jsroot)) for r in chunk.itertuples()]))
        rj = out / f"retire_{b0}.json"
        subprocess.run([a.retire, "--path", str(jsroot), "--jsrepo", a.repo, "--outputformat", "json", "-v",
                        "--outputpath", str(rj), "--exitwith", "0"], env=env, capture_output=True, timeout=3600)
        try:
            rdata = json.loads(rj.read_text()).get("data", [])
        except Exception as e:
            print("retire output unreadable", e, file=sys.stderr)
            rdata = []
        idx = {}
        for r in res:
            for f, (u, origin) in json.loads(r.get("js_index", "{}")).items():
                idx[f] = (r["capture_id"], u, origin)
        for item in rdata:
            f = item.get("file")
            cid, u, origin = idx.get(f, (None, None, None))
            if cid is None:
                continue
            for c in item.get("results", []):
                sev = [v.get("severity", "unknown") for v in c.get("vulnerabilities", [])]
                ctx = ""
                if sev:  # keep a short, redacted context around the version string, for checking the detection by eye
                    try:
                        body = Path(f).read_bytes()
                        k = body.find(str(c.get("version")).encode())
                        if k >= 0:
                            ctx = redact(body[max(0, k - 250):k + 150]).decode("utf-8", "replace")
                    except Exception:
                        pass
                libs.append({"capture_id": cid, "component": c.get("component"), "version": c.get("version"),
                             "origin": origin, "via": "retire", "detection": c.get("detection"), "n_vulns": len(sev),
                             "severities": ",".join(sorted(set(sev))), "file": Path(f).name[:80], "context": ctx})
        for r in res:
            for u in json.loads(r.get("script_urls", "[]")):
                origin = "first" if reg(urlsplit(u).hostname) == r.get("app_reg") else "third"
                for comp, ver in uri_detect(repo, u):
                    vs = vulns_for(repo, comp, ver)
                    libs.append({"capture_id": r["capture_id"], "component": comp, "version": ver, "origin": origin,
                                 "via": "uri", "script_url_reg": reg(urlsplit(u).hostname), "n_vulns": len(vs),
                                 "severities": ",".join(sorted({v["severity"] for v in vs}))})
            r.pop("js_index", None)
            r.pop("script_urls", None)
            rows.append(r)
        shutil.rmtree(jsroot, ignore_errors=True)
        print(f"batch {b0}: {len(res)} apps, retire items {len(rdata)}", flush=True)
    per = pd.DataFrame(rows)
    lib = pd.DataFrame(libs)
    per.to_parquet(out / "per_app.parquet")
    lib.to_parquet(out / "libs.parquet")
    print("wrote", out)


if __name__ == "__main__":
    main()
