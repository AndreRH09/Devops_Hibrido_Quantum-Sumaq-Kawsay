import { requireRole } from "@/lib/auth";
import Header from "../Header";

async function health(): Promise<string | null> {
  try {
    const r = await fetch(`${process.env.API_URL}/health`, { cache: "no-store", signal: AbortSignal.timeout(5000) });
    return r.ok ? (await r.json()).commit : null;
  } catch {
    return null;
  }
}

export default async function DevOps() {
  await requireRole("devops");
  const commit = await health();
  return (
    <>
      <Header view="Administrador DevOps" />
      <main className="page">
        <section className="panel">
          <h1>Estado del servicio</h1>
          <dl className="facts">
            <div><dt>Servicio</dt><dd>{commit ? "Disponible" : "No responde"}</dd></div>
            <div><dt>Versión desplegada</dt><dd className="mono">{commit?.slice(0, 7) ?? "Desconocida"}</dd></div>
          </dl>
        </section>
      </main>
    </>
  );
}
