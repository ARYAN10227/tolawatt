"""The code book and a small keyword search (BM25) over it."""
import json
import math
import pathlib
import re
from collections import Counter

DATA = pathlib.Path(__file__).parent / "data" / "isco08.json"
STOP = set("a an and are as at be by for from i in into is it me my of on or our that the their them they this to up we who with you do does etc not other".split())

# The ILO writes British English. The model often does not.
BRITISH = {"tire": "tyre", "tires": "tyres", "labor": "labour", "laborer": "labourer", "laborers": "labourers",
           "jewelry": "jewellery", "jeweler": "jeweller", "jewelers": "jewellers", "plow": "plough", "plowing": "ploughing",
           "plowman": "ploughman", "molder": "moulder", "mold": "mould", "molding": "moulding", "fiber": "fibre",
           "center": "centre", "color": "colour", "counselor": "counsellor", "program": "programme"}


def british(text):
    return re.sub(r"[A-Za-z]+", lambda m: BRITISH.get(m.group().lower(), m.group()), text)


def words(text):
    out = []
    for w in re.findall(r"[a-z]+", text.lower()):
        if w in STOP or len(w) < 2:
            continue
        for end in ("ing", "ers", "er", "ies", "es", "ed", "s"):
            if w.endswith(end) and len(w) - len(end) >= 3:
                w = w[: -len(end)]
                break
        out.append(w)
    return out


class CodeBook:
    def __init__(self, rows=None):
        self.rows = rows or json.loads(DATA.read_text())
        self.by_code = {r["code"]: r for r in self.rows}
        self.docs = [Counter(words(" ".join([r["title"], r["title"], *r["included"], *r["included"],
                                             r["definition"], r["tasks"]]))) for r in self.rows]
        self.sizes = [sum(d.values()) for d in self.docs]
        self.mean = sum(self.sizes) / len(self.sizes)
        self.df = Counter(w for d in self.docs for w in d)

    def search(self, query, limit=5):
        n, scored = len(self.docs), []
        for i, doc in enumerate(self.docs):
            score = 0.0
            for w in set(words(query)):
                tf = doc.get(w, 0)
                if tf:
                    idf = math.log(1 + (n - self.df[w] + 0.5) / (self.df[w] + 0.5))
                    score += idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * self.sizes[i] / self.mean))
            if score:
                scored.append((-score, self.rows[i]["code"]))
        return [self.by_code[c] for _, c in sorted(scored)[:limit]]


def full(r):
    return (f"{r['code']} {r['title']}\n{r['definition']}\n{r['tasks']}\n"
            f"Included: {'; '.join(r['included'])}\nBelongs elsewhere: {'; '.join(r['excluded'])}\n{r['notes']}").strip()


def short(r):
    return f"{r['code']} {r['title']} (e.g. {'; '.join(r['included'][:6])})"
