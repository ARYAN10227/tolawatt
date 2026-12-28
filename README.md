# Tolawatt

**An offline agent that finds a person's official job code, with the battery cost of every step in its Sentry trace.**

[![Watch the demo](docs/video.jpg)](https://www.youtube.com/watch?v=GzKyPHsAH3A)

A survey worker is in a village with no power and no signal. People say what they do in their own words: "I sit by the highway and fix punctures." The survey needs one of 436 official job codes (ISCO-08). Tolawatt finds it with Qwen3-4B running on the laptop, and records how many milliwatt-hours each model call and tool call used.

A tola is a hamlet, and an old Indian unit of weight.

## What it found

24 people the agent was never tuned on, in two rounds, on a MacBook Air M3:

| | v1 | final version |
|---|---|---|
| Right | 26 of 48 | 26 of 48 |
| Battery per person | 79.0 mWh | **24.9 mWh (−68%)** |
| Input tokens per person | 5,308 | 2,049 (1,359 of them reused) |
| Time per person | 87 s | 35 s |

- v1 got 22 of 48 wrong. In all 22, no tool had ever shown the model the right code. The keyword search was failing, not the model.
- Writing one token costs about as much battery as reading five.
- Turning off reasoning saved the most battery of any single fix, and dropped practice answers from 8 right to 5.

**Half right is not good enough to use alone.** A person must check the codes.

## How it works

```
their words -> model call -> search_codes / read_code -> model call -> save_answer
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
| `results/` | every run, one line per person. `held_out-shown.jsonl` says whether the search ever showed the right code |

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

- The answers go in as typed text. There is no speech recognition.
- One laptop, one small model, 34 short English answers. They were written for this test with AI help and are not from real villagers. The expected codes come from the ILO's own example occupations.
- `energy.mwh` is the chip, not the screen or the rest of the laptop. The GPU counter covers the whole Mac, and the Mac was in light use during the runs.
- **People per charge is a rough estimate.** On 8 people, with the laptop plugged in and drawing about 20 W in total, v1 used about 0.61 Wh per person and the final version 0.18. On my worn 46 Wh battery that is about 75 people per charge against 250, if the laptop did nothing else. I have not run it down to empty to check.
- The search is plain keyword matching. It is the weakest part.

## Credits

Team: [Aryan Raj](https://dev.to/aryanraj12), [Arka Prabha](https://dev.to/arzentavis) and [Akash Deep](https://dev.to/akash_deep).

Built with Claude Code, which wrote most of the code and helped with the text. The job codes are ISCO-08 by the International Labour Organization, downloaded and not copied here. The model is [Qwen3-4B-4bit](https://huggingface.co/mlx-community/Qwen3-4B-4bit) (Apache-2.0). The idea of billing AI by energy came from reading about Neuralwatt.

MIT licence.
