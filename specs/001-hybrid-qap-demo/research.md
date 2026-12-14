# Research: Demo híbrida clásico-cuántica con panel DevOps

**Fecha**: 2026-12-13 | **Spec**: [spec.md](spec.md)

Incluye la fase 2 de Weder (división cuántico-clásica). Las mediciones locales usaron Windows, Python 3.14,
Qiskit 2.6.2, NumPy 2.4.4 y SciPy 1.18.1; en EC2 los tiempos pueden ser mayores.

## 1. División cuántico-clásica (Weder, fase 2)

| Parte | Lado | Motivo |
|---|---|---|
| Elegir vecindario, aceptar, perturbar | Clásico | Control secuencial con estado |
| Construir QUBO e Ising | Clásico | Prepara el circuito de cada instancia |
| Resolver el subproblema de 3×3 | **Cuántico: QAOA, 9 qubits** | El circuito no crece con N |
| Ajustar β y γ | Clásico: COBYLA | Bucle variacional, solo al entrenar |
| Decodificar, validar y calcular costo | Clásico | Verificación barata |

**Decisión**: conservar la división existente. El subproblema tiene solo 6 soluciones: no hay ventaja cuántica.

**Alternativa descartada**: qap10 como un solo circuito. Necesita 100 qubits y no se puede simular.

## 2. Métodos por instancia

| Instancia | Híbrido | Medición | Clásico |
|---|---|---|---|
| N=3 | QAOA directo, p=2, parámetros guardados | 0.03 s; óptimo 24 | Búsqueda local, LNS exacto |
| N=4 | QAOA directo, p=2, parámetros guardados | 1.25 s; óptimo 32 | Búsqueda local, LNS exacto |
| qap10 | QAOA-LNS con parámetros transferidos | ver tabla siguiente | Búsqueda local, LNS exacto |

**Decisión**: usar los parámetros transferidos que ya están en `results/02_stage2_n10.json`, sin entrenar durante la
demo. Optimizar N=4 en vivo tardó 14.7 s y llegó a ~500 MiB de pico.

| Iteraciones en qap10 | Costos (semillas 0, 1, 2) | Tiempo por ejecución |
|---|---|---|
| 300 | 362, 364, 364 | 5.7 s |
| 600 | 362, 364, 360 | 11.5 s |
| **1 000** | 354, 354, **340** | 19.1 s |
| 3 000 | Media 345.6 en 10 semillas (referencia del repo) | ~60 s |

**Valor por defecto en la demo**: 1 000 iteraciones. La meta de 5 % (SC-004) se verifica con 3 000.

## 3. Progreso sin modificar el solver

**Decisión**: ejecutar cada cálculo local en un subproceso `python -u -m api.run_solver` y leer su salida.
`lns(log_every=...)` ya imprime `iter X/Y mejor=Z`.

**Razón**: no toca `src/qap/` (principio I), aísla fallos y memoria, y permite cancelar por tiempo.

**Alternativas**: agregar un callback a `lns()` modifica el núcleo; dividir la ejecución en tramos reinicia el
generador aleatorio y cambia los resultados. N=3 y N=4 no iteran, así que solo muestran su estado.

## 4. Cola y persistencia

**Decisión**: un proceso de API, un hilo que atiende una cola local (1 activa, 5 en espera) y SQLite en un volumen.
Los trabajos de IBM usan otro hilo de consulta para que su cola externa no bloquee el simulador.

**Al reiniciar**: los cálculos locales activos pasan a `failed`. Los de IBM se retoman con su `ibm_job_id`.

**Alternativas**: Redis con Celery o Supabase agregan servicios sin un requisito que los pida.

## 5. Contrato

**Decisión**: [contracts/openapi.yaml](contracts/openapi.yaml) fija el diseño. Al implementarlo, FastAPI exporta
`contracts/openapi.json` en la raíz, que pasa a ser la **fuente única**. CI falla si el exportado difiere del
versionado y usa `oasdiff` para detectar cambios incompatibles. De ese archivo salen los tipos del front.

**Alternativa**: generar el servidor desde el YAML, como Moguel et al. El solver ya existe y no aporta.

## 6. Gates cuánticos

**Problema**: el umbral previo de 28 % factible depende de la semilla. Con p=2, N=3:

| Semilla de optimización | Factible |
|---|---|
| 7 | 29.7 % |
| 8 | 22.7 % |
| 9 | 24.5 % |

Además, el optimizador puede variar entre plataformas. Un gate con 1.7 puntos de margen fallaría sin un defecto real.

**Decisión**:

| Gate en cada PR | Criterio |
|---|---|
| Muestreo | Con parámetros fijos, la fracción factible observada está a ≤ 4σ de la probabilidad exacta del circuito |
| Calidad | Con esos parámetros, factible ≥ 20 % (medido 23.7 %; azar 1.2 %) y se encuentra el costo 24 |
| QUBO/Ising | Energías coinciden con el costo en todas las permutaciones de N=3 |
| Recursos lógicos, p=2 | 9 qubits, profundidad ≤ 29, ≤ 72 puertas 2q |
| Recursos transpilados, p=1 | ≤ 150 puertas 2q en FakeFez con semilla fija (mediana medida 133) |

σ = √(p(1−p)/shots). Con 4 096 shots y p ≈ 0.237, 4σ ≈ 2.7 puntos.

**Nightly**: optimización real con semillas 7, 8 y 9, y qap10 con 3 000 iteraciones y 10 semillas (gap medio ≤ 5 %).

## 7. IBM Quantum

**Decisión**: `SamplerV2` en modo job, N=3, p=1, 1 024 shots, `max_execution_time=30`, transpilación de nivel 3 con
semilla fija. Parámetros entrenados en simulador: 16.6 % factible en el caso ideal.

**Consumo**: `service.usage()` entrega `usage_consumed_seconds`. Confirmado con la cuenta real el 2026-12-13: plan
Open, 10 s consumidos de 600, ventana móvil de 28 días. Equipos disponibles: `ibm_fez`, `ibm_kingston` e
`ibm_marrakesh`, de 156 qubits. Si falta ese dato o la consulta falla, se rechaza el envío.

**Admisión**: `consumido + reservado + 30 ≤ 300`, evaluado y reservado en una misma transacción.

**Autorización**: el envío exige además un permiso temporal otorgado por `devops`, guardado en SQLite y comprobado en la
misma transacción. Vence por la hora del servidor, sin tareas programadas. La API key nunca sale del servidor: lo que se
autoriza o revoca es el uso, no la clave. **Alternativa descartada**: crear y borrar API keys de IBM en cada permiso;
exigiría guardar una credencial con más privilegios.

**Qué medir**: la **fracción factible frente al azar (6/512 ≈ 1.2 %)**. "Encontró el óptimo" no prueba nada aquí: hay
512 cadenas posibles y 1 024 shots, así que el azar también lo encuentra al menos el 86 % de las veces. Con ~130
puertas 2q el resultado real puede acercarse al azar, y se mostrará igual.

## 8. Acceso

**Decisión**: dos cuentas con hash en variables de entorno de Vercel y cookie firmada, `HttpOnly`, `Secure` y
`SameSite=Lax`. El servidor de Next.js llama a la API con un secreto y el rol; la API valida ambos en cada solicitud.

**Alternativas**: Supabase Auth agrega un servicio para dos cuentas fijas. Llamar a EC2 desde el navegador expondría el secreto.

## 9. Infraestructura

**Decisión**: una plantilla CloudFormation (`deploy/stack.yaml`) crea la instancia `t3.small`, IP elástica, grupo de
seguridad, roles, OIDC, SNS y presupuesto. Es el *Topology Modeling* de Weder y permite borrar todo junto.

- Región `us-east-2`, la configurada localmente.
- Créditos de CPU en modo `standard`, para evitar cargos por exceso.
- Parámetros secretos bajo `/qsk/`: la cuenta ya tiene otros parámetros que no se deben tocar.
- HTTPS con Caddy y `<ip>.sslip.io`. **Riesgo**: ese dominio comparte límites de Let's Encrypt. Se prueba el lunes; si
  falla, la alternativa es un túnel de Cloudflare o un subdominio gratuito.

**Acceso resuelto (2026-12-13)**: `amplify-dev` no puede usar EC2, IAM ni Budgets, y sus permisos no se amplían. La
pila se crea con el perfil `qsk`, que usa credenciales temporales de `aws login`. La organización bloquea contraseñas
para usuarios IAM y los servicios probados en `us-east-1` y `sa-east-1`. En `us-east-2`, el simulador de IAM permite
los recursos previstos y el `--dry-run` de EC2 pasó.

## 10. Despliegue y panel DevOps

**Decisión**: el repositorio es público. CI publica la imagen en GHCR con el SHA; luego SSM ejecuta `deploy.sh`, que
levanta la versión, comprueba `/health` y un cálculo N=3, y restaura la anterior si algo falla. El script registra
cada despliegue o reversión en el volumen.

**Panel**: la API entrega versión, salud, despliegues, consumo y alertas. Next.js consulta los gates en GitHub desde el
servidor, con caché y hora del dato.

**Validado en Linux (2026-12-13)**, en un contenedor local con 2 CPU y 2 GiB. El pico fue de **400 MiB**, con N=4.

| Cálculo (semilla 7) | Costo | Tiempo |
|---|---|---|
| N=3 híbrido | 24 (óptimo) | 0.04 s |
| N=4 híbrido | 32 (óptimo) | 3.2 s |
| qap10 híbrido, 1 000 iteraciones | 364 (gap 7.1 %) | 21.9 s |
| qap10 híbrido, 3 000 iteraciones | 340 (óptimo) | 66.8 s |
| qap10 búsqueda local | 340 (óptimo) | 0.15 s |

Falta medir en la `t3.small`, que puede ser más lenta.
