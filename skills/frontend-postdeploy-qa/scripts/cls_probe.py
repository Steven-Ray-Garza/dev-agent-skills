#!/usr/bin/env python3
"""Measure first-load layout shift (CLS) with the main scripts delayed.

Usage: cls_probe.py TARGET [--widths 1135,1280] [--height 800] [--delay-ms 400]
                    [--settle-ms 600] [--max-cls 0.01]
TARGET is an http or https URL, or an existing directory that is served on a local port.
Every script request is delayed by --delay-ms. The page is read only after the
load event plus --settle-ms, so slow multi-script pages finish hydrating first.
Exit codes: 0 every width at or under the limit (also for --help), 1 a width is
over the limit, 2 usage error, bad target or Playwright unavailable (report
UNVERIFIED, tool unavailable).
"""
import argparse
import functools
import http.server
import os
import sys
import threading
import time

INIT = (
    "window.__cls=0;window.__src=[];"
    "new PerformanceObserver(function(l){l.getEntries().forEach(function(e){"
    "if(!e.hadRecentInput){window.__cls+=e.value;"
    "(e.sources||[]).forEach(function(s){window.__src.push(s.node?s.node.nodeName+'#'+(s.node.id||''):'?')})}})})"
    ".observe({type:'layout-shift',buffered:true});"
)


def serve(directory):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args, **kwargs):
            return None

    handler = functools.partial(Quiet, directory=directory)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d/" % srv.server_address[1]


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("target")
    ap.add_argument("--widths", default="1135,1280")
    ap.add_argument("--height", type=int, default=800)
    ap.add_argument("--delay-ms", type=int, default=400)
    ap.add_argument("--settle-ms", type=int, default=600)
    ap.add_argument("--max-cls", type=float, default=0.01)
    try:
        a = ap.parse_args(argv)
        widths = [int(w) for w in a.widths.split(",") if w]
    except SystemExit as exc:
        return 0 if exc.code == 0 else 2
    except ValueError:
        return 2
    if not (a.target.startswith("http://") or a.target.startswith("https://") or os.path.isdir(a.target)):
        print("target must be an http(s) URL or an existing directory: %s" % a.target)
        return 2
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("UNVERIFIED (tool unavailable): playwright is not installed")
        return 2
    srv = None
    url = a.target
    if os.path.isdir(a.target):
        srv, url = serve(os.path.abspath(a.target))
    over = False
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for w in widths:
                page = browser.new_page(viewport={"width": w, "height": a.height})
                page.add_init_script(INIT)
                page.route("**/*.js", lambda r: (time.sleep(a.delay_ms / 1000.0), r.continue_()))
                page.goto(url)
                page.wait_for_load_state("load")
                page.wait_for_timeout(a.settle_ms)
                cls = page.evaluate("window.__cls")
                src = sorted(set(page.evaluate("window.__src")))
                verdict = "ok" if cls <= a.max_cls else "OVER"
                over = over or cls > a.max_cls
                print("width=%d cls=%.4f %s sources=%s" % (w, cls, verdict, ",".join(src)))
                page.close()
            browser.close()
    finally:
        if srv:
            srv.shutdown()
            srv.server_close()
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
