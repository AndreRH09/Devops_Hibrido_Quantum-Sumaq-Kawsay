# Implementation Plan: Demo híbrida clásico-cuántica con panel DevOps

**Branch**: `001-hybrid-qap-demo` | **Date**: 2026-12-13 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/001-hybrid-qap-demo/spec.md`

## Summary

Se envuelve el solver existente en un microservicio con contrato OpenAPI, desplegado en un contenedor sobre EC2. Un
front en Vercel ofrece dos vistas: ejecutar y comparar en vivo, y observar el proceso DevOps. El simulador sostiene la
demo; IBM Quantum se usa para N=3 con cuota protegida.

## Technical Context

**Language/Version**: Python 3.13 (API), TypeScript con Node 24 (front)

**Primary Dependencies**: FastAPI, Qiskit 2.6.2, qiskit-ibm-runtime 0.52.1, NumPy 2.4.4, SciPy 1.18.1; Next.js 16

**Storage**: SQLite en un volumen de Docker

**Testing**: pytest; Playwright para el flujo principal; `oasdiff` para el contrato

**Target Platform**: Linux x86 en EC2 `t3.small` (`us-east-2`); Vercel

**Project Type**: aplicación web con API

**Performance Goals**: confirmar el 95 % de solicitudes en < 2 s; N=3 en segundos; qap10 con 1 000 iteraciones medido en 19 s locales

**Constraints**: 2 GiB de RAM; CI < 5 min; 30/120/300 s de QPU; sin dominio propio; congelamiento el 2026-12-16

**Scale/Scope**: hasta 5 personas, 1 cálculo local y 1 de hardware a la vez, 2 vistas más el login

No quedan puntos NEEDS CLARIFICATION. Las decisiones están en [research.md](research.md).

## Constitution Check

| Principio | Antes | Después del diseño | Cómo se cumple |
|---|---|---|---|
| I. Núcleo intacto | ✅ | ✅ | Subproceso que usa `src/qap/` sin editarlo |
| II. Contrato único | ✅ | ✅ | `contracts/openapi.json` exportado y comparado en CI |
| III. Gates | ✅ | ✅ | Pruebas estadísticas, de recursos y de contrato; IBM no bloquea |
| IV. Cuota de QPU | ✅ | ✅ | Autorización temporal y reserva transaccional; sin dato de consumo se rechaza |
| V. Honestidad | ✅ | ✅ | Origen y procedencia en cada resultado; comparación con el azar |
| VI. Secretos | ✅ | ✅ | Parameter Store, variables de Vercel y OIDC |
| VII. Simplicidad | ✅ | ✅ | Un contenedor de aplicación, SQLite y sin broker |

Sin violaciones.

## Architecture

```mermaid
flowchart LR
  U[Navegador] --> V[Next.js en Vercel: sesión y rol]
  V -->|HTTPS + secreto| C
  subgraph EC2
    C[Caddy] --> A[FastAPI]
    A --> D[(SQLite)]
    A --> W[Cola local]
    W -->|subproceso| Q[src/qap]
    A --> H[Hilo de hardware]
  end
  H --> I[IBM Quantum]
  H -->|más de 120 s| N[SNS]
  V -->|lectura de gates| G[GitHub]
  G -->|GHCR, OIDC y SSM| EC2
```

## Project Structure

### Documentation (this feature)

```text
specs/001-hybrid-qap-demo/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/openapi.yaml
├── checklists/requirements.md
└── tasks.md                  # lo crea /speckit-tasks
```

### Source Code (repository root)

```text
src/qap/                      # existente, sin cambios
data/  results/  scripts/     # existentes, sin cambios
api/
├── main.py                   # rutas, límites y autorización
├── store.py                  # SQLite: trabajos, cuota, alertas y autorizaciones
├── worker.py                 # cola local y subproceso
├── run_solver.py             # entrada del subproceso
└── hardware.py               # transpilación, IBM y admisión
contracts/openapi.json        # exportado por la API
tests/                        # pytest: clásico, cuántico, cuota, API y contrato
web/                          # Next.js: login, demo, devops y proxy
deploy/
├── stack.yaml                # CloudFormation
├── compose.yaml
├── Caddyfile
└── deploy.sh                 # desplegar, verificar y revertir
.github/workflows/
├── ci.yml
├── deploy.yml
└── nightly.yml
Dockerfile
requirements-api.txt          # versiones fijas
```

**Structure Decision**: `api/` y `web/` son carpetas nuevas junto al núcleo existente. `requirements.txt` se conserva
para reproducir los experimentos originales.

## Delivery Order

| Día | Entrega | Historias |
|---|---|---|
| Lun 14 | API y pruebas, Docker, CI. En paralelo: pila AWS, certificado HTTPS y **primer job real de IBM** | US1, US3 |
| Mar 15 | Despliegue con reversión; login y vista demo | US1, US2 |
| Mié 16 | Panel DevOps, alerta, ensayo, capturas y congelamiento | US2, US3 |
| Jue 17 | Presentación | — |

**Orden de recorte**: correo SNS, nightly, prueba Playwright. La alerta en pantalla, los gates, la reversión y el
bloqueo de cuota se conservan.

## Risks

| Riesgo | Respuesta |
|---|---|
| La sesión de AWS (`qsk`) vence o la organización cambia sus políticas | Repetir `aws login`; mientras, todo corre en Docker local |
| `sslip.io` sin certificado | Probar el lunes; túnel o subdominio gratuito |
| Cola de IBM larga | Enviar el lunes y mostrar el resultado guardado |
| Hardware cerca del azar | Mostrarlo junto a la referencia de 1.2 % |
| Fallo de red en la presentación | Contenedor local y video de respaldo |

## Complexity Tracking

No aplica: no hay violaciones que justificar.
