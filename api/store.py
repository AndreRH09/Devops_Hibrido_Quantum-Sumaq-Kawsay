"""Persistencia en SQLite. La tabla job también es la cola local."""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

MAX_LOCAL_JOBS = 6  # 1 en curso + 5 en espera
ALERT_S, BLOCK_S, RESERVE_S = 120, 300, 30

JOB_TABLE = """
CREATE TABLE IF NOT EXISTS job (
  id TEXT PRIMARY KEY,
  instance TEXT NOT NULL CHECK (instance IN ('n3', 'n4', 'qap10', 'custom')),
  method TEXT NOT NULL CHECK (method IN ('hybrid', 'local_search', 'lns_exact')),
  target TEXT NOT NULL CHECK (target IN ('simulator', 'ibm')),
  iterations INTEGER NOT NULL, shots INTEGER NOT NULL, seed INTEGER NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'done', 'failed')),
  progress REAL, best_cost REAL, result TEXT, error TEXT, provenance TEXT NOT NULL,
  ibm_job_id TEXT, qpu_reserved_s REAL NOT NULL DEFAULT 0, qpu_used_s REAL,
  created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT, flows TEXT, distances TEXT,
  cancel_requested INTEGER NOT NULL DEFAULT 0
);"""

SCHEMA = JOB_TABLE + """
CREATE TABLE IF NOT EXISTS alert (
  id INTEGER PRIMARY KEY, created_at TEXT NOT NULL, threshold_s REAL NOT NULL, value_s REAL NOT NULL,
  source TEXT NOT NULL CHECK (source IN ('live', 'test')), cleared_at TEXT
);
CREATE TABLE IF NOT EXISTS usage_snapshot (
  id INTEGER PRIMARY KEY CHECK (id = 1), consumed_s REAL, limit_s REAL, checked_at TEXT NOT NULL, ok INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS hardware_grant (
  id INTEGER PRIMARY KEY, granted_at TEXT NOT NULL, expires_at TEXT NOT NULL, revoked_at TEXT
);
"""


class QueueFull(Exception):
    pass


class NotAuthorized(Exception):
    pass


class Rejected(Exception):
    """Hardware ocupado o cuota insuficiente; el mensaje se muestra al usuario."""


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = self._connect()
        conn.execute("PRAGMA journal_mode = WAL")  # leer el estado no espera a las escrituras
        conn.executescript(SCHEMA)
        if "'custom'" not in conn.execute("SELECT sql FROM sqlite_master WHERE name = 'job'").fetchone()[0]:
            # Base anterior a 006: SQLite no cambia un CHECK, así que se reconstruye la tabla con sus trabajos
            cols = ", ".join(r["name"] for r in conn.execute("PRAGMA table_info(job)"))
            conn.executescript(f"BEGIN IMMEDIATE; ALTER TABLE job RENAME TO job_old; {JOB_TABLE} "
                               f"INSERT INTO job ({cols}) SELECT {cols} FROM job_old; DROP TABLE job_old; COMMIT;")
        if "cancel_requested" not in [r["name"] for r in conn.execute("PRAGMA table_info(job)")]:
            conn.execute("ALTER TABLE job ADD COLUMN cancel_requested INTEGER NOT NULL DEFAULT 0")
        conn.close()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        conn.row_factory = sqlite3.Row
        return conn

    @contextmanager
    def tx(self):
        """Transacción de escritura: leer y decidir aquí dentro es atómico."""
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        finally:
            conn.close()  # sin COMMIT, SQLite revierte

    def fail_interrupted(self) -> None:
        with self.tx() as db:
            db.execute(
                "UPDATE job SET status = 'failed', error = 'El servicio se reinició durante el cálculo', finished_at = ? "
                "WHERE target = 'simulator' AND status IN ('queued', 'running')", (now(),))

    def enqueue(self, req: dict, provenance: dict) -> dict:
        job_id = str(uuid.uuid4())
        with self.tx() as db:
            active = db.execute("SELECT COUNT(*) FROM job WHERE target = 'simulator' "
                                "AND status IN ('queued', 'running')").fetchone()[0]
            if active >= MAX_LOCAL_JOBS:
                raise QueueFull
            db.execute(
                "INSERT INTO job (id, instance, method, target, iterations, shots, seed, status, provenance, created_at, "
                "flows, distances) VALUES (?, ?, ?, ?, ?, ?, ?, 'queued', ?, ?, ?, ?)",
                (job_id, req["instance"], req["method"], req["target"], req["iterations"], req["shots"], req["seed"],
                 json.dumps(provenance), now(), *(json.dumps(req[k]) if req.get(k) else None
                                                  for k in ("flows", "distances"))))
        return self.get(job_id)

    def claim_next(self) -> dict | None:
        with self.tx() as db:
            row = db.execute("SELECT id FROM job WHERE target = 'simulator' AND status = 'queued' "
                             "ORDER BY created_at, rowid LIMIT 1").fetchone()
            if row is None:
                return None
            db.execute("UPDATE job SET status = 'running', started_at = ? WHERE id = ?", (now(), row["id"]))
        return self.get(row["id"])

    def set_progress(self, job_id: str, progress: float, best_cost: float) -> None:
        with self.tx() as db:
            db.execute("UPDATE job SET progress = ?, best_cost = ? WHERE id = ?", (progress, best_cost, job_id))

    def finish(self, job_id: str, result: dict | None = None, error: str | None = None) -> None:
        with self.tx() as db:
            db.execute(
                "UPDATE job SET status = ?, result = ?, error = ?, finished_at = ?, "
                "progress = CASE WHEN ? THEN 1 ELSE progress END, best_cost = COALESCE(?, best_cost) WHERE id = ?",
                ("done" if result else "failed", json.dumps(result) if result else None, error, now(),
                 result is not None, result["cost"] if result else None, job_id))

    # Hardware cuántico: autorización temporal, cuota y el único trabajo de IBM

    def _one(self, sql: str, *args) -> sqlite3.Row | None:
        conn = self._connect()
        try:
            return conn.execute(sql, args).fetchone()
        finally:
            conn.close()

    @staticmethod
    def _access(row: sqlite3.Row | None) -> dict:
        grant = {k: row[k] if row else None for k in ("granted_at", "expires_at", "revoked_at")}
        active = bool(row and not row["revoked_at"]
                      and datetime.fromisoformat(row["expires_at"]) > datetime.now(timezone.utc))
        return {"active": active, **grant}

    def access(self) -> dict:
        return self._access(self._one("SELECT * FROM hardware_grant ORDER BY id DESC LIMIT 1"))

    def grant(self, minutes: int) -> dict:
        start = datetime.now(timezone.utc)
        with self.tx() as db:
            db.execute("UPDATE hardware_grant SET revoked_at = ? WHERE revoked_at IS NULL", (start.isoformat(),))
            db.execute("INSERT INTO hardware_grant (granted_at, expires_at) VALUES (?, ?)",
                       (start.isoformat(), (start + timedelta(minutes=minutes)).isoformat()))
        return self.access()

    def revoke(self) -> dict:
        with self.tx() as db:
            db.execute("UPDATE hardware_grant SET revoked_at = ? WHERE revoked_at IS NULL", (now(),))
            # Lo que aún no salió hacia IBM se cierra aquí; lo ya enviado lo cancela el hilo si sigue en cola
            db.execute("UPDATE job SET status = 'failed', error = 'Cancelado: se revocó la autorización', "
                       "finished_at = ?, qpu_reserved_s = 0 WHERE target = 'ibm' AND status = 'queued' "
                       "AND started_at IS NULL", (now(),))
            db.execute("UPDATE job SET cancel_requested = 1 WHERE target = 'ibm' AND status IN ('queued', 'running')")
        return self.access()

    def save_usage(self, consumed: float, limit: float | None) -> None:
        """Guarda el consumo y emite una sola alerta por cada cruce de ALERT_S."""
        with self.tx() as db:
            db.execute("INSERT OR REPLACE INTO usage_snapshot (id, consumed_s, limit_s, checked_at, ok) "
                       "VALUES (1, ?, ?, ?, 1)", (consumed, limit, now()))
            if consumed <= ALERT_S:
                db.execute("UPDATE alert SET cleared_at = ? WHERE cleared_at IS NULL", (now(),))
            elif db.execute("SELECT 1 FROM alert WHERE cleared_at IS NULL").fetchone() is None:
                db.execute("INSERT INTO alert (created_at, threshold_s, value_s, source) VALUES (?, ?, ?, 'live')",
                           (now(), ALERT_S, consumed))

    def admit(self, req: dict, provenance: dict, consumed: float) -> dict:
        """Autorización, hardware libre y cuota se deciden y reservan en una sola transacción."""
        job_id = str(uuid.uuid4())
        with self.tx() as db:
            grant = db.execute("SELECT * FROM hardware_grant ORDER BY id DESC LIMIT 1").fetchone()
            if not self._access(grant)["active"]:
                raise NotAuthorized
            active, reserved = db.execute(
                "SELECT COUNT(*), COALESCE(SUM(qpu_reserved_s), 0) FROM job "
                "WHERE target = 'ibm' AND status IN ('queued', 'running')").fetchone()
            if active:
                raise Rejected("Ya hay una ejecución en hardware; espera a que termine")
            if consumed + reserved + RESERVE_S > BLOCK_S:
                raise Rejected(f"Cuota insuficiente: {consumed:.0f} s consumidos más {RESERVE_S} s superan {BLOCK_S} s")
            db.execute(
                "INSERT INTO job (id, instance, method, target, iterations, shots, seed, status, provenance, "
                "created_at, qpu_reserved_s) VALUES (?, ?, ?, 'ibm', ?, ?, ?, 'queued', ?, ?, ?)",
                (job_id, req["instance"], req["method"], req["iterations"], req["shots"], req["seed"],
                 json.dumps(provenance), now(), RESERVE_S))
        return self.get(job_id)

    def active_hardware(self) -> dict | None:
        row = self._one("SELECT id FROM job WHERE target = 'ibm' AND status IN ('queued', 'running') "
                        "ORDER BY created_at LIMIT 1")
        return self.get(row["id"]) if row else None

    def latest_hardware(self) -> dict | None:
        row = self._one("SELECT id FROM job WHERE target = 'ibm' AND status = 'done' "
                        "ORDER BY finished_at DESC LIMIT 1")
        return self.get(row["id"]) if row else None

    def claim_hardware(self, job_id: str) -> bool:
        """Marca el inicio del envío; False si se revocó justo antes."""
        with self.tx() as db:
            return db.execute("UPDATE job SET started_at = ? WHERE id = ? AND status = 'queued'",
                              (now(), job_id)).rowcount == 1

    def submitted(self, job_id: str, ibm_job_id: str, backend: str) -> None:
        with self.tx() as db:
            db.execute("UPDATE job SET ibm_job_id = ?, provenance = json_set(provenance, '$.backend', ?, "
                       "'$.ibm_job_id', ?) WHERE id = ?", (ibm_job_id, backend, ibm_job_id, job_id))

    def running(self, job_id: str) -> None:
        with self.tx() as db:
            db.execute("UPDATE job SET status = 'running' WHERE id = ?", (job_id,))

    def close_hardware(self, job_id: str, result: dict | None = None, error: str | None = None,
                       qpu_used: float | None = None) -> None:
        with self.tx() as db:
            db.execute("UPDATE job SET qpu_reserved_s = 0, qpu_used_s = ? WHERE id = ?", (qpu_used, job_id))
        self.finish(job_id, result=result, error=error)

    def ops(self) -> dict:
        """Lo que el panel DevOps necesita de la base, en una sola lectura."""
        conn = self._connect()
        try:
            active, reserved = conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(qpu_reserved_s), 0) FROM job WHERE status IN ('queued', 'running')"
            ).fetchone()
            usage = conn.execute("SELECT consumed_s, limit_s, checked_at FROM usage_snapshot").fetchone()
            alerts = conn.execute("SELECT created_at, threshold_s, value_s, source FROM alert "
                                  "ORDER BY id DESC LIMIT 20").fetchall()
        finally:
            conn.close()
        return {"active_jobs": active, "reserved_s": reserved, "usage": dict(usage) if usage else None,
                "alerts": [dict(a) for a in alerts]}

    def get(self, job_id: str) -> dict | None:
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM job WHERE id = ?", (job_id,)).fetchone()
        finally:
            conn.close()
        if row is None:
            return None
        job = dict(row)
        job["provenance"] = json.loads(job["provenance"])
        for key in ("result", "flows", "distances"):
            job[key] = json.loads(job[key]) if job[key] else None
        return job
