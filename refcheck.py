#!/usr/bin/env python3
"""
refcheck.py v2 - pre-registered reference-existence checker (Instrument 2).

Checks each reference in a CSV against Crossref, DataCite and OpenAlex using a
FIXED matching rule and writes one verdict per reference. Standard library only.

Input CSV columns (filled by hand during the ground-truth step):
  id, set (target|control), ref_type (journal|book|chapter|government|chinese|other),
  first_author (as cited; "Yip" or "Yip, P. S. F." or an organisation name; blank if none),
  year (as cited; "2019", "2019a", "in press"), title (as cited), doi (as cited, any form),
  ground_truth (A|B|C|D)

PRE-REGISTERED RULE (freeze before the run; record the git commit hash)
  A candidate record MATCHES the cited reference when ALL hold:
   T  title:  character similarity >= 0.90 against the record's title, or its
              title + subtitle, or main titles (text before ":", "?", " - ") in any
              pairing of cited and record. Main titles count only if >= 25 normalised
              characters (8 for CJK). Cited titles shorter than that need >= 0.98.
   Y  year:   cited year equals ANY listed date (issued, print, online), or is
              within +/-1 of the EARLIEST date. "2019a" -> 2019.
   A  author: cited surname matches the record's FIRST author: family name
              (compound allowed); given name only if exactly equal and the family
              field has 2+ words (a swapped Chinese name); display names in either
              order; organisations by similarity >= 0.9 or whole-word subset.
              Records with no authors fall back to the first editor; with neither,
              a cited author cannot be verified -> no match (author_unverifiable).
  Waivers (logged in `notes`): no cited year or no cited author -> criterion
  waived and T needs >= 0.95.
  Decision:
    cited DOI found (Crossref, then DataCite) and record matches  -> PASS doi_match
    cited DOI found but record fails                              -> FLAG doi_mismatch
    cited DOI resolves at doi.org but no metadata available       -> FLAG doi_exists_unverified
    cited DOI unknown everywhere                                  -> FLAG doi_not_found
    no DOI: any of top-5 Crossref + top-5 OpenAlex matches        -> PASS search_match
    title and year matched only author-less records               -> FLAG author_unverifiable
    otherwise                                                     -> FLAG not_found
    network failure after retries                                 -> ERROR (not cached; re-run)
  Sensitivity variant (--strict): T >= 0.95 on full title or title + subtitle only
  (no main-title variants), Y equal to a listed date, A on family name / last word
  of display name / organisation similarity only. Report default and strict side by side.

Known limits (route to human review; report as findings): romanisation variants
(Ye vs Yip), traditional vs simplified Chinese, translated titles, works not
indexed in any database (many government reports and Chinese-language sources).

Usage:
  python3 refcheck.py refs.csv results.csv --mailto you@link.cuhk.edu.hk
  python3 refcheck.py refs.csv results.csv --mailto ... --offline   # replay cache
"""
import argparse
import csv
import difflib
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

TITLE_THRESHOLD = 0.90
STRICT_THRESHOLD = 0.95
SHORT_THRESHOLD = 0.98
SHORT_LATIN = 25
SHORT_CJK = 8
YEAR_TOLERANCE = 1
ROWS = 5
PAUSE_SECONDS = 0.3
RETRIES = 3
BACKOFF_SECONDS = 2.0

_PUNCT = re.compile(r"[\W_]+", re.UNICODE)
_CJK = re.compile(r"[㐀-鿿豈-﫿]")
_YEAR = re.compile(r"(19|20)\d{2}")
_DOI_PREFIX = re.compile(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)


class FetchError(Exception):
    """Raised when an API cannot be reached after retries (never cached)."""

# ------------------------------------------------------------- normalising --


def normalise(text):
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", str(text)).lower()
    text = "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c))
    return " ".join(_PUNCT.sub(" ", text).split())


def is_cjk(text):
    return bool(_CJK.search(text or ""))


def normalise_doi(doi):
    d = _DOI_PREFIX.sub("", (doi or "").strip()).strip().rstrip(".,;").lower()
    return d if d.startswith("10.") else ""


def cited_year(text):
    m = _YEAR.search(text or "")
    return int(m.group(0)) if m else None


def cited_surname(text):
    """'Yip, P. S. F.' or 'Yip PSF' -> 'yip'; organisation names unchanged."""
    t = (text or "").strip()
    if "," in t:
        t = t.split(",")[0]
    else:
        parts = t.split()
        if len(parts) >= 2 and re.fullmatch(r"[A-Z]{1,4}\.?", parts[-1]):   # Vancouver style
            t = " ".join(parts[:-1])
    return normalise(t)


# ---------------------------------------------------------------- matching --


def _ratio(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def title_similarity(cited, record_title, record_subtitle="", strict=False):
    """Best character similarity over the pre-registered title variants.
    Strict mode uses only the full title and title + subtitle."""
    c = normalise(cited)
    variants = [(c, normalise(record_title))]
    if record_subtitle:
        variants.append((c, normalise(record_title + " " + record_subtitle)))
    if not strict:
        rec_main, cited_main = _main_title(record_title), _main_title(cited)
        if rec_main:                           # cited without the record's subtitle
            variants.append((c, rec_main))
        if cited_main:                         # cited with a subtitle the record lacks
            variants.append((cited_main, normalise(record_title)))
        if rec_main and cited_main:            # same main title, different subtitle (= class B)
            variants.append((cited_main, rec_main))
    return max(_ratio(a, b) for a, b in variants)


_SEPARATORS = (":", "?", " - ", " – ", "：", "？")


def _main_title(raw):
    """Normalised text before the first subtitle separator, if long enough to be specific."""
    raw = raw or ""
    cut = min((raw.find(s) for s in _SEPARATORS if s in raw), default=-1)
    if cut <= 0:
        return ""
    main = normalise(raw[:cut])
    return main if len(main) >= (SHORT_CJK if is_cjk(main) else SHORT_LATIN) else ""


def title_threshold(cited, strict, waived):
    if len(normalise(cited)) < (SHORT_CJK if is_cjk(cited) else SHORT_LATIN):
        return SHORT_THRESHOLD
    return STRICT_THRESHOLD if (strict or waived) else TITLE_THRESHOLD


def _word_edge(name, s):
    return name == s or name.startswith(s + " ") or name.endswith(" " + s)


def first_author_matches(cited, first, strict=False):
    """Compare a cited surname with the record's FIRST author only.
    Default: family name (compound allowed); given name only when it looks like a
    swapped surname (exactly equal, family has 2+ words); OpenAlex display names
    in either order; organisations by similarity or whole-word subset (2+ words).
    Strict: family name, or the last word of a display name, or organisation
    similarity >= 0.9 only."""
    c = cited_surname(cited)
    if not c or not first:
        return False
    if first.get("org"):
        org = normalise(first["org"])
        if _ratio(c, org) >= 0.9:
            return True
        if strict:
            return False
        ct, ot = set(c.split()), set(org.split())
        return (len(ct) >= 2 and ct <= ot) or (len(ot) >= 2 and ot <= ct)
    fam, giv = normalise(first.get("family")), normalise(first.get("given"))
    full = normalise(first.get("full"))
    if fam and _word_edge(fam, c):
        return True
    if not strict and giv and giv == c and len(fam.split()) >= 2:
        return True
    if full:
        if full == c or full.endswith(" " + c):
            return True
        if not strict and full.startswith(c + " "):   # surname-first display names
            return True
        if not strict and is_cjk(c) and full.replace(" ", "").startswith(c.replace(" ", "")):
            return True                                # Chinese name written as one string
    joined = [fam.replace(" ", "") + giv.replace(" ", ""),
              giv.replace(" ", "") + fam.replace(" ", "")]
    return is_cjk(c) and c.replace(" ", "") in joined


def year_matches(year, rec_years, strict=False):
    """Default: equal to any listed date, or within +/-1 of the EARLIEST date.
    Strict: equal to a listed date."""
    ys = sorted(int(y) for y in rec_years if y is not None)
    if not ys:
        return False
    if year in ys:
        return True
    return (not strict) and abs(year - ys[0]) <= YEAR_TOLERANCE


def evaluate(ref, rec, strict=False):
    """Return (matches, similarity, notes) for one candidate record."""
    notes = []
    year = cited_year(ref.get("year"))
    author = (ref.get("first_author") or "").strip()
    waived = False
    if year is None:
        notes.append("year_waived")
        waived = True
    if not author:
        notes.append("author_waived_uncited")
        waived = True
    sim = title_similarity(ref.get("title"), rec.get("title", ""), rec.get("subtitle", ""), strict)
    ok = sim >= title_threshold(ref.get("title"), strict, waived)
    if ok and year is not None:
        ok = year_matches(year, rec.get("years", []), strict)
    if ok and author:
        first = rec.get("first")
        if first is None:                      # no authors or editors listed: cannot verify
            notes.append("author_unverifiable")
            ok = False
        else:
            ok = first_author_matches(author, first, strict)
            if ok and first.get("role") == "editor":
                notes.append("matched_editor")
    return ok, sim, notes


# ------------------------------------------------------------------ fetch --


class Fetcher:
    """HTTP GET with retries and an on-disk cache of REAL answers only."""

    def __init__(self, mailto, cache_path=None, offline=False):
        self.mailto, self.cache_path, self.offline = mailto, cache_path, offline
        self.cache = {}
        if cache_path and os.path.exists(cache_path):
            with open(cache_path, encoding="utf-8") as f:
                self.cache = json.load(f)

    def get_json(self, url):
        if url in self.cache:
            return self.cache[url]
        if self.offline:
            raise FetchError("offline and not cached: " + url)
        # Email and key travel in headers only, so neither reaches the cache or results.
        headers = {"User-Agent": "refcheck/2.1 (mailto:%s)" % self.mailto}
        key = os.environ.get("OPENALEX_API_KEY", "").strip()
        if key and url.startswith("https://api.openalex.org/"):
            headers["Authorization"] = "Bearer " + key
        req = urllib.request.Request(url, headers=headers)
        for attempt in range(RETRIES):
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    data = {"_http_status": 404}      # a real answer: cache it
                    break
                err = "HTTP %d" % e.code              # 429 / 5xx: retry, never cache
            except (urllib.error.URLError, TimeoutError, ValueError) as e:
                err = str(e)
            time.sleep(BACKOFF_SECONDS * (2 ** attempt))
        else:
            raise FetchError(err + ": " + url)
        time.sleep(PAUSE_SECONDS)
        self.cache[url] = data
        return data

    def save(self):
        if self.cache_path:
            with open(self.cache_path, "w", encoding="utf-8") as f:
                json.dump(self.cache, f, ensure_ascii=False, indent=1)

# ---------------------------------------------------------------- records --


def _years_from_parts(*parts):
    ys = []
    for p in parts:
        dp = (p or {}).get("date-parts")
        if dp and dp[0] and dp[0][0]:
            ys.append(int(dp[0][0]))
    return ys


def crossref_record(item):
    authors = item.get("author") or []
    editors = item.get("editor") or []
    first = None
    if authors:
        a = next((x for x in authors if x.get("sequence") == "first"), authors[0])
        first = ({"org": a["name"]} if a.get("name") and not a.get("family")
                 else {"family": a.get("family", ""), "given": a.get("given", "")})
    elif editors:                              # edited books: fall back to the first editor
        e = editors[0]
        first = ({"org": e["name"], "role": "editor"} if e.get("name") and not e.get("family")
                 else {"family": e.get("family", ""), "given": e.get("given", ""), "role": "editor"})
    return {"source": "crossref", "doi": (item.get("DOI") or "").lower(),
            "title": (item.get("title") or [""])[0],
            "subtitle": (item.get("subtitle") or [""])[0] if item.get("subtitle") else "",
            "years": _years_from_parts(item.get("issued"), item.get("published-print"),
                                       item.get("published-online"), item.get("published")),
            "first": first}


def openalex_record(item):
    auths = item.get("authorships") or []
    first = None
    if auths:
        a = next((x for x in auths if x.get("author_position") == "first"), auths[0])
        name = (a.get("author") or {}).get("display_name") or ""
        if name:
            first = {"full": name}
    return {"source": "openalex", "doi": (item.get("doi") or "").replace("https://doi.org/", "").lower(),
            "title": item.get("display_name") or "", "subtitle": "",
            "years": [item.get("publication_year")], "first": first}


def datacite_record(attrs, doi):
    creators = attrs.get("creators") or []
    first = None
    if creators:
        c = creators[0]
        first = ({"family": c.get("familyName", ""), "given": c.get("givenName", "")}
                 if c.get("familyName") else {"org": c.get("name", "")})
    titles = attrs.get("titles") or [{}]
    return {"source": "datacite", "doi": doi, "title": titles[0].get("title", ""),
            "subtitle": "", "years": [attrs.get("publicationYear")], "first": first}


def lookup_doi(fetcher, doi):
    """Return (record or None, status) with status in found|exists_unverified|not_found."""
    q = urllib.parse.quote(doi, safe="/")
    data = fetcher.get_json("https://api.crossref.org/works/%s" % q)
    if "message" in data:
        return crossref_record(data["message"]), "found"
    data = fetcher.get_json("https://api.datacite.org/dois/%s" % q)
    attrs = (data.get("data") or {}).get("attributes")
    if attrs:
        return datacite_record(attrs, doi), "found"
    data = fetcher.get_json("https://doi.org/api/handles/%s" % q)
    if data.get("responseCode") == 1:
        return None, "exists_unverified"
    return None, "not_found"


def search(fetcher, ref):
    q = " ".join(x for x in (ref.get("title"), cited_surname(ref.get("first_author")),
                             str(cited_year(ref.get("year")) or "")) if x)
    cands = []
    data = fetcher.get_json("https://api.crossref.org/works?rows=%d&query.bibliographic=%s"
                            % (ROWS, urllib.parse.quote(q)))
    cands += [crossref_record(it) for it in ((data.get("message") or {}).get("items") or [])]
    data = fetcher.get_json("https://api.openalex.org/works?per-page=%d&search=%s"
                            % (ROWS, urllib.parse.quote(ref.get("title") or "")))
    cands += [openalex_record(it) for it in (data.get("results") or [])]
    return cands

# ------------------------------------------------------------------ check --


def check(fetcher, ref, strict=False):
    """Return dict: verdict, reason, matched (record or None), closest, closest_sim, notes."""
    out = {"matched": None, "closest": None, "closest_sim": 0.0, "notes": set()}
    unverifiable = []

    def consider(rec):
        ok, sim, notes = evaluate(ref, rec, strict)
        if sim > out["closest_sim"]:
            out["closest_sim"], out["closest"] = sim, rec
        if "author_unverifiable" in notes:
            unverifiable.append(rec)
        if ok and out["matched"] is None:
            out["matched"] = rec
            out["notes"].update(notes)
        return ok

    try:
        doi = normalise_doi(ref.get("doi"))
        if doi:
            rec, status = lookup_doi(fetcher, doi)
            if rec is not None and consider(rec):
                return {**out, "verdict": "PASS", "reason": "doi_match"}
            reason = {"found": "doi_mismatch", "exists_unverified": "doi_exists_unverified",
                      "not_found": "doi_not_found"}[status]
            found = any([consider(c) for c in search(fetcher, ref)])
            return {**out, "verdict": "FLAG",
                    "reason": reason + ("; work_found_by_search" if found else "")}
        if any([consider(c) for c in search(fetcher, ref)]):
            return {**out, "verdict": "PASS", "reason": "search_match"}
        return {**out, "verdict": "FLAG",
                "reason": "author_unverifiable" if unverifiable else "not_found"}
    except FetchError as e:
        return {**out, "verdict": "ERROR", "reason": "network: %s" % e}


def summarise(rows):
    def table(key):
        counts = {}
        for r in rows:
            k = (r["set"], r[key], r["verdict"])
            counts[k] = counts.get(k, 0) + 1
        print("\n%-8s %-12s %5s %5s %5s" % ("set", key, "FLAG", "PASS", "ERROR"))
        for s, g in sorted({(s, g) for s, g, _ in counts}):
            print("%-8s %-12s %5d %5d %5d" % (s, g, counts.get((s, g, "FLAG"), 0),
                  counts.get((s, g, "PASS"), 0), counts.get((s, g, "ERROR"), 0)))
    table("ground_truth")
    table("ref_type")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("input_csv")
    p.add_argument("output_csv")
    p.add_argument("--mailto", required=True, help="your email (polite API pool)")
    p.add_argument("--cache", default="refcheck_cache.json")
    p.add_argument("--offline", action="store_true", help="replay cached responses only")
    p.add_argument("--strict", action="store_true", help="pre-registered sensitivity variant")
    a = p.parse_args(argv)

    fetcher = Fetcher(a.mailto, a.cache, a.offline)
    with open(a.input_csv, newline="", encoding="utf-8-sig") as f:
        refs = list(csv.DictReader(f))
    out = []
    try:
        for i, ref in enumerate(refs, 1):
            r = check(fetcher, ref, a.strict)
            m, c = r["matched"] or {}, r["closest"] or {}
            out.append({**ref, "verdict": r["verdict"], "reason": r["reason"],
                        "notes": ";".join(sorted(r["notes"])),
                        "matched_source": m.get("source", ""), "matched_doi": m.get("doi", ""),
                        "matched_title": m.get("title", ""),
                        "closest_similarity": "%.3f" % r["closest_sim"],
                        "closest_doi": c.get("doi", ""), "closest_title": c.get("title", "")})
            print("[%d/%d] %s %s %s" % (i, len(refs), ref["id"], r["verdict"], r["reason"]),
                  file=sys.stderr)
    finally:
        fetcher.save()
    with open(a.output_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    summarise(out)
    if any(r["verdict"] == "ERROR" for r in out):
        print("\nSome references hit network errors; re-run to fill them in.", file=sys.stderr)


if __name__ == "__main__":
    main()

