"""Fetch public help-centre pages into data/sources/<dir>/sources.md (PLAN.md step 1).

  python3 scripts/fetch_sources.py data/sources/source_urls.json [--only uk_energy]

Each page is downloaded, stripped to visible text and capped, so the author model gets
industry realism only. These are public pages of real companies; the author is told not to
copy names, numbers or exact figures. Nothing from the benchmark is fetched.
Prints only per-page character counts.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
PER_PAGE = 7000
SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form", "button", "iframe"}


class Text(HTMLParser):
    """HTMLParser that extracts visible body text while skipping script/style elements."""
    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        """Track entry into ignored tags such as script, style, or noscript."""
        if tag in SKIP:
            self.skip += 1
        if tag in ("p", "li", "h1", "h2", "h3", "h4", "tr", "br", "div"):
            self.out.append("\n")

    def handle_endtag(self, tag):
        """Decrement skip depth when leaving an ignored HTML element."""
        if tag in SKIP and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        """Append visible character data outside skipped elements."""
        if not self.skip:
            self.out.append(data)


def page_text(url: str) -> str:
    """Fetch a web page and return normalized visible text."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        ctype = r.headers.get("Content-Type", "")
    if "pdf" in ctype or url.lower().endswith(".pdf"):
        return ""
    p = Text()
    p.feed(raw.decode("utf-8", errors="replace"))
    t = html.unescape("".join(p.out))
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in t.splitlines()]
    lines = [ln for ln in lines if len(ln) > 2]
    return "\n".join(lines)[:PER_PAGE]


def main() -> None:
    """CLI entrypoint for downloading reference company source pages."""
    ap = argparse.ArgumentParser()
    ap.add_argument("spec", type=Path)
    ap.add_argument("--only")
    a = ap.parse_args()
    spec = json.loads(a.spec.read_text())
    for d, entry in spec.items():
        if a.only and d != a.only:
            continue
        parts = [f"# Public help-centre reference material: {entry['title']}\n\n"
                 "Reference only. Do not copy names, phone numbers or exact figures.\n"]
        n = 0
        for url in entry["urls"]:
            try:
                t = page_text(url)
            except Exception as e:  # noqa: BLE001
                print(f"{d}: FAIL {url} ({type(e).__name__})")
                continue
            if len(t) < 800:
                print(f"{d}: SHORT {len(t)} {url}")
                continue
            n += 1
            parts.append(f"\n## Source {n}: {url}\n\n{t}\n")
            print(f"{d}: ok {len(t)} {url}")
        out = REPO / "data" / "sources" / d / "sources.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("".join(parts))
        print(f"{d}: {n} sources, {out.stat().st_size} bytes", file=sys.stderr)


if __name__ == "__main__":
    main()
