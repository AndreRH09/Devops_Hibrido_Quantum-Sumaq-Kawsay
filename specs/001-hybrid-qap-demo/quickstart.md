# Quickstart: validación de la demo

Los comandos describen el resultado esperado **después** de implementar. Contrato:
[contracts/openapi.yaml](contracts/openapi.yaml). Datos: [data-model.md](data-model.md).

## Requisitos previos

- Docker Desktop encendido, Python 3.13 y Node 24.
- Para la nube: acceso administrador a AWS, proyecto en Vercel, API key y CRN de IBM Quantum.
- Los secretos se escriben en AWS Parameter Store (`/qsk/*`) y en Vercel. Nunca en el repositorio ni en un chat.

## 1. Pruebas locales

```bash
pip install -r requirements-api.txt
python -m pytest
```

**Esperado**: todo en verde en menos de 5 minutos, sin llamar a IBM.

## 2. Servicio local

```bash
docker build -t qsk-api .
docker run --rm -p 8000:8000 -e API_SECRET=local-dev qsk-api
curl localhost:8000/health
curl -X POST localhost:8000/jobs -H "Authorization: Bearer local-dev" -H "X-Role: demo" \
  -H "Content-Type: application/json" -d '{"instance":"n3","method":"hybrid"}'
```

**Esperado**: `/health` responde `ok`; el trabajo devuelve `202` y termina con costo 24.

## 3. Escenarios de aceptación

| # | Acción | Esperado | Cubre |
|---|---|---|---|
| 1 | Ejecutar qap10 con 1 000 iteraciones y recargar | El progreso continúa; asignación válida | US1 |
| 2 | Comparar con búsqueda local | Costo, gap y tiempo lado a lado | US1 |
| 3 | Enviar 5 000 iteraciones | `422`, sin crear trabajo | FR-012 |
| 4 | Pedir `/ops/status` con rol `demo` | `403` | FR-003 |
| 5 | Pedir `/jobs` sin secreto | `401` | FR-001 |
| 6 | Simular consumo de 115 a 125 s, dos consultas | Una sola alerta, rotulada como prueba | FR-017 |
| 7 | Simular 250 s consumidos y 30 reservados | `409` | FR-018 |
| 8 | Simular fallo al consultar consumo | `503`; el simulador funciona | FR-018 |
| 9 | Reiniciar durante un cálculo local | El trabajo queda `failed` | Caso límite |
| 10 | Enviar a `ibm` sin autorización, y con una vencida | `403`; el simulador funciona | FR-027 |
| 11 | Autorizar o revocar con rol `demo` | `403` | FR-028 |
| 12 | Autorizar 30 min, revocar y enviar a `ibm` | Vencimiento visible; luego `403` | FR-029 |

## 4. Entrega

| Acción | Esperado | Captura para el informe |
|---|---|---|
| PR que empeora el circuito | Gate en rojo; no se puede integrar | Sí |
| Corregir el PR | Gates en verde | Sí |
| Integrar a `main` | Nuevo commit en `/health` y en el panel | Sí |
| Desplegar una imagen con `/health` roto | Vuelve la versión anterior; panel muestra `rolled_back` | Sí |

## 5. Hardware real

Autorizar desde la vista `devops` y enviar N=3 a `ibm` una sola vez. **Esperado**: backend, `ibm_job_id` y segundos de QPU visibles. Comparar el uso real
con los ~2.3 s estimados y la fracción factible con el 1.2 % del azar. Ocultar CRN y cuenta en la captura.
