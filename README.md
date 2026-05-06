# fetch-refs

Given a DOI, fetch the paper and emit its references as a markdown block ready to paste into Obsidian.

## Usage

```bash
python3 fetch_refs.py 10.1109/52.896248
python3 fetch_refs.py https://doi.org/10.1109/52.896248
python3 fetch_refs.py 10.1109/52.896248 > refs.md
```

Accepts bare DOIs, `doi:` prefix, or full `https://doi.org/...` URLs.

By default the tool resolves every bare-DOI reference through CrossRef so the output has full title/authors/year. That costs one API call per such ref but produces a readable bibliography.

## Flags

`--fast` — skip the per-reference lookups. Bare-DOI refs render as just a link. Use offline or when you only want a quick scan.

`--no-opencitations` — in `--fast` mode, also skip the OpenCitations existence check.

## How it works

1. Hit CrossRef for the parent DOI.
2. Read `message.reference[]`. Some entries are fully structured, some are bare DOIs, some are unstructured citation strings.
3. Default: look up each bare DOI in CrossRef to fill in metadata.
   `--fast`: optionally check OpenCitations to confirm citations exist.
4. Render markdown to stdout.

Stdlib only. No `pip install`.

## Tests

```bash
python3 -c "import tests.test_format as t; [getattr(t,n)() for n in dir(t) if n.startswith('test_')]; print('OK')"
```
