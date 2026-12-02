# Sanad · سند

Sanad is the Mauritanian Journal officiel (1959-2026, Arabic and French), searchable from a phone or a laptop. For each text it shows whether it was in force on a given date, and it always shows the printed page as proof.

- Search, status, page images and prepared answers run on one machine with **no internet and no cloud account**. Tested: the browser contacts only `localhost`.
- The **chat** (`#/chat`) is the only part that calls outside: it sends the question (national ID numbers, phone numbers, e-mails and IBANs masked first) and the retrieved Gazette texts to the language model set in `llm.py`. Without a model configured, the chat says so and the search without AI keeps working.
- Interface in Arabic (default), French and English.
- Not legal advice: only the Journal officiel is authoritative.

## What you need
- Linux with Python 3.11+ and [`uv`](https://docs.astral.sh/uv/).
- `pdftoppm` (poppler-utils) to draw the page images.
- Optional: `tesseract` with the `osd` model, to turn upright the pages that were scanned sideways.
- **The data folder** `08-journal-officiel-texte/`, built by the Gazette pipeline (`ocr-test-2026-11-21/rebuild_all.sh`), with:
  - `gazette.sqlite`, `acts.sqlite`, `legal_graph.sqlite`, `graph.sqlite`, `search-norm.sqlite`, `articles-fts.sqlite`, `lexicon-fr-ar.json`.
- **The original PDFs** of the Journal officiel (for the page images). The path is `CORPUS` in `server/app.py`.
- **The pipeline folder** (`ocr-test-2026-11-21/`): the server imports `legal_graph`, `textnorm`, `legal_agent` (pure functions only) and `article_search` from it.

## Start it
```bash
cd sanad-app
SANAD_DENSE=1 SANAD_DENSE_THREADS=4 SANAD_XLANG=1 SANAD_MAX_TOKENS=8000 \
SANAD_LLM=anthropic SANAD_LLM_MODEL=claude-haiku-5-5 SANAD_LLM_REWRITE_MODEL=claude-haiku-5-5 \
uv run --with fastapi --with uvicorn --with snowballstemmer --with numpy --with pillow --with boto3 \
  --with onnxruntime --with tokenizers python server/app.py --port 8765      # then open http://localhost:8765
# for other computers on the office network:   ... python server/app.py --host 0.0.0.0 --port 8765
```
- Search by meaning (`SANAD_DENSE=1`) uses BGE-M3 fine-tuned on Gazette question-article pairs, run on the CPU with ONNX:
  `08-journal-officiel-texte/models/bge-m3-sanad-ft/onnx/` and the article vectors in `vectors-bge-m3-ft/`. `SANAD_FT=0` uses the base model.
- The chat model (`llm.py`, `SANAD_LLM`):
  - `bedrock`: Claude on Amazon Bedrock eu-central-1, the hackathon sandbox, until 28 Nov 2026;
  - `anthropic`: the Anthropic API, with `ANTHROPIC_API_KEY` in the environment;
  - `openai`: any OpenAI-compatible server (`SANAD_LLM_URL`).
- Measured cost with Haiku 5.5: about $0.004 per answer, and about 9 s of model time.
- The chat stops itself when the project ledger reaches `SANAD_CHAT_STOP_USD` (default 2300).
- After a data rebuild, run `server/build_stats.py` (with `networkx`) and restart the server.
- Paths (defaults = this PC): `SANAD_DATA` (the data folder), `SANAD_FINDINGS` (04-analyse/findings), `SANAD_CORPUS` (the PDFs),
  `SANAD_PIPE` (the pipeline folder), `SANAD_KB` (06-base-assistant), `SANAD_CACHE` (page images). On the CNC server, every path must be
  inside its own project folder, and the server must listen on 127.0.0.1 on a free port.

## How an answer is made
- **Prepared answer:** the question matches one of the answers the AI assistant prepared before the cloud sandbox closed. It is kept only if every number in it is found in its sources. The answers to the independent test questions are replayed only when the judge graded them correct with no side error (final-x2 first, then v3c: 141 of 150; `answer-bank/bank-exclusions.json` lists the ones kept out after a later check).
  - With no model provider: a question that matches a prepared question gets its answer at any turn; a close wording gets the prepared question as a button; anything else gets "not connected" and the no-AI search. The masked-identifier notice is shown in every case.
  - Under every answer, the status block lists only the texts the answer cites (`server/status_refresh.py`, `keep_cited`).
- **Chat (AI):** `server/chat_api.py`, `POST /api/chat`. The steps:
  1. a follow-up ("and for civil servants?") is rewritten into one standalone question from the last 3 turns, and shown as "understood";
  2. a prepared answer is used if it is the same question;
  3. otherwise the checked pipeline runs (`legal_agent.run`):
     - retrieval: words, FR↔AR word list and meaning search, plus the question translated FR↔AR;
     - the status of each cited text on the date asked;
     - the answer, from those texts only, in the question's language;
     - a refusal when the texts do not support an answer;
     - every number checked against the sources;
     - a fixed note on old ouguiya amounts before 2018.
  - One answer at a time. Each exchange is logged locally in `data/chat-log.jsonl`.
- **Texts only (no AI):** otherwise, the app shows:
  - the acts named in the question, with their status on the date asked;
  - the articles closest to the question (`article_search.py`: normalised words, FR↔AR word list, a small list of everyday and Hassaniya words; acts about named persons pushed down; codes first; repealed texts pushed down);
  - the closest Gazette pages.

## Checks you can run
| Check | Command | Last result |
|---|---|---|
| Every button, 3 languages, keyboard, axe WCAG AA on every page, one check per critic P1, the v3 pages (merged Explore, full law network, subjects, institutions, How Sanad works, About) | `env -u VIRTUAL_ENV PATH=$HOME/.local/bin:/usr/bin:/bin uv run --isolated --no-project -q --with playwright python design/walk.py` (server running) | 250/250 incl. 69 axe WCAG 2.1 AA audits and the late-date note check (27 Nov 04:35 UTC, after D12b-D12d and D13; log `design/v3/walk-2026-11-27-d12d.log`) |
| 16 everyday questions (FR, AR, Hassaniya) reach the right act | `uv run --with boto3 --with numpy --with snowballstemmer python ../../aws-sandbox-2026-11/ocr-test-2026-11-21/citizen_check.py` | 16/16 acts, 7/7 exact articles (27 Nov, on this PC and on the CNC test copy) |
| No-AI mode on the 139 answerable questions of the independent test set: is the evidence page on screen? | `uv run --with fastapi --with uvicorn --with snowballstemmer --with numpy --with pillow --with boto3 python server/texts_eval.py` | page shown 120/139 (86.3%); right act shown 125/139 (re-measured 27 Nov after D12b, unchanged; 26 Nov: fine-tuned model, article repairs, individual-measure fix, 736 acts recovered from their twin; 102/139 with words only on 25 Nov); page or the same article in the other edition 131/139 (second measure, 27 Nov) |
| Prepared answers: a reworded question finds its answer, never another one | `uv run -q --with fastapi --with uvicorn --with snowballstemmer --with numpy --with pillow --with boto3 python design/bank_match_check.py` | 141/150 independent questions find their prepared answer, 0 wrong matches; 3,878 rewordings find their own answer, 0 another (27 Nov) |
| Status engine on 100 point-in-time questions | `uv run --with boto3 --with numpy --with snowballstemmer python ../../aws-sandbox-2026-11/ocr-test-2026-11-21/status_check.py` | 97/100 (27 Nov 19:25 UTC, after 76 change-event corrections each confirmed by three readings; the lost item had passed through a wrong event) |
| Chat on the 150 independent questions (61 AR, 89 FR), graded by a blind AI judge holding the answer keys | `aws-sandbox-2026-11/ocr-test-2026-11-21/answer-bank/answers-final-x4/` and `FINAL-X4-JUDGE.md` | 145/150 = 96.7% (95% CI 92.4-98.6), 0 wrong, 0 invented, all in the question's language (27 Nov); 45 more items by another agent: 41/45 (`AG6B-JUDGE.md`) |
| Gazette errors read three times (Opus/Claude Code, Sonnet, Opus) on the page images, values never shown to the readers | `../../aws-sandbox-2026-11/ocr-test-2026-11-21/recheck_findings.py` (results `findings/recheck-3.jsonl`) | 432 published, 65 held back (`/api/findings/held`) (27 Nov) |
| Proof images of the findings (printed line, figure boxed) read back by a vision model | `make_finding_crops.py`, `verify_crops.py` | 540/540 crops read as the finding's figure (27 Nov) |
| Error exercise: rules, ledger tamper tests, every recorded run re-verified | `cd server && python -m exercise.selftest` | all pass (27 Nov) |
| Error exercise with AI agents (Haiku on Bedrock), 3 scenarios x AR/FR; a second model reads each claim against its cited texts and each action for its legal basis | `cd server && python -m exercise.run --scenario <id> --models bedrock --lang fr --repeat 3` | final code: pass^3 in all 6 scenario x language pairs (18/18 runs); 78% of 779 claims fully supported, 2% not (labelled); keyword baseline 0/6 (28 Nov) |
| 10 surprise judge events, graded blind by independent agents | `python -m exercise.judge_rehearsal --tag <t>`; grades in `validation/judge-rehearsal-grades-*` | 0 fail / 10 partial in the last rehearsal (from 5 fails in the first, 27 Nov) |
| Follow-up rewriting (30 conversations, AR/FR) | `python ../../aws-sandbox-2026-11/ocr-test-2026-11-21/eval_chat_rewrite.py` | 30/30 (25 Nov) |
| The key quote of each answerable test question is in the texts given to the chat model (offline, no model call) | `SANAD_DENSE=1 uv run -q --with numpy --with snowballstemmer --with onnxruntime --with tokenizers --with boto3 python ../../aws-sandbox-2026-11/ocr-test-2026-11-21/eval_context_recall.py` | 138/139 (26 Nov; 118/139 in the configuration judged 132/150) |
| Nothing leaves the machine (search, status, pages) | `design/net.py` lists the hosts contacted | only `localhost:8765` on 28 pages incl. the v3 pages and the meaning map (27 Nov); the chat's model call, when connected, is made by the server, after masking |

## Files
- `server/app.py`: the API (read-only SQLite).
- `server/titles.py`: cleans act titles.
- `server/build_stats.py`: the numbers and the law network shown in Explore.
- `server/build_network.py`: the full law network (a dot for each of the graph's texts), laid out offline into `web/data/network-full.json` and `network-titles.json`: `uv run --isolated --no-project -q --with igraph --with numpy python server/build_network.py`, after `build_stats.py`.
- `design/v3/UX-AUDIT-2026-11-27.md`: the v3 page-by-page audit (empty space measured, motion, merges, standard pages, font, network) and what changed.
- `web/`: the app, with no framework. Fonts are bundled (OFL licences in `web/fonts/`).
- `design/`:
  - `DESIGN-PLAN.md`: colours, type, layout, principles;
  - `SCREEN-REVIEW.md`: what the screenshots showed and what was fixed;
  - `DEMO-SCRIPT-7MIN.md`;
  - `screens/`;
  - the logo sources.

## Known limits
- **Missing acts:** some headings are unreadable on the scans, so those acts are missing from the index.
- **"Presumed in force" is not certainty:** the index of repeals is partial, and implicit repeal is for a judge to decide.
- **Number homonyms:** one number can belong to two decrees (two series). The engine uses the date when the user gives it.
- **No-AI search** shows the right page for 120 of 139 independent questions (the right act for 125): 19 still miss the page. (The former known miss, "Combien de personnes faut-il pour créer une association ?", now finds loi 2021-004 first.)
- **Chat:**
  - judged correct on 132 of 150 questions by an AI judge, not yet by jurists;
  - 18 answers were wrong or incomplete:
    - 10 because the right article was not among the texts given to the model;
    - 2 because the excerpt stopped before the article;
    - 6 because the model misread texts it had (judge's cause labels);
  - always check the cited page.
- **Arabic Penal Code:** the archive's Arabic edition starts in 1989, so the 1983 Arabic text is absent.
- **Dates:** 34 acts are dated more than 31 days after the issue that printed them. Most are the Gazette's own misprints (kept as printed);
  some may be our misreadings not yet checked on the image. The act page says so. 14 of our misreadings were corrected from the page image (D12b, D12f, D12g); the rest were checked on the image or are illegible.
- **Personal data:** the Gazette contains names and national ID numbers. Keep the app on an internal network. Public release only under loi 2017-020 (APD steps).
