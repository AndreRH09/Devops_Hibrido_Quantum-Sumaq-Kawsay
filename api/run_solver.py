"""Ejecuta un cálculo en un subproceso: python -u -m api.run_solver '<json>'.

Imprime el avance ("iter X/Y mejor=Z", que ya emite lns) y termina con una línea JSON.
"""
from __future__ import annotations

import json
import math
import sys
import time

from . import ROOT

OPTIMA = {"n3": 24, "n4": 32, "qap10": 340}


def load_instance(name: str):
    from qap.problem import QAP

    qap = QAP.from_csv(ROOT / "data/qap10_F.csv", ROOT / "data/qap10_D.csv", "qap10")
    return qap if name == "qap10" else qap.sub(int(name[1:]))


def transfer_params() -> list[float]:
    """Parámetros QAOA (p=2) ya entrenados y guardados por el proyecto."""
    saved = json.loads((ROOT / "results/02_stage2_n10.json").read_text(encoding="utf-8"))
    return saved["qaoa_transfer_params"]["normalized_params"]


def random_feasible_fraction(n: int) -> float:
    """Probabilidad de que una cadena de n^2 bits al azar sea una permutación."""
    return math.factorial(n) / 2 ** (n * n)


def solve(instance: str, method: str, iterations: int, shots: int, seed: int,
          flows: list[list[int]] | None = None, distances: list[list[int]] | None = None) -> dict:
    import numpy as np
    from qap.classical import multistart_local_search
    from qap.hybrid import lns
    from qap.problem import QAP, brute_force, gap
    from qap.qaoa import run_qaoa
    from qap.qubo import build_qubo

    if instance == "custom":  # matrices del usuario, ya validadas por la API (N <= 10)
        qap = QAP(np.array(flows, dtype=int), np.array(distances, dtype=int), "custom")
        optimum = brute_force(qap)[1]
    else:
        qap = load_instance(instance)
        optimum = OPTIMA[instance]
    feasible = random = None
    start = time.perf_counter()

    if method == "local_search":
        perm = multistart_local_search(qap, starts=50, seed=seed)["perm"]
    elif method == "hybrid" and qap.n <= 4:  # QAOA directo sobre N² qubits
        r = run_qaoa(build_qubo(qap.F, qap.D), qap.cost, reps=2, shots=shots, seed=seed, optimal_cost=optimum,
                     fixed_params=transfer_params())
        perm, feasible, random = r.best_perm, r.feasible_fraction, random_feasible_fraction(qap.n)
    else:
        quantum = method == "hybrid"
        r = lns(qap, solver="qaoa" if quantum else "exact", m=3, iters=iterations, seed=seed, shots=shots,
                log_every=max(1, iterations // 50), qaoa_params=transfer_params() if quantum else None)
        perm = r["perm"]
        if quantum:
            feasible, random = r["mean_feasible_fraction"], random_feasible_fraction(3)

    seconds = time.perf_counter() - start
    if perm is not None and not qap.is_permutation(perm):
        raise ValueError("asignación inválida")
    cost = None if perm is None else qap.cost(perm)
    if cost is None or (optimum == 0 and cost > 0):
        gap_pct = None  # sin asignación, o un óptimo 0 que no admite porcentaje
    else:
        gap_pct = gap(cost, optimum) if optimum else 0.0
    return {
        "assignment": None if perm is None else [int(x) for x in perm],
        "cost": cost,
        "gap_pct": gap_pct,
        "optimum": optimum,
        "seconds": seconds,
        "feasible_fraction": feasible,
        "random_feasible_fraction": random,
    }


if __name__ == "__main__":
    print(json.dumps(solve(**json.loads(sys.argv[1]))))
