"use server";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { COOKIE, HOME } from "@/lib/auth";
import { checkPassword, createSession, SESSION_SECONDS } from "@/lib/session";

// ponytail: sin límite de intentos; scrypt y contraseñas largas bastan para una demo. Agregarlo si el enlace se difunde.
export async function login(_: string | null, form: FormData): Promise<string | null> {
  const role = form.get("role");
  const password = form.get("password");
  if (typeof password !== "string" || password.length > 200 || !checkPassword(role, password))
    return "La contraseña no corresponde a esta cuenta";
  (await cookies()).set(COOKIE, createSession(role), {
    httpOnly: true, secure: true, sameSite: "lax", path: "/", maxAge: SESSION_SECONDS,
  });
  redirect(HOME[role]);
}

export async function logout() {
  (await cookies()).delete(COOKIE);
  redirect("/login");
}
