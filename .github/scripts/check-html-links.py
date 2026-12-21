#!/usr/bin/env python3
"""Verify local/relative links in HTML files resolve to files in the repo."""

from __future__ import annotations

import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[2]
SKIP_SCHEMES = {
    "http",
    "https",
    "mailto",
    "tel",
    "javascript",
    "data",
    "blob",
    "about",
}
LINK_ATTRS = {"href", "src", "poster", "action", "cite"}
PLACEHOLDER_MARKERS = ("{{", "}}", "{%", "%}", "${", "<%", "%>")
INDEX_NAMES = ("index.html", "index.htm")


class LinkCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, value in attrs:
            if value is None:
                continue
            attr = name.lower()
            if attr in LINK_ATTRS:
                self.links.append((attr, value))
            elif attr == "srcset":
                for candidate in value.split(","):
                    url = candidate.strip().split()[0] if candidate.strip() else ""
                    if url:
                        self.links.append(("srcset", url))


def is_placeholder(url: str) -> bool:
    return any(marker in url for marker in PLACEHOLDER_MARKERS)


def should_skip(url: str) -> bool:
    stripped = url.strip()
    if not stripped or stripped.startswith("#"):
        return True
    if is_placeholder(stripped):
        return True
    parsed = urlsplit(stripped)
    scheme = parsed.scheme.lower()
    if scheme in SKIP_SCHEMES:
        return True
    if stripped.startswith("//"):
        return True
    return False


def local_path(url: str) -> str | None:
    stripped = url.strip()
    parsed = urlsplit(stripped)
    path = unquote(parsed.path)
    if path == "":
        return None
    return path


def resolve_target(html_file: Path, path: str) -> Path:
    if path.startswith("/"):
        candidate = (ROOT / path.lstrip("/")).resolve()
    else:
        candidate = (html_file.parent / path).resolve()
    return candidate


def existing_target(candidate: Path, original_path: str) -> Path | None:
    try:
        candidate.relative_to(ROOT)
    except ValueError:
        return None

    if candidate.is_file():
        return candidate

    directory_like = original_path.endswith("/") or candidate.is_dir() or not candidate.suffix
    search_dirs = []
    if candidate.is_dir():
        search_dirs.append(candidate)
    elif directory_like:
        search_dirs.append(candidate)

    for directory in search_dirs:
        for index_name in INDEX_NAMES:
            index_file = directory / index_name
            if index_file.is_file():
                return index_file

    if not original_path.endswith("/") and not candidate.suffix:
        html_file = candidate.with_suffix(".html")
        if html_file.is_file():
            return html_file

    return None


def iter_html_files() -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if ".git" in path.parts:
            continue
        if path.suffix.lower() in {".html", ".htm"}:
            files.append(path)
    return sorted(files)


def main() -> int:
    html_files = iter_html_files()
    if not html_files:
        print("No HTML files found.")
        return 0

    failures: list[str] = []
    checked = 0

    for html_file in html_files:
        parser = LinkCollector()
        parser.feed(html_file.read_text(encoding="utf-8", errors="replace"))
        rel = html_file.relative_to(ROOT)
        for attr, raw in parser.links:
            if should_skip(raw):
                continue
            path = local_path(raw)
            if path is None:
                continue
            checked += 1
            target = resolve_target(html_file, path)
            found = existing_target(target, path)
            if found is None:
                failures.append(f"{rel}: {attr}={raw!r} does not resolve to a local file")
            else:
                print(f"OK  {rel}: {attr}={raw!r} -> {found.relative_to(ROOT)}")

    print(f"Checked {checked} local/relative link(s) in {len(html_files)} HTML file(s).")
    if failures:
        print("Broken local links:", file=sys.stderr)
        for item in failures:
            print(f"  {item}", file=sys.stderr)
        return 1
    print("All local/relative HTML links resolve.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
