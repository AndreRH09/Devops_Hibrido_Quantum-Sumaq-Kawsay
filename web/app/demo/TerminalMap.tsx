import type { Instance } from "@/lib/api";

const COLS = 4, CELL_X = 160, CELL_Y = 132, WIDTH = 680;

/** Plano fiel a los datos: la distancia entre puertas es la de esta cuadrícula (Manhattan). */
export default function TerminalMap({ instance, assignment, running }: {
  instance: Pick<Instance, "n" | "flows">; assignment: number[] | null; running: boolean;
}) {
  const { n, flows } = instance;
  const rows = Math.ceil(n / COLS);
  const left = (WIDTH - Math.min(n, COLS) * CELL_X) / 2 + CELL_X / 2;
  const gate = (i: number) => ({ x: left + (i % COLS) * CELL_X, y: 74 + Math.floor(i / COLS) * CELL_Y });
  const apron = rows * CELL_Y + 52;
  const waiting = (i: number) => ({ x: WIDTH / 2 + (i - (n - 1) / 2) * Math.min(62, WIDTH / n), y: apron });
  const maxFlow = Math.max(...flows.flat(), 1);
  const ids = Array.from({ length: n }, (_, i) => i);

  return (
    <svg className="map" viewBox={`0 0 ${WIDTH} ${apron + 44}`} role="img" data-running={running}
      aria-label={assignment
        ? `Plano: ${assignment.map((g, f) => `vuelo ${f + 1} en puerta ${g + 1}`).join(", ")}`
        : `Plano con ${n} vuelos en espera y ${n} puertas libres`}>
      {ids.map((i) => {
        const { x, y } = gate(i);
        return (
          <g key={i} transform={`translate(${x} ${y})`}>
            <rect className="gate" x={-44} y={-44} width={88} height={88} rx={10} />
            <text className="gate-name" x={-34} y={-24}>P{i + 1}</text>
          </g>
        );
      })}
      <g className="flows" data-show={!!assignment}>
        {assignment && ids.flatMap((a) => ids.slice(a + 1).filter((b) => flows[a][b] > 0).map((b) => {
          const p = gate(assignment[a]), q = gate(assignment[b]);
          const dx = q.x - p.x, dy = q.y - p.y, bend = 0.16;
          return (
            <path key={`${a}-${b}`} strokeWidth={1 + (flows[a][b] / maxFlow) * 7}
              d={`M${p.x} ${p.y} Q${(p.x + q.x) / 2 + dy * bend} ${(p.y + q.y) / 2 - Math.abs(dx) * bend} ${q.x} ${q.y}`}>
              <title>{`V${a + 1} y V${b + 1}: flujo ${flows[a][b]}`}</title>
            </path>
          );
        }))}
      </g>
      <line className="apron" x1={20} x2={WIDTH - 20} y1={apron - 34} y2={apron - 34} />
      {ids.map((i) => {
        const { x, y } = assignment ? gate(assignment[i]) : waiting(i);
        return (
          <g key={i} className="flight" style={{ transform: `translate(${x}px, ${y}px)`, transitionDelay: `${i * 45}ms` }}>
            <g className="flight-body" style={{ animationDelay: `${i * 90}ms` }}>
              <circle r={21} />
              <text textAnchor="middle" y={5}>V{i + 1}</text>
            </g>
          </g>
        );
      })}
    </svg>
  );
}
