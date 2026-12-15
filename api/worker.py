"""Un hilo que atiende la cola local: un cálculo a la vez, cada uno en un subproceso."""
from __future__ import annotations

import json
import logging
import re
import subprocess
import sys
import threading

from . import ROOT
from .store import Store

TIMEOUT_S = 300
PROGRESS = re.compile(r"iter (\d+)/(\d+) mejor=(\d+)")
log = logging.getLogger("uvicorn.error")


class Worker(threading.Thread):
    def __init__(self, store: Store):
        super().__init__(daemon=True, name="worker")
        self.store = store
        self.wake = threading.Event()
        self.stopping = False
        self.proc: subprocess.Popen | None = None

    def run(self) -> None:
        while not self.stopping:
            self.wake.clear()  # antes de mirar la cola: un aviso posterior no se pierde
            job = self.store.claim_next()
            if job is None:
                self.wake.wait()
                continue
            try:
                self.store.finish(job["id"], result=self.execute(job))
            except Exception as exc:
                if self.stopping:
                    return  # al arrancar, fail_interrupted registra el reinicio
                log.exception("trabajo %s fallido", job["id"])
                error = str(exc) if isinstance(exc, TimeoutError) else "El cálculo falló"
                self.store.finish(job["id"], error=error)

    def execute(self, job: dict) -> dict:
        params = {k: job[k] for k in ("instance", "method", "iterations", "shots", "seed", "flows", "distances")}
        timed_out = threading.Event()
        with subprocess.Popen([sys.executable, "-u", "-m", "api.run_solver", json.dumps(params)], cwd=ROOT,
                              stdout=subprocess.PIPE, text=True, encoding="utf-8") as proc:
            self.proc = proc
            timer = threading.Timer(TIMEOUT_S, lambda: (timed_out.set(), proc.kill()))
            timer.start()
            last = ""
            try:
                for line in proc.stdout:
                    last = line
                    if m := PROGRESS.search(line):
                        self.store.set_progress(job["id"], int(m[1]) / int(m[2]), float(m[3]))
            finally:
                timer.cancel()
        if timed_out.is_set():
            raise TimeoutError(f"El cálculo superó {TIMEOUT_S} s")
        if proc.returncode:
            raise RuntimeError(f"el subproceso terminó con código {proc.returncode}")
        return json.loads(last)

    def stop(self) -> None:
        self.stopping = True
        self.wake.set()
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
        self.join(timeout=5)
