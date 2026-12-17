"""Regional reachability and load performance (PHASE2_PLAN.md section 6b).

One fresh, uncached desktop load per app per region. Vantage points are Mullvad WireGuard exit nodes
reached through Tailscale. The tunnel from the Mac mini to the exit node adds its own latency, so every
region also records a tunnel baseline: repeated cold HTTPS fetches of Cloudflare's anycast trace
endpoint, which is served from the edge nearest the exit. An app's corrected time is its time minus the
median baseline for that region. Comparisons between platforms within a region need no correction,
because every app pays the same tunnel cost.

Never switch the Mac mini's own exit node for this: on 2026-12-14 doing so removed its default route and cut
it off for 58 hours (D-042). Tunnel only this process's traffic. This module only
verifies, via the trace's `loc` field, that traffic leaves from the expected country, and refuses to run
otherwise.

Also here: a DNS-injection probe for mainland China. A DNS query sent to an address inside China that
runs no DNS server gets no answer, unless the Great Firewall injects a forged one on the way, which it
does for blocked names. Controls (blocked and unblocked names) are sent in the same run, so the probe
validates itself. It only detects DNS-level blocking, not IP, SNI or HTTP blocking.

Ethics: public pages only, one load per app per region, the project's research user agent, no
interaction, and no more than two concurrent loads per platform.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import json
import random
import socket
import statistics
import struct
import time
from pathlib import Path

from . import config

GEO_DIR = config.ARCHIVE_ROOT / "geo"
HEADER_KEYS = ("server", "cf-ray", "cf-cache-status", "x-vercel-id", "x-vercel-cache", "x-amz-cf-pop", "x-cache",
               "x-served-by", "via", "fly-request-id", "x-nf-request-id", "x-github-request-id", "age")
TRACE_URL = "https://www.cloudflare.com/cdn-cgi/trace"
CHALLENGE_TITLES = ("just a moment", "attention required", "access denied", "verify you are human", "403 forbidden")

_INIT = """
window.__lcp = null;
try { new PerformanceObserver(l => { for (const e of l.getEntries()) window.__lcp = e.startTime; })
      .observe({type: 'largest-contentful-paint', buffered: true}); } catch (e) {}
"""
_NAV = """() => { const n = performance.getEntriesByType('navigation')[0]; if (!n) return null;
  const t = n.toJSON(); return {dns: t.domainLookupEnd - t.domainLookupStart, connect: t.connectEnd - t.connectStart,
  tls: t.secureConnectionStart > 0 ? t.connectEnd - t.secureConnectionStart : null, ttfb: t.responseStart,
  dcl: t.domContentLoadedEventEnd, load: t.loadEventEnd || null, redirect: t.redirectEnd - t.redirectStart,
  doc_transfer: t.transferSize, lcp: window.__lcp,
  text_len: document.body ? document.body.innerText.length : 0, title: document.title.slice(0, 120)}; }"""


# ------------------------------------------------------------------ sample

def _rank(seed: int, app_id: str) -> str:
    return hashlib.sha256(f"geo:{seed}:{app_id}".encode()).hexdigest()


def draw_sample(frame, run: str, per: int = 50, seed: int = 20261214, min_group: int = 50) -> Path:
    """Equal allocation: `per` analysable apps from every group with at least `min_group` of them."""
    out = GEO_DIR / run
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for g, sub in frame.groupby("grp"):
        if len(sub) < min_group:
            continue
        sub = sub.assign(_r=sub["app_id"].map(lambda a: _rank(seed, a))).sort_values("_r").head(per)
        rows.append(sub[["app_id", "grp", "url", "capture_id"]])
    import pandas as pd
    s = pd.concat(rows, ignore_index=True)
    p = out / "apps.csv"
    s.to_csv(p, index=False)
    (out / "sample.json").write_text(json.dumps({"run": run, "per": per, "seed": seed, "min_group": min_group,
                                                 "n": len(s), "groups": s["grp"].value_counts().to_dict(),
                                                 "drawn_at": _now()}, indent=1))
    return p


# ------------------------------------------------------------------ region checks

def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def trace() -> dict:
    import httpx
    r = httpx.get(TRACE_URL, timeout=15)
    return dict(ln.split("=", 1) for ln in r.text.strip().splitlines() if "=" in ln)


def tunnel_baseline(n: int = 15) -> dict:
    """Cold HTTPS fetches (new connection each time) of the nearest Cloudflare edge."""
    import httpx
    conn = []
    for _ in range(n):
        t0 = time.perf_counter()
        try:
            with httpx.Client(timeout=15) as c:
                with c.stream("GET", TRACE_URL) as r:
                    t1 = time.perf_counter()
                    r.read()
            conn.append((t1 - t0) * 1000)       # DNS + TCP + TLS + first byte, like a cold page load
        except Exception:  # noqa: BLE001
            continue
        time.sleep(0.2)
    return {"n": len(conn), "median_ms": statistics.median(conn) if conn else None,
            "p25_ms": statistics.quantiles(conn, n=4)[0] if len(conn) >= 4 else None,
            "p75_ms": statistics.quantiles(conn, n=4)[2] if len(conn) >= 4 else None, "at": _now()}


# ------------------------------------------------------------------ page loads

async def _load(browser, app: dict, sem_all, sem_plat) -> dict:
    rec = {"app_id": app["app_id"], "grp": app["grp"], "url": app["url"], "at": _now()}
    async with sem_all, sem_plat:
        ctx = await browser.new_context(user_agent=config.USER_AGENT, locale="en-US",
                                        viewport={"width": 1366, "height": 900}, service_workers="block",
                                        extra_http_headers={"Accept-Language": config.ACCEPT_LANGUAGE})
        try:
            await ctx.add_init_script(_INIT)
            page = await ctx.new_page()
            # no media downloads (same rule as capture)
            await page.route("**/*", lambda r: r.abort() if r.request.resource_type == "media" else r.continue_())
            cdp = await ctx.new_cdp_session(page)
            await cdp.send("Network.enable")
            net = {"bytes": 0, "n": 0, "failed": 0}
            cdp.on("Network.loadingFinished", lambda e: net.update(bytes=net["bytes"] + int(e.get("encodedDataLength", 0)),
                                                                  n=net["n"] + 1))
            cdp.on("Network.loadingFailed", lambda e: net.update(failed=net["failed"] + (0 if e.get("canceled") else 1)))
            t0 = time.perf_counter()
            resp = None
            try:
                resp = await page.goto(app["url"], wait_until="domcontentloaded", timeout=45000)
                rec["dcl_wall_ms"] = (time.perf_counter() - t0) * 1000
                try:
                    await page.wait_for_load_state("load", timeout=30000)
                    rec["load_wall_ms"] = (time.perf_counter() - t0) * 1000
                except Exception:  # noqa: BLE001
                    rec["load_timeout"] = True
                await page.wait_for_timeout(2500)
            except Exception as e:  # noqa: BLE001
                rec["error"] = f"{type(e).__name__}: {str(e).splitlines()[0]}"[:200]
            if resp is not None:
                rec["status"] = resp.status
                rec["final_url"] = page.url[:300]
                h = await resp.all_headers()
                rec["headers"] = {k: h[k][:120] for k in HEADER_KEYS if k in h}
                try:
                    sa = await resp.server_addr()
                    rec["remote_ip"] = sa["ipAddress"] if sa else None
                except Exception:  # noqa: BLE001
                    pass
            try:
                rec.update(await page.evaluate(_NAV) or {})
            except Exception:  # noqa: BLE001
                pass
            rec.update(bytes=net["bytes"], requests=net["n"], failed_requests=net["failed"])
            t = (rec.get("title") or "").lower()
            rec["challenge"] = any(s in t for s in CHALLENGE_TITLES) or rec.get("status") in (403, 429, 451)
            ok_status = 200 <= (rec.get("status") or 0) < 400
            rendered = (rec.get("text_len") or 0) > 0 or rec.get("bytes", 0) > 50_000   # canvas apps have no text
            rec["reachable"] = ok_status and not rec["challenge"] and rendered
        finally:
            await ctx.close()
    return rec


async def _run_apps(apps: list[dict], out: Path, concurrency: int, region_meta: dict, rebaseline_every: int,
                    progress) -> None:
    from playwright.async_api import async_playwright
    sem_all = asyncio.Semaphore(concurrency)
    sem_plat = {g: asyncio.Semaphore(config.CAPTURE_MAX_PER_PLATFORM_CONCURRENT) for g in {a["grp"] for a in apps}}
    done = 0
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        try:
            with out.open("a") as f:
                for i in range(0, len(apps), rebaseline_every):
                    chunk = apps[i:i + rebaseline_every]
                    bl = await asyncio.to_thread(tunnel_baseline, 8)
                    f.write(json.dumps({"_baseline": bl}) + "\n")
                    for coro in asyncio.as_completed([_load(browser, a, sem_all, sem_plat[a["grp"]]) for a in chunk]):
                        r = await coro
                        r["region"] = region_meta["region"]
                        f.write(json.dumps(r, default=str) + "\n")
                        f.flush()
                        done += 1
                        if progress and done % 50 == 0:
                            progress(f"  {region_meta['region']}: {done}/{len(apps)}")
        finally:
            await browser.close()


def run_region(run: str, region: str, expect_loc: str, concurrency: int = 6, limit: int | None = None,
               rebaseline_every: int = 100, progress=print) -> Path:
    import pandas as pd
    base = GEO_DIR / run
    apps = pd.read_csv(base / "apps.csv").to_dict("records")
    random.Random(f"{run}:{region}").shuffle(apps)          # spread platforms over time
    if limit:
        apps = apps[:limit]
    out = base / f"{region}.jsonl"
    seen = set()
    if out.exists():
        for ln in out.read_text().splitlines():
            try:
                seen.add(json.loads(ln).get("app_id"))
            except ValueError:
                pass
    todo = [a for a in apps if a["app_id"] not in seen]
    tr = trace()
    if expect_loc and tr.get("loc") != expect_loc:
        raise SystemExit(f"region {region}: traffic leaves from {tr.get('loc')} (colo {tr.get('colo')}), "
                         f"expected {expect_loc}; refusing to run")
    # A country match is not proof of a tunnel (home is US too): a VPN region must not use the home address.
    direct = base / "us-direct.meta.json"
    if not region.startswith("us-direct") and direct.exists():
        home = {x["trace"]["ip"] for x in json.loads(direct.read_text())["sessions"]}
        home_net = {":".join(ip.split(":")[:4]) if ":" in ip else ip for ip in home}
        ip = tr.get("ip", "")
        if (":".join(ip.split(":")[:4]) if ":" in ip else ip) in home_net:
            raise SystemExit(f"region {region}: traffic still leaves from the home connection; refusing to run")
    meta = {"region": region, "expect_loc": expect_loc, "trace": {k: tr.get(k) for k in ("loc", "colo", "ip", "warp")},
            "baseline_start": tunnel_baseline(15), "started_at": _now(), "n_todo": len(todo), "n_done_before": len(seen),
            "git": config.git_commit(), "user_agent": config.USER_AGENT, "concurrency": concurrency}
    progress(f"{region}: exit {meta['trace']}  baseline {meta['baseline_start']['median_ms']:.0f} ms  {len(todo)} apps")
    asyncio.run(_run_apps(todo, out, concurrency, meta, rebaseline_every, progress))
    meta["baseline_end"] = tunnel_baseline(15)
    meta["trace_end"] = {k: v for k, v in trace().items() if k in ("loc", "colo", "ip")}
    meta["finished_at"] = _now()
    mp = base / f"{region}.meta.json"
    prev = json.loads(mp.read_text()) if mp.exists() else {"sessions": []}
    prev["sessions"].append(meta)
    mp.write_text(json.dumps(prev, indent=1))
    return out


# ------------------------------------------------------------------ China DNS-injection probe

CN_TARGET_HOSTS = ("www.tsinghua.edu.cn", "www.pku.edu.cn")    # Chinese university web servers, no public DNS service
CONTROLS_BLOCKED = ("www.google.com", "www.facebook.com", "twitter.com", "www.youtube.com")
CONTROLS_OPEN = ("www.baidu.com", "www.qq.com", "www.taobao.com")
THIRD_PARTY = ("fonts.googleapis.com", "fonts.gstatic.com", "cdn.jsdelivr.net", "unpkg.com", "cdnjs.cloudflare.com",
               "cdn.tailwindcss.com", "esm.sh", "huggingface.co", "www.googletagmanager.com", "images.unsplash.com",
               "supabase.co", "api.supabase.com", "firebaseapp.com", "aistudiocdn.com", "cdn.gpteng.co",
               "generativelanguage.googleapis.com", "github.io", "raw.githubusercontent.com", "vercel.app",
               "netlify.app", "pages.dev", "workers.dev", "fly.dev", "onrender.com", "replit.app")


def _dns_query(name: str) -> tuple[int, bytes]:
    qid = random.randint(0, 0xFFFF)
    q = struct.pack(">HHHHHH", qid, 0x0100, 1, 0, 0, 0)
    q += b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\x00" + struct.pack(">HH", 1, 1)
    return qid, q


def _parse_a(resp: bytes) -> list[str]:
    try:
        qd, an = struct.unpack(">HH", resp[4:8])
        i = 12
        for _ in range(qd):
            while resp[i] != 0:
                i += resp[i] + 1 if resp[i] < 0xC0 else 1
                if resp[i - 1] >= 0xC0:
                    break
            i += 5
        ips = []
        for _ in range(an):
            i += 2 if resp[i] >= 0xC0 else (resp.index(b"\x00", i) - i + 1)
            t, _c, _ttl, ln = struct.unpack(">HHIH", resp[i:i + 10])
            i += 10
            if t == 1 and ln == 4:
                ips.append(socket.inet_ntoa(resp[i:i + 4]))
            i += ln
        return ips
    except Exception:  # noqa: BLE001
        return []


def dns_probe_one(name: str, target_ip: str, wait: float = 2.5) -> dict:
    qid, q = _dns_query(name)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(0.3)
    s.sendto(q, (target_ip, 53))
    answers, t_end = [], time.time() + wait
    while time.time() < t_end:
        try:
            data, src = s.recvfrom(4096)
        except socket.timeout:
            continue
        if len(data) >= 12 and struct.unpack(">H", data[:2])[0] == qid:
            answers.append({"from": src[0], "a": _parse_a(data)})
    s.close()
    return {"name": name, "target": target_ip, "injected": bool(answers), "n_answers": len(answers),
            "answers": answers[:4]}


def dns_probe(names: list[str], repeats: int = 3) -> dict:
    targets = []
    for h in CN_TARGET_HOSTS:
        try:
            targets.append(socket.gethostbyname(h))
        except OSError:
            pass
    rows = []
    for name in list(CONTROLS_BLOCKED) + list(CONTROLS_OPEN) + list(names):
        res = [dns_probe_one(name, t) for t in targets for _ in range(repeats)]
        kind = "control_blocked" if name in CONTROLS_BLOCKED else "control_open" if name in CONTROLS_OPEN else "probe"
        rows.append({"name": name, "kind": kind, "injected_share": sum(r["injected"] for r in res) / max(1, len(res)),
                     "n": len(res), "example": next((r["answers"] for r in res if r["answers"]), [])})
        time.sleep(0.2)
    ok = all(r["injected_share"] > 0.5 for r in rows if r["kind"] == "control_blocked") and \
        all(r["injected_share"] == 0 for r in rows if r["kind"] == "control_open")
    return {"at": _now(), "targets": targets, "controls_valid": ok, "rows": rows}
