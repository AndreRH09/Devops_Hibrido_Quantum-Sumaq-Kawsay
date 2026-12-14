"""Gates cuánticos (research.md, sección 6). Bajar un umbral exige justificarlo en el PR."""
import itertools
import math

import numpy as np
import pytest
from qiskit import transpile
from qiskit.quantum_info import Statevector

from api.run_solver import load_instance, random_feasible_fraction, transfer_params
from qap.qaoa import qaoa_circuit, run_qaoa
from qap.qubo import build_qubo, perm_to_bits

SHOTS = 4096


@pytest.fixture(scope="module")
def n3():
    qap = load_instance("n3")
    return qap, build_qubo(qap.F, qap.D)


@pytest.fixture(scope="module")
def sampled(n3):
    qap, qubo = n3
    return run_qaoa(qubo, qap.cost, reps=2, shots=SHOTS, seed=7, optimal_cost=24, fixed_params=transfer_params())


def test_qubo_and_ising_match_cost(n3):
    qap, qubo = n3
    for p in itertools.permutations(range(3)):
        assert qubo.energy(perm_to_bits(p, 3))[0] == pytest.approx(qap.cost(p))
    diagonal = np.real(qubo.to_ising().to_matrix(sparse=True).diagonal())
    assert diagonal == pytest.approx(qubo.all_energies(), abs=1e-3)


def test_sampling_matches_exact_distribution(n3, sampled):
    _, qubo = n3
    probs = Statevector(qaoa_circuit(qubo.to_ising(), 2).assign_parameters(sampled.params)).probabilities()
    p = sum(probs[int("".join(map(str, perm_to_bits(s, 3)[::-1])), 2)] for s in itertools.permutations(range(3)))
    assert abs(sampled.feasible_fraction - p) <= 4 * math.sqrt(p * (1 - p) / SHOTS)


def test_quality_is_far_from_random(sampled):
    assert sampled.feasible_fraction >= 0.20 > 10 * random_feasible_fraction(3)
    assert sampled.best_cost == 24


def test_logical_resources(sampled):
    assert sampled.n_qubits == 9
    assert sampled.circuit_depth <= 29
    assert sampled.two_qubit_gates <= 72


def test_transpiled_resources(n3):
    from qiskit_ibm_runtime.fake_provider import FakeFez

    circuit = qaoa_circuit(n3[1].to_ising(), 1)
    circuit.measure_all()
    isa = transpile(circuit, FakeFez(), optimization_level=3, seed_transpiler=7)
    assert isa.num_nonlocal_gates() <= 150
