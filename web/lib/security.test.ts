import assert from "node:assert/strict";
import { scryptSync } from "node:crypto";
import { test } from "node:test";
import { authorize } from "./routes.ts";
import { checkPassword, createSession, readSession, SESSION_SECONDS } from "./session.ts";

process.env.SESSION_SECRET = "s".repeat(32);
const hash = (p: string) => `00ff:${scryptSync(p, Buffer.from("00ff", "hex"), 64).toString("hex")}`;
process.env.DEMO_PASSWORD_HASH = hash("clave-demo");
process.env.DEVOPS_PASSWORD_HASH = hash("clave-devops");
const JOB = "jobs/3f2b1c9e-0a4d-4c55-9b7e-1d2c3b4a5f60";

test("la sesión conserva el rol y vence", () => {
  const token = createSession("demo");
  assert.equal(readSession(token), "demo");
  assert.equal(readSession(token, Date.now() + (SESSION_SECONDS + 1) * 1000), null);
});

test("rechaza sesiones alteradas", () => {
  const token = createSession("demo");
  assert.equal(readSession(token.replace("demo", "devops")), null);
  assert.equal(readSession(token.replace(/\.\d+\./, ".9999999999.")), null);
  for (const bad of [undefined, "", "demo", "demo.9999999999.", `${token}.x`, token.slice(0, -2)])
    assert.equal(readSession(bad), null);
});

test("cada cuenta acepta solo su contraseña", () => {
  assert.equal(checkPassword("demo", "clave-demo"), true);
  assert.equal(checkPassword("devops", "clave-demo"), false);
  assert.equal(checkPassword("demo", ""), false);
  assert.equal(checkPassword("admin", "clave-demo"), false);
});

test("el proxy solo abre las rutas permitidas a cada rol", () => {
  assert.equal(authorize("POST", "jobs", "demo"), 200);
  assert.equal(authorize("GET", JOB, "demo"), 200);
  assert.equal(authorize("POST", "jobs", null), 401);
  assert.equal(authorize("POST", "jobs", "devops"), 403);
  assert.equal(authorize("POST", "custom-jobs", "demo"), 200);
  assert.equal(authorize("GET", `custom-${JOB}`, "demo"), 200);
  assert.equal(authorize("POST", "custom-jobs", "devops"), 403);
  assert.equal(authorize("GET", "hardware/access", "demo"), 200);
  assert.equal(authorize("GET", "hardware/latest", "demo"), 200);
  for (const method of ["POST", "DELETE"]) {
    assert.equal(authorize(method, "hardware/access", "demo"), 403);
    assert.equal(authorize(method, "hardware/access", "devops"), 200);
  }
  for (const path of ["health", "docs", "jobs/..", `${JOB}/x`, "jobs/../ops/status"])
    assert.equal(authorize("GET", path, "demo"), 404);
});
