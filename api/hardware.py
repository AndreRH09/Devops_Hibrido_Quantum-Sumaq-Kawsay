"""IBM Quantum: circuito N=3, admisión ya resuelta por el almacén, envío y seguimiento en su propio hilo."""
from __future__ import annotations

import logging
import os
import threading
from datetime import datetime, timezone
from functools import lru_cache

from .run_solver import OPTIMA, load_instance, random_feasible_fraction
from .store import Store, now

SHOTS = 1024
MAX_QPU_S = 30
POLL_S = 5.0  # con un trabajo activo
USAGE_S = 300.0  # sin trabajo, cada cuánto se consulta el consumo
log = logging.getLogger("uvicorn.error")


class UsageUnavailable(Exception):
    """Sin dato de consumo no se envía nada."""


@lru_cache(maxsize=1)
def build_circuit():
    """Problema, QUBO, circuito medido (p=1) y resultado ideal. Entrena en simulador una sola vez."""
    from qap.qaoa import qaoa_circuit, run_qaoa
    from qap.qubo import build_qubo

    qap = load_instance("n3")
    qubo = build_qubo(qap.F, qap.D)
    ideal = run_qaoa(qubo, qap.cost, reps=1, shots=SHOTS, seed=7, optimal_cost=OPTIMA["n3"])
    circuit = qaoa_circuit(qubo.to_ising(), 1).assign_parameters(ideal.params)
    circuit.measure_all()
    return qap, qubo, circuit, ideal


def transpile(circuit, backend, seed: int = 7):
    from qiskit.transpiler import generate_preset_pass_manager

    isa = generate_preset_pass_manager(optimization_level=3, backend=backend, seed_transpiler=seed).run(circuit)
    twoq = sum(1 for i in isa.data if i.operation.num_qubits == 2)
    return isa, {"two_qubit_gates": twoq, "depth": isa.depth()}


def analyze(counts: dict[str, int], qap, qubo) -> dict:
    """Fracción de muestras válidas y mejor asignación. No repara muestras inválidas."""
    total = sum(counts.values())
    feasible = optimal = 0
    best_perm = best_cost = None
    for bits, c in counts.items():
        perm = qubo.decode([int(b) for b in bits[::-1]])  # qubit 0 = carácter derecho
        if perm is None:
            continue
        feasible += c
        cost = float(qap.cost(perm))
        if cost == OPTIMA["n3"]:
            optimal += c
        if best_cost is None or cost < best_cost:
            best_perm, best_cost = [int(x) for x in perm], cost
    return {"shots": total, "feasible_fraction": feasible / total, "optimal_fraction": optimal / total,
            "random_feasible_fraction": random_feasible_fraction(3), "assignment": best_perm, "cost": best_cost}


def connect():
    """La clave solo vive en variables de entorno del servidor."""
    from qiskit_ibm_runtime import QiskitRuntimeService

    key, crn = os.environ.get("IBM_QUANTUM_API_KEY"), os.environ.get("IBM_QUANTUM_CRN")
    if not key or not crn:
        raise UsageUnavailable("IBM Quantum no está configurado en el servidor")
    return QiskitRuntimeService(channel="ibm_quantum_platform", token=key, instance=crn)


def make_sampler(backend):
    from qiskit_ibm_runtime import SamplerV2

    sampler = SamplerV2(mode=backend)
    sampler.options.max_execution_time = MAX_QPU_S
    return sampler


class Hardware(threading.Thread):
    def __init__(self, store: Store):
        super().__init__(daemon=True, name="hardware")
        self.store = store
        self.wake = threading.Event()
        self.stopping = False
        self._service = None

    def service(self):
        if self._service is None:
            self._service = connect()
        return self._service

    def refresh_usage(self) -> float:
        """Consulta y guarda el consumo (y la alerta de 120 s). Devuelve los segundos consumidos."""
        try:
            usage = self.service().usage()
            consumed = float(usage["usage_consumed_seconds"])
        except Exception as exc:
            log.warning("no se pudo consultar el consumo de QPU: %s", type(exc).__name__)
            raise UsageUnavailable("No se puede conocer el consumo de QPU; usa el simulador") from None
        limit = usage.get("usage_limit_seconds")
        self.store.save_usage(consumed, None if limit is None else float(limit))
        return consumed

    def step(self) -> bool:
        """Avanza el trabajo de hardware activo. Devuelve False si no hay ninguno."""
        job = self.store.active_hardware()
        if job is None:
            return False
        if job["ibm_job_id"] is None:
            self._submit(job)
        else:
            self._follow(job)
        return True

    def _submit(self, job: dict) -> None:
        if job["started_at"]:  # un proceso anterior murió a mitad del envío: no se reenvía, podría gastar dos veces
            return self.store.close_hardware(job["id"], error="No se pudo confirmar el envío a IBM")
        if not self.store.claim_hardware(job["id"]):
            return
        try:
            _, _, circuit, _ = build_circuit()
            backend = self.service().least_busy(operational=True, simulator=False, min_num_qubits=9)
            isa, _ = transpile(circuit, backend, job["seed"])
            remote = make_sampler(backend).run([isa], shots=SHOTS)
            self.store.submitted(job["id"], remote.job_id(), backend.name)
        except Exception as exc:
            log.error("envío a IBM fallido: %s", type(exc).__name__)
            self.store.close_hardware(job["id"], error="No se pudo enviar el trabajo a IBM")

    def _follow(self, job: dict) -> None:
        remote = self.service().job(job["ibm_job_id"])
        state = str(remote.status())
        if state == "DONE":
            self._collect(job, remote)
        elif state in ("ERROR", "CANCELLED"):
            self.store.close_hardware(job["id"], error="IBM no completó el trabajo", qpu_used=qpu_seconds(remote))
        elif state == "RUNNING":
            self.store.running(job["id"])
        elif job["cancel_requested"]:
            remote.cancel()
            self.store.close_hardware(job["id"], error="Cancelado: se revocó la autorización")
        if state in ("DONE", "ERROR", "CANCELLED"):
            try:
                self.refresh_usage()
            except UsageUnavailable:
                pass  # ya quedó en el log

    def _collect(self, job: dict, remote) -> None:
        qap, qubo, _, _ = build_circuit()
        out = analyze(remote.result()[0].data.meas.get_counts(), qap, qubo)
        cost = out["cost"]
        created = datetime.fromisoformat(job["created_at"])
        result = {
            "assignment": out["assignment"], "cost": cost,
            "gap_pct": None if cost is None else 100 * (cost - OPTIMA["n3"]) / OPTIMA["n3"],
            "optimum": OPTIMA["n3"], "seconds": (datetime.fromisoformat(now()) - created).total_seconds(),
            "feasible_fraction": out["feasible_fraction"],
            "random_feasible_fraction": out["random_feasible_fraction"],
        }
        self.store.close_hardware(job["id"], result=result, qpu_used=qpu_seconds(remote))

    def run(self) -> None:
        while not self.stopping:
            self.wake.clear()
            wait = POLL_S
            try:
                if not self.step():
                    wait = USAGE_S
                    if os.environ.get("IBM_QUANTUM_API_KEY"):
                        self.refresh_usage()
            except UsageUnavailable:
                pass
            except Exception as exc:  # un fallo de red no da el trabajo por perdido
                log.warning("seguimiento en IBM: %s", type(exc).__name__)
            self.wake.wait(wait)

    def stop(self) -> None:
        self.stopping = True
        self.wake.set()
        self.join(timeout=5)


def qpu_seconds(remote) -> float | None:
    try:
        value = remote.metrics()["usage"]["quantum_seconds"]
        return None if value is None else float(value)
    except Exception:
        return None
