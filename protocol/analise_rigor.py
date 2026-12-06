"""Statistical significance analysis for paired voice-agent evaluations.

Computes 95% Wilson score confidence intervals, exact two-sided McNemar tests
on paired telephony runs, and exact two-sided Fisher tests on Full-Duplex-Bench v1.0.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * n)) / n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def mcnemar_exact_p(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p_one = sum(math.comb(n, i) for i in range(k + 1)) * (0.5 ** n)
    return min(1.0, 2.0 * p_one)


def fisher_exact_2x2(a: int, b: int, c: int, d: int) -> float:
    n = a + b + c + d
    r1 = a + b
    c1 = a + c
    denom = math.comb(n, r1)
    p_obs = math.comb(c1, a) * math.comb(n - c1, r1 - a) / denom
    total = 0.0
    for x in range(max(0, r1 + c1 - n), min(r1, c1) + 1):
        px = math.comb(c1, x) * math.comb(n - c1, r1 - x) / denom
        if px <= p_obs + 1e-12:
            total += px
    return min(1.0, total)


def analyze_varre(varre_dir: Path, baseline: str = "Xbase") -> dict:
    configs = sorted(p.name for p in varre_dir.iterdir() if p.is_dir())
    data: dict[str, dict[str, dict]] = {}
    for cfg in configs:
        data[cfg] = {}
        for av in sorted((varre_dir / cfg).glob("*/avaliacao.json")):
            obj = json.loads(av.read_text())
            data[cfg][obj["id"]] = obj

    common_ids = sorted(set.intersection(*(set(data[c].keys()) for c in configs)))
    results = {"n_common": len(common_ids), "configs": {}}
    for cfg in configs:
        ok = sum(1 for cid in common_ids if data[cfg][cid].get("fim_certo"))
        lo, hi = wilson_ci(ok, len(common_ids))
        entry: dict = {"k": ok, "n": len(common_ids), "rate": ok / len(common_ids), "ci95": [lo, hi]}
        if cfg != baseline and baseline in data:
            b = sum(1 for cid in common_ids if data[cfg][cid].get("fim_certo") and not data[baseline][cid].get("fim_certo"))
            c = sum(1 for cid in common_ids if not data[cfg][cid].get("fim_certo") and data[baseline][cid].get("fim_certo"))
            entry["mcnemar_vs_baseline"] = {"b_gain": b, "c_loss": c, "p_exact": mcnemar_exact_p(b, c)}
        results["configs"][cfg] = entry
    return results


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--varre-dir", type=Path, required=True, help="Directory with paired config subdirectories")
    ap.add_argument("--baseline", default="Xbase")
    args = ap.parse_args()
    print(json.dumps(analyze_varre(args.varre_dir, args.baseline), indent=2))


if __name__ == "__main__":
    main()
