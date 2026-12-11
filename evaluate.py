"""Run both rankers on the same queries, candidate sets, and binary judgments."""
import argparse
import json
from statistics import mean

from engine import DATA, Index


def metrics(rows, relevant):
    ids = [row["doc"]["id"] for row in rows]
    first = next((rank for rank, i in enumerate(ids, 1) if i in relevant), None)
    return sum(i in relevant for i in ids[:5]) / 5, 1 / first if first else 0


def evaluate():
    cases = json.loads((DATA / "judgments.json").read_text(encoding="utf8"))
    index = Index()
    output = []
    for c in cases:
        if not set(c["relevant"]) <= index.docs.keys():
            raise ValueError(f"Unknown document in {c['id']}")
        result = index.search(c["query"], c["library"], c["version"])
        entry = {"id": c["id"]}
        for mode in ("baseline", "aware"):
            p5, rr = metrics(result[mode], c["relevant"])
            entry[mode] = {"p5": p5, "rr": rr, "top5": [r["doc"]["id"] for r in result[mode][:5]]}
        output.append(entry)
    return {"queries": output, "mean": {mode: {m: mean(e[mode][m] for e in output)
            for m in ("p5", "rr")} for mode in ("baseline", "aware")}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", action="store_true", help="include per-query results and top five IDs")
    args = parser.parse_args()
    result = evaluate()
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{len(result['queries'])} queries | illustrative judgments\nRanker       P@5      MRR")
        for name, values in result["mean"].items():
            print(f"{name:10} {values['p5']:7.3f} {values['rr']:8.3f}")
