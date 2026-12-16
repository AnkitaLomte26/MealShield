"""Explicit-run FDA source preparation; no network activity on import.

The resulting complete source cache is local evaluation input and must stay out
of distributed archives. Parsing creates a versioned canonical plain-text view
of the page; it is not a claim to preserve original HTML whitespace/layout.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler


ROOT = Path(__file__).resolve().parent
MAX_BYTES = 5 * 1024 * 1024
SOCKET_TIMEOUT_SECONDS = 15
TOTAL_TIMEOUT_SECONDS = 40
CANONICALIZATION = "mealshield-fda-html-v1"


class SourcePreparationError(RuntimeError):
    """A source could not be fetched or confidently parsed."""


@dataclass
class Element:
    tag: str
    attrs: dict[str, str]
    children: list = field(default_factory=list)


VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
IGNORE = {"script", "style", "noscript", "nav", "footer", "form", "button", "svg", "iframe", "template", "aside"}
BLOCK = {"p", "div", "section", "article", "main", "h1", "h2", "h3", "h4", "h5", "h6", "li", "ul", "ol", "dl", "dt", "dd", "figure", "figcaption", "blockquote"}


class FDAHTMLParser(HTMLParser):
    """Small inert tree parser. It neither executes HTML nor loads subresources."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Element("root", {})
        self.stack = [self.root]
        self.node_count = 0

    def handle_starttag(self, tag, attrs):
        self.node_count += 1
        if self.node_count > 100_000 or len(self.stack) > 200:
            raise SourcePreparationError("HTML structure exceeds parser limits.")
        node = Element(tag, dict(attrs))
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def _walk(node):
    if isinstance(node, Element):
        yield node
        for child in node.children:
            yield from _walk(child)


def _plain(node):
    if isinstance(node, str):
        # Entity decoding was performed by HTMLParser. Normalize HTML layout
        # whitespace, not lexical content, spelling, case, or punctuation.
        return re.sub(r"\s+", " ", node)
    if node.tag in IGNORE or node.attrs.get("aria-hidden") == "true" or "hidden" in node.attrs:
        return ""
    body = "".join(_plain(child) for child in node.children)
    if node.tag == "br":
        return "\n"
    if node.tag in {"td", "th"}:
        return body.strip() + " | "
    if node.tag == "tr":
        return "\n" + body.rstrip(" |") + "\n"
    if node.tag == "table":
        return "\n" + body + "\n"
    if node.tag in BLOCK:
        return "\n" + body + "\n"
    return body


def _canonical(node):
    return "\n".join(line.strip() for line in _plain(node).splitlines() if line.strip())


def extract_announcement(html: str, expected_year: str | None = None):
    """Return canonical text and parsing notes, or fail without fallback."""
    parser = FDAHTMLParser()
    parser.feed(html)
    parser.close()
    candidates = []
    for node in _walk(parser.root):
        # Explicit content landmarks only. Never silently accept entire body.
        if node.tag in {"article", "main"} or node.attrs.get("role") == "main" or node.attrs.get("id") in {"main-content", "main"}:
            text = _canonical(node)
            if re.search(r"company\s+announcement", text, re.I) and re.search(r"recall", text, re.I):
                candidates.append((len(text), node.tag, text))
    if not candidates:
        raise SourcePreparationError("No recognized main/article region containing a company recall announcement. FDA page layout may have changed; inspect the page manually.")
    # A page may nest article inside main; use the smallest adequate region to
    # exclude navigation while keeping the article's headings and tables.
    candidates.sort(key=lambda item: item[0])
    _, tag, text = candidates[0]
    if len(text) < 180:
        raise SourcePreparationError("Announcement is unexpectedly short; refusing a possibly truncated source.")
    if not re.search(r"\b(?:lot(?:s)?|UPC|best[ -]by|best\s+before|expiration)\b", text, re.I):
        raise SourcePreparationError("No product-identification signal found in announcement text.")
    if not re.search(r"\b(?:19|20)\d{2}\b", text):
        raise SourcePreparationError("No four-digit date year found; source may be incomplete.")
    if expected_year and expected_year not in text:
        raise SourcePreparationError("Fixture publication year is absent; verify whether the linked page changed.")
    if re.search(r"access denied|request rejected|verify you are human|captcha", text, re.I):
        raise SourcePreparationError("Source appears to contain a blocking/interstitial page.")
    return text, [
        f"Selected {tag} content landmark; deterministic HTML entity decoding and whitespace canonicalization applied.",
        "Mechanical checks do not establish complete recall scope. Inspect text and tables against the linked page before approving extraction.",
        "Table cells are separated with |; merged cells, images, footnotes and layout-dependent relationships may need manual review.",
    ]


def verify_fda_url(url: str):
    parts = urlparse(url)
    if parts.scheme != "https" or parts.hostname not in {"fda.gov", "www.fda.gov"} or parts.username or parts.password or parts.port not in {None, 443}:
        raise SourcePreparationError("Only HTTPS fda.gov/www.fda.gov URLs without credentials are permitted.")
    return url


class FDARedirectHandler(HTTPRedirectHandler):
    max_redirections = 5
    max_repeats = 2

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        verify_fda_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_notice(record: dict):
    url = verify_fda_url(record["url"])
    started = time.monotonic()
    request = Request(url, headers={"User-Agent": "MealShield-Research-Prototype/0.1 (explicit local source preparation)", "Accept": "text/html", "Accept-Encoding": "identity"})
    opener = build_opener(FDARedirectHandler())
    with opener.open(request, timeout=SOCKET_TIMEOUT_SECONDS) as response:
        final_url = verify_fda_url(response.geturl())
        if response.status != 200:
            raise SourcePreparationError(f"Unexpected HTTP status {response.status}.")
        if response.headers.get_content_type() not in {"text/html", "application/xhtml+xml"}:
            raise SourcePreparationError("Source is not an HTML announcement.")
        encoding_header = response.headers.get("Content-Encoding", "identity").lower()
        if encoding_header not in {"", "identity"}:
            raise SourcePreparationError("Unexpected compressed response; refusing unbounded decompression.")
        content_length = response.headers.get("Content-Length")
        if content_length and int(content_length) > MAX_BYTES:
            raise SourcePreparationError("Source exceeds 5 MiB download limit.")
        chunks, size = [], 0
        while True:
            if time.monotonic() - started > TOTAL_TIMEOUT_SECONDS:
                raise SourcePreparationError("Source exceeded total download time budget.")
            block = response.read(min(65536, MAX_BYTES + 1 - size))
            if not block:
                break
            size += len(block)
            if size > MAX_BYTES:
                raise SourcePreparationError("Source exceeds 5 MiB download limit.")
            chunks.append(block)
        raw = b"".join(chunks)
        charset = response.headers.get_content_charset() or "utf-8"
    html = raw.decode(charset, errors="strict")
    text, warnings = extract_announcement(html, record["published_date"][:4])
    result = dict(record)
    result.update(text=text, snapshot_is_excerpt=False, snapshot_is_joined_excerpts=False,
                  snapshot_scope="Canonical text from the selected FDA announcement content landmark; inspect source layout and linked attachments separately.",
                  final_url=final_url, fetched_at_utc=datetime.now(timezone.utc).isoformat(),
                  text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
                  html_sha256=hashlib.sha256(raw).hexdigest(), source_bytes=len(raw),
                  canonicalization=CANONICALIZATION, preparation_warnings=warnings,
                  review_required=True)
    return result


def self_test():
    html = '''<html><body><nav>NOT SOURCE</nav><main><h1>Sample recall</h1>
    <h2>Company Announcement</h2><p>January 5, 2024. This entirely synthetic
    announcement is written for the parser test only. It identifies Example
    Beans and contains enough explanatory text to exercise truncation checks.</p>
    <table><tr><th>UPC</th><th>Lot</th></tr><tr><td>000000000000</td><td>A01</td></tr></table>
    <p>Best by: 01/30/2024 &amp; no additional lots.</p><script>DO NOT EXECUTE</script>
    </main><footer>NOT SOURCE FOOTER</footer></body></html>'''
    text, warnings = extract_announcement(html, "2024")
    assert "000000000000 | A01" in text
    assert "01/30/2024 & no additional lots." in text
    assert "NOT SOURCE" not in text and "DO NOT EXECUTE" not in text
    assert warnings
    for bad in ["<html><body>Company Announcement recall lot 2024</body></html>", "<main><h2>Company Announcement</h2>Recall lot 2024</main>"]:
        try:
            extract_announcement(bad)
        except SourcePreparationError:
            pass
        else:
            raise AssertionError("Expected incomplete or unrecognized structure to fail.")
    for bad_url in ["http://www.fda.gov/test", "https://fda.gov.example.com/test", "https://user@www.fda.gov/test", "https://example.com/test"]:
        try:
            verify_fda_url(bad_url)
        except SourcePreparationError:
            pass
        else:
            raise AssertionError("Expected off-policy URL to fail.")
    assert verify_fda_url("https://www.fda.gov/safety/example")
    print("Synthetic parser and URL-policy self-test passed. No network requests made.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["development", "evaluation", "all"], default="development")
    parser.add_argument("--output", type=Path, default=ROOT / "outputs" / "full_notices.json")
    parser.add_argument("--self-test", action="store_true", help="Run synthetic parser tests only; no network access.")
    args = parser.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    records = json.loads((ROOT / "data" / "official_notices.json").read_text(encoding="utf-8"))
    selected = [n for n in records if args.split == "all" or n["split"] == args.split]
    if not selected:
        print("ERROR: No source notices selected.", file=sys.stderr)
        return 1
    print(f"Fetching {len(selected)} official source pages for {args.split}. Complete source cache is local-only; exclude it from submission archives.")
    prepared = []
    for record in selected:
        try:
            prepared.append(fetch_notice(record))
            print(f"Prepared {record['id']}; source inspection still required.")
        except Exception as exc:
            print(f"ERROR for {record['id']}: {type(exc).__name__}: {exc}", file=sys.stderr)
            print("No cache written or replaced. No excerpt fallback was used.", file=sys.stderr)
            return 1
    output = args.output.resolve()
    allowed = (ROOT / "outputs").resolve()
    if not output.is_relative_to(allowed) or output.suffix.lower() != ".json":
        print("ERROR: Source cache output must be a .json file inside the project's outputs directory.", file=sys.stderr)
        return 1
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(prepared, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(output)
    print(f"Saved {len(prepared)} source records to {output}. Source hashes and retrieval timestamps recorded.")
    print("Review extracted text and table relationships before using or approving any model extraction. No extraction benchmark has been run.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
