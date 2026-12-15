import "server-only";
import type { components } from "./api-types";

export type OpsStatus = components["schemas"]["OpsStatus"];

/** Llamada directa a la API desde el servidor de Next, con el rol ya verificado por la página. */
export async function opsStatus(): Promise<OpsStatus | null> {
  try {
    const r = await fetch(`${process.env.API_URL}/ops/status`, {
      headers: { Authorization: `Bearer ${process.env.API_SECRET}`, "X-Role": "devops" },
      cache: "no-store",
      signal: AbortSignal.timeout(5000),
    });
    return r.ok ? await r.json() : null;
  } catch {
    return null;
  }
}
