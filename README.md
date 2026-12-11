# FixFinder

FixFinder searches Python errors against 22 curated pandas and NumPy troubleshooting records. It shows a plain BM25 ranking beside a ranking that also considers the installed library version, GitHub issue status, and source year. Each result links to the original issue or documentation.

[Watch the FixFinder tutorial on Illinois Media Space](https://mediaspace.illinois.edu/media/t/1_h12myjcp) · [YouTube mirror](https://www.youtube.com/watch?v=Ncxeer7-Rgc)

## Run locally

Use Python 3.10 or newer. The app uses only the standard library and includes its corpus. It builds the in-memory index at startup. No package install, API key, network connection, or database setup is needed to search. Opening an external source link requires internet access.

**Windows:** Right-click the downloaded ZIP and choose **Extract All**. Open the extracted **FixFinder** folder that contains `app.py`. Right-click an empty area and choose **Open in Terminal**. Run:

```powershell
py -3 app.py
```

**macOS or Linux:** In the directory containing `app.py`, run:

```sh
python3 app.py
```

Open **http://127.0.0.1:8765** in a browser. Leave the terminal running. Press Ctrl+C to stop. If the port is already in use, append `--port 8766` to the command and open the printed address. On Windows, `python` also works if it starts Python 3.10+.

## Try one search

1. Click **Date range endpoints**. The example asks how to exclude the last date of a pandas range, with pandas 2.2 selected.
2. Compare the first result in each column. BM25 ranks a legacy recipe using `closed='left'` first. Version-aware search promotes the recipe using `inclusive='left'`.
3. Expand **Example and ranking details** under each result to see the code, covered version interval, source status, and scores. Click the title to inspect the source.
4. Change the version to **1.3.5** and click **Compare results**. The older recipe moves to the top of the version-aware column. The baseline order stays the same.
5. Paste a different traceback or API name. You can leave both environment fields blank. Select a library if you type a version into the separate field. A single unambiguous inline package/version pair such as `numpy==1.24.4` also works.

**Corpus** lists every source record. Search text goes to the server on your own computer. The app does not save queries or call an external search service.

## How retrieval works

**Preprocessing.** The engine drops Python traceback headers, file-location lines, and caret-only indicators. It retains error messages and code lines, lowercases identifiers, keeps dotted API names and their components, and maps the prefixes `np.` and `pd.` to the full package names. It removes common stop words. Repeating a query word has no effect. Package/version pairs are extracted from the text. Explicit form values take precedence.

**BM25.** Each record contributes its title twice, symptom, fix, and code example to an inverted index. Each posting stores a term frequency. The engine caches document lengths, average length, and corpus-wide IDF at startup. At query time it visits the postings for matched terms. It scopes candidates to the selected or inferred library for both rankers. Each candidate must share at least one term beyond boilerplate such as “AttributeError” or “unexpected keyword argument.”

For each distinct matching query term, the score contribution is:

```text
idf = log(1 + (N - df + 0.5) / (df + 0.5))
contribution = idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * length / average_length))
```

Here `k1 = 1.2` and `b = 0.75`. Candidates are sorted by summed contribution, then record ID. Both rankers use the same pool of up to 50 candidates. The interface displays up to five.

**Reranking.** The following fixed heuristic weights make the ranking reproducible and inspectable:

| Component | Contribution |
|---|---|
| Text relevance | Candidate BM25 divided by the highest BM25 for this query |
| Library version | +0.30 inside the annotated interval, −0.30 outside, 0 when unspecified |
| Issue status | +0.04 for a closed GitHub issue, 0 for documentation or an open issue |
| Source year | +0.04 / (1 + number of years since the source year), using 2026 as the snapshot year |

The reranker sums the four components. A tie is broken by raw BM25, then ID. Version intervals include the lower endpoint and exclude the upper endpoint. Releases use numeric ordering, so 1.10 follows 1.9. Major and minor releases are padded with zeros. Prereleases and version expressions are outside the prototype's input format.

## Corpus and interpretation

`data/documents.json` contains 10 pandas and 12 NumPy passages. Each is an original troubleshooting summary with a stable ID, source URL, example, status, source year, and version interval. Multiple records can link to different changes described on the same release-notes page. The issue records capture open/closed status as observed during curation. The year refers to the cited release, manual edition, or issue. Source pages and issue status may change.

The interval describes the **context that record addresses**. For example, a warning before an API removal and an exception after removal can share a suggested replacement. Issue reports can cover just the reporter's patch release. “Outside documented range” means the annotation does not cover that environment. It does not prove the suggested code will fail there. The search engine itself uses only the Python standard library. Examples in the source records assume the reader already has the referenced library and input objects.

The corpus emphasizes API migrations and has limited coverage of niche errors. An issue being closed is a weak signal and can reflect triage or duplication. A useful fix missing from the candidate pool cannot be recovered by reranking. To add a case, copy an existing record, give it a unique ID and source URL, check the version bounds, then restart the server.

## Reproduce the evaluation

In the project directory on Windows:

```powershell
py -3 -m unittest -v
py -3 evaluate.py
py -3 evaluate.py --json
```

Use `python3` in place of `py -3` on macOS or Linux. The JSON output lists per-query scores and top-five IDs. A saved run is included in `data/example-results.json`.

| Ranker | Mean Precision@5 | MRR |
|---|---:|---:|
| BM25 | 0.233 | 0.917 |
| Version-aware | 0.233 | 1.000 |

Among the 18 examples, the first labeled relevant record improved from second to first in three cases and retained its position in the other 15. The top-five relevant counts stayed the same. For this small corpus most queries have only one labeled relevant record, so even placing that record first yields P@5 of 0.20.

**What was judged.** The bundled queries and binary labels in `data/judgments.json` were prepared alongside the corpus as illustrative, AI-authored development cases. They demonstrate that the implementation and metric calculations work. They are not independent human judgments or an estimate of performance on unseen developer errors. A relevant record must address the requested problem and suit the stated environment. With no environment, topical actionable advice suffices. P@5 divides the number of relevant records among the first five by five, including when fewer than five are returned. Reciprocal rank uses the first relevant record anywhere in the retrieved pool, or zero when absent. The metrics average across queries.

**Run a human evaluation.** Make a copy of the project. In that copy, replace the cases in `data/judgments.json` with fresh errors from your own work. For each error, record its library and installed version. Read the 22 corpus records without looking at either ranking, list the IDs of all applicable fixes, and use an empty list if there are none. Run `evaluate.py --json` to score those labels. Report who judged them, the query count, how you chose them, and one failure case. Keep the bundled scores identified as development results.

## Walkthrough for a tutorial recording

1. Launch the app and explain the problem using the date-range query. Two recipes exclude the same endpoint but use different keywords.
2. Compare results at pandas 2.2 and 1.3.5. Expand the top record and follow its source. Point out that the query text stayed fixed.
3. Use **Missing DataFrame method** to show a pasted stack trace. Show the retrieved `items()` example.
4. Open **Corpus** and explain its coverage. Run the evaluation in a terminal and distinguish measured ranking changes from limits of the example set.

## Files

| Path | Purpose |
|---|---|
| `app.py`, `style.css` | Local web server, form, comparison view, and source browser |
| `engine.py` | Query preprocessing, inverted index, BM25, contextual scoring |
| `data/documents.json` | Attributed source records and metadata |
| `data/judgments.json` | Example queries and relevant document IDs |
| `evaluate.py`, `data/example-results.json` | Reproducible evaluator and sample output |
| `test_fixfinder.py` | Regression tests for retrieval, ranking, validation, and metrics |
