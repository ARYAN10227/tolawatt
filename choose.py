"""Apply the rule in PREDICTIONS.md: more right answers wins, battery breaks a tie."""
import json
import sys

from summary import summarise

rows = [json.loads(line) for line in open(sys.argv[1])]
table = summarise(rows)
assert all(table[s]["people"] == 10 for s in ("once", "name")), "the practice run is not finished"
print(max(("once", "name"), key=lambda s: (table[s]["right"], -table[s]["mwh"])))
