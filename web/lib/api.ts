import type { components } from "./api-types";

export type Job = components["schemas"]["Job"];
export type Instance = components["schemas"]["Instance"];
export type JobRequest = Pick<Job["request"], "instance" | "method"> & Partial<Job["request"]>;

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

export async function api<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(`/api/${path}`, body ? { method: "POST", body: JSON.stringify(body) } : undefined)
    .catch(() => { throw new ApiError(0, "Sin conexión. Reintentando…"); });
  if (response.status === 401) location.assign("/login");
  const data = await response.json().catch(() => null);
  if (!response.ok)
    throw new ApiError(response.status, typeof data?.detail === "string" ? data.detail : "Parámetros fuera de los límites");
  return data as T;
}
