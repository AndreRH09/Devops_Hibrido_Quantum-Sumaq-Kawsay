"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { api, ApiError, fromCustom, type CustomJob, type CustomJobRequest, type Instance, type Job, type JobRequest }
  from "@/lib/api";
import Hardware from "./Hardware";
import Num from "./Num";
import TerminalMap from "./TerminalMap";

type Slot = "hybrid" | "classic";
type Method = JobRequest["method"];
type Matrices = { flows: number[][]; distances: number[][] };
const METHODS: { id: Method; name: string; hint: string }[] = [
  { id: "hybrid", name: "Híbrido", hint: "QAOA en simulador, guiado por un bucle clásico" },
  { id: "local_search", name: "Búsqueda local", hint: "Clásico: 50 arranques por intercambios" },
  { id: "lns_exact", name: "LNS exacto", hint: "Clásico: el mismo bucle del híbrido, sin circuito" },
];
const methodName = (id: Method) => METHODS.find((m) => m.id === id)!.name;
const slotOf = (method: Method): Slot => (method === "hybrid" ? "hybrid" : "classic");
const origin = ({ request }: Job) =>
  request.target === "ibm" ? "Hardware cuántico real" : request.method === "hybrid" ? "Simulador cuántico" : "CPU, sin circuito";
const size = (r: Job["request"]) => r.flows?.length ?? (r.instance === "qap10" ? 10 : Number(r.instance.slice(1)));
const detail = ({ request: r }: Job) => {
  if (r.method === "local_search") return "Búsqueda local, 50 arranques";
  if (r.method === "hybrid" && size(r) <= 4) return "QAOA directo, parámetros guardados";
  return `${r.method === "hybrid" ? "QAOA-LNS" : "LNS exacto"}, ${r.iterations!.toLocaleString("es-PE")} iteraciones`;
};
const isActive = (job: Job | null) => job?.status === "queued" || job?.status === "running";
const toCsv = (m: number[][]) => m.map((row) => row.join(",")).join("\n");

/** CSV sin encabezados, separado por comas, punto y coma, tabuladores o espacios. La API valida el resto. */
function parseMatrix(text: string, name: string): number[][] {
  const rows = text.split(/\r?\n/).filter((line) => line.trim()).map((line, r) =>
    line.trim().split(/[\s,;]+/).map((cell, c) => {
      if (!/^\d+$/.test(cell) || +cell > 1000)
        throw new Error(`${name}, fila ${r + 1}, columna ${c + 1}: usa enteros de 0 a 1000`);
      return +cell;
    }));
  if (rows.length < 3 || rows.length > 10) throw new Error(`${name} debe tener entre 3 y 10 filas`);
  return rows;
}

function useJob(id: string | null, custom: boolean) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setError(null);
    if (!id) return setJob(null);
    let stopped = false, timer: ReturnType<typeof setTimeout>;
    (async function poll() {
      try {
        const next = custom ? fromCustom(await api<CustomJob>(`custom-jobs/${id}`)) : await api<Job>(`jobs/${id}`);
        if (stopped) return;
        setJob(next);
        setError(null);
        if (isActive(next)) timer = setTimeout(poll, 700);
      } catch (e) {
        if (stopped) return;
        const { status, message } = e as ApiError;
        setError(message);
        if (status === 0 || status >= 500) timer = setTimeout(poll, 3000);
      }
    })();
    return () => { stopped = true; clearTimeout(timer); };
  }, [id, custom]);
  return { job: job?.id === id ? job : null, error };
}

export default function Demo(initial: { instance: string | null; hybrid: string | null; classic: string | null }) {
  const [instances, setInstances] = useState<Instance[]>([]);
  const [instanceId, setInstanceId] = useState(initial.instance ?? "n3");
  const [method, setMethod] = useState<Method>("hybrid");
  const [iterations, setIterations] = useState(1000);
  const [seed, setSeed] = useState(7);
  const [text, setText] = useState({ flows: "", distances: "" });
  const [ids, setIds] = useState<Record<Slot, string | null>>({ hybrid: initial.hybrid, classic: initial.classic });
  const [view, setView] = useState<Slot>(initial.classic && !initial.hybrid ? "classic" : "hybrid");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const stage = useRef<HTMLElement>(null);

  const custom = instanceId === "custom";
  const hybrid = useJob(ids.hybrid, custom), classic = useJob(ids.classic, custom);
  const jobs = { hybrid, classic };
  const shown = jobs[view].job;
  const parsed = useMemo((): Matrices | Error => {
    try {
      return { flows: parseMatrix(text.flows, "F"), distances: parseMatrix(text.distances, "D") };
    } catch (e) {
      return e as Error;
    }
  }, [text]);

  // Al recargar, las matrices propias vuelven desde el trabajo guardado
  const saved = (hybrid.job ?? classic.job)?.request;
  useEffect(() => {
    if (saved?.flows && saved.distances && !text.flows && !text.distances)
      setText({ flows: toCsv(saved.flows), distances: toCsv(saved.distances) });
  }, [saved, text]);

  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    (function load() {
      api<Instance[]>("instances").then((list) => { setInstances(list); setError(null); })
        .catch((e: ApiError) => { setError(e.message); timer = setTimeout(load, 3000); });
    })();
    return () => clearTimeout(timer);
  }, []);

  // La URL guarda los trabajos: recargar o compartir la pestaña no los pierde
  useEffect(() => {
    const query = new URLSearchParams({ i: instanceId });
    if (ids.hybrid) query.set("h", ids.hybrid);
    if (ids.classic) query.set("c", ids.classic);
    history.replaceState(null, "", `?${query}`);
  }, [instanceId, ids]);

  const instance = instances.find((i) => i.id === instanceId) ?? instances[0];
  const map = custom ? (parsed instanceof Error ? null : { n: parsed.flows.length, flows: parsed.flows }) : instance;
  const iterates = method === "lns_exact" || (method === "hybrid" && (map?.n ?? 0) >= 5);
  const busy = sending || isActive(jobs[slotOf(method)].job);

  async function run(chosen: Method) {
    const matrices = custom ? parsed : null;
    if (matrices instanceof Error) return setError(matrices.message);
    const slot = slotOf(chosen);
    setSending(true);
    setError(null);
    try {
      const { id } = matrices
        ? await api<CustomJob>("custom-jobs", { method: chosen, iterations, seed, ...matrices } satisfies CustomJobRequest)
        : await api<Job>("jobs", { instance: instance.id, method: chosen, iterations, seed } satisfies JobRequest);
      setIds((current) => ({ ...current, [slot]: id }));
      setView(slot);
      stage.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    } catch (e) {
      setError((e as ApiError).message);
    } finally {
      setSending(false);
    }
  }

  function chooseInstance(id: string) {
    setInstanceId(id);
    setIds({ hybrid: null, classic: null });
    setView("hybrid");
  }

  function editMatrix(key: keyof Matrices, value: string) {
    setText((current) => ({ ...current, [key]: value }));
    setIds({ hybrid: null, classic: null });
    setView("hybrid");
  }

  if (!instance) return <main className="page"><p className="loading" role="status">{error ?? "Cargando el plano…"}</p></main>;

  return (
    <main className="page demo">
      <form className="panel controls" onSubmit={(e) => { e.preventDefault(); run(method); }}>
        <h1>Asigna vuelos a puertas</h1>
        <fieldset className="segmented">
          <legend>Vuelos y puertas</legend>
          {instances.map((i) => (
            <label key={i.id}>
              <input type="radio" name="instance" checked={i.id === instance.id} onChange={() => chooseInstance(i.id)} />
              <span>{i.n}</span>
            </label>
          ))}
          <label>
            <input type="radio" name="instance" checked={custom} onChange={() => chooseInstance("custom")} />
            <span>Propias</span>
          </label>
        </fieldset>
        <div className="reveal" data-show={custom} inert={!custom}>
          <div className="matrices">
            {(["flows", "distances"] as const).map((key) => (
              <div className="field" key={key}>
                <label htmlFor={key}>{key === "flows" ? "Flujos entre vuelos (F)" : "Distancias entre puertas (D)"}</label>
                <textarea id={key} rows={4} spellCheck={false} value={text[key]} placeholder={"0,5,2\n5,0,3\n2,3,0"}
                  onChange={(e) => editMatrix(key, e.target.value)} />
                <input type="file" accept=".csv,.txt,text/csv,text/plain" aria-label={`Subir CSV de ${key === "flows" ? "F" : "D"}`}
                  onChange={async (e) => { const file = e.target.files?.[0]; if (file) editMatrix(key, await file.text()); }} />
              </div>
            ))}
            <p className="hint">CSV de N×N sin encabezados, con N entre 3 y 10: simétrica, diagonal en 0 y enteros de 0 a 1000.</p>
          </div>
        </div>
        <fieldset className="methods">
          <legend>Método</legend>
          {METHODS.map((m) => (
            <label key={m.id} data-slot={slotOf(m.id)}>
              <input type="radio" name="method" checked={m.id === method} onChange={() => setMethod(m.id)} />
              <span><strong>{m.name}</strong><small>{m.hint}</small></span>
            </label>
          ))}
        </fieldset>
        <div className="reveal" data-show={iterates} inert={!iterates}>
          <label className="field">
            <span>Iteraciones <output>{iterations.toLocaleString("es-PE")}</output></span>
            <input type="range" min={100} max={3000} step={100} value={iterations}
              onChange={(e) => setIterations(+e.target.value)} />
          </label>
        </div>
        <details>
          <summary>Ajustes</summary>
          <label className="field">
            Semilla
            <input type="number" min={0} max={2147483647} required value={Number.isNaN(seed) ? "" : seed}
              onChange={(e) => setSeed(e.target.valueAsNumber)} />
          </label>
        </details>
        <button className="primary" disabled={busy}>{busy ? "Calculando…" : `Ejecutar ${methodName(method).toLowerCase()}`}</button>
        <p role="alert" className="error" data-show={!!error}>{error}</p>
      </form>

      <section className="panel stage" aria-label="Plano de puertas" ref={stage}>
        <p className="stage-tag" data-slot={view} data-show={!!shown}>{view === "hybrid" ? "Híbrido" : "Clásico"}</p>
        {map ? (
          <TerminalMap key={custom ? `custom-${map.n}` : instance.id} instance={map}
            assignment={shown?.result?.assignment ?? null} running={isActive(shown)} />
        ) : <p className="loading">Pega o sube F y D para ver el plano</p>}
        <Status job={shown} error={jobs[view].error} />
        <p className="legend">Cada línea une dos vuelos con flujo entre sí; su grosor es el flujo.
          El costo suma flujo × distancia entre puertas.</p>
      </section>

      <section className="compare" aria-label="Comparación">
        <Outcome slot="hybrid" title="Híbrido" job={hybrid.job} selected={view === "hybrid"} onSelect={setView}
          action={() => run("hybrid")} actionLabel="Ejecutar híbrido" disabled={sending} />
        <Outcome slot="classic" title="Clásico" job={classic.job} selected={view === "classic"} onSelect={setView}
          action={() => run("local_search")} actionLabel="Comparar con búsqueda local" disabled={sending} />
        <Hardware />
        <p className="note">Esta demo no muestra ventaja cuántica. Cada subproblema del híbrido tiene solo 6 soluciones
          y un método clásico las revisa en menos tiempo. Lo que se muestra es el proceso híbrido completo.</p>
      </section>
    </main>
  );
}

function Status({ job, error }: { job: Job | null; error: string | null }) {
  const progress = job?.progress ?? null;
  let text = "Los vuelos esperan su puerta";
  if (error) text = error;
  else if (job?.status === "queued") text = "En cola";
  else if (job?.status === "running") text = progress ? `${Math.round(progress * 100)} % · mejor costo ${job.best_cost}` : "Calculando";
  else if (job?.status === "failed") text = job.error ?? "El cálculo falló";
  else if (job?.result) text = job.result.assignment
    ? job.result.assignment.map((g, f) => `V${f + 1}→P${g + 1}`).join("  ")
    : "Sin asignación válida: ninguna muestra cumplió las restricciones";
  return (
    <div className="status" role="status" data-state={error ? "failed" : job?.status ?? "idle"}>
      <div className="bar" data-indeterminate={isActive(job) && !progress}>
        <span style={{ transform: `scaleX(${job?.status === "done" ? 1 : progress ?? 0})` }} />
      </div>
      <p key={job?.status ?? "idle"}>{text}</p>
    </div>
  );
}

function Outcome({ slot, title, job, selected, onSelect, action, actionLabel, disabled }: {
  slot: Slot; title: string; job: Job | null; selected: boolean; onSelect: (slot: Slot) => void;
  action: () => void; actionLabel: string; disabled: boolean;
}) {
  const result = job?.result;
  return (
    <article className="panel outcome" data-slot={slot} data-selected={selected && !!job}>
      <header>
        <h2>{title}</h2>
        {job && <span className="origin">{origin(job)}</span>}
      </header>
      {!job && <button type="button" onClick={action} disabled={disabled}>{actionLabel}</button>}
      {job && !result && <p className="pending">{job.status === "failed" ? job.error : "Calculando…"}</p>}
      {job && result && (
        <div className="enter">
          <p className="method">{detail(job)}</p>
          <dl className="facts">
            <div><dt>Costo</dt><dd>{result.cost === null ? "Ninguno" : <Num value={result.cost} />}</dd></div>
            <div><dt>Sobre el óptimo</dt>
              <dd>{result.gap_pct === null ? "Sin dato" : result.gap_pct === 0 ? "Óptimo" : <><Num value={result.gap_pct} digits={1} /> %</>}</dd></div>
            <div><dt>Tiempo</dt><dd><Num value={result.seconds} digits={2} /> s</dd></div>
          </dl>
          {!selected && <button type="button" className="quiet" onClick={() => onSelect(slot)}>Ver en el plano</button>}
          <Provenance job={job} />
        </div>
      )}
    </article>
  );
}

function Provenance({ job }: { job: Job }) {
  const { provenance: p, request, result } = job;
  const percent = (x: number) => `${(x * 100).toLocaleString("es-PE", { maximumFractionDigits: 2 })} %`;
  const rows: [string, string][] = [
    ["Ejecutado en", p.backend],
    ["Fecha", new Date(job.created_at).toLocaleString("es-PE")],
    ["Versión", p.commit.slice(0, 7)],
    ["Semilla", String(p.seed)],
  ];
  if (result?.optimum != null)
    rows.push(["Óptimo de referencia", `${result.optimum}${request.instance === "custom" ? " (fuerza bruta)" : ""}`]);
  if (request.method === "hybrid") rows.push(["Muestras", String(p.shots)]);
  if (result?.feasible_fraction != null && result.random_feasible_fraction != null)
    rows.push(["Muestras válidas", `${percent(result.feasible_fraction)} (al azar: ${percent(result.random_feasible_fraction)})`]);
  rows.push(["Dependencias", Object.entries(p.versions).map(([k, v]) => `${k} ${v}`).join(", ")]);
  return (
    <details>
      <summary>Procedencia</summary>
      <dl className="rows">{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
    </details>
  );
}
