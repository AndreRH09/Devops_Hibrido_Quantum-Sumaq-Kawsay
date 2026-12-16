import pytest

from api.run_solver import load_instance, solve


@pytest.mark.parametrize("method", ["hybrid", "local_search", "lns_exact"])
@pytest.mark.parametrize("instance,n", [("n3", 3), ("qap10", 10)])
def test_valid_and_reproducible(instance, n, method):
    a, b = (solve(instance, method, iterations=40, shots=1024, seed=3) for _ in range(2))
    assert sorted(a["assignment"]) == list(range(n))
    assert a["gap_pct"] >= 0
    assert (a["cost"], a["assignment"]) == (b["cost"], b["assignment"])


def test_n4_hybrid_reaches_optimum():
    assert solve("n4", "hybrid", iterations=1, shots=1024, seed=7)["cost"] == 32


@pytest.mark.parametrize("method", ["hybrid", "local_search", "lns_exact"])
def test_custom_matrices(method):
    qap = load_instance("qap10").sub(5)
    a, b = (solve("custom", method, iterations=40, shots=1024, seed=3, flows=qap.F.tolist(),
                  distances=qap.D.tolist()) for _ in range(2))
    assert sorted(a["assignment"]) == list(range(5))
    assert a["cost"] >= a["optimum"] > 0
    assert (a["cost"], a["assignment"]) == (b["cost"], b["assignment"])
