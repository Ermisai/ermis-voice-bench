"""Recompute the metrics of the sentiment dataset from sentimento-ptbr.csv (stdlib only)."""
import csv, sys
from pathlib import Path
L = ["negativo", "neutro", "positivo"]
rows = list(csv.DictReader(open(Path(__file__).with_name("sentimento-ptbr.csv"), encoding="utf-8")))
def report(ref, pred, name):
    n = len(ref); M = [[sum(1 for r, p in zip(ref, pred) if r == a and p == b) for b in L] for a in L]
    acc = sum(M[i][i] for i in range(3)) / n
    pe = sum(sum(M[i]) * sum(M[j][i] for j in range(3)) for i in range(3)) / n**2
    kap = (acc - pe) / (1 - pe)
    f1 = []
    for i in range(3):
        p = M[i][i] / max(1, sum(M[j][i] for j in range(3))); r = M[i][i] / max(1, sum(M[i])); f1.append(2*p*r/max(1e-9, p+r))
        print(f"  {L[i]}: precision {p:.2f} recall {r:.2f}")
    print(f"{name}: n={n} acc={acc:.3f} macroF1={sum(f1)/3:.3f} kappa={kap:.3f}\n  matrix (rows human neg/neu/pos x cols Ermis): {M}")
ref = [r["rotulo_humano"] for r in rows]
report(ref, [r["rotulo_ermis"] for r in rows], "balanced (default, p>=0.7)")
report(ref, [r["rotulo_ermis_sem_limiar"] for r in rows], "no threshold (most probable class)")
