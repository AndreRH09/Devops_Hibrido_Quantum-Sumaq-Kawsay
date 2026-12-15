# Implementation Plan: Subir matrices propias de flujos y distancias

**Branch**: `006-custom-matrices` | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/006-custom-matrices/spec.md`

## Summary

`POST /jobs` acepta `instance: "custom"` con `flows` y `distances`. La API valida las matrices, las guarda con el
trabajo y el subproceso del solver construye el QAP con ellas; el óptimo de referencia se obtiene por fuerza bruta. La
vista `demo` agrega la opción "Propias" con un campo por matriz para pegar o subir un CSV.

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
| II. Contrato único | ✅ | Solo se agregan campos opcionales y un valor de enum en la solicitud; `oasdiff` en CI |
| III. Gates | ✅ | Pruebas nuevas de validación, ejecución y migración |
| IV. Cuota de QPU | ✅ | `custom` no admite `target=ibm` |
| V. Honestidad | ✅ | El resultado indica el óptimo de referencia usado |
| VI. Secretos | ✅ | Sin cambios |
| VII. Simplicidad | ✅ | Sin tablas ni servicios nuevos; las matrices viven en el trabajo |

## Design

| Pieza | Cambio |
|---|---|
| `api/main.py` | `JobRequest.instance` admite `custom`; `flows` y `distances` opcionales (N×N, 3–10, enteros 0–1000) con validación de forma, simetría y diagonal; `Result.optimum` |
| `api/store.py` | Columnas `flows` y `distances`; reconstrucción de `job` si su `CHECK` no admite `custom` |
| `api/worker.py` | Pasa las matrices al subproceso |
| `api/run_solver.py` | QAP desde las matrices y óptimo por `brute_force`; QAOA directo si N ≤ 4, QAOA-LNS si N ≥ 5 |
| `contracts/openapi.json`, `web/lib/api-types.ts` | Regenerados |
| `web/app/demo/Demo.tsx` | Opción "Propias", campos F y D con carga de CSV, plano con las matrices del usuario |
| `web/lib/api.ts` | Muestra la causa de un `422` de validación |

## Complexity Tracking

No aplica.
