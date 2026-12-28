"""Run the survey answers through one or more setups and store every number.

    python run.py dev v1 short nothink cache all
    python run.py held_out v1 all --seed 7

The setups take turns on each person, so a warm laptop does not favour whichever ran first.
"""
import argparse
import json
import pathlib
import time

import sentry_sdk

from agent import SETUPS, Brain, code_person
from codes import CodeBook
from outbox import OFFLINE_DSN, Outbox

HERE = pathlib.Path(__file__).parent


def start_tracing():
    sentry_sdk.init(dsn=OFFLINE_DSN, transport=Outbox, traces_sample_rate=1.0, environment="field",
                    release="occupation-coder@1.0.0", server_name="field-laptop",
                    data_collection={"gen_ai": {"inputs": True, "outputs": True}})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("group", choices=["dev", "held_out"])
    p.add_argument("setups", nargs="+", choices=list(SETUPS))
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--limit", type=int)
    p.add_argument("--redo", nargs="+", help="only these people; their rows replace the first ones in the tables")
    a = p.parse_args()
    people = json.loads((HERE / "answers.json").read_text())[a.group][: a.limit]
    people = [x for x in people if not a.redo or x["id"] in a.redo]
    start_tracing()
    brain, book = Brain(), CodeBook()
    run_id = f"{'redo-' if a.redo else ''}{a.group}-{time.strftime('%d%H%M')}-s{a.seed}"
    out = HERE / "results" / f"{run_id}.jsonl"
    out.parent.mkdir(exist_ok=True)
    brain.reply([{"role": "user", "content": "hi"}], SETUPS["nothink"], 0)  # first call loads the weights
    with out.open("w") as f:
        for i, person in enumerate(people):
            for k in range(len(a.setups)):
                setup = SETUPS[a.setups[(i + k) % len(a.setups)]]
                brain.forget()
                r = code_person(brain, book, person, setup, a.seed, run_id)
                f.write(json.dumps(r) + "\n")
                f.flush()
                print(f"{r['person']} {r['setup']:8} {r['saved']} {'ok ' if r['right'] else 'BAD'} "
                      f"{r['calls']} calls {r['tokens_in']:6} in {r['tokens_out']:5} out {r['seconds']:6.1f}s "
                      f"{r['mwh']:6.1f} mWh (read {r['reading_mwh']:.1f}, write {r['writing_mwh']:.1f})", flush=True)
    sentry_sdk.flush(timeout=10)
    time.sleep(2)  # the SDK's own thread may still be writing the last spans; exiting now loses them
    print("saved", out)


if __name__ == "__main__":
    main()
