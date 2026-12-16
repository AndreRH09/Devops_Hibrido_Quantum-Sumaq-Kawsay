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
from .hardware import Hardware, UsageUnavailable
from .run_solver import OPTIMA, load_instance
from .store import NotAuthorized, QueueFull, Rejected, Store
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
    instance: InstanceId
    method: Literal["hybrid", "local_search", "lns_exact"]
    target: Literal["simulator", "ibm"] = "simulator"
    iterations: int = Field(1000, ge=1, le=3000, description="Solo se usa en los métodos LNS")
    shots: int = Field(1024, ge=128, le=4096)
    seed: int = Field(7, ge=0, le=2147483647)

    @model_validator(mode="after")
    def ibm_limits(self):
        if self.target == "ibm" and (self.instance, self.method, self.shots) != ("n3", "hybrid", 1024):
            raise ValueError("El hardware solo admite instance=n3, method=hybrid y shots=1024")
        return self


class CustomJobRequest(BaseModel):
    """Matrices propias. Solo en simulador: el hardware admite únicamente la instancia n3 incluida."""
    model_config = ConfigDict(extra="forbid")
    method: Literal["hybrid", "local_search", "lns_exact"]
    iterations: int = Field(1000, ge=1, le=3000, description="Solo se usa en los métodos LNS")
    shots: int = Field(1024, ge=128, le=4096)
    seed: int = Field(7, ge=0, le=2147483647)
    flows: Matrix = Field(description="Flujos entre vuelos, N×N")
    distances: Matrix = Field(description="Distancias entre puertas, N×N")

    @model_validator(mode="after")
    def valid_matrices(self):
        for name, m in (("F", self.flows), ("D", self.distances)):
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
    optimum: float | None = Field(None, description="Óptimo de referencia del gap; por fuerza bruta con matrices propias")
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


class CustomJob(Job):
    request: CustomJobRequest


class HardwareAccessRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    minutes: int = Field(30, ge=5, le=120)


class HardwareAccess(BaseModel):
    active: bool
    granted_at: datetime | None
    expires_at: datetime | None
    revoked_at: datetime | None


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
    app.state.hardware = Hardware(app.state.store)  # retoma por ibm_job_id lo que quedó en IBM
    app.state.hardware.start()
    yield
    app.state.hardware.stop()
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


def public(job: dict) -> Job | CustomJob:
    model, request = (CustomJob, CustomJobRequest) if job["instance"] == "custom" else (Job, JobRequest)
    return model(request={k: job[k] for k in request.model_fields}, qpu_seconds=job["qpu_used_s"], **{
        k: job[k] for k in Job.model_fields if k not in ("request", "qpu_seconds")})


def enqueue(req: dict) -> dict:
    backend = "StatevectorSampler (simulador)" if req["method"] == "hybrid" else "CPU (clásico)"
    provenance = Provenance(commit=COMMIT, versions=VERSIONS, backend=backend, seed=req["seed"], shots=req["shots"])
    try:
        job = app.state.store.enqueue(req, provenance.model_dump())
    except QueueFull:
        raise HTTPException(429, "La cola está llena; reintenta en unos segundos")
    app.state.worker.wake.set()
    return job


NO_GRANT = "El hardware cuántico no está autorizado; pide al administrador que lo habilite"


def submit_hardware(req: dict) -> dict:
    if not app.state.store.access()["active"]:
        raise HTTPException(403, NO_GRANT)
    try:
        consumed = app.state.hardware.refresh_usage()
        provenance = Provenance(commit=COMMIT, versions=VERSIONS, backend="IBM Quantum (sin asignar)",
                                seed=req["seed"], shots=req["shots"])
        job = app.state.store.admit(req, provenance.model_dump(), consumed)
    except UsageUnavailable as exc:
        raise HTTPException(503, str(exc))
    except NotAuthorized:
        raise HTTPException(403, NO_GRANT)
    except Rejected as exc:
        raise HTTPException(409, str(exc))
    app.state.hardware.wake.set()
    return job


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


@app.post("/jobs", operation_id="createJob", status_code=202, responses=errors(401, 403, 409, 429, 503),
          dependencies=[require_role("demo")],
          openapi_extra={"x-quantum": {
              "source": "src/qap/qaoa.py:qaoa_circuit", "algorithm": "QAOA / QAOA-LNS",
              "simulator": {"qubits": {"n3": 9, "n4": 16, "qap10": 9}, "reps": 2},
              "ibm": {"qubits": 9, "reps": 1, "shots": 1024, "maxExecutionSeconds": 30}}})
def create_job(req: JobRequest) -> Job:
    if req.target == "ibm":
        return public(submit_hardware(req.model_dump()))
    return public(enqueue(req.model_dump()))


@app.get("/jobs/{job_id}", operation_id="getJob", responses=errors(401, 403, 404),
         dependencies=[require_role("demo")])
def get_job(job_id: UUID) -> Job:
    job = app.state.store.get(str(job_id))
    if job is None or job["instance"] == "custom":  # los de matrices propias se consultan en /custom-jobs
        raise HTTPException(404, "El trabajo no existe")
    return public(job)


@app.post("/custom-jobs", operation_id="createCustomJob", status_code=202, responses=errors(401, 403, 429),
          dependencies=[require_role("demo")],
          description="Ejecuta sobre matrices propias en simulador. Híbrido: QAOA directo (N² qubits) si N ≤ 4 "
                      "y QAOA-LNS (9 qubits) si N ≥ 5. El gap se mide contra el óptimo por fuerza bruta.")
def create_custom_job(req: CustomJobRequest) -> CustomJob:
    return public(enqueue({**req.model_dump(), "instance": "custom", "target": "simulator"}))


@app.get("/custom-jobs/{job_id}", operation_id="getCustomJob", responses=errors(401, 403, 404),
         dependencies=[require_role("demo")])
def get_custom_job(job_id: UUID) -> CustomJob:
    job = app.state.store.get(str(job_id))
    if job is None or job["instance"] != "custom":
        raise HTTPException(404, "El trabajo no existe")
    return public(job)


@app.get("/hardware/latest", operation_id="getLatestHardwareResult", responses=errors(401, 403, 404),
         dependencies=[require_role("demo")])
def latest_hardware() -> Job:
    job = app.state.store.latest_hardware()
    if job is None:
        raise HTTPException(404, "Todavía no hay resultados de hardware")
    return public(job)


@app.get("/hardware/access", operation_id="getHardwareAccess", responses=errors(401, 403),
         dependencies=[require_role("demo", "devops")])
def get_access() -> HardwareAccess:
    return HardwareAccess(**app.state.store.access())


@app.post("/hardware/access", operation_id="grantHardwareAccess", responses=errors(401, 403),
          dependencies=[require_role("devops")])
def grant_access(req: HardwareAccessRequest) -> HardwareAccess:
    return HardwareAccess(**app.state.store.grant(req.minutes))


@app.delete("/hardware/access", operation_id="revokeHardwareAccess", responses=errors(401, 403),
            dependencies=[require_role("devops")])
def revoke_access() -> HardwareAccess:
    access = app.state.store.revoke()
    app.state.hardware.wake.set()
    return HardwareAccess(**access)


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
