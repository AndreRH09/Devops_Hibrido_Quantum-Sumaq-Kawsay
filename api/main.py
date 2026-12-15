"""API del microservicio. `python -m api.main` exporta el contrato a contracts/openapi.json."""
from __future__ import annotations

import hmac
import json
import os
import platform
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import ROOT
from .run_solver import OPTIMA, load_instance
from .store import QueueFull, Store
from .worker import Worker

COMMIT = os.environ.get("GIT_SHA", "dev")
VERSIONS = {"python": platform.python_version(),
            **{p: version(p) for p in ("qiskit", "qiskit-ibm-runtime", "numpy", "scipy")}}

InstanceId = Literal["n3", "n4", "qap10"]
Row = Annotated[list[Annotated[int, Field(ge=0, le=1000)]], Field(min_length=3, max_length=10)]
Matrix = Annotated[list[Row], Field(min_length=3, max_length=10)]


class Error(BaseModel):
    detail: str


class Health(BaseModel):
    status: Literal["ok"] = "ok"
    commit: str


class Instance(BaseModel):
    id: InstanceId
    n: int
    optimum: float
    flows: list[list[float]]
    distances: list[list[float]]


class JobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    instance: Literal["n3", "n4", "qap10", "custom"]
    method: Literal["hybrid", "local_search", "lns_exact"]
    target: Literal["simulator", "ibm"] = "simulator"
    iterations: int = Field(1000, ge=1, le=3000, description="Solo se usa en los métodos LNS")
    shots: int = Field(1024, ge=128, le=4096)
    seed: int = Field(7, ge=0, le=2147483647)
    flows: Matrix | None = Field(None, description="Solo con instance=custom: flujos entre vuelos, N×N")
    distances: Matrix | None = Field(None, description="Solo con instance=custom: distancias entre puertas, N×N")

    @model_validator(mode="after")
    def ibm_limits(self):
        if self.target == "ibm" and (self.instance, self.method, self.shots) != ("n3", "hybrid", 1024):
            raise ValueError("El hardware solo admite instance=n3, method=hybrid y shots=1024")
        return self

    @model_validator(mode="after")
    def custom_matrices(self):
        given = {"F": self.flows, "D": self.distances}
        if self.instance != "custom":
            if any(m is not None for m in given.values()):
                raise ValueError("Las matrices solo se admiten con instance=custom")
            return self
        if any(m is None for m in given.values()):
            raise ValueError("Faltan las matrices F y D")
        for name, m in given.items():
            n = len(m)
            if any(len(row) != n for row in m):
                raise ValueError(f"{name} no es cuadrada")
            if any(m[i][i] for i in range(n)):
                raise ValueError(f"{name} debe tener la diagonal en 0")
            if any(m[i][j] != m[j][i] for i in range(n) for j in range(i)):
                raise ValueError(f"{name} no es simétrica")
        if len(self.flows) != len(self.distances):
            raise ValueError(f"F es de {len(self.flows)}×{len(self.flows)} y D de {len(self.distances)}×"
                             f"{len(self.distances)}: deben tener el mismo tamaño")
        return self


class Provenance(BaseModel):
    commit: str
    versions: dict[str, str]
    backend: str
    ibm_job_id: str | None = None
    seed: int
    shots: int


class Result(BaseModel):
    assignment: list[int] | None = Field(
        description="Posición = vuelo, valor = puerta. Nulo si no hubo muestras válidas.")
    cost: float | None
    gap_pct: float | None
    optimum: float | None = Field(None, description="Óptimo de referencia del gap; por fuerza bruta en instance=custom")
    seconds: float
    feasible_fraction: float | None = None
    random_feasible_fraction: float | None = None


class Job(BaseModel):
    id: UUID
    request: JobRequest
    status: Literal["queued", "running", "done", "failed"]
    progress: float | None = Field(None, ge=0, le=1)
    best_cost: float | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error: str | None = None
    qpu_seconds: float | None = None
    provenance: Provenance
    result: Result | None = None


class Deployment(BaseModel):
    commit: str
    at: datetime
    status: Literal["active", "failed", "rolled_back"]


class Qpu(BaseModel):
    consumed_s: float | None
    reserved_s: float
    alert_s: Literal[120] = 120
    block_s: Literal[300] = 300
    limit_s: float | None
    checked_at: datetime | None


class AlertOut(BaseModel):
    created_at: datetime
    threshold_s: float
    value_s: float
    source: Literal["live", "test"]


class OpsStatus(BaseModel):
    commit: str
    checked_at: datetime
    active_jobs: int
    deployments: list[Deployment]
    qpu: Qpu
    alerts: list[AlertOut]


def deployments(limit: int = 20) -> list[Deployment]:
    """Historial escrito por deploy/deploy.sh; el más reciente primero."""
    path = os.environ.get("DEPLOYMENTS")
    if not path or not os.path.exists(path):
        return []
    out = []
    for line in reversed(Path(path).read_text(encoding="utf-8").splitlines()[-limit:]):
        try:
            out.append(Deployment.model_validate_json(line))
        except ValueError:
            continue  # una línea dañada no oculta el resto
    return out


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not os.environ.get("API_SECRET"):
        raise RuntimeError("Falta API_SECRET")
    app.state.store = Store(Path(os.environ.get("DATA_DIR", ROOT / ".data")) / "qsk.db")
    app.state.store.fail_interrupted()
    app.state.worker = Worker(app.state.store)
    app.state.worker.start()
    yield
    app.state.worker.stop()


app = FastAPI(title="Quantum Sumaq Kawsay API", version="1.0.0", lifespan=lifespan)
bearer = HTTPBearer(auto_error=False, scheme_name="proxySecret")


def check_secret(cred: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> None:
    if cred is None or not hmac.compare_digest(cred.credentials.encode(), os.environ["API_SECRET"].encode()):
        raise HTTPException(401, "Credencial inválida")


def require_role(*allowed: str):
    def check(_: Annotated[None, Depends(check_secret)],
              x_role: Annotated[str, Header(description="demo o devops. Solo es confiable junto al secreto.")] = ""):
        if x_role not in allowed:
            raise HTTPException(403, "Rol no autorizado")
    return Depends(check)


def errors(*codes: int) -> dict:
    return {c: {"model": Error} for c in codes}


def public(job: dict) -> Job:
    return Job(request={k: job[k] for k in JobRequest.model_fields}, qpu_seconds=job["qpu_used_s"], **{
        k: job[k] for k in Job.model_fields if k not in ("request", "qpu_seconds")})


@app.get("/health", operation_id="getHealth", responses=errors(503))
def health() -> Health:
    if not app.state.worker.is_alive():
        raise HTTPException(503, "La cola local está detenida")
    return Health(commit=COMMIT)


@app.get("/instances", operation_id="listInstances", responses=errors(401, 403),
         dependencies=[require_role("demo", "devops")])
def instances() -> list[Instance]:
    out = []
    for name, optimum in OPTIMA.items():
        qap = load_instance(name)
        out.append(Instance(id=name, n=qap.n, optimum=optimum, flows=qap.F.tolist(), distances=qap.D.tolist()))
    return out


@app.post("/jobs", operation_id="createJob", status_code=202, responses=errors(401, 403, 429),
          dependencies=[require_role("demo")],
          openapi_extra={"x-quantum": {
              "source": "src/qap/qaoa.py:qaoa_circuit", "algorithm": "QAOA / QAOA-LNS",
              "simulator": {"qubits": {"n3": 9, "n4": 16, "qap10": 9, "custom": "N² si N ≤ 4; 9 si N ≥ 5"}, "reps": 2},
              "ibm": {"qubits": 9, "reps": 1, "shots": 1024, "maxExecutionSeconds": 30}}})
def create_job(req: JobRequest) -> Job:
    if req.target == "ibm":
        raise HTTPException(403, "El hardware cuántico no está autorizado")
    backend = "StatevectorSampler (simulador)" if req.method == "hybrid" else "CPU (clásico)"
    provenance = Provenance(commit=COMMIT, versions=VERSIONS, backend=backend, seed=req.seed, shots=req.shots)
    try:
        job = app.state.store.enqueue(req.model_dump(), provenance.model_dump())
    except QueueFull:
        raise HTTPException(429, "La cola está llena; reintenta en unos segundos")
    app.state.worker.wake.set()
    return public(job)


@app.get("/jobs/{job_id}", operation_id="getJob", responses=errors(401, 403, 404),
         dependencies=[require_role("demo")])
def get_job(job_id: UUID) -> Job:
    job = app.state.store.get(str(job_id))
    if job is None:
        raise HTTPException(404, "El trabajo no existe")
    return public(job)


@app.get("/ops/status", operation_id="getOpsStatus", responses=errors(401, 403),
         dependencies=[require_role("devops")],
         description="Versión, despliegues, consumo de QPU y alertas. Requiere el rol devops.")
def ops_status() -> OpsStatus:
    ops = app.state.store.ops()
    usage = ops["usage"] or {}
    return OpsStatus(
        commit=COMMIT, checked_at=datetime.now(timezone.utc), active_jobs=ops["active_jobs"],
        deployments=deployments(), alerts=ops["alerts"],
        qpu=Qpu(consumed_s=usage.get("consumed_s"), reserved_s=ops["reserved_s"], limit_s=usage.get("limit_s"),
                checked_at=usage.get("checked_at")))


def contract() -> str:
    return json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    (ROOT / "contracts/openapi.json").write_text(contract(), encoding="utf-8", newline="\n")
