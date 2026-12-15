import "server-only";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { readSession, type Role } from "./session";

export const COOKIE = "qsk_session";
export const HOME: Record<Role, string> = { demo: "/demo", devops: "/devops" };

export const currentRole = async () => readSession((await cookies()).get(COOKIE)?.value);

/** Para páginas: exige el rol exacto o envía a donde corresponda. */
export async function requireRole(role: Role) {
  const current = await currentRole();
  if (current !== role) redirect(current ? HOME[current] : "/login");
}
