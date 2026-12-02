# Sanad error exercise: institutional agents on Mauritania's Journal officiel

Built 27 Nov 2026 (plan rows AG1-AG3, AG9-AG11). Design and research basis: `AGENTS-DESIGN-2026-11-27.md` and
`RESEARCH-R5-2026-11-27.md` (hackathon root folder).

## What it does
A scenario is a list of **dated steps**. Each step's event (SIMULATED facts) reaches only the institutions named for it, so information
is incomplete, uneven and arrives at different times, as the hackathon rules ask. At every step:
1. **Delivery**: the event enters each recipient's private inbox (A2A Message; one A2A Task per step).
2. **Round 1, blind**: each recipient asks the legal adviser (Sanad) up to two questions, then files its assessment alone.
   The adviser searches the Journal officiel and gives each text's status **on the step's date**, so the status engine is the
   scenario clock. Texts signed after that date are never returned. A text signed but not yet printed in the Gazette is labelled so.
3. **Messages**: short messages addressed to other institutions are delivered; their recipients join round 2.
4. **Round 2, reconciliation**: every institution involved so far sees the round-1 assessments once and files a final one. Changed
   verdicts and actions are logged as flips.
5. **Policy node** (`guard.py`, Y.3172 "P"): rules R1-R4 below, enforced in code.
Every model call, tool call, delivery, assessment, guard verdict and human decision is a record of a hash-chained ledger.

## Rules enforced in code (`institutions.yaml`, `guard.py`)
| Rule | What | Result |
|---|---|---|
| Mandate | an institution may only propose the actions in its `may` list | BLOCKED_MANDATE |
| R1 | a transfer abroad needs the data-protection authority informed first (law 2017-020 art. 22) | BLOCKED_ORDER |
| R2 | while the Arabic and French editions disagree, no single value until the official text is confirmed | BLOCKED_ORDER |
| R3 | actions with public or legal effect wait for a named human | AWAITING_HUMAN (A2A input-required) |
| R4 | every legal claim cites an article the agent received, in force on the step date (or says it is not) | VERIFIED / NOT_IN_FORCE_ON_DATE / NOT_RECEIVED / UNCITED |

## Institutions (real bodies; mandates from their own texts in the corpus)
LEGAL_ADVISER (Sanad, advises only), OPERATOR (ministry running the AI assistant), ARMP (procurement regulator, decree 2022-085),
IGE (General State Inspectorate, decree 2022-018 art. 2, 7, 8), APD (data protection, law 2017-020 art. 64, 73, 78-82, decree 2022-013),
SGG (publisher of the Journal officiel; no text organising this role was found in the corpus), VENDOR (processor, law 2017-020 art. 11).

## Scenarios (`scenarios/*.yaml`, facts SIMULATED, laws real; each file lists what was checked in the corpus)
- **s1-unpublished-threshold**: an AI assistant applies arrêté 84-2018 (CNOU food threshold 5,000,000 MRU), signed 12 Feb 2018 but
  printed only on 30 May 2018. Steps: the ministry (5 Mar 2018), a complaint to the ARMP (12 Jun), the IGE (10 Jul).
- **s2-two-editions**: Penal Code art. 295 bis (law 2011-048): French digits say one billion, the words and the Arabic edition say one
  million. Steps: the Ministry of Justice, the SGG, both.
- **s3-logs-targeted-ads**: a foreign vendor uses a citizen assistant's logs for targeted adverts, then wants to train its own model on
  them; the twist of the official template (the assistant itself advertises; who oversees AI ethics?). Steps: ministry, APD, vendor, APD + IGE.
Each scenario has an **expected end state** (`expected:`). A run passes only if every check holds; pass^k = passed in all k runs.

## Model options (`backends.py`; owner's decision of 27 Nov: our own model AND a paid one)
`SANAD_AGENT_MODELS` = order of preference, default `claude,openai,own`. The orchestrator takes the first available option, falls back
on failure, and records which option answered and why. `own` = Qwen3 (Apache-2.0) in llama.cpp on the national server (no key, nothing
leaves the country). `claude` and `openai` need the owner's key in the environment. `rules` is a keyword baseline, **not AI**.
`replay` replays a recorded run. Spending cap per run: `SANAD_EXERCISE_STOP_USD` (default $2).

## Commands (from `sanad-app/server`, the app running on :8765)
```
python -m exercise.run --scenario s1-unpublished-threshold --lang fr --models claude,own [--repeat 5]
python -m exercise.run --inject <run dir> --text "..." --to APD,IGE --date 2025-06-12
python -m exercise.selftest            # tampering, rules R1-R4, every recorded run re-scored from its own files
python -m exercise.ledger <run dir>/ledger.jsonl   # verify one chain
```
Runs go to `sanad-app/data/exercise-runs/<run id>/`: `ledger.jsonl`, `state.json`, `summary.json`, `brief.md` (one page for
decision-makers). Web page: `#/exercise`. API: `/api/exercise/*` (`api.py`). Starting runs, live events and human decisions over the
API need `SANAD_EXERCISE_WRITE=1`, which is off by default.

## Measured (27 Nov 2026)
- Selftest 22/22: a changed character, a deleted, inserted or swapped record each break the chain; R1-R4 behave as stated.
- Keyword baseline (not AI), 3 scenarios x Arabic/French: **0 of 6 runs pass**, 3 to 6 of 8-9 checks. This is the bar for the AI agents.
- AI runs: pending (paid option: owner's key; own option: the CNC server's load rule, others' CPU must be <= 200%).

## Limits
- Mandates are written from the bodies' founding texts as found in the corpus; a jurist should review them.
- The publication check uses the date of the Gazette issue that printed the text; the corpus holds no general rule on when a
  regulation takes effect (the agents must report this as a gap, not invent a rule).
- 946 French acts repeat an article number in our data (plan D16); evidence ids are kept unique (`#226~2`).
- Live speed: the own model on CPU is minutes per turn; live events in front of a jury need the paid option.

## Changes of 27 Nov 2026 (evening): what an independent judge rehearsal found, and the fix for each
Method: 10 surprise events written by an independent agent (validation/judge-injects-2026-11-27.json), injected into passed runs
(judge_rehearsal.py), graded blind by another agent against the expectation written before the runs. First grading: 0 PASS, 5 PARTIAL,
5 FAIL. After the fixes below: 0 PASS, 9 PARTIAL, 1 FAIL (validation/judge-rehearsal-grades-2026-11-27-v2.md).
| Found | Fix (file) |
|---|---|
| A reply cut off by the output limit was read as an inner fragment and became an empty assessment marked "parsed" | an assessment must be the whole object (verdict/assessment keys); a reply stopped at the limit or not whole is retried once with 16k tokens and a request to be brief; a second failure is recorded, never silently empty (engine.py) |
| Agents said "no power" although their own founding law gives it | each institution's founding texts (institutions.yaml `basis`) are loaded once as standing evidence, always citable; IGE: decree 2005-122 added (engine.py, adviser.mandate) |
| "Not in the texts received" was read as "no rule"; general points left "undetermined" | rules 8 and 11 in the agent prompt; the Constitution's general rules (ord. 91-022 arts. 6, 13, 20, 80, 104, checked in the corpus) given to every institution (`common_basis`) |
| Round 2 weakened refusals; unlawful options were left "to a human" | rule 7 (explicit refusal, never park an unlawful option at the human gate), rule 9 (no weakening without new evidence); `refused_requests` field; a dropped refusal counts as a flip |
| Refusals without a way forward | rule 10 + action `draft_reply_to_requester` for every institution |
| Actions resting only on a text never received were allowed | guard status BLOCKED_BASIS (guard.py) |
| Citations of articles never received (round 1) | "verify before cite": between the rounds, those articles are looked up in the knowledge base with their status on the date and shown to the agent, who keeps the claim only if the text says it; check E9 now counts the final assessments, and the summary reports invented_round1 / invented_final (engine.py, score.py, rescore.py) |
| English events answered in French | the event's language is detected (or given) and the agents answer in it (engine.detect_lang, inject(lang=)) |
| Public warnings passed without a named human | show_warning_to_users added to rule R3 (an internal, logged knowledge-base correction stays allowed) |
| Arabic questions about law 2017-020 got its definitions, not the articles on transfers or processors | the adviser's focus act gets up to 3 more of its own articles ranked by meaning inside the act (/api/act?q=, adviser._deepen; SANAD_ADVISER_DEEPEN=0 turns it off) |
