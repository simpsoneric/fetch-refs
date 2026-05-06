"""Pure-function tests for fetch_refs. No network."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fetch_refs import (
    Paper,
    Reference,
    normalize_doi,
    parse_paper,
    parse_reference,
    render_markdown,
    render_reference,
)


def test_normalize_doi_bare():
    assert normalize_doi("10.1109/52.896248") == "10.1109/52.896248"


def test_normalize_doi_https():
    assert normalize_doi("https://doi.org/10.1109/52.896248") == "10.1109/52.896248"


def test_normalize_doi_doi_prefix():
    assert normalize_doi("doi:10.1109/52.896248") == "10.1109/52.896248"


def test_normalize_doi_dx():
    assert normalize_doi("https://dx.doi.org/10.1109/52.896248") == "10.1109/52.896248"


def test_normalize_doi_strips_whitespace_and_trailing_slash():
    assert normalize_doi("  https://doi.org/10.1109/52.896248/  ") == "10.1109/52.896248"


def test_parse_paper_pulls_title_authors_year():
    message = {
        "DOI": "10.1109/52.896248",
        "title": ["A reference model for requirements and specifications"],
        "author": [{"given": "C.A.", "family": "Gunter"}, {"given": "E.L.", "family": "Gunter"}],
        "issued": {"date-parts": [[2000]]},
    }
    paper = parse_paper(message)
    assert paper.title == "A reference model for requirements and specifications"
    assert paper.authors == ["C.A. Gunter", "E.L. Gunter"]
    assert paper.year == "2000"


def test_parse_reference_structured():
    entry = {
        "key": "bibs1",
        "DOI": "10.1145/225014.225016",
        "article-title": "deriving specifications from requirements",
        "author": "jackson",
        "year": "1995",
        "journal-title": "ICSE",
        "first-page": "15",
    }
    ref = parse_reference(entry)
    assert ref.doi == "10.1145/225014.225016"
    assert ref.authors == ["jackson"]
    assert ref.year == "1995"
    assert ref.title == "deriving specifications from requirements"
    assert ref.is_structured


def test_parse_reference_unstructured():
    entry = {"key": "b1", "unstructured": "Smith, J. 1987. Old Paper."}
    ref = parse_reference(entry)
    assert ref.unstructured == "Smith, J. 1987. Old Paper."
    assert not ref.is_structured


def test_render_reference_structured():
    ref = Reference(
        authors=["jackson"],
        year="1995",
        title="deriving specifications from requirements",
        container="ICSE",
        pages="15",
        doi="10.1145/225014.225016",
    )
    out = render_reference(1, ref)
    assert out.startswith("1. jackson (1995).")
    assert "*deriving specifications from requirements*" in out
    assert "ICSE" in out
    assert "p. 15" in out
    assert "[10.1145/225014.225016](https://doi.org/10.1145/225014.225016)" in out


def test_render_reference_unstructured_marked():
    ref = Reference(unstructured="Smith, J. 1987. Old Paper.")
    out = render_reference(2, ref)
    assert "unstructured" in out
    assert "Smith, J. 1987. Old Paper." in out


def test_render_markdown_no_refs_emits_note():
    paper = Paper(doi="10.0/x", title="T", authors=["A"], year="2020")
    out = render_markdown(paper, [])
    assert "No references deposited" in out
    assert "# References: T" in out


def test_render_markdown_golden():
    paper = Paper(
        doi="10.1109/52.896248",
        title="A reference model",
        authors=["C.A. Gunter", "E.L. Gunter"],
        year="2000",
    )
    refs = [
        Reference(authors=["jackson"], year="1995", title="deriving specs", doi="10.1145/x"),
        Reference(unstructured="Old citation string"),
    ]
    out = render_markdown(paper, refs)
    assert "# References: A reference model" in out
    assert "## References (2)" in out
    assert "1. jackson (1995). *deriving specs*. [10.1145/x](https://doi.org/10.1145/x)" in out
    assert "2. > unstructured: Old citation string" in out
