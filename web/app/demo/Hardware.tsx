"use client";
import { useEffect, useState } from "react";
import { api, ApiError, type HardwareAccess, type Job, type JobRequest } from "@/lib/api";

const when = (iso: string) => new Date(iso).toLocaleString("es-PE", { dateStyle: "short", timeStyle: "short" });
const percent = (x: number) => `${(x * 100).toLocaleString("es-PE", { maximumFractionDigits: 1 })} %`;
const KEY = "qsk_ibm_job";

/** Envío de N=3 a IBM Quantum. Nada de la demo principal depende de esto. */
export default function Hardware() {
  const [access, setAccess] = useState<HardwareAccess | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [latest, setLatest] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [jobId, setJobId] = useState<string | null>(null);
  const active = job?.status === "queued" || job?.status === "running";

  useEffect(() => setJobId(sessionStorage.getItem(KEY)), []);

  useEffect(() => {
    let stopped = false, timer: ReturnType<typeof setTimeout>;
    (async function poll() {
      const [a, j, l] = await Promise.allSettled([
        api<HardwareAccess>("hardware/access"),
        jobId ? api<Job>(`jobs/${jobId}`) : Promise.resolve(null),
        api<Job>("hardware/latest"), // 404 mientras no haya ningún resultado
      ]);
      if (stopped) return;
      if (a.status === "fulfilled") setAccess(a.value);
      if (j.status === "fulfilled") setJob(j.value);
      if (l.status === "fulfilled") setLatest(l.value);
      timer = setTimeout(poll, 5000);
    })();
    return () => { stopped = true; clearTimeout(timer); };
  }, [jobId]);

  async function send() {
    setSending(true);
    setError(null);
    try {
      const { id } = await api<Job>("jobs", { instance: "n3", method: "hybrid", target: "ibm" } satisfies JobRequest);
      sessionStorage.setItem(KEY, id);
      setJobId(id);
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setSending(false);
    }
  }

  return (
    <article className="panel outcome hardware">
      <header>
        <h2>Hardware cuántico real</h2>
        <span className="origin">
          {access?.active ? `Autorizado hasta ${when(access.expires_at!)}` : "Sin autorización"}
        </span>
      </header>
      <p className="method">Envía la instancia de 3 vuelos a IBM Quantum (9 qubits, 1024 muestras).</p>
      <button type="button" onClick={send} disabled={!access?.active || active || sending}>Ejecutar en hardware</button>
      {!access?.active && <p className="hint">Falta la autorización del administrador. El simulador sigue disponible.</p>}
      {error && <p className="error" data-show="true" role="alert">{error}</p>}
      {job && job.status !== "done" && (
        <p className="pending" role="status">
          {job.status === "queued" ? "En cola de IBM" : job.status === "running" ? "Ejecutando en la QPU" : job.error}
          {active && job.provenance.ibm_job_id && ` · ${job.provenance.backend} · ${job.provenance.ibm_job_id}`}
        </p>
      )}
      {latest && <Saved job={latest} />}
    </article>
  );
}

function Saved({ job }: { job: Job }) {
  const { result, provenance } = job;
  if (!result) return null;
  return (
    <div className="enter">
      <p className="method">Último resultado real guardado, del {when(job.created_at)}</p>
      <dl className="rows">
        <div><dt>Equipo</dt><dd>{provenance.backend}</dd></div>
        <div><dt>Trabajo</dt><dd>{provenance.ibm_job_id}</dd></div>
        <div><dt>Uso de QPU</dt><dd>{job.qpu_seconds == null ? "Sin dato" : `${job.qpu_seconds} s`}</dd></div>
        <div><dt>Muestras válidas</dt>
          <dd>{percent(result.feasible_fraction ?? 0)} (al azar: {percent(result.random_feasible_fraction ?? 0)})</dd></div>
        <div><dt>Asignación</dt>
          <dd>{result.assignment
            ? `${result.assignment.map((g, f) => `V${f + 1}→P${g + 1}`).join("  ")} · costo ${result.cost}`
            : "Sin asignación válida"}</dd></div>
      </dl>
    </div>
  );
}
