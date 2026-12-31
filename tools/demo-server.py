#!/usr/bin/env python3
"""A pretend FreshRSS with made-up feeds, for screenshots and trying the app
without a real account. Connect to http://127.0.0.1:8099, user "demo",
API password "demo". Everything resets when it stops.

  GET /demo/new?n=3   three new articles arrive
  GET /demo/break     every request fails until /demo/fix
  GET /demo/log       the edits received so far"""
import colorsys
import json
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

READ, STARRED = "user/-/state/com.google/read", "user/-/state/com.google/starred"
ALL = "user/-/state/com.google/reading-list"
FEEDS = [("Harbor Lights Journal", "Photography"), ("Slow Shutter", "Photography"), ("The Rack Shelf", "Homelab"),
         ("Quiet Fans", "Homelab"), ("Kernel Notes", "Linux"), ("Tiling Weekly", "Linux"), ("Crumb & Crust", "Kitchen")]
TITLES = [
    ["Four mornings at the same pier", "What a cheap prime taught me about waiting", "Fog is a free softbox"],
    ["Counting to thirty in the dark", "A tripod is a promise", "Long exposures without the math"],
    ["Labeling cables is an act of kindness", "One small server, two years later", "Backups you have actually restored"],
    ["Replacing the last loud fan", "How I measured idle power for a week", "Rubber feet, revisited"],
    ["Reading a stack trace from the bottom up", "What changed in this release", "Sleep states, explained slowly"],
    ["Three windows are enough", "Keyboard layers for people who forget", "A calmer status bar"],
    ["The overnight loaf", "Why your crust goes soft", "Weighing water & other small habits"]]
BODY = ("<p>%s is one of those things that looks simple until you try to explain it to someone else.</p>"
        "<p>I started with the obvious approach, wrote down what went wrong, and changed one thing at a time. "
        "Most of the changes made no difference. Two of them did, and they were not the two I expected.</p>"
        "<p>If you only take one idea from this: give it a week before you decide. The first day tells you what is "
        "new, and the seventh tells you what is useful.</p>")
HUES = [28, 205, 150, 260, 340, 185, 45]


def color(hue, saturation, lightness):
    return "#" + "".join(f"{round(c * 255):02x}" for c in colorsys.hls_to_rgb(hue / 360, lightness, saturation))


class Demo:
    def __init__(self):
        self.items, self.broken, self.log = [], False, []
        start = time.time()
        for n in range(int(sys.argv[2]) if len(sys.argv) > 2 else 126):
            self.add(start - 900 - n * 2700, read=n % 9 == 4, starred=n % 11 == 3)

    def add(self, when, read=False, starred=False):
        n = len(self.items)
        feed = (n * 3) % 7
        self.items.append({"id": f"tag:demo/{n:06d}", "feed": feed, "title": TITLES[feed][n // 7 % 3], "when": when,
                           "read": read, "starred": starred, "picture": n % 5 != 2})

    def stream(self, name):
        def fits(i):
            return (name == ALL or name == STARRED and i["starred"] or name == f"feed/{i['feed']}"
                    or name == f"user/-/label/{FEEDS[i['feed']][1]}")
        return sorted((i for i in self.items if fits(i)), key=lambda i: -i["when"])


demo = Demo()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)
        body = parse_qs(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode())
        if url.path == "/demo/new":
            for _ in range(int(query.get("n", ["1"])[0])):
                demo.add(time.time())
            return self.reply("OK")
        if url.path in ("/demo/break", "/demo/fix"):
            demo.broken = url.path == "/demo/break"
            return self.reply("OK")
        if url.path == "/demo/log":
            return self.reply("\n".join(demo.log))
        if url.path.startswith("/picture/"):
            n = int(url.path.split("/")[2])
            h = HUES[n % 7]
            return self.reply(f'<svg xmlns="http://www.w3.org/2000/svg" width="160" height="160"><rect width="160" height="160" '
                              f'fill="{color(h, .45, .72)}"/><circle cx="{40 + n * 37 % 80}" cy="52" r="20" fill="{color(h, .7, .9)}"/>'
                              f'<path d="M0 118L50 {70 + n % 4 * 9}L92 112L124 84L160 116V160H0Z" fill="{color(h, .38, .38)}"/></svg>',
                              kind="image/svg+xml")
        if demo.broken:
            return self.reply("broken on purpose", 503)
        path = url.path.split("/api/greader.php", 1)[-1]
        if path == "":
            return self.reply("OK")
        if path == "/accounts/ClientLogin":
            good = body.get("Email") == ["demo"] and body.get("Passwd") == ["demo"]
            return self.reply("Auth=demo/token\n") if good else self.reply("no", 401)
        if self.headers.get("Authorization") != "GoogleLogin auth=demo/token":
            return self.reply("no", 401)
        path = path.removeprefix("/reader/api/0/")
        if path == "token":
            return self.reply("edit")
        if path == "subscription/list":
            return self.reply(json.dumps({"subscriptions": [
                {"id": f"feed/{n}", "title": title, "htmlUrl": "https://example.com/",
                 "categories": [{"id": f"user/-/label/{label}", "label": label}]} for n, (title, label) in enumerate(FEEDS)]}))
        if path == "unread-count":
            names = [ALL] + [f"feed/{n}" for n in range(7)] + [f"user/-/label/{c}" for c in {c for _, c in FEEDS}]
            return self.reply(json.dumps({"unreadcounts": [
                {"id": n, "count": sum(not i["read"] for i in demo.stream(n))} for n in names]}))
        if path.startswith("stream/contents/"):
            items = [i for i in demo.stream(unquote(path[len("stream/contents/"):])) if not (READ in query.get("xt", []) and i["read"])]
            start, count = int(query.get("c", ["0"])[0]), int(query.get("n", ["20"])[0])
            page = {"items": [self.article(i) for i in items[start:start + count]]}
            if start + count < len(items):
                page["continuation"] = str(start + count)
            return self.reply(json.dumps(page))
        if path == "edit-tag":
            demo.log.append(f"edit {body}")
            for i in demo.items:
                if i["id"] in body.get("i", []):
                    for key, tag in (("read", READ), ("starred", STARRED)):
                        i[key] = (i[key] or tag in body.get("a", [])) and tag not in body.get("r", [])
            return self.reply("OK")
        if path == "mark-all-as-read":
            demo.log.append(f"mark all {body}")
            for i in demo.stream(body["s"][0]):
                i["read"] = i["read"] or i["when"] * 1e6 <= int(body["ts"][0])
            return self.reply("OK")
        self.reply("?", 404)

    do_POST = do_GET

    def article(self, i):
        n = int(i["id"][-6:])
        picture = f'<img src="http://{self.headers["Host"]}/picture/{n}">' if i["picture"] else ""
        return {"id": i["id"], "title": i["title"], "published": int(i["when"]), "author": "Demo Writer",
                "canonical": [{"href": f"https://example.com/{n}"}],
                "origin": {"streamId": f"feed/{i['feed']}", "title": FEEDS[i["feed"]][0]},
                "categories": [tag for key, tag in (("read", READ), ("starred", STARRED)) if i[key]],
                "summary": {"content": picture + BODY % i["title"]}}

    def reply(self, text, status=200, kind="text/plain; charset=utf-8"):
        data = text.encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8099
    print(f"demo FreshRSS on http://127.0.0.1:{port}  user: demo  API password: demo", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
