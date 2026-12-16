"""Ejecuta el circuito QAOA de N=3 (9 qubits, p=1) en hardware de IBM Quantum.

Sin argumentos no se conecta a IBM: entrena los parámetros en simulador y transpila para FakeFez.

    python scripts/06_ibm_hardware.py              # ensayo local, sin cuenta
    python scripts/06_ibm_hardware.py --usage      # consulta el consumo, no gasta QPU
    python scripts/06_ibm_hardware.py --send       # envía UN trabajo (pide confirmación)
    python scripts/06_ibm_hardware.py --job ID     # recupera un trabajo ya enviado

Credenciales: variables IBM_QUANTUM_API_KEY e IBM_QUANTUM_CRN.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from api.hardware import MAX_QPU_S, SHOTS, analyze, build_circuit, transpile
from api.run_solver import random_feasible_fraction
from api.store import BLOCK_S

SEED = 7
OPTIMUM = 24
RANDOM_FEASIBLE = random_feasible_fraction(3)
OUTPUT = ROOT / "results/06_ibm_n3.json"


def connect():
    from qiskit_ibm_runtime import QiskitRuntimeService

    key, crn = os.environ.get("IBM_QUANTUM_API_KEY"), os.environ.get("IBM_QUANTUM_CRN")
    if not key or not crn:
        sys.exit("Faltan las variables IBM_QUANTUM_API_KEY e IBM_QUANTUM_CRN")
    return QiskitRuntimeService(channel="ibm_quantum_platform", token=key, instance=crn)


def consumed_seconds(service) -> float:
    """Sin dato de consumo no se envía nada."""
    value = service.usage().get("usage_consumed_seconds")
    if value is None:
        sys.exit("IBM no informó el consumo; no se envía nada")
    return float(value)


def collect(job, qap, qubo, extra: dict) -> None:
    print(f"Esperando el trabajo {job.job_id()}. Puedes cortar con Ctrl+C y recuperarlo con --job.")
    counts = job.result()[0].data.meas.get_counts()
    record = {
        "source": "hardware", "ibm_job_id": job.job_id(), "backend": job.backend().name,
        "created_at": job.creation_date.astimezone(timezone.utc).isoformat() if job.creation_date else None,
        "saved_at": datetime.now(timezone.utc).isoformat(),
        "qpu_seconds": job.metrics().get("usage", {}).get("quantum_seconds"),
        "n": 3, "qubits": 9, "reps": 1, "seed": SEED, **extra, **analyze(counts, qap, qubo), "counts": counts,
    }
    OUTPUT.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in record.items() if k != "counts"}, indent=2))
    print(f"Guardado en {OUTPUT.relative_to(ROOT)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="QAOA N=3 en IBM Quantum")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--usage", action="store_true", help="consulta el consumo de QPU")
    mode.add_argument("--send", action="store_true", help="envía un trabajo real")
    mode.add_argument("--job", metavar="ID", help="recupera un trabajo ya enviado")
    args = parser.parse_args()

    if args.usage:
        print(f"Consumido: {consumed_seconds(connect()):.0f} s (bloqueo en {BLOCK_S} s)")
        return

    qap, qubo, circuit, ideal = build_circuit()
    reference = {"ideal_feasible_fraction": ideal.feasible_fraction}

    if args.job:
        collect(connect().job(args.job), qap, qubo, reference)
        return

    print(f"Simulador ideal: {ideal.feasible_fraction:.1%} válidas (al azar {RANDOM_FEASIBLE:.1%}), "
          f"mejor costo {ideal.best_cost:.0f} (óptimo {OPTIMUM})")

    if not args.send:
        from qiskit_ibm_runtime.fake_provider import FakeFez

        _, size = transpile(circuit, FakeFez())
        print(f"Transpilado para FakeFez: {size['two_qubit_gates']} puertas de 2 qubits, profundidad {size['depth']}")
        print("Ensayo local: no se envió nada a IBM.")
        return

    from qiskit_ibm_runtime import SamplerV2

    service = connect()
    consumed = consumed_seconds(service)
    if consumed + MAX_QPU_S > BLOCK_S:
        sys.exit(f"Bloqueado: {consumed:.0f} s consumidos + {MAX_QPU_S} s supera {BLOCK_S} s")
    backend = service.least_busy(operational=True, simulator=False, min_num_qubits=9)
    isa, size = transpile(circuit, backend)
    print(f"Equipo: {backend.name}. {size['two_qubit_gates']} puertas de 2 qubits. Consumido: {consumed:.0f} s")
    if input(f"Enviar {SHOTS} shots (máximo {MAX_QPU_S} s de QPU)? Escribe 'si': ").strip().lower() != "si":
        sys.exit("Cancelado: no se envió nada")

    sampler = SamplerV2(mode=backend)
    sampler.options.max_execution_time = MAX_QPU_S
    job = sampler.run([isa], shots=SHOTS)
    print(f"Enviado. ID del trabajo: {job.job_id()}")
    collect(job, qap, qubo, reference | size)


if __name__ == "__main__":
    main()
