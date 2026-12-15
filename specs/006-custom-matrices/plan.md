# Implementation Plan: Subir matrices propias de flujos y distancias

**Branch**: `006-custom-matrices` | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/006-custom-matrices/spec.md`

## Summary

Rutas nuevas `POST /custom-jobs` y `GET /custom-jobs/{id}` reciben y devuelven `flows` y `distances`. La API valida
las matrices, las guarda con el trabajo y el subproceso del solver construye el QAP con ellas; el óptimo de referencia
se obtiene por fuerza bruta. La vista `demo` agrega la opción "Propias" con un campo por matriz para pegar o subir un
CSV.

`/jobs` no cambia: su respuesta repite la solicitud con `additionalProperties: false`, así que agregarle campos o el
valor `custom` es una ruptura para `oasdiff` (6 errores en la primera versión de este PR).

## Technical Context

**Language/Version**: Python 3.13 (API), TypeScript con Node 24 (front); sin dependencias nuevas

**Storage**: SQLite; la tabla `job` gana `flows` y `distances` (JSON). Una base anterior se reconstruye al arrancar,
porque SQLite no permite cambiar el `CHECK` de `instance`

**Testing**: pytest (API, solver y migración); el resto de gates sin cambios

**Constraints**: cuerpo de la solicitud ≤ 2 KiB en el proxy (10×10 ×2 ocupa ~1.2 KiB); fuerza bruta ≤ ~3 s con N=10

## Constitution Check

| Principio | Cumple | Cómo |
|---|---|---|
| I. Núcleo intacto | ✅ | `src/qap/` sin cambios: se usan `QAP` y `brute_force` existentes |
| II. Contrato único | ✅ | Solo se agregan rutas, esquemas y `Result.optimum` (opcional); `/jobs` intacto; `oasdiff` en CI |
| III. Gates | ✅ | Pruebas nuevas de validación, ejecución y migración |
| IV. Cuota de QPU | ✅ | `/custom-jobs` no tiene `target`: siempre simulador |
| V. Honestidad | ✅ | El resultado indica el óptimo de referencia usado |
| VI. Secretos | ✅ | Sin cambios |
| VII. Simplicidad | ✅ | Sin tablas ni servicios nuevos; las matrices viven en el trabajo |

## Design

| Pieza | Cambio |
|---|---|
| `api/main.py` | `CustomJobRequest` (N×N, 3–10, enteros 0–1000, forma, simetría y diagonal), `CustomJob`, `POST /custom-jobs`, `GET /custom-jobs/{id}`; `GET /jobs/{id}` responde `404` a un trabajo propio; `Result.optimum` |
| `api/store.py` | Columnas `flows` y `distances`; reconstrucción de `job` si su `CHECK` no admite `custom` |
| `api/worker.py` | Pasa las matrices al subproceso |
| `api/run_solver.py` | QAP desde las matrices y óptimo por `brute_force`; QAOA directo si N ≤ 4, QAOA-LNS si N ≥ 5 |
| `contracts/openapi.json`, `web/lib/api-types.ts` | Regenerados |
| `web/app/demo/Demo.tsx` | Opción "Propias", campos F y D con carga de CSV, plano con las matrices del usuario |
| `web/lib/api.ts`, `web/lib/routes.ts` | Tipos de `/custom-jobs`, rutas permitidas al rol `demo` y causa de un `422` |

## Complexity Tracking

No aplica.
