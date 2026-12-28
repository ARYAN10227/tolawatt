"""Why were the wrong answers wrong? Reads the stored spans, not the results files.

    python report.py held_out v1 once
    python report.py held_out save        # writes results/held_out-shown.jsonl
"""
import json
import re
import statistics as st
import sys
from collections import defaultdict

from replay import HERE, spans


def runs(group):
    """One dict per person and setup: the root span, its steps, and every code the tools showed."""
    traces = defaultdict(list)
    for s in spans():
        if str(s["a"].get("run_id", "")).startswith(group):
            traces[s["a"]["run_id"], s["a"]["setup"], s["a"]["person"]].append(s)
    for t in traces.values():
        root = [s for s in t if s["a"]["sentry.op"] == "gen_ai.invoke_agent"]
        if root:
            a = root[0]["a"]
            text = "\n".join(s["a"].get("gen_ai.tool.call.result", "") for s in t if s["a"]["sentry.op"] == "gen_ai.execute_tool")
            yield {"trace": root[0]["trace_id"], "run": a["run_id"], "setup": a["setup"], "person": a["person"], "right": a["answer.right"],
                   "mwh": a["energy.mwh"], "saved": a["answer.saved"], "expected": a["answer.expected"],
                   "shown": bool(re.search(rf"(?m)^{a['answer.expected']} [A-Z]", text)),
                   "errors": [s["a"]["error.type"] for s in t if s["a"].get("error.type")]}


def save(group):
    """Keep the answer without the traces, which are not in the repository."""
    out = HERE / "results" / f"{group}-shown.jsonl"
    rows = [r for r in runs(group)] + [r for r in runs("redo-" + group)]
    out.write_text("".join(json.dumps(r) + "\n" for r in sorted(rows, key=lambda r: (r["run"], r["person"], r["setup"]))))
    print(out)


def main(group, *setups):
    if setups == ("save",):
        return save(group)
    found = list(runs(group))
    redone = {(r["run"].rsplit("-", 1)[1], r["person"]): r["run"] for r in runs("redo-" + group)}
    found = [r for r in found if (r["run"].rsplit("-", 1)[1], r["person"]) not in redone] + list(runs("redo-" + group))
    done = defaultdict(set)
    for r in found:
        done[r["run"], r["person"]].add(r["setup"])
    for name in setups:
        g = [r for r in found if r["setup"] == name and set(setups) <= done[r["run"], r["person"]]]
        wrong = [r for r in g if not r["right"]]
        e = sorted(r["mwh"] for r in g)
        print(f"{name}: {len(g)} runs, {len(g) - len(wrong)} right, {len(wrong)} wrong. "
              f"In {sum(not r['shown'] for r in wrong)} of the wrong ones no tool ever showed the right code. "
              f"When it was shown: {sum(r['right'] for r in g if r['shown'])}/{sum(r['shown'] for r in g)} right. "
              f"mWh mean {st.mean(e):.1f}, median {st.median(e):.1f}, lowest {e[0]:.1f}, highest {e[-1]:.1f}. "
              f"tool errors {sum(len(r['errors']) for r in g)}")


if __name__ == "__main__":
    main(*sys.argv[1:])
