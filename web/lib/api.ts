import type { components } from "./api-types";

type S = components["schemas"];
/** Trabajo de /jobs o de /custom-jobs (matrices propias), con la solicitud en una sola forma. */
export type Job = Omit<S["Job"], "request"> & {
  request: Omit<S["JobRequest"], "instance"> & { instance: S["JobRequest"]["instance"] | "custom" }
    & Partial<Pick<S["CustomJobRequest"], "flows" | "distances">>;
};
export type CustomJob = S["CustomJob"];
export type Instance = S["Instance"];
export type JobRequest = Pick<S["JobRequest"], "instance" | "method"> & Partial<S["JobRequest"]>;
export type CustomJobRequest = Pick<S["CustomJobRequest"], "method" | "flows" | "distances"> & Partial<S["CustomJobRequest"]>;

/** Un trabajo de matrices propias con la forma de los de /jobs: siempre en simulador. */
export const fromCustom = (job: CustomJob): Job => ({ ...job, request: { ...job.request, instance: "custom", target: "simulator" } });

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

export type HardwareAccess = S["HardwareAccess"];

export async function api<T>(path: string, body?: unknown, method = body ? "POST" : "GET"): Promise<T> {
  const response = await fetch(`/api/${path}`, { method, body: body ? JSON.stringify(body) : undefined })
    .catch(() => { throw new ApiError(0, "Sin conexión. Reintentando…"); });
  if (response.status === 401) location.assign("/login");
  const data = await response.json().catch(() => null);
  // De un 422 solo se muestran los mensajes propios de la API ("Value error, …"), no los de tipo o rango
  const detail = Array.isArray(data?.detail) ? data.detail[0]?.msg?.match(/^Value error, (.*)/)?.[1] : data?.detail;
  if (!response.ok)
    throw new ApiError(response.status, typeof detail === "string" ? detail : "Parámetros fuera de los límites");
  return data as T;
}
