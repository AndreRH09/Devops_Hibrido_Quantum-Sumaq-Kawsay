import "server-only";

const REPO = process.env.GITHUB_REPO ?? "AndreRH09/Devops_Hibrido_Quantum-Sumaq-Kawsay";

export type Gate = { name: string; ok: boolean | null };
export type Pipeline = { commit: string; url: string; at: string; ok: boolean | null; gates: Gate[] };

async function gh<T>(path: string): Promise<T> {
  const r = await fetch(`https://api.github.com/repos/${REPO}/${path}`, {
    headers: {
      Accept: "application/vnd.github+json",
      ...(process.env.GITHUB_TOKEN && { Authorization: `Bearer ${process.env.GITHUB_TOKEN}` }),
    },
    next: { revalidate: 60 }, // sin token GitHub admite 60 consultas por hora
    signal: AbortSignal.timeout(5000),
  });
  if (!r.ok) throw new Error(`GitHub ${r.status}`);
  return r.json();
}

const verdict = (c: string | null) => (c === "success" ? true : c === null ? null : c === "skipped" ? null : false);

/** Último CI de main y el resultado de cada gate. */
export async function latestPipeline(): Promise<Pipeline | null> {
  try {
    const { workflow_runs: [run] } = await gh<{ workflow_runs: any[] }>(
      "actions/workflows/ci.yml/runs?branch=main&event=push&per_page=1");
    if (!run) return null;
    const { jobs } = await gh<{ jobs: any[] }>(`actions/runs/${run.id}/jobs`);
    const gates = jobs.flatMap((j) => j.steps)
      .filter((s: any) => s.name.startsWith("Gate"))
      .map((s: any) => ({ name: s.name.replace(/^Gate (de la |del |de )?(.)/, (_: string, __: string, c: string) => c.toUpperCase()), ok: verdict(s.conclusion) }));
    return { commit: run.head_sha, url: run.html_url, at: run.updated_at, ok: verdict(run.conclusion), gates };
  } catch {
    return null;
  }
}

export const commitUrl = (sha: string) => `https://github.com/${REPO}/commit/${sha}`;
