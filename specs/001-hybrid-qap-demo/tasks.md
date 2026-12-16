# Tasks: Demo híbrida clásico-cuántica con panel DevOps

**Input**: Design documents from `/specs/001-hybrid-qap-demo/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/openapi.yaml](contracts/openapi.yaml)

**Tests**: incluidos. La constitución (principio III) y FR-025 exigen gates automáticos.

**Organization**: tareas agrupadas por historia. Cada historia se puede probar por separado.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: se puede hacer en paralelo (archivos distintos, sin dependencias pendientes).
- **[Story]**: historia a la que pertenece.
- **👤**: requiere una acción del usuario (consola, cuenta o aprobación).
- **📸**: genera una captura para el informe. Ocultar número de cuenta, CRN, IP y nombre completo.

**Reglas para todas las tareas**: no modificar `src/qap/`; AWS solo en `us-east-2` con `--profile qsk`; no tocar las
pilas ni los parámetros existentes de la cuenta; ningún secreto en el repositorio.

---

## Phase 1: Setup

**Purpose**: dependencias fijas e imagen reproducible.

- [x] T001 Crear la rama `001-hybrid-qap-demo` y eliminar el comentario temporal "Sync Impact Report" de `.specify/memory/constitution.md`
- [x] T002 [P] Crear `requirements-api.txt` con versiones fijas (qiskit 2.6.2, qiskit-ibm-runtime 0.52.1, numpy 2.4.4, scipy 1.18.1, fastapi, uvicorn, pytest, httpx) sin modificar `requirements.txt`
- [x] T003 [P] Crear `Dockerfile` (Python 3.13 slim, usuario sin privilegios, `ARG GIT_SHA` expuesto como `GIT_SHA`, uvicorn con un proceso) y `.dockerignore` que excluya `.env*`, `contexto/`, `doc/`, `web/` y `.git`
- [x] T004 Construir la imagen y medir en Linux la memoria pico con N=4 y qap10 (límite 2 GiB); anotar el resultado en la sección 10 de `specs/001-hybrid-qap-demo/research.md`. 👤 Docker Desktop encendido

---

## Phase 2: Foundational

**Purpose**: persistencia, ejecución y autorización que usan todas las historias.

- [x] T005 Implementar `api/store.py`: tablas `Job`, `Alert`, `UsageSnapshot` y `HardwareGrant` en SQLite según `data-model.md`; al iniciar, los jobs `simulator` en `queued` o `running` pasan a `failed`
- [x] T006 [P] Implementar `api/run_solver.py`: carga `data/*.csv`, ejecuta `hybrid`, `local_search` o `lns_exact` con `src/qap/` y los parámetros de `results/02_stage2_n10.json`, imprime el avance y termina con una línea JSON (`assignment`, `cost`, `gap_pct`, `seconds`, `feasible_fraction`, `random_feasible_fraction`); verifica que `assignment` sea una permutación o nulo
- [x] T007 Implementar `api/worker.py`: un hilo, 1 trabajo activo y 5 en espera, subproceso `python -u -m api.run_solver` con límite de tiempo, lectura de `iter X/Y mejor=Z` y guardado en `api/store.py`
- [x] T008 Implementar `api/main.py` con `GET /health` y la autorización común: `Authorization: Bearer` comparado con `API_SECRET` en tiempo constante (`401`) y `X-Role` en `demo` o `devops` (`403`); no arrancar si falta `API_SECRET`

**Checkpoint**: `/health` responde en el contenedor con el commit correcto.

---

## Phase 3: User Story 1 - Ejecutar el solver híbrido en vivo (Priority: P1) 🎯 MVP

**Goal**: entrar como `demo`, ejecutar una instancia, ver el avance y comparar con un método clásico.

**Independent Test**: en local, ejecutar N=3 y qap10 como `demo`; ambos terminan con una asignación válida junto al
resultado clásico.

### Tests for User Story 1

- [x] T009 [P] [US1] Crear `tests/test_quantum.py` con los gates de la sección 6 de `research.md`: muestreo a ≤ 4σ de la probabilidad exacta; factible ≥ 20 % y costo 24 en N=3; energías QUBO/Ising iguales al costo en todas las permutaciones; 9 qubits, profundidad ≤ 29 y ≤ 72 puertas 2q con p=2; ≤ 150 puertas 2q en FakeFez con p=1
- [x] T010 [P] [US1] Crear `tests/test_solver.py`: `local_search` y `lns_exact` dan asignaciones válidas y una ejecución repetida con la misma semilla produce el mismo costo y asignación (SC-005)
- [x] T011 [P] [US1] Crear `tests/test_api.py`: `401` sin secreto, `403` con rol incorrecto, `422` con `iterations` fuera de 1–3000, `shots` fuera de 128–4096 o `seed` fuera de 0–2147483647, `429` con la cola llena, `404` para un trabajo inexistente y N=3 completo hasta `done`

### Implementation for User Story 1

- [x] T012 [US1] Agregar a `api/main.py` `GET /instances`, `POST /jobs` (solo `simulator`; responder `403` a `ibm` hasta T034) y `GET /jobs/{id}` según `contracts/openapi.yaml`, con procedencia completa (FR-014)
- [x] T013 [US1] Exportar el contrato con `python -m api.main` a `contracts/openapi.json` y crear `tests/test_contract.py`, que falla si el archivo difiere de la API
- [x] T014 [P] [US1] Crear la aplicación Next.js 16 en `web/` con TypeScript, `robots` en `noindex` y tipos generados desde `contracts/openapi.json` en `web/lib/api-types.ts`
- [x] T015 [US1] Implementar sesión en `web/lib/session.ts` y `web/app/login/page.tsx`: cuentas `demo` y `devops` con hash `scrypt` en variables de entorno, cookie firmada `HttpOnly`, `Secure`, `SameSite=Lax`, y comparación en tiempo constante, todo con `node:crypto`
- [x] T016 [US1] Implementar el proxy en `web/app/api/[...path]/route.ts`: valida la sesión en cada solicitud, admite solo las rutas del contrato, agrega el secreto y el rol desde el servidor y nunca acepta `X-Role` del navegador
- [x] T017 [US1] Implementar `web/app/demo/page.tsx` con la skill `/design-with-taste`: elegir instancia, método e iteraciones; mostrar estado y avance; conservar el trabajo en la URL al recargar; mostrar asignación vuelo → puerta, costo, gap, tiempo, origen y procedencia
- [x] T018 [US1] Agregar a `web/app/demo/page.tsx` la comparación lado a lado del híbrido con un método clásico, con la nota de que no hay ventaja cuántica
- [x] T019 [US1] Validar en local los escenarios 1, 2, 3, 5 y 9 de `specs/001-hybrid-qap-demo/quickstart.md`. 📸

**Checkpoint**: la demo funciona completa en local. Sirve de respaldo si falla la nube.

---

## Phase 4: User Story 2 - Ver el proceso DevOps aplicado (Priority: P2)

**Goal**: cada cambio pasa por gates, se despliega, se verifica y se puede revertir; el panel lo muestra.

**Independent Test**: entrar como `devops` y comprobar que versión, gates, despliegues y salud coinciden con GitHub y
con `/health`; con `demo`, el panel se rechaza.

### Integración y despliegue

- [x] T020 [P] [US2] Crear `.github/workflows/ci.yml` para PR y `main`: pytest, contrato con `oasdiff`, build de `web/` y build de la imagen; objetivo < 5 min (SC-009)
- [x] T021 [P] [US2] Crear `deploy/stack.yaml` (CloudFormation): presupuesto creado antes que la instancia, EC2 `t3.small` con Amazon Linux 2023, IMDSv2 y créditos `standard`, IP elástica, grupo de seguridad con solo 80 y 443, perfil de instancia con SSM y lectura de `/qsk/*`, SNS y rol OIDC limitado a la rama `main` de este repositorio y a esta instancia
- [x] T022 [P] [US2] Crear `deploy/compose.yaml` y `deploy/Caddyfile`: API sin puerto público, volumen de datos y HTTPS en `<ip>.sslip.io`
- [x] T023 [US2] Crear `deploy/deploy.sh`: descarga la imagen por SHA, lee `/qsk/*`, levanta la versión, comprueba `/health` y un cálculo N=3, restaura la anterior si falla y registra `active`, `failed` o `rolled_back` en `deployments.jsonl`
- [x] T024 [US2] Validar `deploy/stack.yaml`, mostrar el change set y crear la pila `qsk` con `aws cloudformation deploy --profile qsk --region us-east-2`. 👤 Aprobar costo y recursos antes de crear. 📸
- [x] T025 [US2] Guardar `/qsk/api-secret` como `SecureString` en Parameter Store, generado sin mostrarlo, y verificar el certificado HTTPS de `sslip.io`; si falla, usar la alternativa de la sección 9 de `research.md`. 📸
- [x] T026 [US2] Crear `.github/workflows/deploy.yml`: tras CI verde en `main`, publica en GHCR la imagen por SHA, asume el rol por OIDC y ejecuta `deploy.sh` mediante SSM, esperando su resultado. 👤 Hacer público el paquete de GHCR una vez
- [x] T027 [US2] Conectar `web/` a Vercel con variables `API_URL`, `API_SECRET`, `SESSION_SECRET` y los dos hashes. 👤 Autorizar Vercel y definir contraseñas. 📸
- [x] T028 [US2] Exigir los checks de `ci.yml` para integrar en `main` (protección de rama en GitHub). 👤 Aprobar. 📸

### Panel

- [x] T029 [US2] Agregar `GET /ops/status` a `api/main.py` (solo `devops`) con versión, despliegues de `deployments.jsonl`, trabajos activos, QPU y alertas; regenerar `contracts/openapi.json` y cubrir `403` con rol `demo` en `tests/test_api.py`
- [x] T030 [US2] Implementar `web/app/devops/page.tsx` y `web/lib/github.ts` con `/design-with-taste`: versión activa, gates de la última ejecución con enlace y hora del dato, despliegues y reversiones, y salud; si GitHub no responde, mostrar el último dato con su hora
- [x] T031 [US2] Probar el pipeline: PR que empeora el circuito (gate rojo), corrección (verde), integración y despliegue, e imagen con `/health` roto (`rolled_back`), según la sección 4 de `quickstart.md`. 📸

**Checkpoint**: un cambio llega a producción solo con gates verdes y un despliegue roto se revierte.

---

## Phase 5: User Story 3 - Hardware cuántico real con cuota protegida (Priority: P3)

**Goal**: el administrador autoriza o revoca el hardware por tiempo limitado; `demo` envía N=3 a IBM Quantum sin superar
los límites y ve el último resultado real.

**Independent Test**: un envío real autorizado con consumo registrado; vencimiento, revocación, alerta y bloqueo
comprobados sin gastar QPU.

- [x] T032 [US3] Crear `tests/test_quota.py` sin llamar a IBM: 115 → 125 s genera una sola alerta; bajar a 120 o menos permite otra; 250 consumidos y 30 reservados da `409`; un job activo da `409`; fallo de consulta da `503`; dos solicitudes simultáneas aceptan solo una; sin autorización, vencida o revocada da `403`; `demo` no puede autorizar ni revocar (`403`); `minutes` fuera de 5–120 da `422`; revocar cancela un trabajo en cola y deja terminar uno en ejecución
- [x] T033 [US3] Implementar `api/hardware.py`: admisión en `BEGIN IMMEDIATE` (autorización vigente y `consumido + reservado + 30 <= 300`), cancelación del trabajo en cola al revocar, `SamplerV2` en modo job con N=3, p=1, 1024 shots y `max_execution_time=30`, transpilación nivel 3 con semilla fija, consulta de estado en otro hilo, reanudación por `ibm_job_id` y liberación de la reserva al cerrar
- [x] T034 [US3] Habilitar `target=ibm` en `POST /jobs` (exige `instance=n3`, `method=hybrid` y `shots=1024`), `GET /hardware/latest` y `GET`, `POST` y `DELETE /hardware/access` (los dos últimos solo `devops`) en `api/main.py`; regenerar `contracts/openapi.json`
- [x] T035 [US3] Guardar `/qsk/ibm-api-key` y `/qsk/ibm-crn` como `SecureString`, comprobar `service.usage()` sin gastar QPU y después enviar **un** job real. 👤 Crear la API key, guardarla y aprobar el envío. 📸
- [x] T036 [P] [US3] Agregar a `web/app/demo/page.tsx` la sección de hardware: si está autorizado y hasta cuándo, botón deshabilitado con el motivo cuando no lo está, estado en cola, equipo, segundos usados, último resultado rotulado como guardado con fecha, y fracción factible frente al 1.2 % del azar
- [x] T037 [P] [US3] Agregar a `web/app/devops/page.tsx` el apartado "Acceso a hardware" (elegir duración, autorizar, tiempo restante y revocar con confirmación), el consumo frente a 120, 300 y 600 s y las alertas, rotulando las de prueba
- [x] T038 [US3] ~~Enviar la alerta de 120 s a SNS desde `api/hardware.py`. 👤 Confirmar la suscripción de correo. *(Recortable)*~~ Recortada: la alerta queda en el panel DevOps y el tema SNS se quitó del stack.

**Checkpoint**: el hardware funciona con cuota protegida y la demo principal no depende de él.

---

## Phase 6: Polish & Cross-Cutting Concerns

- [ ] T039 [P] Crear `.github/workflows/nightly.yml`: optimización con semillas 7, 8 y 9, y qap10 con 3 000 iteraciones en 10 semillas con gap medio ≤ 5 % (SC-004). *(Recortable: ejecutarlo una vez en local y guardar la salida)*
- [ ] T040 [P] Actualizar `README.md` con arquitectura, uso local y enlace al contrato, sin IP, cuenta ni credenciales
- [ ] T041 Ejecutar todo `specs/001-hybrid-qap-demo/quickstart.md`, incluida la demo con IBM no disponible (SC-011), y revisar el consumo de créditos en AWS
- [ ] T042 Ensayar la presentación, grabar un video de respaldo y congelar los cambios el 2026-12-16. 👤

---

## Dependencies & Execution Order

```text
Setup (T001–T004) → Foundational (T005–T008) → US1 (T009–T019)
                                                 ├→ US2 (T020–T031)
                                                 └→ US3 (T032–T038)
US1 + US2 + US3 → Polish (T039–T042)
```

- **US1**: solo depende de la fase 2. Funciona en local, sin nube.
- **US2**: T021, T022 y T024 pueden empezar el primer día, sin esperar a US1. T026 depende de T020, T023 y T024.
- **US3**: T032–T034 dependen de T012. T035 necesita la pila (T024). T037 necesita el panel (T030).

### Calendario

| Día | Tareas |
|---|---|
| Dom 13 – Lun 14 | T001–T013, T020–T022, T024–T025; si la clave de IBM está lista, T032–T035 |
| Mar 15 | T014–T019, T023, T026–T028 |
| Mié 16 | T029–T031, T036–T037, T040–T042 y congelamiento |
| Jue 17 | Presentación |

**Orden de recorte**: T038, T039, T018 reducido a una tabla. No se recortan gates, reversión, bloqueo de cuota, autorización de hardware ni roles.

---

## Parallel Examples

```text
US1: T009, T010 y T011 (pruebas en archivos distintos)
US2: T020, T021 y T022 (CI, infraestructura y contenedores)
US3: T036 y T037 (vistas distintas)
```

---

## Implementation Strategy

1. **MVP**: fases 1 a 3. Deja una demo local completa.
2. **Entrega evaluada**: fase 4. Añade nube, gates, reversión y panel.
3. **Evidencia cuántica real**: fase 5. Conviene enviar el primer job pronto por la cola de IBM.
4. Detenerse en cada checkpoint, validar y tomar las capturas antes de seguir.
