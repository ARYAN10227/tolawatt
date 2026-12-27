"""Turn results/*.jsonl into the tables used in the post.  python summary.py results/<run>.jsonl ..."""
import json
import sys
from collections import defaultdict


def summarise(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["setup"]].append(r)
    table = {}
    for name, g in groups.items():
        n = len(g)
        total = {k: sum(r[k] for r in g) for k in
                 ("mwh", "reading_mwh", "writing_mwh", "tokens_in", "tokens_kept", "tokens_out", "seconds", "calls", "tool_errors")}
        table[name] = {"people": n, "right": sum(r["right"] for r in g), **{k: v / n for k, v in total.items()}}
    return table


def main():
    rows = [json.loads(line) for path in sys.argv[1:] for line in open(path)]
    done = defaultdict(set)
    for r in rows:
        done[(r["run_id"], r["person"])].add(r["setup"])
    every = {r["setup"] for r in rows}
    rows = [r for r in rows if done[(r["run_id"], r["person"])] == every]  # only people every setup has finished
    table = summarise(rows)
    base = table.get("v1") or next(iter(table.values()))
    print(f"{'setup':8} {'right':>7} {'mWh':>6} {'vs v1':>6} {'read':>6} {'write':>6} {'tok in':>7} {'vs v1':>6} {'reused':>7} {'tok out':>7} {'secs':>6} {'calls':>5} {'errs':>5}")
    for name, t in table.items():
        print(f"{name:8} {t['right']:>3}/{t['people']:<3} {t['mwh']:6.1f} {t['mwh'] / base['mwh'] - 1:+6.0%} {t['reading_mwh']:6.1f} "
              f"{t['writing_mwh']:6.1f} {t['tokens_in']:7.0f} {t['tokens_in'] / base['tokens_in'] - 1:+6.0%} {t['tokens_kept']:7.0f} "
              f"{t['tokens_out']:7.0f} {t['seconds']:6.1f} {t['calls']:5.1f} {t['tool_errors']:5.1f}")


if __name__ == "__main__":
    main()
