# Tolawatt

**An offline agent that finds a person's official job code, with the battery cost of every step in its Sentry trace.**

[[THUMB]]

A survey worker is in a village with no power and no signal. People say what they do in their own words: "I sit by the highway and fix punctures." The survey needs one of 436 official job codes (ISCO-08). Tolawatt finds it with Qwen3-4B running on the laptop, and records how many milliwatt-hours each model call and tool call used.

A tola is a hamlet, and an old Indian unit of weight.

## What it found

24 people the agent was never tuned on, two rounds each, on a MacBook Air M3:

[[FINAL_TABLE]]

- [[REACH]]
- Writing one token costs about as much battery as reading six.
- Turning off reasoning saved the most battery of any single fix, and dropped practice answers from 8 right to 5.

**Half right is not good enough to use alone.** A person must check the codes.

## How it works

```
spoken answer -> model call -> search_codes / read_code -> model call -> save_answer
                     |                |                        |
                     +---- one Sentry span each, with energy.mwh ----> outbox/ (files)
                                                                          |
                                              back online: python outbox.py -> Sentry
```

| File | What it does |
|---|---|
| `agent.py` | the agent, its three tools, and the versions compared here |
| `meter.py` | reads the Mac's energy counters: whole GPU, plus this process on the CPU. No admin rights |
| `outbox.py` | stores Sentry envelopes on disk, posts them later |
| `codes.py` | keyword search over the code book |
| `run.py` | runs the test people through several versions, taking turns |
| `summary.py`, `report.py` | the tables here, and why wrong answers were wrong |
| `laptop_power.py` | whole-laptop power during a run |
| `replay.py` | draws two traced runs side by side at real speed |
| `PREDICTIONS.md` | my guesses and the rule for picking the final version, committed before those runs |
| `results/` | every run, one line per person |

## Run it

Needs an Apple Silicon Mac, Python 3.12, and about 3 GB of disk for the model.

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python get_codes.py                       # downloads the code book from the ILO
.venv/bin/python -m unittest                        # 14 tests, no model needed
.venv/bin/python run.py dev v1 once --limit 2       # first run downloads the model, 2.3 GB
.venv/bin/python replay.py d01 v1 once              # then open demo/replay-d01.html
echo 'SENTRY_DSN=your-dsn' > .env
.venv/bin/python outbox.py                          # sends the stored traces
```

## Limits

- One laptop, one small model, 34 short English answers. They were written for this test with AI help and are not from real villagers. The expected codes come from the ILO's own example occupations.
- `energy.mwh` is the chip, not the screen or the rest of the laptop. The GPU counter covers the whole Mac, and the Mac was in light use during the runs.
- [[CHARGE]]
- The search is plain keyword matching. It is the weakest part.

## Credits

[[TEAM]]

Built with Claude Code, which wrote most of the code and helped with the text. The job codes are ISCO-08 by the International Labour Organization, downloaded and not copied here. The model is [Qwen3-4B-4bit](https://huggingface.co/mlx-community/Qwen3-4B-4bit) (Apache-2.0). The idea of billing AI by energy came from reading about Neuralwatt.

MIT licence.
