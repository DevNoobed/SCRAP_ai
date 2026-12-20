#!/usr/bin/env python3
"""Fetch training text into data/corpus/ — web pages, GitHub repos, local files.

Run on your server (stdlib only, no extra installs):

    # web pages (HTML -> clean text, obeys robots.txt)
    .venv/bin/python scrape.py https://example.com/docs/page.html
    .venv/bin/python scrape.py --file urls.txt

    # whole GitHub repos (source files only: .py .js .html .css .lua .luau ...)
    .venv/bin/python scrape.py --github centau/vide --github karpathy/nanoGPT

    # local files (copies them into the corpus; .html gets cleaned to text)
    .venv/bin/python scrape.py saved_page.html snippet.py

Afterwards just run ./train.sh — the tokenized data rebuilds automatically.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from pathlib import Path

USER_AGENT = "SCRAPai-trainer/1.0 (personal ML training corpus builder)"
MAX_PAGE_BYTES = 2 * 1024 * 1024

SKIP_TAGS = {
    "script", "style", "noscript", "svg", "canvas", "iframe", "head",
    "nav", "footer", "header", "form",
}
NEWLINE_TAGS = {
    "p", "div", "li", "ul", "ol", "table", "tr", "td", "th",
    "h1", "h2", "h3", "h4", "h5", "h6", "br", "section", "article",
    "pre", "blockquote", "dt", "dd",
}
SKIP_DIRS = {
    "node_modules", ".git", "vendor", "dist", "build", "target", ".venv",
    "venv", "coverage", "__pycache__", ".next", ".output", "out",
}
DEFAULT_CODE_EXTS = ".py,.js,.mjs,.html,.htm,.css,.lua,.luau"


class TextExtractor(HTMLParser):
    """Pull readable text out of HTML: drop nav/script junk, keep <pre> verbatim."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip_depth = 0
        self.pre_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP_TAGS:
            self.skip_depth += 1
        elif tag == "pre":
            self.pre_depth += 1
            self.parts.append("\n")
        elif tag in NEWLINE_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP_TAGS:
            self.skip_depth = max(0, self.skip_depth - 1)
        elif tag == "pre":
            self.pre_depth = max(0, self.pre_depth - 1)
            self.parts.append("\n")
        elif tag in NEWLINE_TAGS:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.skip_depth:
            return
        if self.pre_depth:
            self.parts.append(data)
        else:
            self.parts.append(re.sub(r"[ \t]+", " ", data))


def html_to_text(raw: bytes) -> str:
    for enc in ("utf-8", "latin-1"):
        try:
            source = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        return ""
    parser = TextExtractor()
    parser.feed(source)
    parser.close()
    text = "".join(parser.parts).replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return "\n".join(line.rstrip() for line in text.split("\n")).strip() + "\n"


def robots_allowed(url: str) -> bool:
    parts = urllib.parse.urlsplit(url)
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(f"{parts.scheme}://{parts.netloc}/robots.txt")
    try:
        rp.read()
    except Exception:
        return True  # can't read robots.txt -> don't block the user
    return rp.can_fetch(USER_AGENT, url)


def emit(out_dir: Path, name: str, text: str, budget: dict,
         min_chars: int = 120) -> bool:
    """Write text into the corpus if the size budget allows. Returns success."""
    text = text.strip()
    if len(text) < min_chars:
        return False
    if budget["bytes"] <= 0:
        return False
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", name).strip("-").lower()[:80] or "page"
    path = out_dir / f"{slug}.txt"
    n = 2
    while path.exists():
        path = out_dir / f"{slug}-{n}.txt"
        n += 1
    data = text.encode("utf-8", errors="replace")[: budget["bytes"]]
    path.write_bytes(data)
    budget["bytes"] -= len(data)
    return True


def fetch_url(url: str, out_dir: Path, budget: dict) -> bool:
    if not robots_allowed(url):
        print(f"  blocked by robots.txt: {url}")
        return False
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            ctype = resp.headers.get("Content-Type", "").lower()
            raw = resp.read(MAX_PAGE_BYTES)
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as e:
        print(f"  failed: {url} ({e})")
        return False
    if ctype and not ("html" in ctype or ctype.startswith("text/")):
        print(f"  skipped (not text: {ctype}): {url}")
        return False
    text = html_to_text(raw)
    name = urllib.parse.urlsplit(url).netloc + urllib.parse.urlsplit(url).path
    ok = emit(out_dir, name, text, budget)
    print(f"  {'saved' if ok else 'too small'}: {url}")
    return ok


def harvest_github(spec: str, out_dir: Path, exts: set[str], budget: dict,
                   max_file_kb: int) -> int:
    saved = 0
    with tempfile.TemporaryDirectory() as td:
        dest = Path(td) / "repo"
        url = f"https://github.com/{spec}.git"
        try:
            subprocess.run(
                ["git", "clone", "--depth", "1", "--quiet", url, str(dest)],
                check=True, capture_output=True, text=True, timeout=300,
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as e:
            msg = getattr(e, "stderr", "") or str(e)
            print(f"  clone failed for {spec}: {msg.strip()[:300]}")
            return 0
        prefix = spec.replace("/", "-").replace("_", "-")
        for f in sorted(dest.rglob("*")):
            if not f.is_file() or budget["bytes"] <= 0:
                continue
            rel = f.relative_to(dest)
            if any(p.lower() in SKIP_DIRS for p in rel.parts[:-1]):
                continue
            if any(p.startswith(".") for p in rel.parts):
                continue
            if f.suffix.lower() not in exts:
                continue
            if f.name.endswith((".min.js", ".min.css")):
                continue
            if f.stat().st_size > max_file_kb * 1024:
                continue
            raw = f.read_bytes()
            if b"\x00" in raw[:4096]:
                continue
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                try:
                    text = raw.decode("latin-1")
                except UnicodeDecodeError:
                    continue
            flat = "-".join(rel.parts)
            if emit(out_dir, f"{prefix}-{flat}", text, budget, min_chars=16):
                saved += 1
    return saved


def add_local(path: Path, out_dir: Path, budget: dict) -> bool:
    if out_dir in path.resolve().parents or path.resolve().parent == out_dir.resolve():
        print(f"  already in corpus, skipped: {path}")
        return False
    raw = path.read_bytes()
    if path.suffix.lower() in {".html", ".htm"}:
        text = html_to_text(raw)
    else:
        if b"\x00" in raw[:4096]:
            print(f"  binary, skipped: {path}")
            return False
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("latin-1", errors="replace")
    ok = emit(out_dir, path.stem, text, budget, min_chars=1)
    print(f"  {'saved' if ok else 'too small'}: {path}")
    return ok


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("targets", nargs="*",
                    help="URLs and/or local file paths")
    ap.add_argument("--file", action="append", default=[],
                    help="text file with one URL per line (# = comment)")
    ap.add_argument("--github", action="append", default=[], metavar="OWNER/REPO",
                    help="clone a public GitHub repo and harvest its source files")
    ap.add_argument("--out", default="data/corpus", help="output folder")
    ap.add_argument("--ext", default=DEFAULT_CODE_EXTS,
                    help=f"comma list of code extensions for --github (default {DEFAULT_CODE_EXTS})")
    ap.add_argument("--delay", type=float, default=1.0,
                    help="seconds between web fetches (be polite)")
    ap.add_argument("--max-total-mb", type=float, default=20.0,
                    help="stop writing after this much text")
    ap.add_argument("--max-file-kb", type=int, default=512,
                    help="skip single source files larger than this")
    args = ap.parse_args()

    urls: list[str] = []
    locals_: list[Path] = []
    for t in args.targets:
        if Path(t).exists():
            locals_.append(Path(t))
        elif t.startswith(("http://", "https://")):
            urls.append(t)
        else:
            sys.exit(f"not a URL and not an existing file: {t}")
    for f in args.file:
        for line in Path(f).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                urls.append(line)

    if not urls and not args.github and not locals_:
        ap.error("nothing to fetch — give URLs, --file, --github OWNER/REPO, or local files")

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    exts = {e.strip().lower() if e.strip().startswith(".") else "." + e.strip().lower()
            for e in args.ext.split(",") if e.strip()}
    budget = {"bytes": int(args.max_total_mb * 1024 * 1024)}
    saved = 0

    if urls:
        print(f"fetching {len(urls)} URL(s)...")
        for i, url in enumerate(urls):
            if fetch_url(url, out_dir, budget):
                saved += 1
            if i < len(urls) - 1:
                time.sleep(args.delay)

    for spec in args.github:
        print(f"github: {spec} ...")
        saved += harvest_github(spec, out_dir, exts, budget, args.max_file_kb)

    for path in locals_:
        if add_local(path, out_dir, budget):
            saved += 1

    used_mb = (args.max_total_mb * 1024 * 1024 - budget["bytes"]) / (1024 * 1024)
    print(f"\ndone: {saved} file(s) added to {out_dir} ({used_mb:.2f} MB)")
    if budget["bytes"] <= 0:
        print("note: size budget hit — raise --max-total-mb for more")
    if saved:
        print("next: ./train.sh  (tokens rebuild automatically)")


if __name__ == "__main__":
    main()
