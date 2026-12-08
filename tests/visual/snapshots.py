"""Visual regression snapshots of the portal (docs/CODING_STANDARDS.md, section 11).

Renders the portal's key pages from the built-in sample data with a fixed clock,
in-process (no server, no network: outside requests such as web fonts are
blocked so every run renders the same way), and screenshots each page with
Playwright at a fixed viewport.

``shoot`` writes one PNG per page; ``compare`` fails when any page differs
between two folders beyond a small tolerance, and writes a diff image for each.

Usage::

    python -m tests.visual.snapshots shoot before/   (with PYTHONPATH pointing at main's src)
    python -m tests.visual.snapshots shoot after/
    python -m tests.visual.snapshots compare before/ after/ --diff diff/
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image, ImageChops
from playwright.sync_api import Route, sync_playwright

from pejip import portal
from pejip.portal.sample import SampleData

NOW = datetime(2026, 10, 5, 19, 0, tzinfo=UTC)
ORIGIN = "http://portal.test"
PAGES = {
    "home": "/",
    "opportunities": "/opportunities",
    "opportunity": "/opportunities/1",
    "companies": "/companies",
    "watchlist": "/watchlist",
    "search-health": "/search-health",
}
VIEWPORTS = {"desktop": (1280, 900), "mobile": (390, 844)}
# Share of pixels allowed to differ (anti-aliasing noise), per page.
TOLERANCE = 0.001


def _client() -> TestClient:
    app = FastAPI()
    app.include_router(portal.router(SampleData(clock=lambda: NOW), clock=lambda: NOW))
    return TestClient(app)


def shoot(out: Path) -> list[Path]:
    """Screenshot every page at every viewport into ``out``."""
    out.mkdir(parents=True, exist_ok=True)
    client = _client()

    def serve(route: Route) -> None:
        url = urlsplit(route.request.url)
        if f"{url.scheme}://{url.netloc}" != ORIGIN:
            route.abort()
            return
        path = url.path + (f"?{url.query}" if url.query else "")
        response = client.get(path)
        route.fulfill(
            status=response.status_code,
            body=response.content,
            headers={"content-type": response.headers.get("content-type", "text/html")},
        )

    written = []
    with sync_playwright() as pw:
        # CI installs Playwright's own Chromium; elsewhere a local one can be named.
        browser = pw.chromium.launch(executable_path=os.environ.get("VISUAL_CHROMIUM"))
        for view, (width, height) in VIEWPORTS.items():
            page = browser.new_page(viewport={"width": width, "height": height})
            page.route("**/*", serve)
            for name, path in PAGES.items():
                page.goto(ORIGIN + path)
                target = out / f"{name}-{view}.png"
                page.screenshot(path=str(target), full_page=True, animations="disabled")
                written.append(target)
            page.close()
        browser.close()
    return written


def difference(before: Path, after: Path, diff: Path) -> float:
    """Share of pixels that differ; 1.0 when the sizes differ. Writes the diff."""
    with Image.open(before) as old, Image.open(after) as new:
        if old.size != new.size:
            return 1.0
        delta = ImageChops.difference(old.convert("RGB"), new.convert("RGB"))
        red, green, blue = delta.split()
        mask = ImageChops.lighter(ImageChops.lighter(red, green), blue)
        changed = old.size[0] * old.size[1] - mask.histogram()[0]
        if changed:
            diff.parent.mkdir(parents=True, exist_ok=True)
            delta.save(diff)
        return changed / (old.size[0] * old.size[1])


def compare(before: Path, after: Path, diffs: Path) -> list[str]:
    """Pages that changed beyond the tolerance, or were added or removed."""
    names = sorted({p.name for p in before.glob("*.png")} | {p.name for p in after.glob("*.png")})
    changed = []
    for name in names:
        if not (before / name).exists() or not (after / name).exists():
            changed.append(f"{name}: added or removed")
            continue
        share = difference(before / name, after / name, diffs / name)
        if share > TOLERANCE:
            changed.append(f"{name}: {share:.2%} of pixels changed")
    return changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Portal visual regression")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("shoot").add_argument("out", type=Path)
    cmp = sub.add_parser("compare")
    cmp.add_argument("before", type=Path)
    cmp.add_argument("after", type=Path)
    cmp.add_argument("--diff", type=Path, default=Path("visual-diff"))
    args = parser.parse_args(argv)
    if args.command == "shoot":
        for path in shoot(args.out):
            print(path)
        return 0
    changed = compare(args.before, args.after, args.diff)
    for line in changed:
        print(f"Visual change: {line}")
    if changed:
        print(
            "If the change is intended, add the `visual-change` label after reviewing "
            "the before, after and diff images in the run's artifacts."
        )
        return 1
    print(f"No visual change across {len(list(args.after.glob('*.png')))} screenshots.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
