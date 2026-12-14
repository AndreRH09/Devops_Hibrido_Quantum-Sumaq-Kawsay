# Data Model: Demo híbrida clásico-cuántica con panel DevOps

## Persistido en SQLite

### Job

Une la *Ejecución* y el *Resultado* de la spec: cada trabajo tiene como máximo un resultado.

| Campo | Tipo | Regla |
|---|---|---|
| `id` | UUID | Clave |
| `instance` | texto | `n3`, `n4`, `qap10` |
| `method` | texto | `hybrid`, `local_search`, `lns_exact` |
| `target` | texto | `simulator`, `ibm` |
| `iterations` | entero | 1–3000; solo se usa en métodos LNS |
| `shots` | entero | 128–4096 |
| `seed` | entero | 0–2147483647 |
| `status` | texto | Ver estados |
| `progress`, `best_cost` | número o nulo | Avance de 0 a 1 y mejor costo parcial |
| `result` | JSON o nulo | Solo en `done` |
| `error` | texto o nulo | Solo en `failed`; sin secretos |
| `provenance` | JSON | Commit, versiones, backend, semilla y shots |
| `ibm_job_id` | texto o nulo | Solo en `ibm` |
| `qpu_reserved_s` | número | 30 mientras un job de IBM está activo; 0 al cerrar |
| `qpu_used_s` | número o nulo | Uso informado por IBM |
| `created_at`, `started_at`, `finished_at` | fecha UTC | — |

**Reglas**

- `target=ibm` exige `instance=n3`, `method=hybrid` y `shots=1024`.
- Como máximo hay un job `ibm` activo.
- `result.assignment` es una permutación o nulo. Es nulo cuando no hubo muestras factibles.
- `result` incluye `cost`, `gap_pct`, `seconds`, `feasible_fraction` y `random_feasible_fraction`.

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> running
  running --> done
  running --> failed
  queued --> failed
```

Al reiniciar el servicio, los jobs `simulator` en `queued` o `running` pasan a `failed`. Los `ibm` con `ibm_job_id` se
retoman; sin él, pasan a `failed` y liberan la reserva.

### Alert

| Campo | Regla |
|---|---|
| `id`, `created_at` | — |
| `threshold_s` | 120 |
| `value_s` | Consumo al cruzar el umbral |
| `source` | `live` o `test`; las de prueba se rotulan en pantalla |
| `cleared_at` | Se llena cuando el consumo baja a 120 o menos, y permite una alerta nueva |

### UsageSnapshot

Último consumo consultado: `consumed_s`, `limit_s`, `checked_at`, `ok`. Para admitir un envío se consulta de nuevo;
el dato guardado solo sirve para mostrar el panel.

### HardwareGrant

| Campo | Regla |
|---|---|
| `id`, `granted_at` | Fecha UTC |
| `expires_at` | `granted_at` + 5 a 120 minutos; 30 por defecto |
| `revoked_at` | Nulo, o la fecha en que se revocó o se reemplazó |

Vigente: `revoked_at` nulo y hora del servidor anterior a `expires_at`. No hay autorización por defecto. Autorizar de
nuevo cierra la anterior. Las filas no se borran: son el historial.

Al revocar, si el job de IBM sigue en la cola del proveedor, se cancela y pasa a `failed`. Si ya se ejecuta, termina.

**Admisión**, dentro de una transacción `BEGIN IMMEDIATE`:

```text
autorización vigente  Y  consulta correcta  Y  sin job ibm activo  Y  consumido + reservado + 30 <= 300
```

## Fuera de SQLite

| Entidad | Origen |
|---|---|
| Cuenta | Variables de entorno de Vercel: usuario, hash y rol |
| Instancia | `data/*.csv`; óptimos 24, 32 y 340 |
| Despliegue | `deployments.jsonl` en el volumen: commit, fecha y estado (`active`, `failed`, `rolled_back`) |
| Control de calidad | GitHub Actions, en lectura |
