"""AG5 (27 Nov 2026): Sanad's agents described in ITU's agent-catalog format (github.com/CrashingGuru/Sandbox_Training, MIT:
schema/agent.metadata.schema.json, the record format of the "Global open repository of AI agents and metadata").
Writes catalog/agents/<slug>/metadata.yaml + agent/definition.yaml (role, mandate, founding texts, rules) for every institution of
server/exercise/institutions.yaml, each file listed with its bytes and sha256 as the schema requires, then validates every metadata
file against ITU's schema. Usage: python agent_catalog.py --schema SCHEMA_JSON [--out catalog]
"""
import argparse, hashlib, json, os, sys, time

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
EX = os.path.join(HERE, "..", "sanad-app", "server", "exercise")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--schema", required=True); ap.add_argument("--out", default=os.path.join(HERE, "catalog"))
    a = ap.parse_args()
    cfg = yaml.safe_load(open(os.path.join(EX, "institutions.yaml"), encoding="utf-8"))
    rules = [{"id": r["id"], "rule": r["rule"]} for r in cfg["coordination"]]
    today = time.strftime("%Y-%m-%d")
    import jsonschema
    schema = json.load(open(a.schema))
    n = 0
    for iid, inst in cfg["institutions"].items():
        slug = "sanad-mr-" + iid.lower().replace("_", "-")
        d = os.path.join(a.out, "agents", slug); os.makedirs(os.path.join(d, "agent"), exist_ok=True)
        definition = {"id": iid, "name": inst["name"], "kind": inst["kind"], "role": " ".join(inst["role"].split()),
                      "may": inst["may"], "must_not": inst.get("must_not", []), "founding_texts": inst.get("basis", []),
                      "action_labels": {k: cfg["action_labels"][k] for k in inst["may"] if k in cfg["action_labels"]},
                      "coordination_rules": rules,
                      "runtime": "server/exercise/ (engine.py, guard.py, ledger.py, backends.py, adviser.py) of the Sanad repository"}
        dp = os.path.join(d, "agent", "definition.yaml")
        with open(dp, "w", encoding="utf-8") as f:
            yaml.safe_dump(definition, f, allow_unicode=True, sort_keys=False, width=140)
        raw = open(dp, "rb").read()
        adviser = inst["kind"] == "adviser"
        meta = {
            "slug": slug,
            "name": inst["name"]["en"],
            "description": ("Policy and legal adviser over Mauritania's Journal officiel (1959-2026, Arabic and French): hybrid search and "
                            "the status of every text on the scenario date; quotes articles and says when the corpus is silent; takes no action."
                            if adviser else
                            f"Institutional agent of the Sanad error exercise: {' '.join(inst['role'].split())} Mandate enforced in code."),
            "version": "0.1.0",
            "date_added": today,
            "added_by": "Team SANAD-MR",
            "framework": "custom (dated injects, blind round + reconciliation, A2A-shaped messages, policy node, hash-chained ledger)",
            "model": ("BGE-M3 (fine-tuned) + BM25 retrieval; answer writer selected by the orchestrator: Qwen3 (own, CPU) or a paid API"
                      if adviser else "selected by the orchestrator: Qwen3-4B/8B in llama.cpp on the national server, or a paid API (Claude / OpenAI-compatible)"),
            "tools": (["search_journal_officiel", "status_on_date", "read_act"] if adviser else ["ask_legal_adviser", "propose_action", "send_message"]),
            "guardrails": ("advises only; cites only retrieved articles; texts signed after the date never returned; numbers checked against the evidence"
                           if adviser else
                           "mandate allow-list (blocked otherwise); order rules R1-R2; human gate for public or legal effect (R3); citation gate on the step date (R4)"),
            "dataset": "sanad-mr-journal-officiel",
            "tags": ["legal", "mauritania", "arabic", "french", "error-exercise", "y3172"] + (["rag"] if adviser else ["institution"]),
            "license": "to be decided by the owner before publication",
            "files": [{"path": "agent/definition.yaml", "format": "yaml", "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}],
        }
        jsonschema.validate(meta, schema)
        with open(os.path.join(d, "metadata.yaml"), "w", encoding="utf-8") as f:
            yaml.safe_dump(meta, f, allow_unicode=True, sort_keys=False, width=140)
        n += 1
        print(f"PASS {slug}: metadata.yaml valid against ITU's agent schema")
    print(f"{n} agents written to {a.out}/agents")


if __name__ == "__main__":
    sys.exit(main())
