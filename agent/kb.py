"""Kleine Wissensbasis mit BM25-Suche – bewusst ohne Embedding-Modell:
läuft überall, ist nachvollziehbar und reicht für ein paar hundert Artikel."""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass

from .config import DATA_DIR

_STOP = set("""der die das und oder ein eine einen einem einer ich sie wir ihr es ist sind war bei mit
von vom zu zum zur im in am an auf für nicht noch auch schon mal bitte danke hallo guten tag
gruß grüße viele seit heute mein meine unser unsere kann können wie was wenn dass da so""".split())


def _tokens(text: str) -> list[str]:
    toks = re.findall(r"[a-zäöüß0-9]+", text.lower())
    out = []
    for t in toks:
        if len(t) < 3 or t in _STOP:
            continue
        for suf in ("ungen", "ung", "en", "er", "e", "s", "n"):
            if len(t) > 5 and t.endswith(suf):
                t = t[: -len(suf)]
                break
        out.append(t)
    return out


@dataclass
class Artikel:
    id: str
    titel: str
    schlagworte: list[str]
    schritte: list[str]

    def as_text(self) -> str:
        steps = "\n".join(f"{i}. {s}" for i, s in enumerate(self.schritte, 1))
        return f"{self.id} – {self.titel}\n{steps}"


class Wissensbasis:
    def __init__(self, path=DATA_DIR / "wissensbasis.json", k1: float = 1.4, b: float = 0.75):
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.artikel = [Artikel(**a) for a in raw]
        self.docs = [_tokens(f"{a.titel} {' '.join(a.schlagworte)} {' '.join(a.schlagworte)} {' '.join(a.schritte)}")
                     for a in self.artikel]
        self.k1, self.b = k1, b
        self.avgdl = sum(len(d) for d in self.docs) / len(self.docs)
        df = Counter(t for d in self.docs for t in set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.tf = [Counter(d) for d in self.docs]

    def search(self, query: str, top_k: int = 2) -> list[tuple[Artikel, float]]:
        q = _tokens(query)
        scores = []
        for i, d in enumerate(self.docs):
            s = 0.0
            for t in q:
                if t not in self.tf[i]:
                    continue
                f = self.tf[i][t]
                s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(d) / self.avgdl))
            scores.append((self.artikel[i], s))
        scores.sort(key=lambda x: x[1], reverse=True)
        return [(a, round(s, 2)) for a, s in scores[:top_k] if s > 0]
