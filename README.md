# Sanad

Search, status-at-a-date and proof over Mauritania's Journal officiel, in Arabic, French and English, with institutional agents
tested in error scenarios. Team SANAD-MR, ITU AI for Good UAE hackathon (final, Dubai, 9 December 2026).

## What is in this repository
- `app/`: the web application (server in `app/server`, front end in `app/web`) and the institutional agents (`app/server/exercise`).
- `pipeline/`: reading, indexing and status engine for the Gazette (acts, articles, events, French/Arabic twins, search).
- `itu-adapter/`: export of the law articles into ITU's knowledge-base format (Y.3172).
- `Sanad_SANAD-MR_AI4Good_UAE_Report_final-draft.pdf`: the project report.

## What is not in this repository
The data is not published: no Gazette text extracted by OCR, no databases, no vectors, no evaluation sets, no logs. The code runs
against data folders given by environment variables (`SANAD_DATA`, `SANAD_PIPE`, `SANAD_KB`, `SANAD_CORPUS`).

## Licence
The source code is under the MIT licence (`LICENSE`). The licence covers the code only, not any data.
