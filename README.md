# ExamPredict · upload, understand, practise

A local Python/Streamlit course workspace. Students upload **course materials**, **past exams**, or both, then click **Analyze my course**. AI infers a shared topic map and an exam format, explains call-specific historical evidence, and produces a ready-to-use mock exam. Question counts and the theory/exercise balance are inferred rather than requested from the student.

Historical patterns and experimental priorities are **not calibrated probabilities or reliable forecasts**. AI-generated solutions may be wrong.

## Start / update

The project in this folder has already been updated. In the Terminal running the old app, press **Control + C**, then:

```bash
bash start.sh
```

Refresh the browser at the local URL, normally `http://127.0.0.1:8501`. Keep Terminal open. Do not enter these commands in IDLE/Python Shell.

For a new installation, extract the ZIP, install Python 3.11/3.12, open Terminal in `exampredict-ai`, and run `bash start.sh` (macOS/Linux) or `start.bat` (Windows). First installation needs Internet. Manual installation:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1
```

## The main experience

1. Upload PDFs into the two separate boxes. Both are optional, but at least one source collection is needed.
2. Click **Analyze my course**.
3. Read the course summary and exam outlook; open or download your mock exam.

Set up the API connection once in the sidebar. There are no required topic edits, question-by-question approvals, difficulty choices or question-count settings in this flow. **Advanced tools** exposes the previous detailed editor for exceptional corrections, metadata, backups and optional manual generation controls. See [ADVANCED.md](ADVANCED.md).

| Sources | What the platform can infer |
|---|---|
| Materials + past exams | Course content from teaching sources; format/style from past papers; historical topic and question-family patterns |
| Past exams only | Format/style/content from those papers; historical patterns |
| Materials only | Course-grounded practice with an explicitly estimated format; no historical predictions |

If question headings are recognized, the modal question count is used; ties favor the latest dated paper. AI infers the type mix and difficulty. Unknown layouts use an additional AI extraction step. With materials only, AI proposes an estimated practice format. Supported automatic formats contain 1–60 questions. Duration is labelled estimated unless an explicit timing quotation from an exam page is provided and the numeric duration matches it. It is not silently treated as observed.

A normal analysis makes two AI calls (understanding and mock generation), plus one call interpreting the computed timeline when past exams exist. Unknown question layouts can need additional extraction calls. The result is cached locally. Reopening the app does not trigger paid calls. A failed mock can be retried without repeating course understanding; **Create another mock** regenerates only the paper.

## Call-aware exam outlook

The default calendar implements the requested five-call schedule:

| Session | Calls |
|---|---|
| Winter | January, February |
| Summer | June, July |
| September | September only |

The next call after the current month is suggested automatically using Europe/Rome time. It is a calendar suggestion, not knowledge of your actual appointment date. Change **Next exam · optional** if your next exam differs (including a call later in the current month). Other course calendars can still be explored with the generic chronology in Advanced tools; the automatic five-call view does not silently map April or other unsupported months.

Only sampled papers whose questions all have validated AI labels enter the automatic timeline; unsampled or partially labelled papers are excluded rather than mixed with lexical guesses. The same target call is compared across years: a February outlook uses previous February papers as separate evidence from overall frequency. Conditional January→February and June→July patterns are calculated only when both historical partner papers exist and the preceding partner paper for the target year is available. Missing papers/years are unknown, never inferred topic absences. Multiple PDFs/dates mapped to the same year and call are grouped; this could combine alternate versions or extra dates outside the chosen calendar. Correct source dates if that grouping is inappropriate.

Dates are extracted from YYYYMMDD filenames, with a fallback to a day/month/year date found in the first two pages. Date extraction can be wrong or ambiguous. Advanced tools lets you correct it. Papers with no usable date, an unsupported month, or no classified topics are excluded from timeline denominators and listed.

Recurring question **families** are inferred semantically by AI, then analysed on the same calendar. A family such as “solve a recurrence by substitution” is not proof of identical repeated questions. Alternating-year evidence is sought **within the same call**, with at least six consecutive observed years, at least 80% alternating agreement and a 15-point improvement over the majority baseline. Missing years break this assessment. Alternation is exploratory, not a significance test.

### Experimental priority and historical comparison

Without enough same-call data, priority = 90% overall observed-call frequency + 10% frequency in the last three observed calls. With at least three previous same-call years, it uses 55% overall + 35% same-call + 10% recent frequency. An eligible same-call alternation contributes 20%, only when the most recent same-call year is immediately before the target year. A preceding partner-call condition contributes 25% when at least three matched historical pairs are available. These are transparent heuristic weights, **not trained/calibrated probabilities**. Being absent for a long time is not by itself a score boost.

The historical check holds out each year/call and uses only earlier calls for vocabulary, counts, conditional pairs and ranking. It compares top-3 topic recall with simple overall frequency, after at least four earlier observed calls. Papers in the target call and later calls never enter its numerical predictor. The shared AI topic taxonomy, however, is inferred from the full supplied sample; this is exploratory retrospective checking, **not an independent prospective evaluation**. The UI reports when the timeline method fails to beat frequency. It does not predict exact questions or assess question difficulty.

An AI narrative interprets these computed tables. Its explanation is model-generated and can be inaccurate; the evidence table and limitations remain available underneath. No historical narrative is generated from materials alone.

## Sources, context and limitations

- Supported uploads: text PDFs, maximum 25 MB / 150 pages each. Export PowerPoint/Word to PDF first. Scans need external OCR. Graph images, equations, tables and code spacing may be lost; this version does not interpret images.
- Source roles are defined by upload box, not guessed. Teaching exercises are not counted as past exam observations.
- AI course analysis samples up to 40 papers (most recent dated papers first), up to 60 recognized questions per sampled paper, with roughly 110,000 question-text characters distributed among papers plus bounded page excerpts, and up to 24 teaching passages / 35,000 characters. Very long question text is excerpted and flagged in sample notes. It does not guarantee complete coverage of every page.
- All sampled question IDs must receive exactly one valid AI label. Topic citations and inferred format totals are validated. For recognized questions, AI labels do not overwrite original question text or solutions.
- Generation uses these source excerpts and the inferred format, with the selected call’s computed evidence guiding practice emphasis rather than claiming to predict exact questions. Every generated question must cite a teaching passage if teaching exists, and an exam source if exams exist. It must include its own data/code/graph edge list instead of relying on a missing source diagram.
- Schema, count, exact type mix, selected topic names, difficulty, duration and source references are checked. These checks do **not** prove factual accuracy, solvability, novelty, real difficulty or correctness of worked solutions.
- English/Italian source language is inferred for generation. The main interface is English; the optional detailed editor remains Italian.
- Course classifications, dates, inferred duration and sampling limitations are inspectable. You can correct sources in Advanced tools. Modified sources invalidate the saved automatic report and require reanalysis.

## API key and costs

Set **AI connection → OpenAI API key** in the sidebar or copy `.env.example` to `.env`:

```dotenv
OPENAI_API_KEY=your_key_here
OPENAI_MODEL=gpt-5.4-mini
```

Current default: [GPT-5.4 mini](https://developers.openai.com/api/docs/models/gpt-5.4-mini), with Responses structured outputs and `reasoning.effort=none`. Standard prices verified on 6 November 2026: $0.75 per million input tokens and $4.50 per million output tokens, before any taxes, regional uplifts or discounts. Actual costs depend on source excerpts, generated output and retries. Older `.env` defaults naming GPT-4.1 mini or GPT-5 mini are resolved to the active default without changing keys. Custom model names remain configurable; account availability must be checked with your own key/credit.

Clicking **Analyze** or **Create another mock** authorizes the displayed AI operation and sends selected extracted text to OpenAI. Keys are not exported or saved in SQLite. Local import, indexing, computed calendar tables and viewing saved results make no AI calls. Requests use timeout/retries, `store=False`, redacted errors and no document-code execution. `store=False` is not a promise of no provider-side retention. The per-response output ceiling is 16,000 tokens; unusually large structured responses can be incomplete and rejected.

No real paid AI calls or quality evaluation of generated exams have been performed in this development environment. Tests use injected fake AI responses; real semantic quality remains to be evaluated on your documents.

## Local persistence

`local/workspace.sqlite3` contains course texts, metadata, topic map and cached AI results. `local/pdfs/` contains originals. Both collections remain separate and scoped to the course. Original filenames are replaced with safe hashes on disk.

Back up the whole `local` folder with the server stopped to retain everything. The content JSON backup in Advanced tools contains documents/metadata/topic maps but **does not include original PDF bytes or automatic AI result caches**. Version-1/2 backups remain importable there. Do not delete `local` when updating code. Removing a document through Advanced tools also removes its saved original and invalidates a matching cached report.

This remains a localhost, single-user prototype without login, cloud hosting or concurrent-user support. Original corpus PDFs are for this private testing delivery; check your rights before redistributing them.

## Tests and corpus

```bash
.venv/bin/python scripts/run_tests.py
.venv/bin/python scripts/validate_corpus.py
```

Or use `python -m pytest -q` in the activated environment. **Latest local validation: 97 tests passed, including both simple and advanced Streamlit flows; none skipped.** Actual test results are recorded in `data/test_results.json`; corpus extraction/triage results are in `data/corpus_report.json`.

Tests cover PDF errors and real fixtures, three source modes, inferred format validation, timing quotations, source citations, saved-result reuse, simple and advanced Streamlit flows, course isolation, call-specific frequencies, missing years, alternating years, preceding partner calls, retrospective cutoffs and export handling. AppTest runs against temporary databases, never your saved course.

Ten of the sixteen original attachments were accessible: 88 pages, 130 extracted questions. The remaining six are not bundled or tested. The detailed editor’s legacy triage marks 110 usable and 20 for inspection; the automatic main flow does not require manual approval of every question. These counts describe extraction structure, not semantic correctness.

## Main modules

```text
app.py                         Simplified upload → analyze → results interface
advanced_app.py                Optional detailed editor and manual controls
exampredict/automatic.py        AI course understanding and inferred-format generation
exampredict/calendar_patterns.py Call-specific and alternating-year evidence/backtests
exampredict/models.py           Typed documents, questions and mock exams
exampredict/materials.py        Page chunks, lexical linking and retrieval
exampredict/extraction.py       PDF/question/solution extraction
exampredict/llm.py              Shared structured Responses adapter
exampredict/storage.py          Local SQLite content and result snapshots
exampredict/config.py           Active model defaults and verified request options
exampredict/patterns.py         Legacy generic chronology in Advanced tools
exampredict/review.py           Optional detailed-view triage
exampredict/export.py           Markdown, escaped HTML and spreadsheet-safe CSV
```

## Dataset Availability

The original exam papers and course materials are not included in this public repository due to copyright considerations.
Users can provide their own datasets to perform exam analysis, topic prediction and mock exam generation.
Some experimental results and tests may require the original dataset to be fully reproduced.