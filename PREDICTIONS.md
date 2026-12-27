# Written before the first full run (27 Dec 2026)

What I had seen by then: a meter check with made-up text, and one practice person (d01) in two setups.

The meter check on this MacBook Air M3 with Qwen3-4B-4bit:

| | tokens | mWh |
|---|---|---|
| read a long prompt, write 1 token | 1,801 in | 15.8 and 16.2 |
| read a longer prompt, write 1 token | 3,601 in | 35.0 and 35.9 |
| short prompt, write a story | 200 out | 11.4 and 11.1 |

So one written token costs about as much as six read tokens.

Three fixes, each tried alone against v1 and then together:

- `short`: search returns one line per occupation, not the full entry. This is the usual advice: send fewer tokens.
- `nothink`: Qwen3 stops writing its reasoning before each step.
- `cache`: the laptop keeps what the model has already read. The token count of a call does not change.

My guesses:

1. `short` cuts the most tokens of the three, but not the most battery.
2. `nothink` cuts the most battery.
3. `cache` cuts battery while the input token count stays the same.
4. `nothink` costs some right answers.

The final comparison is v1 against `all` on 24 held-out answers that are not used to pick anything.
The expected codes come from the ILO's own list of example occupations, not from me.
