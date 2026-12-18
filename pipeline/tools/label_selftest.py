"""End-to-end test of the swipe labeler (vibecap/gallery/label.py) on a SEPARATE local gallery instance.

Never touches the production gallery: starts `serve()` on 127.0.0.1:8766 with a throwaway auth dir (test accounts
only), a throwaway work dir (labels DB, access log) and a throwaway SYNTHETIC task (30 items, generated WebP images,
coders_per_item=2) unless --tasks-dir/--task point at real task folders (read-only). Passwords stay in memory.

Checks: sign-in through the real login form; iPhone emulation (Chromium); answers by touch swipes and buttons; undo
after upload sends a 'retract' that becomes effective, re-answering supersedes it; network off (context offline AND
the server process stopped), page reloaded offline, 5 more answers plus an undo before upload; back online -> exact
row counts, no duplicates, retry adds nothing; batches never carry meta; export is fail-closed (403 and admin=false
without label_admins, 403 for accounts not listed); HEAD on /label/api/* is 405 and logs no export; malformed input
gets 400 (never a dropped connection); client_ts / app_version validated; CSV formula cells neutralised; effective
answer = latest server arrival; only the signed-in coder's labels are flushed; the buffer is reset on an account change;
rejected labels stay visible and can be re-sent or downloaded; leases are visible (n_held_by_others, "No items free
right now" instead of "All done"), last 24 h and are not renewed for items held untouched > 24 h; per-coder item order;
double coding; cache headers / 304; shell size and time to first card on a throttled link (400 kbps, 400 ms RTT),
cold and warm cache, and offline. Deletes the throwaway dirs at the end (unless --keep).

Run from pipeline/: PYTHONPATH=. .venv/bin/python tools/label_selftest.py [--tasks-dir DIR --task NAME] [--keep]
"""
import argparse
import http.client
import json
import os
import random
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

PORT = 8766
BASE = f"http://127.0.0.1:{PORT}"
SYN = "selftest_task"
CODERS = [f"selftest{i}" for i in range(1, 7)]


def start_server(env):
    out = open(Path(env["VIBECAP_WORK"]).parent / "server.log", "a")     # a file, so a full pipe can never block it
    p = subprocess.Popen([sys.executable, "-c",
                          f"from vibecap.gallery import serve; serve(host='127.0.0.1', port={PORT})"],
                         env=env, stdout=out, stderr=subprocess.STDOUT, text=True)
    for _ in range(100):
        try:
            urllib.request.urlopen(BASE + "/robots.txt", timeout=1)
            return p
        except Exception:
            if p.poll() is not None:
                raise SystemExit("server died: " + (Path(env["VIBECAP_WORK"]).parent / "server.log").read_text()[-2000:])
            time.sleep(0.2)
    raise SystemExit("server did not start")


def stop_server(p):
    p.terminate()
    try:
        p.wait(10)
    except subprocess.TimeoutExpired:
        p.kill()


def touch_swipe(cdp, x0, y0, x1, y1, steps=8):
    cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x0, "y": y0}]})
    for k in range(1, steps + 1):
        cdp.send("Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": [
            {"x": x0 + (x1 - x0) * k / steps, "y": y0 + (y1 - y0) * k / steps}]})
        time.sleep(0.012)
    cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})


def make_task(d: Path, n=30):
    """A synthetic task: n items, ~20-30 KB WebP images like the real ones, one item id that starts with '@'."""
    import pandas as pd
    from PIL import Image, ImageDraw
    (d / "img").mkdir(parents=True)
    rng = random.Random(1)
    items = []
    for i in range(n):
        iid = f"item{i:03d}" if i < n - 1 else "@formula-item"
        im = Image.new("RGB", (720, 1100), (rng.randrange(256), rng.randrange(256), rng.randrange(256)))
        dr = ImageDraw.Draw(im)
        for _ in range(900):
            x, y = rng.randrange(720), rng.randrange(1100)
            dr.rectangle([x, y, x + rng.randrange(4, 30), y + rng.randrange(4, 30)],
                         fill=(rng.randrange(256), rng.randrange(256), rng.randrange(256)))
        f = f"img/{i:03d}.webp"
        im.save(d / f, "WEBP", quality=45, method=6)
        items.append({"item_id": iid, "prompt": None, "text": f"Synthetic item {i}", "images": [f],
                      "meta": json.dumps({"verdict": "dead" if i % 2 else "alive", "kind": "bare_hash"})})
    pd.DataFrame(items).to_parquet(d / "items.parquet", index=False)
    (d / "task.json").write_text(json.dumps({"task": SYN, "title": "Self-test", "question": "Is this a test?",
                                             "instructions": "Synthetic items.", "coders_per_item": 2,
                                             "answers": {"right": "Yes", "left": "No", "up": "Can't tell"}}))


def raw_http(data: bytes) -> bytes:
    """Send raw bytes, return the whole reply (b'' = connection dropped without a reply)."""
    s = socket.create_connection(("127.0.0.1", PORT), timeout=10)
    s.sendall(data)
    out = b""
    try:
        while True:
            c = s.recv(65536)
            if not c:
                break
            out += c
    except socket.timeout:
        pass
    s.close()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks-dir", type=Path, help="real task folders (read-only); default: a synthetic task")
    ap.add_argument("--task", default=SYN)
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args()

    tmp = Path(tempfile.mkdtemp(prefix="label_selftest_", dir=os.environ.get("TMPDIR")))
    (tmp / "work").mkdir()
    tasks_dir = a.tasks_dir or tmp / "tasks"
    if not a.tasks_dir:
        make_task(tasks_dir / SYN)
    env = {**os.environ, "VIBECAP_AUTH_DIR": str(tmp / "auth"), "VIBECAP_WORK": str(tmp / "work"),
           "VIBECAP_LABEL_TASKS": str(tasks_dir), "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    os.environ.update({k: env[k] for k in ("VIBECAP_AUTH_DIR", "VIBECAP_WORK", "VIBECAP_LABEL_TASKS")})
    from vibecap.gallery import access, label            # imported after the env points at the throwaway dirs
    assert str(access.USERS_FILE).startswith(str(tmp)) and str(label.DB_PATH).startswith(str(tmp))
    assert str(label.ADMINS_FILE).startswith(str(tmp)) and not label.ADMINS_FILE.exists()
    pw = {u: access.add_user(u, "selftest") for u in CODERS}
    db = label.DB_PATH
    spec = json.loads((tasks_dir / a.task / "task.json").read_text())
    import pyarrow.parquet as pq
    ids_all = [str(x) for x in pq.read_table(tasks_dir / a.task / "items.parquet").column("item_id").to_pylist()]
    n_items = len(ids_all)
    assert 12 <= n_items <= 100, "task needs 12..100 items"
    R = {"tmp": str(tmp), "task": a.task, "n_items": n_items, "coders_per_item": spec.get("coders_per_item")}
    fails = []
    T = a.task

    def check(name, ok, info=""):
        R.setdefault("checks", {})[name] = bool(ok)
        print(("PASS " if ok else "FAIL ") + name + (f"  ({info})" if info != "" else ""), flush=True)
        if not ok:
            fails.append(name)

    def q(sql, *args):
        con = sqlite3.connect(db)
        try:
            return con.execute(sql, args).fetchall()
        finally:
            con.close()

    def http(path, cookie=None, data=None, headers=None, method=None):
        h = dict(headers or {})
        if cookie:
            h["Cookie"] = cookie
        rq = urllib.request.Request(BASE + path, data=data, headers=h, method=method or ("POST" if data else "GET"))

        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *x):
                return None
        try:
            r = urllib.request.build_opener(NoRedirect).open(rq, timeout=10)
            return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()
        except (http.client.RemoteDisconnected, ConnectionError) as e:
            return -1, {}, str(e).encode()

    JH = {"Content-Type": "application/json", "X-Label": "1"}

    def post(path, cookie, obj):
        return http(path, cookie, json.dumps(obj).encode(), JH)

    def login_cookie(user):
        from urllib.parse import urlencode
        st, hd, _ = http("/login", data=urlencode({"user": user, "password": pw[user], "next": "/label/"}).encode(),
                         headers={"Content-Type": "application/x-www-form-urlencoded"})
        assert st == 303, st
        return f"{access.COOKIE}=" + hd["Set-Cookie"].split(";", 1)[0].split("=", 1)[1]

    def lab(lid, item, ans, cts="2026-12-18T10:00:00.000Z", ver="selftest", coder=None):
        d = {"label_id": lid, "task": T, "item_id": item, "answer": ans, "client_ts": cts, "app_version": ver}
        if coder:
            d["coder"] = coder
        return d

    def tasks_of(cookie):
        r = json.loads(http("/label/api/tasks", cookie)[2])
        return r["me"], next(t for t in r["tasks"] if t["task"] == T)

    srv = start_server(env)
    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as p:
            dev = {**{k: v for k, v in p.devices["iPhone 13"].items() if k != "default_browser_type"},
                   "bypass_csp": True}   # test-only: lets Playwright evaluate its own probes
            br = p.chromium.launch()

            def signin(ctx, user):
                pg = ctx.new_page()
                pg.goto(BASE + "/label/")
                assert "/login" in pg.url, pg.url
                pg.fill("#u", user)
                pg.fill("#p", pw[user])
                pg.click("button[type=submit]")
                pg.wait_for_url("**/label/")
                return pg

            # ---------------------------------------------------------------- HTTP checks (no browser)
            check("unauthenticated /label/ redirects to sign-in",
                  http("/label/")[0] == 303 and "/login" in http("/label/")[1].get("Location", ""))
            check("unauthenticated API is 401", http("/label/api/tasks")[0] == 401)
            c5 = login_cookie("selftest5")

            # fail-closed export: no label_admins file -> nobody may export, and the client is told admin=false
            me5, _ = tasks_of(c5)
            check("no label_admins: /api/tasks says admin=false", me5["admin"] is False, me5)
            check("no label_admins: export is 403", http(f"/label/api/export?format=csv", c5)[0] == 403)
            check("/label/api/me removed", http("/label/api/me", c5)[0] == 404)

            # HEAD on the API: 405, and no export is run / logged
            log_p = tmp / "work" / "logs" / "gallery_access.jsonl"
            n_log = log_p.read_text().count("label_export") if log_p.exists() else 0
            heads = [http(pth, c5, method="HEAD")[0] for pth in
                     ("/label/api/export?format=csv", "/label/api/tasks", "/label/api/batch", "/label/api/labels")]
            n_log2 = log_p.read_text().count("label_export") if log_p.exists() else 0
            check("HEAD on /label/api/* is 405", heads == [405] * 4, heads)
            check("HEAD export writes no export log entry", n_log2 == n_log, f"{n_log} -> {n_log2}")

            # malformed input: 400 with a reply, never a dropped connection
            bad = {"n='abc'": {"task": T, "n": "abc", "held": []}, "held=5": {"task": T, "n": 1, "held": 5},
                   "held=[5]": {"task": T, "n": 1, "held": [5]}, "n=[1]": {"task": T, "n": [1], "held": []},
                   "held idle_s='x'": {"task": T, "n": 1, "held": [{"id": ids_all[0], "idle_s": "x"}]},
                   "n=1e999": None}
            codes = {}
            for k, obj in bad.items():
                body = b'{"task":"%s","n":1e999,"held":[]}' % T.encode() if obj is None else json.dumps(obj).encode()
                codes[k] = http("/label/api/batch", c5, body, JH)[0]
            codes["labels=5"] = post("/label/api/labels", c5, {"labels": 5})[0]
            codes["not JSON"] = http("/label/api/labels", c5, b"{nope", JH)[0]
            codes["export format=xml"] = http("/label/api/export?format=xml", c5)[0]   # 403 first (not admin)
            ck = c5.split("=", 1)
            rep = raw_http((f"POST /label/api/batch HTTP/1.1\r\nHost: x\r\nCookie: {ck[0]}={ck[1]}\r\n"
                            "Content-Type: application/json\r\nX-Label: 1\r\nContent-Length: abc\r\n\r\n{}").encode())
            codes["Content-Length: abc"] = int(rep.split(b" ", 2)[1]) if rep.startswith(b"HTTP/") else -1
            want = {k: 400 for k in codes}
            want["export format=xml"] = 403
            check("malformed requests get 400 (no dropped connection)", codes == want, codes)
            check("a batch after the malformed ones still works (server alive)",
                  post("/label/api/batch", c5, {"task": T, "n": 0, "held": []})[0] == 200)

            # label validation
            st, _, body = post("/label/api/labels", c5, {"labels": [
                lab("selftest-badts-0001", ids_all[0], "yes", cts="9999=HYPERLINK(1)"),
                lab("selftest-badts-0002", ids_all[0], "yes", cts=None),
                lab("selftest-badver-001", ids_all[0], "yes", ver="=cmd|' /C calc'!A0"),
                lab("selftest-badver-002", ids_all[0], "yes", ver=""),
                lab("selftest-badans-001", ids_all[0], "maybe")]})
            why = [x["reason"] for x in json.loads(body)["rejected"]]
            check("client_ts must be ISO-8601, app_version [A-Za-z0-9._-]{1,40}",
                  why == ["bad client_ts", "bad client_ts", "bad app_version", "bad app_version", "invalid"]
                  and not q("select count(*) from labels where coder='selftest5'")[0][0], why)

            # ---------------------------------------------------------------- coder 1: online, retract, offline, online
            ctx = br.new_context(**dev)
            pg = signin(ctx, "selftest1")
            cookie1 = "; ".join(f"{c['name']}={c['value']}" for c in ctx.cookies())
            st, hd, body = post("/label/api/batch", cookie1, {"task": T, "n": 5, "held": []})
            txt = body.decode()
            check("batch carries no meta/verdict", st == 200 and '"meta"' not in txt and "verdict" not in txt
                  and "did_something" not in txt, f"status {st}")
            check("lease time is 24 h", json.loads(txt).get("lease_s") == 86400, json.loads(txt).get("lease_s"))
            img = json.loads(txt)["items"][0]["images"][0]
            st, hd, _ = http(img, cookie1)
            etag = hd.get("ETag")
            check("image cache headers", st == 200 and "immutable" in hd.get("Cache-Control", "") and etag,
                  hd.get("Cache-Control"))
            check("image If-None-Match -> 304", http(img, cookie1, headers={"If-None-Match": etag})[0] == 304)
            check("POST without X-Label header refused", http("/label/api/labels", cookie1, b'{"labels":[]}',
                                                              {"Content-Type": "application/json"})[0] == 400)
            st, _, body = post("/label/api/labels", cookie1, {"labels": [lab("selftest-wrongcoder-1", ids_all[0], "yes",
                                                                             coder="someoneelse")]})
            check("label under another account rejected", json.loads(body)["rejected"][0]["reason"] == "wrong_coder")
            # per-coder seeded order: two fresh coders get the same items in different orders
            o5 = [i["item_id"] for i in json.loads(post("/label/api/batch", c5, {"task": T, "n": 300, "held": []})[2])["items"]]
            con = sqlite3.connect(db); con.execute("delete from leases where coder='selftest5'"); con.commit(); con.close()
            c6 = login_cookie("selftest6")
            o6 = [i["item_id"] for i in json.loads(post("/label/api/batch", c6, {"task": T, "n": 300, "held": []})[2])["items"]]
            # (selftest5/6 now hold leases on these items; released below so the double-coding checks stay exact)
            con = sqlite3.connect(db); con.execute("delete from leases where coder in ('selftest5','selftest6')"); con.commit(); con.close()
            check("per-coder seeded item order", o5 and o6 and o5 != o6 and sorted(o5) == sorted(o6),
                  f"first items {o5[:2]} vs {o6[:2]}")

            st, hd, _ = http("/gallery/index.html", cookie1)
            check("gallery itself still served (regression)", st == 200 and hd.get("Cache-Control") == "no-cache", st)
            pg.wait_for_selector(".card:not(.back) img", timeout=30000)
            if pg.is_visible("#iGo"):
                pg.click("#iGo")
            pg.wait_for_function(f"document.querySelector('#stats').textContent.includes('{min(n_items, 100)} ready')",
                                 timeout=60000)
            pg.wait_for_function("navigator.serviceWorker && navigator.serviceWorker.controller", timeout=15000)
            cdp = ctx.new_cdp_session(pg)
            seen = []

            def cur_item():
                return pg.evaluate("S.cur && S.cur.item_id")

            def do(kind):
                it = cur_item()
                box = pg.locator(".card:not(.back)").bounding_box()
                cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
                if kind == "swipe_right":
                    touch_swipe(cdp, cx, cy, cx + box["width"] * 0.6, cy + 10)
                elif kind == "swipe_left":
                    touch_swipe(cdp, cx, cy, cx - box["width"] * 0.6, cy)
                elif kind == "swipe_up":
                    touch_swipe(cdp, cx, cy, cx, cy - box["height"] * 0.35)
                elif kind == "mouse_right":
                    pg.mouse.move(cx, cy); pg.mouse.down(); pg.mouse.move(cx + 260, cy, steps=6); pg.mouse.up()
                else:
                    pg.tap({"yes": "#bR", "no": "#bL", "unsure": "#bU", "skip": "#bS"}[kind])
                pg.wait_for_function(f"S.cur && S.cur.item_id !== {json.dumps(it)} || (!S.cur && !S.flying)",
                                     timeout=5000)
                seen.append(it)

            def synced():
                pg.wait_for_function("document.querySelector('#stats').textContent.includes(' 0 to upload')", timeout=30000)

            for k in ("swipe_right", "swipe_left", "swipe_up", "no", "mouse_right"):
                do(k)
            synced()
            n_db = q("select count(*) from labels")[0][0]
            check("5 online answers uploaded", n_db == 5, n_db)

            # undo AFTER upload -> explicit retract, effective; then re-answer -> effective again
            last = seen[-1]
            pg.tap("#bUndo")
            pg.wait_for_function(f"S.cur && S.cur.item_id === {json.dumps(last)}", timeout=5000)
            synced()
            rows = q("select answer from labels where coder='selftest1' and item_id=? order by server_ts, rowid", last)
            _, t1 = tasks_of(cookie1)
            check("undo after upload sends a 'retract' row", [r[0] for r in rows] == ["yes", "retract"], rows)
            check("retract is effective: item no longer counted as done", t1["n_done_by_me"] == 4, t1["n_done_by_me"])
            do("yes")
            synced()
            _, t1 = tasks_of(cookie1)
            check("re-answer after retract counts again", t1["n_done_by_me"] == 5, t1["n_done_by_me"])

            # network fully off: browser offline AND server stopped; reload the page offline
            ctx.set_offline(True)
            stop_server(srv)
            pg.reload()
            pg.wait_for_selector(".card:not(.back) img", timeout=15000)
            check("offline reload shows a card from the buffer", pg.evaluate("!!S.cur"),
                  f"ttfc {pg.evaluate('window.__ttfc'):.0f} ms")
            check("offline indicator shown", pg.is_visible("#net"))
            cdp = ctx.new_cdp_session(pg)
            for k in ("swipe_right", "yes", "swipe_left"):
                do(k)
            pg.tap("#bUndo")                      # undo before upload: must not create a label
            pg.wait_for_function(f"S.cur && S.cur.item_id === {json.dumps(seen[-1])}", timeout=5000)
            seen.pop()
            for k in ("unsure", "swipe_right", "skip"):
                do(k)
            pend = pg.evaluate("S.pending")
            check("5 offline answers held in the outbox", pend == 5, pend)
            outbox = pg.evaluate("outbox()")
            check("outbox labels carry a per-phone sequence", all(isinstance(x.get("n"), int) for x in outbox))

            srv = start_server(env)
            ctx.set_offline(False)
            synced()
            n, nid, nitem, coders = q("select count(*), count(distinct label_id), count(distinct item_id), "
                                      "group_concat(distinct coder) from labels")[0]
            check("exactly 12 rows after sync (10 answers + retract + re-answer)", n == 12, n)
            check("no duplicate labels / 10 distinct items", nid == 12 and nitem == 10, f"ids {nid}, items {nitem}")
            check("coder is the signed-in account", coders == "selftest1", coders)
            ans = dict(q("select answer, count(*) from labels group by answer"))
            check("answers stored as yes/no/unsure/skip/retract", set(ans) <= label.ANSWERS, ans)
            st, _, body = post("/label/api/labels", cookie1, {"labels": outbox})
            n2 = q("select count(*) from labels")[0][0]
            check("retrying the same labels adds nothing (idempotent)",
                  n2 == 12 and len(json.loads(body)["accepted"]) == 5, n2)

            # only the signed-in coder's labels are flushed; another account's stay on the phone, visibly
            pg.evaluate("""tx('outbox', 'readwrite', o => { o.put({label_id: 'selftest-other-0001', task: %s,
                item_id: %s, coder: 'someoneelse', n: 0, answer: 'yes', client_ts: new Date().toISOString(),
                app_version: 'x'}); })""" % (json.dumps(T), json.dumps(ids_all[0])))
            pg.evaluate("flush()")
            time.sleep(1.5)
            still = pg.evaluate("outbox().then(a => a.map(l => l.coder))")
            check("another account's label is not sent and stays in the outbox", still == ["someoneelse"]
                  and q("select count(*) from labels where label_id='selftest-other-0001'")[0][0] == 0
                  and pg.is_visible("#warn") and "someoneelse" in pg.inner_text("#warn"), still)
            pg.evaluate("tx('outbox', 'readwrite', o => { o.delete('selftest-other-0001'); })")

            # rejected labels: visible count, re-send, download; never lost
            pg.evaluate("""tx('outbox', 'readwrite', o => { o.put({label_id: 'selftest-rejected-01', task: %s,
                item_id: 'no-such-item', coder: S.me.user, n: nextN(), answer: 'yes',
                client_ts: new Date().toISOString(), app_version: 'x'}); }).then(() => flush())""" % json.dumps(T))
            pg.wait_for_selector("#rej:not([hidden])", timeout=10000)
            txt_rej = pg.inner_text("#rej")
            pg.click("#rej")
            pg.wait_for_selector("#rejbox:not([hidden])")
            with pg.expect_download() as dl:
                pg.click("#rDl")
            dl_body = json.loads(Path(dl.value.path()).read_text())
            pg.click("#rSend")
            time.sleep(1.5)
            pg.wait_for_selector("#rej:not([hidden])", timeout=10000)
            check("rejected label shown as a count, downloadable, re-sendable, kept",
                  txt_rej.startswith("1 not accepted") and dl_body[0]["label"]["label_id"] == "selftest-rejected-01"
                  and pg.evaluate("rejectedAll().then(a => a.length)") == 1 and pg.evaluate("S.pending") == 0,
                  f"{txt_rej!r}, download {len(dl_body)} item(s)")
            # undo of an answer the server had rejected: leaves the rejected list, sends no retract, and a later
            # "Send again" cannot bring it back
            n_before = q("select count(*) from labels")[0][0]
            pg.evaluate("S.hist.push({item: {...S.ready[S.ready.length - 1]}, label_id: 'selftest-rejected-01'})")
            pg.evaluate("undo()")
            pg.wait_for_selector("#rej", state="hidden", timeout=10000)
            pg.evaluate("rejResend()")
            time.sleep(1.5)
            check("undo of a rejected answer removes it; no retract; 'Send again' cannot revive it",
                  pg.evaluate("rejectedAll().then(a => a.length)") == 0 and pg.evaluate("outbox().then(a => a.length)") == 0
                  and pg.evaluate("S.pending") == 0 and q("select count(*) from labels")[0][0] == n_before
                  and q("select count(*) from labels where label_id='selftest-rejected-01'")[0][0] == 0,
                  f"rows {n_before}")

            # export: fail-closed until the account is listed
            st, _, _ = http(f"/label/api/export?format=csv&task={T}", cookie1)
            check("export 403 for selftest1 before it is listed", st == 403, st)
            label.ADMINS_FILE.write_text("# label admins (self-test)\nselftest1\n")
            me1, _ = tasks_of(cookie1)
            me5, _ = tasks_of(c5)
            check("listed account: admin=true; others admin=false", me1["admin"] is True and me5["admin"] is False)
            check("export 403 for an account not listed", http(f"/label/api/export?format=csv", c5)[0] == 403)
            st, hd, body = http(f"/label/api/export?format=csv&task={T}", cookie1)
            import csv as _csv
            import io as _io
            rows = list(_csv.DictReader(_io.StringIO(body.decode())))
            check("CSV export: 12 rows with meta", st == 200 and len(rows) == 12 and all(r["meta"] for r in rows),
                  f"{len(rows)} rows")
            eff_last = [r["answer"] for r in rows if r["item_id"] == last and r["effective"] == "True"]
            check("export: re-answer effective, retract not", eff_last == ["yes"], eff_last)
            st, hd, body = http("/label/api/export?format=parquet", cookie1)
            check("parquet export", st == 200 and body[:4] == b"PAR1", f"{len(body)} bytes")
            ctx.close()

            # ---------------------------------------------------------------- coder 2: cold + warm on a slow link
            # truly cold: sign in by a direct POST, so nothing is cached yet. Service workers are blocked in this
            # context because page-level throttling does not apply to a worker's own fetches.
            ctx = br.new_context(**dev, service_workers="block")
            ck2 = login_cookie("selftest2").split("=", 1)[1]
            ctx.add_cookies([{"name": access.COOKIE, "value": ck2, "url": BASE}])
            pg = ctx.new_page()
            cdp = ctx.new_cdp_session(pg)
            cdp.send("Network.enable")
            slow = {"offline": False, "latency": 400, "downloadThroughput": 400_000 / 8, "uploadThroughput": 400_000 / 8}
            cdp.send("Network.emulateNetworkConditions", slow)
            sizes, urls = {}, {}
            cdp.on("Network.loadingFinished", lambda e: sizes.__setitem__(e["requestId"], e["encodedDataLength"]))
            cdp.on("Network.responseReceived", lambda e: urls.__setitem__(e["requestId"], e["response"]["url"]))
            t0 = time.time()
            pg.goto(BASE + "/label/")
            pg.wait_for_function("window.__ttfc", timeout=120000)
            cold = pg.evaluate("window.__ttfc")
            wall = (time.time() - t0) * 1000
            time.sleep(1)
            shell = sum(v for k, v in sizes.items() if urls.get(k, "").split("?")[0].endswith(
                ("/label/", "/label/app.js", "/label/manifest.webmanifest")))
            api_b = sum(v for k, v in sizes.items() if "/label/api/" in urls.get(k, ""))
            img_b = sum(v for k, v in sizes.items() if "/label/img/" in urls.get(k, ""))
            R["cold"] = {"ttfc_ms": round(cold), "wall_ms": round(wall), "shell_bytes": shell, "api_bytes": api_b,
                         "image_bytes_so_far": img_b}
            check("shell transfer < 40 KB", 0 < shell < 40_000, f"{shell} bytes over the wire (gzip)")
            check("cold first card on 400 kbps / 400 ms RTT", cold < 10_000, f"{cold:.0f} ms")
            pg.wait_for_function(f"S.ready.length >= {n_items}", timeout=180000)
            R["cold"]["buffer_full_ms"] = round(pg.evaluate("performance.now()"))
            R["cold"]["image_bytes_total"] = sum(v for k, v in sizes.items() if "/label/img/" in urls.get(k, ""))
            ctx.close()

            ctx = br.new_context(**dev)           # normal context with the service worker: first visit, then warm
            ctx.add_cookies([{"name": access.COOKIE, "value": ck2, "url": BASE}])
            pg = ctx.new_page()
            pg.goto(BASE + "/label/")
            pg.wait_for_function("navigator.serviceWorker.controller", timeout=60000)
            pg.wait_for_function(f"S.ready.length >= {n_items}", timeout=120000)
            cdp = ctx.new_cdp_session(pg)
            cdp.send("Network.enable")
            cdp.send("Network.emulateNetworkConditions", slow)
            pg.reload()
            pg.wait_for_function("window.__ttfc", timeout=60000)
            warm = pg.evaluate("window.__ttfc")
            R["warm"] = {"ttfc_ms": round(warm)}
            check("warm first card on the same slow link", warm < 1500, f"{warm:.0f} ms")
            ctx.set_offline(True)
            pg.reload()
            pg.wait_for_function("window.__ttfc", timeout=60000)
            R["offline"] = {"ttfc_ms": round(pg.evaluate("window.__ttfc"))}
            check("offline first card", R["offline"]["ttfc_ms"] < 1500, f"{R['offline']['ttfc_ms']} ms")
            ctx.set_offline(False)
            ctx.close()

            # ---------------------------------------------------------------- double coding and lease visibility
            # coder 2 holds every item; coder 1 answered 10 (1 skip) and holds the rest -> coder 3 can get only the
            # skipped item (a skip does not count towards coders_per_item); everything else is held by others
            c3 = login_cookie("selftest3")
            _, t3 = tasks_of(c3)
            r3 = json.loads(post("/label/api/batch", c3, {"task": T, "n": 100, "held": []})[2])
            got3 = [i["item_id"] for i in r3["items"]]
            n_skip = ans.get("skip", 0)
            if (spec.get("coders_per_item") or 1) == 2:
                check("3rd coder gets only coder 1's skipped items", len(got3) == n_skip, f"{len(got3)} items, {n_skip} skipped")
                check("tasks list counts leases (n_left_for_me, n_held_by_others)",
                      t3["n_left_for_me"] == n_skip and t3["n_held_by_others"] == n_items - n_skip,
                      f"left {t3['n_left_for_me']}, held by others {t3['n_held_by_others']}")
                # coder 4: everything is held by others -> the client says so instead of "All done"
                c4 = login_cookie("selftest4")
                _, t4 = tasks_of(c4)
                ctx = br.new_context(**dev)
                ctx.add_cookies([{"name": access.COOKIE, "value": c4.split("=", 1)[1], "url": BASE}])
                pg = ctx.new_page()
                pg.goto(BASE + "/label/")
                pg.wait_for_selector("#stage .msg", timeout=30000)
                pg.wait_for_function("!S.filling && document.querySelector('#stage .msg') && "
                                     "!document.querySelector('#stage .msg').textContent.includes('Loading')", timeout=30000)
                msg = pg.inner_text("#stage .msg")
                check("all items leased by others: client says so, not 'All done'",
                      t4["n_left_for_me"] == 0 and t4["n_held_by_others"] == n_items and "No items free" in msg
                      and "All done" not in msg, msg[:80])
                ctx.close()
                # lease renewal: a held item touched recently is renewed; one held untouched > 24 h is not
                it3 = got3[0]
                age = "update leases set ts = ts - 25*3600 where coder='selftest3'"
                con = sqlite3.connect(db); con.execute(age); con.commit(); con.close()
                post("/label/api/batch", c3, {"task": T, "n": 0, "held": [{"id": it3, "idle_s": 60}]})
                g4a = json.loads(post("/label/api/batch", c4, {"task": T, "n": 100, "held": []})[2])["items"]
                con = sqlite3.connect(db); con.execute(age); con.commit(); con.close()
                post("/label/api/batch", c3, {"task": T, "n": 0, "held": [{"id": it3, "idle_s": 25 * 3600}]})
                g4b = json.loads(post("/label/api/batch", c4, {"task": T, "n": 100, "held": []})[2])["items"]
                check("lease renewed for a recently touched held item, not for one untouched > 24 h",
                      len(g4a) == 0 and [i["item_id"] for i in g4b] == [it3], f"{len(g4a)} then {len(g4b)}")

            # ---------------------------------------------------------------- effective = latest server arrival
            x = ids_all[-2]
            post("/label/api/labels", c5, {"labels": [lab("selftest-order-0001", x, "yes", cts="2026-12-18T12:00:00.000Z")]})
            time.sleep(0.01)
            post("/label/api/labels", c5, {"labels": [lab("selftest-order-0002", x, "no", cts="2026-12-18T09:00:00.000Z")]})
            st, _, body = http(f"/label/api/export?format=csv&task={T}", cookie1)
            rows = list(_csv.DictReader(_io.StringIO(body.decode())))
            eff = [r["answer"] for r in rows if r["coder"] == "selftest5" and r["effective"] == "True"]
            check("effective answer = latest server arrival (not client clock)", eff == ["no"], eff)

            # ---------------------------------------------------------------- CSV formula neutralisation
            post("/label/api/labels", c5, {"labels": [lab("selftest-formula-01", "@formula-item", "yes")]})
            body = http(f"/label/api/export?format=csv&task={T}", cookie1)[2].decode()
            unit = [label._csv_cell(v) for v in ("=1+1", "+1", "-1", "@a", "ok", 5)]
            check("CSV cells starting with = + - @ get a leading apostrophe",
                  ",'@formula-item," in body and ",@formula-item," not in body
                  and unit == ["'=1+1", "'+1", "'-1", "'@a", "ok", 5], unit)

            # ---------------------------------------------------------------- account change resets the buffer
            ctx = br.new_context(**dev)
            pg = signin(ctx, "selftest1")
            pg.wait_for_function("S.ready.length > 0", timeout=30000)
            n1 = pg.evaluate("tx('items','readonly', s => req(s.getAll())).then(a => a.length)")
            pg.goto(BASE + "/logout")
            pg.goto(BASE + "/login?next=/label/")     # /label/ itself now comes from the service worker cache
            pg.fill("#u", "selftest6"); pg.fill("#p", pw["selftest6"]); pg.click("button[type=submit]")
            pg.wait_for_url("**/label/")
            pg.wait_for_function("S.me && S.me.user === 'selftest6' && !S.filling", timeout=30000)
            time.sleep(2)
            coders = pg.evaluate("tx('items','readonly', s => req(s.getAll())).then(a => [...new Set(a.map(i => i.coder))])")
            check("account change: previous coder's buffer removed", n1 > 0 and set(coders) <= {"selftest6"}, f"{n1} items of selftest1 before; now {coders}")
            ctx.close()
            br.close()
    finally:
        stop_server(srv)
        R["server_tracebacks"] = (tmp / "server.log").read_text().count("Traceback")
        if not a.keep:
            shutil.rmtree(tmp, ignore_errors=True)
    check("no tracebacks in the server log", R["server_tracebacks"] == 0, R["server_tracebacks"])
    R["failed"] = fails
    R["n_checks"] = len(R["checks"])
    R["n_passed"] = sum(R["checks"].values())
    print(json.dumps({k: v for k, v in R.items() if k != "checks"}, indent=1))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
