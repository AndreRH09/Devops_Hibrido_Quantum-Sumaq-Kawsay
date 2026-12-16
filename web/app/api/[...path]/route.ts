import { currentRole } from "@/lib/auth";
import { authorize } from "@/lib/routes";

const MAX_BODY = 2048;
const fail = (status: number, detail: string) => Response.json({ detail }, { status });

async function handler(request: Request, { params }: { params: Promise<{ path: string[] }> }) {
  const path = (await params).path.join("/");
  const role = await currentRole();
  const status = authorize(request.method, path, role);
  if (status === 401) return fail(401, "Inicia sesión para continuar");
  if (status === 403) return fail(403, "Tu cuenta no tiene acceso a esta función");
  if (status === 404) return fail(404, "La ruta no existe");

  const body = request.method === "POST" ? await request.text() : undefined;
  if (body && body.length > MAX_BODY) return fail(413, "La solicitud es demasiado grande");

  try {
    // Se envían solo estos encabezados: un X-Role del navegador nunca llega a la API
    const upstream = await fetch(`${process.env.API_URL}/${path}`, {
      method: request.method,
      headers: {
        Authorization: `Bearer ${process.env.API_SECRET}`,
        "X-Role": role!,
        ...(body && { "Content-Type": "application/json" }),
      },
      body,
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(10_000),
    });
    return new Response(await upstream.text(), {
      status: upstream.status,
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
    });
  } catch {
    return fail(502, "El servicio de cálculo no responde");
  }
}

export { handler as GET, handler as POST, handler as DELETE };
