"use client";
import { useEffect, useState } from "react";
import { api, ApiError, type HardwareAccess } from "@/lib/api";

/** Autorizar y revocar el hardware. La API vuelve a comprobar el rol. */
export default function Access() {
  const [access, setAccess] = useState<HardwareAccess | null>(null);
  const [minutes, setMinutes] = useState(30);
  const [error, setError] = useState<string | null>(null);
  const [now, setNow] = useState(0);

  async function call(method?: "POST" | "DELETE") {
    try {
      setAccess(await api<HardwareAccess>("hardware/access", method === "POST" ? { minutes } : undefined, method));
      setError(null);
    } catch (e) {
      setError((e as ApiError).message);
    }
  }

  useEffect(() => {
    call();
    setNow(Date.now());
    const clock = setInterval(() => setNow(Date.now()), 1000);
    const refresh = setInterval(() => call(), 15_000);
    return () => { clearInterval(clock); clearInterval(refresh); };
  }, []);

  const left = access?.active ? Math.max(0, Math.floor((Date.parse(access.expires_at!) - now) / 1000)) : 0;

  return (
    <section className="panel access" aria-labelledby="access-title">
      <h2 id="access-title">Acceso a hardware</h2>
      <p className="big">{left ? `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}` : "Sin autorización"}
        {left > 0 && <small> restantes</small>}</p>
      <label className="field">
        Duración
        <select value={minutes} onChange={(e) => setMinutes(+e.target.value)}>
          {[5, 15, 30, 60, 120].map((m) => <option key={m} value={m}>{m} minutos</option>)}
        </select>
      </label>
      <div className="actions">
        <button type="button" onClick={() => call("POST")}>Autorizar</button>
        <button type="button" disabled={!left}
          onClick={() => confirm("¿Revocar el acceso y cancelar el trabajo en cola?") && call("DELETE")}>Revocar</button>
      </div>
      {error && <p className="error" data-show="true" role="alert">{error}</p>}
    </section>
  );
}
