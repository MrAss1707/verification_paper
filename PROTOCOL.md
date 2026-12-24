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

### Amendment 1, 24 December 2026: who scores
Reason: the author asked Claude to draft the scores to save time.

- Claude drafts every policy score with a short reason.
- The author opens each source, pastes the sentence behind every score above 0, confirms every 0, and changes any score he disagrees with. Changes are logged.
- The paper reports the scores as drafted by Claude and checked by the author, with the number changed.
- CityU was drafted just before this amendment. The other seven universities had not been scored.
- Study 3 does not change: the author classifies the references by hand.

Rules for close calls, used for all eight universities:
- Approving or signing off AI use, with no duty to check accuracy, scores V3 = 1.
- An offence that names fabricated references without mentioning AI scores V4 = 2, because it covers fake AI references.
- "Expected to" counts as Should.
- For plagiarism, V1 = 1 for a duty to acknowledge sources and 2 only if checking citations is named.
- A document behind a login the author does not have is not scored. The row says so.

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

### Amendment 2, 24 December 2026: who classifies the references, and a second policy scorer
Reason: the author asked Claude to finish the classification with separate agents.

- Two Claude agents each classify all 62 works alone, using the three steps above. Neither sees the other's answers, the checker's output or any discussion of which references were fake.
- Where they differ, Claude looks at the evidence again and settles the class. Every such case is logged with its reason.
- A third Claude agent scores the 64 V questions again without seeing the first scores. Agreement is reported as a percentage and as Cohen's kappa. Differences are settled and logged.
- These agents are the same kind of model, so their agreement is not the same as agreement between two people. The paper says so.
- The author checks every C and D, a sample of the A and B works, and the policy scores. The paper reports only the checks he has actually done.
- refcheck.py runs only after the classes are settled. If OpenAlex cannot be reached, a Crossref-only run may be reported, labelled as preliminary, until the full run replaces it.

This replaces "the author classifies the references by hand" in Amendment 1. No reference had been classified and the checker had not been run on refs.csv when this was committed.

### Amendment 3, 24 December 2026: how differences were settled
These rules were written after both sets of answers had been seen, so they are not pre-registered. Each one either applies an existing rule more evenly or works against the paper's argument.

Policy scores (`data/policy_scores.csv`):
- If one scorer found a document the other had missed, the document counts.
- If both read the same text differently and both readings are reasonable, keep the reading that weakens the paper's argument: the higher score for AI, the lower score for plagiarism.
- Needing a teacher's or supervisor's permission to use AI counts as approval of AI use, so V3 = 1 under Amendment 1. This now applies to every university that asks for it.
- The Must-only index takes the highest score each question reaches in Must wording, even if Should wording scores higher.
- HKU's V2 and V3 for plagiarism are not scored, because the Graduate School form needs a login. A faculty note describes that form, and the paper reports what it says.

References (`data/reference_classes.csv`):
- Agreed classes stand, even where a stricter reading is possible.
- For the four differences, the C test is read strictly: same authors, year and journal.

Breaches of the protocol:
- Classifier 1 opened the retracted article by accident from a search result and saw its retraction notice. It says it did not use it.
- An agent checking the facts of the case tested the article's DOIs in Crossref before the classes were settled. Neither classifier saw its results.

refcheck.py had not been run on refs.csv when this was committed.

### Amendment 4, 24 December 2026: changes after two reviews of the draft
- A zero that rests on a document nobody could open is starred, because the closed document may hold a rule. `data/policy_scores.csv` names the document in `unopened_document`. Starred zeros count as 0 in the index, so those index values are minimums.
- PolyU's thesis form GSB18 has the chief supervisor confirm the proper use of citation and referencing. This was scored under plagiarism. It is the nearest thing found to a second person checking references, and the paper now says so.
- Correction: the first `results_crossref_strict.csv`, committed at 18:45, was made without the `--strict` option and was a copy of the default run. A reviewer found this. The file now holds the real strict run, which also flags reference 59.
- The program was also run on this paper's own references that have a DOI (`self_check/`). This run was not planned in advance.

