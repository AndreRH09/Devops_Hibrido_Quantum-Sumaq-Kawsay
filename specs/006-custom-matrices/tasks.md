# Tasks: Subir matrices propias de flujos y distancias

**Input**: Design documents from `/specs/006-custom-matrices/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md)

**Tests**: incluidos (principio III).

## Format: `[ID] [P?] [Story] Description`

**Reglas**: no modificar `src/qap/`; contrato compatible hacia atrás; ningún secreto en el repositorio.

---

## Phase 1: User Story 2 - Rechazar matrices inválidas (P1)

- [x] T043 [P] [US2] En `tests/test_api.py`, `422` en `POST /custom-jobs` para: matriz nula, N < 3 o N > 10, no
  cuadrada, tamaños distintos, asimétrica, diagonal distinta de cero, valores fuera de 0–1000, `target` o `instance`;
  `401` sin secreto y `403` con `devops`
- [x] T044 [US2] En `api/main.py`, `CustomJobRequest` con límites declarados y validación de FR-032; sin `target`
  (FR-038)

## Phase 2: User Story 1 - Ejecutar sobre matrices propias (P1)

- [x] T045 [P] [US1] En `tests/test_api.py`, las matrices N=3 de qap10 en `/custom-jobs` terminan con costo 24,
  óptimo 24 y gap 0 (SC-013) y la consulta devuelve las matrices; `/jobs` y `/custom-jobs` no se cruzan (`404`); una
  base creada antes de 006 se migra sin perder trabajos
- [x] T046 [P] [US1] En `tests/test_solver.py`, `custom` con N=5 da asignaciones válidas y reproducibles con los tres
  métodos
- [x] T047 [US1] `api/store.py`: columnas `flows` y `distances` y reconstrucción de `job` en bases anteriores
- [x] T048 [US1] `POST /custom-jobs` y `GET /custom-jobs/{id}` en `api/main.py`; `api/worker.py` y
  `api/run_solver.py`: matrices al subproceso, óptimo por fuerza bruta y `Result.optimum`
- [x] T049 [US1] Regenerar `contracts/openapi.json` (`python -m api.main`) y `web/lib/api-types.ts` (`npm run types`)
- [x] T050 [US1] `web/app/demo/Demo.tsx`: opción "Propias", campos F y D (pegar o subir CSV), plano con esas
  matrices, recuperación al recargar y óptimo de referencia en la procedencia; `web/lib/routes.ts` abre
  `/custom-jobs` al rol `demo` y `web/lib/api.ts` muestra la causa del `422`
- [x] T051 [US1] Validar en la web desplegada: subir las matrices N=3 de qap10 y comparar híbrido y búsqueda local. 📸

## Dependencies

T043 → T044; T045–T046 → T047–T048 → T049 → T050 → T051.
