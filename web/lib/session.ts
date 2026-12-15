import { createHmac, scryptSync, timingSafeEqual } from "node:crypto";

export const ROLES = ["demo", "devops"] as const;
export type Role = (typeof ROLES)[number];

export const SESSION_SECONDS = 12 * 60 * 60;

const isRole = (value: unknown): value is Role => ROLES.includes(value as Role);

function secret(): string {
  const value = process.env.SESSION_SECRET;
  if (!value || value.length < 32) throw new Error("SESSION_SECRET debe tener al menos 32 caracteres");
  return value;
}

const sign = (payload: string) => createHmac("sha256", secret()).update(payload).digest();

export function createSession(role: Role, now = Date.now()): string {
  const payload = `${role}.${Math.floor(now / 1000) + SESSION_SECONDS}`;
  return `${payload}.${sign(payload).toString("base64url")}`;
}

/** Devuelve el rol solo si la firma es válida y la sesión no venció. */
export function readSession(token: string | undefined, now = Date.now()): Role | null {
  const [role, expires, signature, ...rest] = (token ?? "").split(".");
  if (!isRole(role) || !signature || rest.length) return null;
  const expected = sign(`${role}.${expires}`);
  const actual = Buffer.from(signature, "base64url");
  if (actual.length !== expected.length || !timingSafeEqual(actual, expected)) return null;
  return Number(expires) * 1000 > now ? role : null;
}

/** Hash guardado como "sal:clave" en hexadecimal, sin "$" que los archivos .env expandan. */
export function checkPassword(role: unknown, password: string): role is Role {
  if (!isRole(role)) return false;
  const stored = { demo: process.env.DEMO_PASSWORD_HASH, devops: process.env.DEVOPS_PASSWORD_HASH }[role];
  const [salt, key] = (stored ?? "").split(":");
  if (!salt || key?.length !== 128) throw new Error(`Falta el hash de la cuenta ${role}`);
  return timingSafeEqual(scryptSync(password, Buffer.from(salt, "hex"), 64), Buffer.from(key, "hex"));
}
