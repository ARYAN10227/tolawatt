"""Whole-laptop power while a run goes on, to answer "how many people per charge?"

    python laptop_power.py            # samples every 5 s while run.py is running
    python laptop_power.py report     # joins the samples with the stored spans

macOS updates this figure about once a minute or faster, and it includes the screen and other apps.
"""
import json
import pathlib
import re
import statistics as st
import subprocess
import sys
import time

LOG = pathlib.Path(__file__).parent / "results" / "laptop-power.jsonl"


def sample():
    text = subprocess.run(["ioreg", "-rn", "AppleSmartBattery"], capture_output=True, text=True).stdout
    get = lambda k: int(re.search(rf'"{k}"\s*=\s*(\d+)', text).group(1))
    return {"t": time.time(), "watts": get("SystemLoad") / 1000, "mah": get("AppleRawMaxCapacity"), "volts": get("Voltage") / 1000}


def watch():
    with LOG.open("a") as f:
        while subprocess.run(["pgrep", "-f", "run.py held_out"], capture_output=True).returncode == 0:
            f.write(json.dumps(sample()) + "\n")
            f.flush()
            time.sleep(5)


def report():
    from replay import spans
    rows = [json.loads(line) for line in LOG.open()]
    used = {}
    for s in spans():
        a = s["a"]
        if a["sentry.op"] == "gen_ai.invoke_agent" and str(a.get("run_id")).startswith("held_out"):
            w = [r["watts"] for r in rows if s["start_timestamp"] <= r["t"] <= s["end_timestamp"]]
            if w:
                used.setdefault(a["setup"], []).append((st.mean(w) * (s["end_timestamp"] - s["start_timestamp"]) / 3600, st.mean(w)))
    print(f"{len(rows)} samples")
    for name, v in used.items():
        print(f"{name}: {len(v)} people, {st.mean(x[0] for x in v) * 1000:.0f} mWh of the whole laptop each, {st.mean(x[1] for x in v):.1f} W on average")


if __name__ == "__main__":
    report() if sys.argv[1:] == ["report"] else watch()
