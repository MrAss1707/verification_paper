#!/usr/bin/env python3
"""Preliminary run of refcheck.py with Crossref alone.

Use this only when OpenAlex, DataCite and doi.org cannot be reached. The matching
rules in refcheck.py are untouched. Two lookups are skipped:
  - OpenAlex search returns no candidates, so a real work that only OpenAlex holds
    is flagged. False flags can only go down in the full run.
  - A cited DOI that Crossref does not know is flagged as doi_not_found without
    asking DataCite or doi.org.

  python3 run_crossref_only.py refs.csv results_crossref_default.csv --mailto you@example.com --cache cache_crossref.json
"""
import refcheck

_get = refcheck.Fetcher.get_json


def get_json(self, url):
    if url.startswith("https://api.crossref.org/"):
        return _get(self, url)
    if url.startswith("https://api.openalex.org/"):
        return {"results": []}
    return {"_http_status": 404}


refcheck.Fetcher.get_json = get_json

if __name__ == "__main__":
    refcheck.main()
