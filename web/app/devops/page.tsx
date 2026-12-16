import { requireRole } from "@/lib/auth";
import { commitUrl, latestPipeline } from "@/lib/github";
import { opsStatus } from "@/lib/server-api";
import Header from "../Header";
import Access from "./Access";
import Refresh from "./Refresh";

const time = (iso: string) =>
  new Date(iso).toLocaleString("es-PE", { timeZone: "America/Lima", dateStyle: "short", timeStyle: "short" });
const short = (sha: string) => sha.slice(0, 7);
const STATUS = { active: "Desplegado", rolled_back: "Revertido", failed: "Fallido" } as const;
const QUOTA = 600;

export default async function DevOps() {
  await requireRole("devops");
  const [ops, pipeline] = await Promise.all([opsStatus(), latestPipeline()]);
  const live = ops?.deployments.find((d) => d.status === "active" && d.commit === ops.commit);
  const consumed = ops?.qpu.consumed_s ?? null;
  const pct = (s: number) => `${Math.min(100, (s / QUOTA) * 100)}%`;

  return (
    <>
      <Header view="Administrador DevOps" />
      <Refresh />
      <main className="page ops">
        <section className="panel summary" aria-label="Estado">
          <div className="facts">
            <div><dt>Servicio</dt><dd data-ok={!!ops}>{ops ? "Disponible" : "No responde"}</dd></div>
            <div><dt>Versión en servicio</dt>
              <dd className="mono">{ops ? <a href={commitUrl(ops.commit)}>{short(ops.commit)}</a> : "—"}</dd></div>
            <div><dt>Desplegada</dt><dd>{live ? time(live.at) : "—"}</dd></div>
            <div><dt>Cálculos activos</dt><dd>{ops?.active_jobs ?? "—"}</dd></div>
          </div>
          <p className="checked">{ops ? `Comprobado ${time(ops.checked_at)}` : "No se pudo consultar la API"}{" · "}
            se actualiza cada 15 s</p>
        </section>

        <section className="panel gates" aria-labelledby="gates-title">
          <header>
            <h2 id="gates-title">Controles de calidad</h2>
            {pipeline && <a href={pipeline.url}>{`CI de ${short(pipeline.commit)} · ${time(pipeline.at)}`}</a>}
          </header>
          {pipeline ? (
            <ul>
              {pipeline.gates.map((g) => (
                <li key={g.name} data-ok={String(g.ok)}>
                  <span className="mark" aria-hidden>{g.ok ? "✓" : g.ok === false ? "✕" : "–"}</span>
                  <span>{g.name}</span>
                  <span className="verdict">{g.ok ? "Pasó" : g.ok === false ? "Falló" : "No aplicó"}</span>
                </li>
              ))}
            </ul>
          ) : <p className="empty">GitHub no respondió. Se reintenta en un minuto.</p>}
        </section>

        <section className="board" aria-labelledby="board-title">
          <h2 id="board-title">Despliegues</h2>
          {ops?.deployments.length ? (
            <table>
              <thead><tr><th>Hora</th><th>Versión</th><th>Estado</th></tr></thead>
              <tbody>
                {ops.deployments.map((d, i) => (
                  <tr key={`${d.commit}-${d.at}`} data-status={d.status} style={{ animationDelay: `${i * 40}ms` }}>
                    <td>{time(d.at)}</td>
                    <td><a href={commitUrl(d.commit)}>{short(d.commit)}</a></td>
                    <td>{d === live ? "● En servicio" : STATUS[d.status]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <p className="empty">Aún no hay despliegues registrados.</p>}
        </section>

        <Access />

        <section className="panel quota" aria-labelledby="quota-title">
          <h2 id="quota-title">Consumo de QPU</h2>
          <p className="big">{consumed === null ? "Sin consulta" : `${consumed} s`}<small> de {QUOTA} s en 28 días</small></p>
          <div className="gauge" role="img" aria-label={`Consumido ${consumed ?? 0} s, reservado ${ops?.qpu.reserved_s ?? 0} s`}>
            <span className="used" style={{ width: pct(consumed ?? 0) }} />
            <span className="reserved" style={{ left: pct(consumed ?? 0), width: pct(ops?.qpu.reserved_s ?? 0) }} />
            <i style={{ left: pct(120) }}><b>Alerta 120 s</b></i>
            <i style={{ left: pct(300) }}><b>Bloqueo 300 s</b></i>
          </div>
          <h3>Alertas</h3>
          {ops?.alerts.length ? (
            <ul className="alerts">
              {ops.alerts.map((a) => (
                <li key={a.created_at}>{time(a.created_at)} · superó {a.threshold_s} s con {a.value_s} s
                  {a.source === "test" && <span className="tag">prueba</span>}</li>
              ))}
            </ul>
          ) : <p className="empty">Sin alertas. El simulador no consume cuota.</p>}
        </section>
      </main>
    </>
  );
}
