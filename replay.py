"""Draw two traced runs side by side, at real speed, from the spans that go to Sentry.

    python replay.py <person> <setup> <setup> [run_id]     # writes demo/replay-<person>.html
"""
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).parent


def spans():
    for f in sorted([*(HERE / "sent").glob("*.envelope"), *(HERE / "outbox").glob("*.envelope")]):
        for line in f.read_bytes().split(b"\n"):
            if line.startswith(b'{"version"'):
                for item in json.loads(line)["items"]:
                    yield {**item, "a": {k: v["value"] for k, v in item["attributes"].items()}}


def text_of(messages):
    return json.loads(messages)[0]["parts"][0]["content"]


def one_run(all_spans, person, setup, run_id=None):
    mine = [s for s in all_spans if s["a"].get("person") == person and s["a"].get("setup") == setup
            and (not run_id or s["a"].get("run_id") == run_id)]
    roots = [s for s in mine if s["a"]["sentry.op"] == "gen_ai.invoke_agent"]
    if not roots:
        sys.exit(f"no trace for {person} {setup} {run_id or ''}")
    root = roots[-1]
    steps = []
    for s in sorted((s for s in mine if s["trace_id"] == root["trace_id"] and s is not root), key=lambda s: s["start_timestamp"]):
        a = s["a"]
        step = {"start": s["start_timestamp"] - root["start_timestamp"], "end": s["end_timestamp"] - root["start_timestamp"],
                "mwh": a["energy.mwh"]}
        if a["sentry.op"] == "gen_ai.chat":
            reply = text_of(a["gen_ai.output.messages"])
            think = re.search(r"<think>(.*?)</think>", reply, re.S)
            step.update(kind="model", first=step["start"] + a["gen_ai.response.time_to_first_chunk"], read=a["energy.reading_mwh"],
                        write=a["energy.writing_mwh"], tokens_in=a["gen_ai.usage.input_tokens"],
                        kept=a["gen_ai.usage.cache_read.input_tokens"], tokens_out=a["gen_ai.usage.output_tokens"],
                        think=(think.group(1) if think else "").strip())
        else:
            result = a["gen_ai.tool.call.result"]
            step.update(kind="tool", name=a["gen_ai.tool.name"], args=json.loads(a["gen_ai.tool.call.arguments"]),
                        found=re.findall(r"(?m)^(\d{4}) ([A-Z][^\n(]+)", result)[:5], error=a.get("error.type"))
        steps.append(step)
    a = root["a"]
    return {"setup": setup, "person": person, "run_id": a["run_id"], "trace_id": root["trace_id"],
            "answer": text_of(a["gen_ai.input.messages"]), "saved": a["answer.saved"], "right": a["answer.right"],
            "mwh": a["energy.mwh"], "seconds": root["end_timestamp"] - root["start_timestamp"], "steps": steps}


def main(person, left, right, run_id=None):
    found = list(spans())
    runs = [one_run(found, person, s, run_id) for s in (left, right)]
    page = (HERE / "demo" / "template.html").read_text()
    out = HERE / "demo" / f"replay-{person}.html"
    out.write_text(page.replace("/*RUNS*/[]", json.dumps(runs).replace("</", "<\\/")))
    print(out, [(r["setup"], r["saved"], round(r["mwh"], 1), round(r["seconds"], 1)) for r in runs])


if __name__ == "__main__":
    main(*sys.argv[1:])
