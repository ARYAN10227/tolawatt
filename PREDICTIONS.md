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

# Added after 28 of the 50 runs in the first practice run, before any run of `once` or `name`

What the traces had shown: without reasoning the model searches for the villager's own words, and
one person (d05, the tyre repairer) cost v1 289 mWh with no answer, because the model wrote "tire"
and the ILO writes "tyre". So `once` and `name` also accept both spellings, answer a refused code
with the codes that can be saved, refuse a repeated call, and stop at 40 mWh per person.

The rule for the final setup: the one of `once` and `name` with more right answers on the ten practice
people. If they tie, the one that uses less battery. Then v1 against that one on the 24 held-out people,
with seeds 7 and 8. Every held-out run is reported, whatever it says.
