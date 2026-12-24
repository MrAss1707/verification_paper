# verification_paper

Protocol and reference checker for the paper *Principle Without Procedure: Who Checks AI-Generated References in Hong Kong Universities?*

| File | What it is |
|---|---|
| `PROTOCOL.md` | Scoring rules and reference-check steps, fixed before any scoring |
| `refs.csv` | The 62 cited works; `ground_truth` holds the settled class |
| `data/policy_scores.csv` | Both scorers' policy scores, the settled scores and the reasons |
| `data/reference_classes.csv` | Both classifiers' answers, the settled classes and the evidence |
| `refcheck.py` | Checks references against Crossref, DataCite and OpenAlex |
| `test_refcheck.py` | 51 offline tests |
| `run_crossref_only.py` | Runs the same rules with Crossref alone, when OpenAlex cannot be reached |
| `results_crossref_default.csv`, `results_crossref_strict.csv` | Preliminary results of 24 December 2026, Crossref only |
| `self_check/` | The same program run on the paper's own references |
| `cache_crossref.json` | Crossref's answers for that run, so `--offline` repeats it |
| `trial.csv` | One real and one invented reference, for a trial run |

The checker, its tests and the protocol text were written with Claude (Anthropic). Claude agents also produced the scores and classes; see Amendments 1 to 4.

## Run

Python 3 only, nothing to install. OpenAlex needs a free key from https://openalex.org/settings/api.

```
export OPENALEX_API_KEY=your_key        # Windows PowerShell: $env:OPENALEX_API_KEY="your_key"
python3 -m unittest test_refcheck
python3 refcheck.py trial.csv trial_results.csv --mailto you@example.com --cache trial_cache.json
```

The trial should give X1 PASS and X2 FLAG. After every row in `refs.csv` has been classified by hand:

```
python3 refcheck.py refs.csv results_default.csv --mailto you@example.com --cache cache.json
python3 refcheck.py refs.csv results_strict.csv --mailto you@example.com --cache cache.json --strict
```

- Rows marked `ERROR` hit network problems. Run the same command again to fill them in.
- `cache.json` keeps every answer, so `--offline` repeats the run exactly. It holds neither the key nor the email address.

## Known blind spots

These need a human: romanisation variants (Ye, Yip), traditional and simplified Chinese titles, translated titles, short generic titles, and works that no database indexes, such as many government reports.
