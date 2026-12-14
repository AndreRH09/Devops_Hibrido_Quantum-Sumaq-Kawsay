import { requireRole } from "@/lib/auth";
import Header from "../Header";
import Demo from "./Demo";

export default async function Page({ searchParams }: { searchParams: Promise<Record<string, string | string[]>> }) {
  await requireRole("demo");
  const query = await searchParams;
  const one = (key: string) => (typeof query[key] === "string" ? query[key] : null);
  return (
    <>
      <Header view="Usuario final" />
      <Demo instance={one("i")} hybrid={one("h")} classic={one("c")} />
    </>
  );
}
