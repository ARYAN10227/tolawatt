#!/bin/zsh
# Waits for the practice run, applies the rule, then runs the held-out people twice.
set -e
cd "${0:A:h}"
export SENTRY_AGENT_HINTS=0
while pgrep -f "bin/python run.py dev v1 once name" >/dev/null; do sleep 3; done
RUN=$1
WIN=$(.venv/bin/python choose.py $RUN)
.venv/bin/python summary.py $RUN | tee CHOICE.txt
echo "chosen by the rule: $WIN" | tee -a CHOICE.txt
git add -A
git -c user.name=ARYAN10227 -c user.email=191250587+ARYAN10227@users.noreply.github.com commit -qm "Practice run finished: the rule picks $WIN"
for seed in 7 8; do caffeinate -i .venv/bin/python run.py held_out v1 $WIN --seed $seed; done
.venv/bin/python summary.py results/held_out-*.jsonl
date
