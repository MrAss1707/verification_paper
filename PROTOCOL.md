# Protocol: Principle Without Procedure

Frozen before any policy is scored and before any reference is classified. Later changes are new commits with a reason.

## What was already known when this was committed
- Claude had read or summarised most of the policy documents and noted relevant passages. No scores had been given.
- The publisher's retraction note says at least 24 references could not be verified. No reference had been classified by hand and the checker had not been run on this list.

## Changes from the plan of 1 December 2026
- No control papers. False flags are measured only on the retracted paper's own real references.
- A second scorer is optional. If there is none, the paper says so as a limitation.
- The checker now sends an OpenAlex key, which OpenAlex has required since February 2026. Its matching rules are unchanged.

## Study 2: policy scoring
Universities: CUHK, HKU, HKUST, PolyU, CityU, HKBU, LingU, EdUHK. Documents in force on 1 December 2026. Course outlines and department pages do not count.

Score each question twice, once for checking AI output and once for checking plagiarism.

| Question | 0 | 1 | 2 |
|---|---|---|---|
| V1 Told to check? | No instruction; a warning alone is 0 | Told to check AI output in general | Told to check references or citations specifically |
| V2 Record of checking? | No | A template or example exists but is optional | Must record what was checked and how |
| V3 Someone else checks? | No | Someone is named responsible but has no duty to check | Someone other than the author must check or sign off |
| V4 Named offence? | Not addressed | Only covered by general misconduct rules | Failing to verify, or fake AI output, is named as an offence |

- Silence scores 0.
- Mark each score above 0 as Must (must, shall, required) or Should (should, encouraged, may).
- If two documents differ, take the higher score and name the document.
- For plagiarism, "check" means checking originality or similarity. V3 = 2 only if a named staff role must review the output. V4 = 2 when plagiarism is named as an offence.
- Principle index = V1 / 2. Procedure index = (V2 + V3 + V4) / 6, reported for Must items only and for all items.

## Study 3: reference check
Target: the 61 printed references of doi:10.1007/s42379-025-00201-x. Entry 21 runs two works together, so it is split into 21a and 21b, giving 62 works.

Classify every work by hand before running the checker. Search Google Scholar, the publisher's site, CNKI, the CUHK library and the relevant government site.

1. Is there a real work with this main title? No, but the same authors, year and journal have another title: C. No, and nothing similar: D.
2. Is the cited first author one of its authors, and does any cited DOI open that work? No to either: C.
3. Count wrong details: author order, year, subtitle, journal, volume, pages, initials. None: A. One or two: B. Three or more: C.

"Not found" means not found, not proven fabricated.

Test the checker on trial.csv first. Those two references are not part of the study.

Then run refcheck.py once in default mode and once with --strict. Report raw counts:
- Main result: how many C and D works were flagged.
- Second result: how many A works were wrongly flagged.
- Both by reference type.
