# Sanad with ITU's reference code (plan AG5, 27 Nov 2026)

The event page asks teams to "use ITU reference code to extract, structure, and ingest data into a vectorized, distributed knowledge
base". Sanad's own pipeline (OCR, article cutting, French/Arabic linking, status engine, hybrid search) is richer than the reference
code, so this folder makes the link visible: Sanad's records go into ITU's own knowledge-base class, and its agents are described in
ITU's own catalog format.

## 1. Knowledge base through ITU's `KnowledgeBase` (`sanad_to_itu_kb.py`)
- ITU code used unchanged: `simulation/server/knowledge/kb.py` and `config.py` of github.com/CrashingGuru/ITUAIReadiness
  (MIT, Vishnu Ram OV), commit 84010da9e9c443afcceeccb86d1700a662223395, fetched as single files (not the whole repository).
- One record per article (ITU's own corpus guidance: "Chunk clause-wise for the Acts"), stored with `KnowledgeBase.add_documents`.
- Metadata: ITU's seven keys with ITU's conventions (`source_file`, `source_type`, `country`, `chunk_index`, `total_chunks`,
  `ingested_at`, `document_category`), plus the legal fields ITU's chunks lack: act id, edition, type, number, year, article, title,
  signature and publication dates (also as YYYYMMDD integers for range filters), issue, page, status today, twin act, `thread_id`
  shared by the two editions, and `eli_style` (an ELI-like path, not an official ELI).
- Embeddings: base BGE-M3 (MIT, not fine-tuned), so the export does not depend on the open licence question of our fine-tuned model
  (plan AG8). General texts only: individual measures naming private persons are not in the vector set.
- Measured 1 Dec 22:4x after the act-index fix (laws and ordinances, live data): **53,978 live articles of 3,701 acts**, 0 general law articles without a base vector (2,068 encoded on the CNC CPU, same model and text format; 300 Kaggle control rows: cosine >= 0.99976). `check`: **7/7 PASS**. (Morning: 52,776 articles of 3,552 acts.)
  The 27 Nov figure (43,809 articles of 2,864 acts) is withdrawn: that export took every row that had a 25 Nov vector, so it held
  16,427 articles RETIRED since by the OCR second reading and the data fixes, and it missed 25,396 live ones. The export now takes
  live rows only, general rules only (today's individual-measure flags), and never an article with a national ID number in context;
  base BGE-M3 vectors for the 78,179 rows added since 25 Nov were made on 1 Dec with the same Kaggle method (300 control rows reproduce
  their 25 Nov vectors: cosine >= 0.99952). Earlier measurement, 27 Nov: `check` **7/7 PASS** with
  ITU's own functions: `search()` finds the queried article first, `search_by_country("Mauritania")` works, an as-of filter through
  `search(where={"published_ord": {"$lte": 20150101}})` excludes law 2017-020, edition + status filters work.
- Full export (all 197,737 live general-text articles with a base vector, 1 Dec; 268 others withheld for an ID number or a private phone/e-mail) is for the CNC server (RAM on this PC is tight).

```
python sanad_to_itu_kb.py export --r1 <ITU repo dir> --out <chroma dir> [--types loi,ordonnance] [--limit N]
python sanad_to_itu_kb.py check  --r1 <ITU repo dir> --out <chroma dir>
(packages: chromadb, pydantic-settings, numpy)
```

## 2. Agents in ITU's catalog format (`agent_catalog.py`)
- Schema: `schema/agent.metadata.schema.json` of github.com/CrashingGuru/Sandbox_Training (MIT), commit
  b4f5073346e4bc661070f53c8e005b229ee1d6bc.
- `catalog/agents/sanad-mr-<institution>/metadata.yaml` + `agent/definition.yaml` (role, mandate, founding texts, coordination rules),
  with bytes and sha256 per file as the schema requires. **7/7 records valid** against ITU's schema (27 Nov).
- The `license` field says "to be decided by the owner before publication": nothing is published without the owner's go.

## Not done yet
- Registration in ITU's Y.3176 peer-to-peer discovery service (needs the Lab's instance).
- A query encoder for questions inside ITU's flow (ITU uses nomic-embed-text through Ollama; our base BGE-M3 vectors need the BGE-M3
  query encoder, present on the CNC copy).
