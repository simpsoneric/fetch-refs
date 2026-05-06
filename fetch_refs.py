"""Fetch a paper's references from a DOI and render them as markdown.

Usage: python fetch_refs.py <doi>
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Iterable

CROSSREF_WORK = "https://api.crossref.org/works/{doi}"
OPENCITATIONS_REFS = "https://opencitations.net/index/coci/api/v1/references/{doi}"
USER_AGENT = "fetch-refs/0.1 (mailto:simpson.eric@gmail.com)"


@dataclass
class Reference:
    authors: list[str] = field(default_factory=list)
    year: str | None = None
    title: str | None = None
    container: str | None = None
    volume: str | None = None
    issue: str | None = None
    pages: str | None = None
    doi: str | None = None
    unstructured: str | None = None

    @property
    def is_structured(self) -> bool:
        """Has enough metadata to render a meaningful citation. A bare DOI does not qualify."""
        return bool(self.title or (self.authors and self.year))


@dataclass
class Paper:
    doi: str
    title: str | None = None
    authors: list[str] = field(default_factory=list)
    year: str | None = None


def normalize_doi(raw: str) -> str:
    """Accept bare, doi:, or https://doi.org/ forms; return bare DOI."""
    s = raw.strip()
    for prefix in ("https://doi.org/", "http://doi.org/", "https://dx.doi.org/", "http://dx.doi.org/", "doi:"):
        if s.lower().startswith(prefix):
            s = s[len(prefix):]
            break
    return s.strip("/")


def _http_get_json(url: str, timeout: float = 15.0) -> dict | list:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    last_err: Exception | None = None
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise
            last_err = e
        except (urllib.error.URLError, TimeoutError) as e:
            last_err = e
        time.sleep(0.5 * (attempt + 1))
    assert last_err is not None
    raise last_err


def fetch_crossref(doi: str) -> dict:
    url = CROSSREF_WORK.format(doi=urllib.parse.quote(doi, safe="/"))
    payload = _http_get_json(url)
    assert isinstance(payload, dict)
    return payload["message"]


def fetch_opencitations_refs(doi: str) -> dict[str, dict]:
    """Return a map from cited DOI (lowercased) to the OpenCitations record."""
    url = OPENCITATIONS_REFS.format(doi=urllib.parse.quote(doi, safe="/"))
    try:
        payload = _http_get_json(url)
    except Exception as e:
        print(f"warning: OpenCitations lookup failed: {e}", file=sys.stderr)
        return {}
    out: dict[str, dict] = {}
    if isinstance(payload, list):
        for entry in payload:
            cited = (entry.get("cited") or "").lower().strip()
            if cited:
                out[cited] = entry
    return out


def _join_authors(crossref_authors: list[dict] | None) -> list[str]:
    if not crossref_authors:
        return []
    names: list[str] = []
    for a in crossref_authors:
        if "family" in a:
            given = a.get("given", "").strip()
            family = a.get("family", "").strip()
            names.append(f"{given} {family}".strip() if given else family)
        elif "name" in a:
            names.append(a["name"])
    return names


def _crossref_year(item: dict) -> str | None:
    for key in ("issued", "published", "published-print", "published-online"):
        parts = item.get(key, {}).get("date-parts")
        if parts and parts[0] and parts[0][0]:
            return str(parts[0][0])
    return None


def parse_paper(message: dict) -> Paper:
    title = (message.get("title") or [None])[0]
    return Paper(
        doi=message.get("DOI", ""),
        title=title,
        authors=_join_authors(message.get("author")),
        year=_crossref_year(message),
    )


def parse_reference(entry: dict) -> Reference:
    """Convert a Crossref reference entry into our typed shape."""
    doi = entry.get("DOI")
    doi = doi.lower() if doi else None
    author = entry.get("author")
    authors = [author] if isinstance(author, str) and author else []
    return Reference(
        authors=authors,
        year=entry.get("year"),
        title=entry.get("article-title") or entry.get("volume-title"),
        container=entry.get("journal-title"),
        volume=entry.get("volume"),
        issue=entry.get("issue"),
        pages=entry.get("first-page"),
        doi=doi,
        unstructured=entry.get("unstructured"),
    )


def enrich_with_opencitations(refs: list[Reference], oc_index: dict[str, dict]) -> None:
    """Confirm via OpenCitations; fall back to DOI placeholder so the ref isn't bare."""
    for ref in refs:
        if ref.is_structured or not ref.doi:
            continue
        if ref.doi in oc_index and not ref.title:
            ref.title = f"(cited DOI {ref.doi})"


def enrich_via_crossref_lookup(refs: list[Reference]) -> None:
    """For each DOI-only ref, fetch its CrossRef record to fill title/authors/year."""
    for ref in refs:
        if ref.is_structured or not ref.doi:
            continue
        try:
            msg = fetch_crossref(ref.doi)
        except Exception as e:
            print(f"warning: CrossRef lookup for {ref.doi} failed: {e}", file=sys.stderr)
            continue
        if not ref.title:
            t = msg.get("title")
            if t:
                ref.title = t[0]
        if not ref.authors:
            ref.authors = _join_authors(msg.get("author"))
        if not ref.year:
            ref.year = _crossref_year(msg)
        if not ref.container:
            cont = msg.get("container-title")
            if cont:
                ref.container = cont[0]


def _format_authors(authors: list[str], limit: int = 3) -> str:
    if not authors:
        return ""
    if len(authors) <= limit:
        return ", ".join(authors)
    return ", ".join(authors[:limit]) + ", et al."


def render_reference(idx: int, ref: Reference) -> str:
    if not ref.is_structured and ref.unstructured:
        return f"{idx}. > unstructured: {ref.unstructured.strip()}"

    parts: list[str] = []
    authors = _format_authors(ref.authors)
    year = f"({ref.year})" if ref.year else ""
    head = " ".join(p for p in (authors, year) if p)
    if head:
        parts.append(f"{head}.")
    if ref.title:
        parts.append(f"*{ref.title}*.")
    container_bits: list[str] = []
    if ref.container:
        container_bits.append(ref.container)
    if ref.volume:
        vol = ref.volume + (f"({ref.issue})" if ref.issue else "")
        container_bits.append(vol)
    if ref.pages:
        container_bits.append(f"p. {ref.pages}")
    if container_bits:
        parts.append(", ".join(container_bits) + ".")
    if ref.doi:
        parts.append(f"[{ref.doi}](https://doi.org/{ref.doi})")

    body = " ".join(parts).strip()
    if not body:
        body = "(no metadata)"
    return f"{idx}. {body}"


def render_markdown(parent: Paper, refs: list[Reference]) -> str:
    lines: list[str] = []
    title = parent.title or "(untitled)"
    lines.append(f"# References: {title}")
    lines.append("")
    meta_bits: list[str] = []
    if parent.authors:
        meta_bits.append(_format_authors(parent.authors, limit=5))
    if parent.year:
        meta_bits.append(f"({parent.year})")
    if meta_bits:
        lines.append(" ".join(meta_bits))
    lines.append(f"DOI: [{parent.doi}](https://doi.org/{parent.doi})")
    lines.append("")

    if not refs:
        lines.append("> No references deposited with CrossRef for this DOI.")
        return "\n".join(lines) + "\n"

    lines.append(f"## References ({len(refs)})")
    lines.append("")
    for i, ref in enumerate(refs, start=1):
        lines.append(render_reference(i, ref))
    return "\n".join(lines) + "\n"


def collect_references(message: dict) -> list[Reference]:
    raw_refs: Iterable[dict] = message.get("reference", []) or []
    return [parse_reference(r) for r in raw_refs]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch references for a DOI as markdown.")
    parser.add_argument("doi", help="DOI in any form: bare, doi:, or https://doi.org/...")
    parser.add_argument(
        "--fast",
        action="store_true",
        help="Skip per-reference CrossRef lookups. Bare-DOI refs render as just a link. Use offline or for quick scans.",
    )
    parser.add_argument(
        "--no-opencitations",
        action="store_true",
        help="In --fast mode, also skip the OpenCitations existence check.",
    )
    args = parser.parse_args(argv)

    doi = normalize_doi(args.doi)
    try:
        message = fetch_crossref(doi)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            print(f"error: DOI not found in CrossRef: {doi}", file=sys.stderr)
            return 1
        print(f"error: CrossRef request failed ({e.code}): {e.reason}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    parent = parse_paper(message)
    refs = collect_references(message)

    needs_fallback = any((not r.is_structured) and r.doi for r in refs)
    if refs and needs_fallback and not args.fast:
        enrich_via_crossref_lookup(refs)
    elif refs and needs_fallback and args.fast and not args.no_opencitations:
        oc_index = fetch_opencitations_refs(doi)
        if oc_index:
            enrich_with_opencitations(refs, oc_index)

    sys.stdout.write(render_markdown(parent, refs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
