"""Persistencia en SQLite. La tabla job también es la cola local."""
from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

MAX_LOCAL_JOBS = 6  # 1 en curso + 5 en espera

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
  created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT, flows TEXT, distances TEXT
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
