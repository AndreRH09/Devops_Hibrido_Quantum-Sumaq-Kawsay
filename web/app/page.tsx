import { redirect } from "next/navigation";
import { currentRole, HOME } from "@/lib/auth";

export default async function Page() {
  const role = await currentRole();
  redirect(role ? HOME[role] : "/login");
}
