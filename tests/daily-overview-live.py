"""Read the public pages used to navigate to the Rallybook daily board."""
from html.parser import HTMLParser
from urllib.parse import urljoin
from urllib.request import HTTPRedirectHandler, Request, build_opener

SITE = "https://rallybook-sports.pirat038038.workers.dev"
PAGES = {
    "/": ({"rallybook-home-sports-nav"}, {"/daily-overview.html"}),
    "/sports.html": ({"sports-overview-link"}, {"/daily-overview.html"}),
    "/daily-overview.html": ({"overview-date", "overview-rows", "quality-panel", "directory-load"}, {"/in-play.html"}),
    "/in-play.html": ({"inplay-table", "coverage"}, {"/daily-overview.html"}),
}


class NativeRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not req.full_url.endswith(".html") or newurl != req.full_url.removesuffix(".html"):
            raise RuntimeError(f"Unexpected redirect from {req.full_url} to {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Page(HTMLParser):
    def __init__(self, url):
        super().__init__()
        self.url = url
        self.ids = set()
        self.links = set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "a" and a.get("href"):
            self.links.add(urljoin(self.url, a["href"]))


def main():
    opener = build_opener(NativeRedirect())
    for path, (ids, links) in PAGES.items():
        req = Request(SITE + path, headers={"Cache-Control": "no-cache", "Accept": "text/html", "User-Agent": "Rallybook-Release-Check/1"})
        with opener.open(req, timeout=30) as res:
            if res.status != 200 or res.headers.get_content_type() != "text/html":
                raise RuntimeError(f"Invalid HTML response for {path}")
            body = res.read(2 * 1024 * 1024 + 1)
            if len(body) > 2 * 1024 * 1024:
                raise RuntimeError(f"Oversize HTML at {path}")
            page = Page(res.url)
            page.feed(body.decode("utf-8"))
        missing = (ids - page.ids) | ({SITE + p for p in links} - page.links)
        if missing:
            raise RuntimeError(f"{path} missing {sorted(missing)}")
        print(f"{path} → {page.url} HTTP 200, navigation verified")


if __name__ == "__main__":
    main()
