import type { Role } from "./session";

const UUID = "[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}";

/** Únicas rutas de la API que el navegador puede alcanzar, y con qué rol. */
const ROUTES: [method: string, path: RegExp, roles: Role[]][] = [
  ["GET", /^instances$/, ["demo", "devops"]],
  ["POST", /^jobs$/, ["demo"]],
  ["GET", new RegExp(`^jobs/${UUID}$`), ["demo"]],
  ["POST", /^custom-jobs$/, ["demo"]],
  ["GET", new RegExp(`^custom-jobs/${UUID}$`), ["demo"]],
  ["GET", /^hardware\/latest$/, ["demo"]],
  ["GET", /^hardware\/access$/, ["demo", "devops"]],
  ["POST", /^hardware\/access$/, ["devops"]],
  ["DELETE", /^hardware\/access$/, ["devops"]],
];

export function authorize(method: string, path: string, role: Role | null): 200 | 401 | 403 | 404 {
  if (!role) return 401;
  const route = ROUTES.find(([m, p]) => m === method && p.test(path));
  if (!route) return 404;
  return route[2].includes(role) ? 200 : 403;
}
