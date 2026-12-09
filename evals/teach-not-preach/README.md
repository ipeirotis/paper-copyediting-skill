# Teach-not-preach: whole-paper teaching rewrites

This eval measures what happens when a model rewrites a published paper from scratch so that it teaches, which is what `/paper:teach` does. It asks two questions about each rewrite: is it easier to read, and did it stay as rigorous as the original?

It comes with a baseline. Ten well-cited ML papers were rewritten with one prompt, audited for rigor by three models, fixed, and judged blind by three models. For three of the papers, 17 screened human judges also compared passages on Prolific. All of those results are in [`../results/teach-not-preach/`](../results/teach-not-preach/).

## The papers

All ten predate 2022, so the originals are human-written. They are listed in [`papers.json`](papers.json) with the arXiv version used.

| Key | Paper | arXiv |
|---|---|---|
| bn | Batch Normalization (ICML 2015) | 1502.03167v3 |
| mc | Model Cards for Model Reporting (FAT* 2019) | 1810.03993v2 |
| eqopp | Equality of Opportunity in Supervised Learning (NeurIPS 2016) | 1610.02413v1 |
| tradeoffs | Inherent Trade-Offs in the Fair Determination of Risk Scores (ITCS 2017) | 1609.05807v2 |
| influence | Understanding Black-box Predictions via Influence Functions (ICML 2017) | 1703.04730v3 |
| gcn | Semi-Supervised Classification with Graph Convolutional Networks (ICLR 2017) | 1609.02907v4 |
| ig | Axiomatic Attribution for Deep Networks (ICML 2017) | 1703.01365v2 |
| dpsgd | Deep Learning with Differential Privacy (CCS 2016) | 1607.00133v2 |
| snorkel | Snorkel: Rapid Training Data Creation with Weak Supervision (PVLDB 2017) | 1711.10160v1 |
| wsw | Who Said What: Modeling Individual Labelers Improves Classification (AAAI 2018) | 1703.08774v2 |

### Why the texts are not here

Every paper in the set is under arXiv's default license (non-exclusive license to distribute), which lets arXiv distribute the paper but gives no one else that right. So this folder ships no paper text, and no rewrite text either, since a rewrite is a derivative of the paper. That covers the human-study passages too.

What ships instead:

- arXiv IDs and versions, and [`fetch_originals.py`](fetch_originals.py), which downloads each source, flattens it, and checks a SHA-256 hash against the exact file the baseline used. All ten hashes match.
- The rewrite prompt and the full pipeline in [`pipeline/`](pipeline/), so the rewrites can be regenerated. Model output is not deterministic, so a regenerated rewrite will differ from the one that was judged.
- All scores, verdicts, and audit notes, with quoted text removed (details below).

## Running it on a rewriter

```bash
python3 fetch_originals.py --work work --plain     # originals into work/flat and work/plain
```

To score a new rewriter, such as Blue Pencil's `/paper:teach`, put its output for paper `<key>` at `work/rewrites/<key>_<label>.tex`, then:

```bash
export TNP_WORK=work
python3 pipeline/to_plain.py work/rewrites/<key>_<label>.tex work/plain/<key>_<label>.txt
python3 pipeline/council.py <key> work/flat/<key>_original.tex work/rewrites/<key>_<label>.tex <label>   # rigor audit
PAPERS=<key> VARIANTS=<label> python3 pipeline/judge.py                                                  # blind readability
```

Compare the counts against the baseline with `python3 summarize.py`. These scripts predate `scripts/council.py`, which runs a similar council for `/paper:teach` with anonymized packages and swapped rounds; the baseline numbers come from the scripts here. To rerun the baseline pipeline itself for one paper (rewrite, audit, two fix passes, compile, judge), use `pipeline/run_paper.sh <key> carbon`.

The pipeline calls the OpenAI, Gemini, and Anthropic APIs directly and reads `OPENAI_API_KEY`, `GEMINI_API_KEY`, and `ANTHROPIC_CLAUDE_KEY`. `llm.py` keeps a running cost estimate in `$TNP_WORK/out/usage.jsonl` and stops at 90% of `BUDGET` (default $25). The baseline's ten papers cost about $35 for rewrite, audit, fixes, and judging. Pangram scoring needs `PANGRAM_API_KEY`.

## How the baseline was made

1. **Rewrite.** Gemini 4 Carbon rewrote each flattened LaTeX paper with the prompt in `pipeline/rewrite.py`: the author's original "teach, not preach" request, fixed answers to the questions it invites, and rules on what must not change (numbers, equations, citations, labels, hedges).
2. **Council audit.** GPT-5.5, Gemini 3.1 Pro, and Claude Sonnet 5.5 each compared the rewrite with the original and listed every place it was less rigorous or less faithful (`pipeline/council.py`).
3. **Fix.** GPT-5.5 turned the audit into exact-substring edits on the rewrite (`pipeline/fix.py`). Claude audited the fixed version again and a second fix pass followed. The result is the "fixed rewrite."
4. **Model judges.** The same three models read the original and the fixed rewrite, unlabeled, in both orders, and answered four questions: easier to read, better for learning, more precise and trustworthy, would rather read (`pipeline/judge.py`).
5. **Pangram.** Each original, rewrite, and fixed rewrite was scored with Pangram's AI-text detector.
6. **Human judges.** Two passage pairs (original vs fixed rewrite) were cut from each paper (`pipeline/select_passages.py`). For GCN, Equality of Opportunity, and Who Said What, screened Prolific participants judged them. See below.

## Baseline results

From `python3 summarize.py`:

- **Model judges, full papers, 60 judgments** (10 papers, 3 judges, 2 orders): the fixed rewrite was easier to read 60 to 0, better for learning 60 to 0, and preferred 60 to 0. On precision it won 52 to 8.
- **Rigor.** In the first rewrite, before any fix, the three auditors flagged 3 critical, 132 major, and 291 minor issues across the ten papers. The common ones were hedges removed, claims added, and scope widened. One rewrite invented a derivation for Snorkel; the fix pass removed it. The fixed rewrites were not audited again by all three models, so their remaining issue count is not known.
- **Pangram**, mean fraction of text classified as AI: originals 0.00, rewrites 0.16, fixed rewrites 0.09 (the Snorkel fixed rewrite was not scored).
- **Human judges**, 17 judges and 68 pair judgments on three papers: the rewrite was easier to read 58 to 9 and better for learning 62 to 3. Fourteen judges favored the rewrite overall, none favored the original, and three were even (sign test p = 0.0001). Dropping judgments with under 30 seconds of reading leaves 39 to 3 on ease of reading.

## Results files

All under `../results/teach-not-preach/`, one JSON object per line unless noted.

- `model_judges.jsonl`: every full-paper verdict. `order` is `OA` (original shown as A) or `OB`; the `*_mapped` fields give the winner as `original` or `carbon_post2` (the fixed rewrite). `reason` is the judge's own explanation.
- `council_audits.jsonl`: one record per paper, auditor, and audited version (`rewrite`, or `fixed_once` for Claude's audit after the first fix). Each rigor issue keeps `severity`, `category`, and `problem`. The quotes from both versions and the suggested replacement text were removed, since they copy paper and rewrite text. Also 1 to 10 readability scores per version and the auditor's preference.
- `fixes.jsonl`: per paper and fix pass, how many edits were proposed and applied, and the issues the fixer chose to skip, with its reason. The edit text itself was removed.
- `pangram.jsonl`: Pangram's document-level numbers for each version. Window text was removed.
- `human/pairs.json` (a single JSON array): the 20 passage pairs, without text. Each has a topic, the first and last 12 words of the original passage (`fetch_originals.py --passages` uses them to cut the passage from the fetched paper and checks it against `original_sha256`), word counts for both sides, and the comprehension questions with answer keys. `used_in_human_study` marks the six pairs that people judged.
- `human/qualification.jsonl`: answers to the qualification test (the test passage, written for the test, is in `human_study/qualification.json`). `order` is the shuffled option order shown, and `choice` indexes into it.
- `human/judgments.jsonl`: one record per main-study submission, with per-pair reading times, comprehension answers, the four ratings, and the optional comment. Raw ratings run from -2 (A clearly) to +2 (B clearly), where A is the left column (`left`); the `*_toward_revised` fields convert them so positive favors the rewrite. `first` is the version read alone before the side-by-side view.

### Human data

- Participants are coded `P01` to `P37`. The code is shared across the qualification test and the main studies, so a person's records can be linked within this dataset. The Prolific IDs were replaced with codes drawn at random, and the mapping was not kept. Prolific study and session IDs and absolute timestamps were dropped; `submission_order` keeps the order of arrival.
- Comments were read for identifying information and none was found. Some quote a few words of a passage.
- `prolific_status` records the decision on each submission. Two were rejected for no effort (reads of 1 to 6 seconds). `summarize.py` counts only approved ones.
- Participants were Prolific users with a completed graduate degree in AI, ML, NLP, data science, or statistics who passed the qualification test (26 of the 37 people whose test answers were recorded). Each main study paid $3 for about 12 minutes.

## Known limits

- Ten papers, all famous, all ML. Models may have seen them, which helps both the rewriter and the judges.
- One rewriter (Gemini 4 Carbon) produced every baseline rewrite.
- Claude judges showed a preference for Claude-written text in an earlier pilot, so judge and rewriter should come from different model families when possible.
- The comprehension questions did not work: people who looked at a passage for 5 seconds still answered both correctly, and GPT-5.5 answered most of them with no passage at all (`llm_no_passage_correct`). Treat the comprehension fields as a failed measure.
- Judges who came back for a second paper read much faster (median first read fell from about 75 seconds to about 25), probably because they knew both versions would be shown side by side.
- Plain text comes from pandoc, so it depends on the pandoc version. With pandoc 3.1.3, 18 of 20 passages come out identical to the study text. Pandoc fails on the Snorkel source, so `to_plain.py` stops with an error for it rather than hand the judges a partial text, and the two Snorkel passages cannot be cut automatically. The baseline used a hand-repaired plain text for Snorkel.
- The pilot rounds on Batch Normalization and Model Cards (Claude and Gemini 4 Neon rewriters, head-to-head rewriter comparisons) are not included.

## Files

- `papers.json`: the ten papers, versions, licenses, and hashes of the flattened sources.
- `fetch_originals.py`: rebuilds the originals (and, optionally, plain text and study passages) from arXiv.
- `summarize.py`: prints the baseline numbers from the results files. Offline.
- `test_release.py`: offline checks that the results carry no paper text, no long strings, and no Prolific IDs.
- `pipeline/`: rewrite, audit, fix, judge, Pangram, and passage-selection scripts, as used for the baseline.
- `human_study/`: the FastAPI app (run as a Hugging Face Docker Space) that served the Prolific studies, the qualification test, and the Prolific launcher. The app expects a `pairs.json` with passage text, which has to be rebuilt locally.
