"""Offline tests for refcheck.py v2 (no network). Includes every case raised in review."""
import os
import json
import unittest

import refcheck as rc

rc.BACKOFF_SECONDS = 0
rc.PAUSE_SECONDS = 0


class FakeFetcher:
    """Canned API answers by URL prefix; `fail` simulates an unreachable API."""

    def __init__(self, crossref_doi=None, crossref_items=(), openalex_items=(),
                 datacite=None, handles=(), fail=False):
        self.mailto = "test@example.com"
        self.crossref_doi = crossref_doi or {}
        self.crossref_items = list(crossref_items)
        self.openalex_items = list(openalex_items)
        self.datacite = datacite or {}
        self.handles = set(handles)
        self.fail = fail
        self.urls = []

    def get_json(self, url):
        self.urls.append(url)
        if self.fail:
            raise rc.FetchError("HTTP 429")
        if url.startswith("https://api.crossref.org/works/"):
            doi = url.split("/works/")[1].split("?")[0]
            rec = self.crossref_doi.get(doi)
            return {"message": rec} if rec else {"_http_status": 404}
        if url.startswith("https://api.crossref.org/works?"):
            return {"message": {"items": self.crossref_items}}
        if url.startswith("https://api.openalex.org/works?"):
            return {"results": self.openalex_items}
        if url.startswith("https://api.datacite.org/dois/"):
            doi = url.split("/dois/")[1]
            a = self.datacite.get(doi)
            return {"data": {"attributes": a}} if a else {"_http_status": 404}
        if url.startswith("https://doi.org/api/handles/"):
            doi = url.split("/handles/")[1]
            return {"responseCode": 1} if doi in self.handles else {"responseCode": 100}
        raise AssertionError(url)


def cr(doi, title, year, authors, subtitle=None, **dates):
    item = {"DOI": doi, "title": [title], "issued": {"date-parts": [[year]]},
            "author": authors}
    if subtitle:
        item["subtitle"] = [subtitle]
    for k, v in dates.items():
        item[k.replace("_", "-")] = {"date-parts": [[v]]}
    return item


REAL = cr("10.1000/real", "Marriage and fertility decline in Hong Kong", 2019,
          [{"family": "Yip", "given": "Paul", "sequence": "first"}, {"family": "Lam", "sequence": "additional"}])


def ref(**kw):
    base = {"id": "T01", "set": "target", "ref_type": "journal", "first_author": "Yip",
            "year": "2019", "title": "Marriage and fertility decline in Hong Kong",
            "doi": "", "ground_truth": "A"}
    base.update(kw)
    return base


class Titles(unittest.TestCase):
    def test_identical(self):
        self.assertEqual(rc.title_similarity("A long enough title about fertility", "a long enough title about fertility"), 1.0)

    def test_words_contained_in_longer_title_do_not_match(self):
        s = rc.title_similarity("Fertility decline in Hong Kong",
                                "Marriage, housing costs and fertility decline in Hong Kong families")
        self.assertLess(s, 0.9)

    def test_cited_main_title_equals_record_main_title(self):
        s = rc.title_similarity("Fertility decline in Hong Kong",
                                "Fertility decline in Hong Kong: marriage, employment and housing costs")
        self.assertEqual(s, 1.0)   # same main title; author and year must still match

    def test_two_words_vs_long_title_low(self):
        self.assertLess(rc.title_similarity("Hong Kong", "Suicide prevention in Hong Kong youth"), 0.6)

    def test_short_title_needs_near_exact(self):
        self.assertEqual(rc.title_threshold("Fertility", False, False), rc.SHORT_THRESHOLD)

    def test_cited_subtitle_vs_record_subtitle_field(self):
        s = rc.title_similarity("Ultra-low fertility in East Asia: causes and policy responses",
                                "Ultra-low fertility in East Asia", "Causes and policy responses")
        self.assertGreaterEqual(s, 0.95)

    def test_cited_subtitle_vs_record_main_title_only(self):
        s = rc.title_similarity("Ultra-low fertility in East Asia: causes and policy responses",
                                "Ultra-low fertility in East Asia")
        self.assertGreaterEqual(s, 0.95)

    def test_typo_plus_subtitle(self):
        s = rc.title_similarity("Ultra-low fertilty in East Asia: causes", "Ultra-low fertility in East Asia")
        self.assertGreaterEqual(s, 0.9)

    def test_chinese(self):
        self.assertGreaterEqual(rc.title_similarity("香港生育率下降的原因", "香港生育率下降的原因。"), 0.95)
        self.assertLess(rc.title_similarity("香港生育率下降的原因", "內地城市住房政策研究"), 0.5)


class Authors(unittest.TestCase):
    def test_second_author_cited_as_first_fails(self):
        self.assertFalse(rc.first_author_matches("Lam", {"family": "Yip", "given": "Paul"}))

    def test_comma_initials(self):
        self.assertTrue(rc.first_author_matches("Yip, P. S. F.", {"family": "Yip", "given": "Paul S. F."}))

    def test_openalex_surname_first_order(self):
        self.assertTrue(rc.first_author_matches("Yip", {"full": "Yip Siu-fai"}))

    def test_openalex_western_order(self):
        self.assertTrue(rc.first_author_matches("Yip", {"full": "Paul S. F. Yip"}))

    def test_crossref_swapped_family_given(self):
        self.assertTrue(rc.first_author_matches("Yip", {"family": "Siu Fai", "given": "Yip"}))

    def test_compound_surname(self):
        self.assertTrue(rc.first_author_matches("Au Yeung", {"full": "Ka Ming Au Yeung"}))

    def test_cjk_full_name(self):
        self.assertTrue(rc.first_author_matches("葉兆輝", {"family": "葉", "given": "兆輝"}))
        self.assertTrue(rc.first_author_matches("葉", {"family": "葉", "given": "兆輝"}))

    def test_organisation(self):
        self.assertTrue(rc.first_author_matches("Census and Statistics Department",
                                                {"org": "Census and Statistics Department, HKSAR"}))

    def test_romanisation_variant_is_known_limit(self):
        self.assertFalse(rc.first_author_matches("Ye", {"family": "Yip"}))


class Years(unittest.TestCase):
    def test_suffix(self):
        self.assertEqual(rc.cited_year("2019a"), 2019)

    def test_in_press(self):
        self.assertIsNone(rc.cited_year("in press"))

    def test_online_year_accepted(self):
        rec = rc.crossref_record(cr("10.1/x", "Marriage and fertility decline in Hong Kong", 2017,
                                    [{"family": "Yip"}], published_print=2019, published_online=2017))
        ok, _, _ = rc.evaluate(ref(year="2017"), rec)
        self.assertTrue(ok)


class Dois(unittest.TestCase):
    def test_normalise(self):
        for raw in ("https://doi.org/10.1000/REAL", "doi: 10.1000/real", "http://dx.doi.org/10.1000/real.",
                    " 10.1000/real "):
            self.assertEqual(rc.normalise_doi(raw), "10.1000/real")
        self.assertEqual(rc.normalise_doi("not a doi"), "")

    def test_url_form_doi_resolves(self):
        f = FakeFetcher(crossref_doi={"10.1000/real": REAL})
        r = rc.check(f, ref(doi="https://doi.org/10.1000/real"))
        self.assertEqual((r["verdict"], r["reason"]), ("PASS", "doi_match"))

    def test_datacite_fallback(self):
        dc = {"titles": [{"title": "Marriage and fertility decline in Hong Kong"}],
              "publicationYear": 2019, "creators": [{"familyName": "Yip", "givenName": "Paul"}]}
        f = FakeFetcher(datacite={"10.5000/dc": dc})
        r = rc.check(f, ref(doi="10.5000/dc"))
        self.assertEqual((r["verdict"], r["reason"]), ("PASS", "doi_match"))
        self.assertEqual(r["matched"]["source"], "datacite")

    def test_registered_elsewhere_flagged_unverified(self):
        f = FakeFetcher(handles={"10.7000/cnki"})
        r = rc.check(f, ref(doi="10.7000/cnki"))
        self.assertEqual(r["verdict"], "FLAG")
        self.assertTrue(r["reason"].startswith("doi_exists_unverified"))

    def test_fake_doi(self):
        r = rc.check(FakeFetcher(), ref(doi="10.1000/fake"))
        self.assertEqual((r["verdict"], r["reason"]), ("FLAG", "doi_not_found"))

    def test_doi_to_unrelated_paper(self):
        other = cr("10.1000/other", "Soil nitrogen dynamics in boreal forests", 2019, [{"family": "Smith"}])
        r = rc.check(FakeFetcher(crossref_doi={"10.1000/other": other}), ref(doi="10.1000/other"))
        self.assertEqual((r["verdict"], r["reason"]), ("FLAG", "doi_mismatch"))


class Decisions(unittest.TestCase):
    def test_search_match(self):
        r = rc.check(FakeFetcher(crossref_items=[REAL]), ref())
        self.assertEqual((r["verdict"], r["reason"]), ("PASS", "search_match"))

    def test_generic_title_chimera_flagged(self):
        real = cr("10.1/r", "Fertility decline in Hong Kong: marriage, employment and housing costs", 2019,
                  [{"family": "Wong", "sequence": "first"}, {"family": "Chan", "sequence": "additional"}])
        r = rc.check(FakeFetcher(crossref_items=[real]),
                     ref(first_author="Chan", year="2018", title="Fertility decline in Hong Kong", ground_truth="C"))
        self.assertEqual(r["verdict"], "FLAG")

    def test_main_title_only_citation_passes_with_right_author(self):
        real = cr("10.1/r", "Fertility decline in Hong Kong: marriage, employment and housing costs", 2019,
                  [{"family": "Wong", "sequence": "first"}])
        r = rc.check(FakeFetcher(crossref_items=[real]),
                     ref(first_author="Wong", year="2019", title="Fertility decline in Hong Kong"))
        self.assertEqual(r["verdict"], "PASS")

    def test_short_generic_main_title_not_used(self):
        real = cr("10.1/r", "Fertility: a review of recent Hong Kong evidence", 2019, [{"family": "Wong"}])
        r = rc.check(FakeFetcher(crossref_items=[real]),
                     ref(first_author="Wong", year="2019", title="Fertility"))
        self.assertEqual(r["verdict"], "FLAG")

    def test_reports_matched_record_not_closest(self):
        decoy = cr("10.1/d", "Marriage and fertility decline in Hong Kong", 2005, [{"family": "Lee"}])
        match = cr("10.1/m", "Marriage and fertility decline in Hong Kong 1981 2011", 2019, [{"family": "Yip"}])
        r = rc.check(FakeFetcher(crossref_items=[decoy, match]),
                     ref(title="Marriage and fertility decline in Hong Kong, 1981-2011"))
        self.assertEqual(r["verdict"], "PASS")
        self.assertEqual(r["matched"]["doi"], "10.1/m")

    def test_corporate_author_record(self):
        rec = cr("10.1/g", "Women and men in Hong Kong key statistics", 2018,
                 [{"name": "Census and Statistics Department"}])
        r = rc.check(FakeFetcher(crossref_items=[rec]),
                     ref(first_author="Census and Statistics Department", year="2018",
                         title="Women and men in Hong Kong: key statistics", ref_type="government"))
        self.assertEqual(r["verdict"], "PASS")

    def test_edited_book_falls_back_to_editor(self):
        book = {"DOI": "10.1/b", "title": ["Family change in East Asian societies"],
                "issued": {"date-parts": [[2015]]}, "editor": [{"family": "Chan"}]}
        r = rc.check(FakeFetcher(crossref_items=[book]),
                     ref(first_author="Chan", year="2015", title="Family change in East Asian societies"))
        self.assertEqual(r["verdict"], "PASS")
        self.assertIn("matched_editor", r["notes"])

    def test_authorless_record_cannot_pass_a_cited_author(self):
        oa = {"display_name": "Marriage and fertility decline in Hong Kong society", "publication_year": 2016,
              "authorships": [], "doi": ""}
        r = rc.check(FakeFetcher(openalex_items=[oa]),
                     ref(first_author="Fakename", year="2016",
                         title="Marriage and fertility decline in Hong Kong society"))
        self.assertEqual((r["verdict"], r["reason"]), ("FLAG", "author_unverifiable"))

    def test_in_press_waives_year_with_strict_title(self):
        r = rc.check(FakeFetcher(crossref_items=[REAL]), ref(year="in press"))
        self.assertEqual(r["verdict"], "PASS")
        self.assertIn("year_waived", r["notes"])

    def test_strict_variant_rejects_off_by_one_year(self):
        r = rc.check(FakeFetcher(crossref_items=[REAL]), ref(year="2020"), strict=True)
        self.assertEqual(r["verdict"], "FLAG")
        r = rc.check(FakeFetcher(crossref_items=[REAL]), ref(year="2020"))
        self.assertEqual(r["verdict"], "PASS")

    def test_rate_limit_is_error_not_flag(self):
        r = rc.check(FakeFetcher(fail=True), ref(doi="10.1000/real"))
        self.assertEqual(r["verdict"], "ERROR")


class ReviewRound3(unittest.TestCase):
    """Cases from the third independent review (chimera defences and strict variant)."""

    def test_given_name_does_not_match(self):
        self.assertFalse(rc.first_author_matches("Lam", {"family": "Wong", "given": "Lam Ching"}))
        self.assertFalse(rc.first_author_matches("Man", {"family": "Chan", "given": "Man-ki"}))

    def test_swapped_name_still_matches_but_not_in_strict(self):
        first = {"family": "Siu Fai", "given": "Yip"}
        self.assertTrue(rc.first_author_matches("Yip", first))
        self.assertFalse(rc.first_author_matches("Yip", first, strict=True))

    def test_org_needs_whole_words(self):
        self.assertFalse(rc.first_author_matches("Ng", {"org": "Hong Kong Council of Social Service"}))
        self.assertFalse(rc.first_author_matches("Li", {"org": "Public Policy Research Institute"}))
        self.assertFalse(rc.first_author_matches("Ma", {"org": "Census and Statistics Department"}))
        self.assertTrue(rc.first_author_matches("Census and Statistics Department",
                                                {"org": "Census and Statistics Department, HKSAR"}))

    def test_cjk_surname_against_unspaced_full_name(self):
        self.assertTrue(rc.first_author_matches("葉", {"full": "葉兆輝"}))
        self.assertFalse(rc.first_author_matches("陳", {"full": "葉兆輝"}))

    def test_vancouver_initials(self):
        self.assertTrue(rc.first_author_matches("Yip PSF", {"family": "Yip", "given": "Paul"}))

    def test_year_window_anchored_on_earliest_date(self):
        rec = rc.crossref_record(cr("10.1/y", "Marriage and fertility decline in Hong Kong society", 2016,
                                    [{"family": "Chan", "sequence": "first"}],
                                    published_online=2016, published_print=2019))
        results = {y: rc.evaluate(ref(first_author="Chan", year=str(y),
                                      title="Marriage and fertility decline in Hong Kong society"), rec)[0]
                   for y in (2015, 2016, 2017, 2018, 2019, 2020)}
        self.assertEqual(results, {2015: True, 2016: True, 2017: True, 2018: False, 2019: True, 2020: False})

    def test_wrong_subtitle_same_verdict_on_both_sources(self):
        cited = ref(title="Low fertility in Hong Kong families: causes and policy consequences", year="2018")
        crr = rc.crossref_record(cr("10.1/r", "Low fertility in Hong Kong families", 2018,
                                    [{"family": "Yip", "given": "Paul", "sequence": "first"}],
                                    subtitle="evidence from the 2016 by-census"))
        oar = rc.openalex_record({"display_name": "Low fertility in Hong Kong families: evidence from the 2016 by-census",
                                  "publication_year": 2018,
                                  "authorships": [{"author_position": "first", "author": {"display_name": "Paul S. F. Yip"}}]})
        self.assertEqual(rc.evaluate(cited, crr)[0], rc.evaluate(cited, oar)[0])
        self.assertTrue(rc.evaluate(cited, crr)[0])                 # default: subtitle-only error = class B
        self.assertFalse(rc.evaluate(cited, crr, strict=True)[0])   # strict drops main-title rules
        self.assertFalse(rc.evaluate(cited, oar, strict=True)[0])

    def test_question_mark_separator(self):
        rec = rc.crossref_record(cr("10.1/q", "Why is fertility so low in Hong Kong today? Evidence from panel data",
                                    2015, [{"family": "Chan", "sequence": "first"}]))
        ok, _, _ = rc.evaluate(ref(first_author="Chan", year="2015",
                                   title="Why is fertility so low in Hong Kong today"), rec)
        self.assertTrue(ok)

    def test_short_main_title_without_subtitle_is_flagged_by_design(self):
        rec = rc.crossref_record(cr("10.1/s", "Ageing in Hong Kong: a policy review", 2015,
                                    [{"family": "Chan", "sequence": "first"}]))
        ok, _, _ = rc.evaluate(ref(first_author="Chan", year="2015", title="Ageing in Hong Kong"), rec)
        self.assertFalse(ok)   # under 25 characters: too generic to trust; goes to a human


class KeyAndEmailStayPrivate(unittest.TestCase):
    """The key goes to OpenAlex only; neither key nor email reaches the cache."""

    def _headers_for(self, url):
        import io
        from unittest import mock
        seen = {}

        def fake_urlopen(req, timeout=0):
            seen.update({k.lower(): v for k, v in req.header_items()})
            seen["url"] = req.full_url
            return io.BytesIO(b"{}")
        f = rc.Fetcher("me@example.com")
        with mock.patch.dict(os.environ, {"OPENALEX_API_KEY": "SECRET"}), \
                mock.patch.object(rc.urllib.request, "urlopen", fake_urlopen), \
                mock.patch.object(rc.time, "sleep", lambda s: None):
            f.get_json(url)
        self.assertNotIn("SECRET", json.dumps(f.cache))
        self.assertNotIn("me@example.com", json.dumps(f.cache))
        return seen

    def test_key_sent_to_openalex_only(self):
        self.assertEqual(self._headers_for("https://api.openalex.org/works?search=x").get("authorization"),
                         "Bearer SECRET")
        self.assertNotIn("authorization", self._headers_for("https://api.crossref.org/works?rows=5"))

    def test_search_urls_carry_no_email(self):
        urls = []

        class Spy:
            mailto = "me@example.com"

            def get_json(self, url):
                urls.append(url)
                return {}
        rc.search(Spy(), ref(title="Some title here", year="2018"))
        rc.lookup_doi(Spy(), "10.1/x")
        self.assertTrue(urls)
        self.assertFalse(any("example.com" in u for u in urls))


class FetcherCache(unittest.TestCase):
    def test_errors_not_cached(self):
        import urllib.request
        f = rc.Fetcher("t@example.com")
        original = urllib.request.urlopen

        def boom(*a, **k):
            raise urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None)
        urllib.request.urlopen = boom
        try:
            with self.assertRaises(rc.FetchError):
                f.get_json("https://api.crossref.org/works/10.1/x")
        finally:
            urllib.request.urlopen = original
        self.assertEqual(f.cache, {})

    def test_404_cached(self):
        import urllib.request
        f = rc.Fetcher("t@example.com")
        original = urllib.request.urlopen

        def nf(*a, **k):
            raise urllib.error.HTTPError("u", 404, "Not Found", {}, None)
        urllib.request.urlopen = nf
        try:
            self.assertEqual(f.get_json("https://api.crossref.org/works/10.1/x"), {"_http_status": 404})
        finally:
            urllib.request.urlopen = original
        self.assertIn("https://api.crossref.org/works/10.1/x", f.cache)


if __name__ == "__main__":
    unittest.main()

