# Feature Specification: Demo híbrida clásico-cuántica con panel DevOps

**Feature Branch**: `001-hybrid-qap-demo`

**Created**: 2026-12-13

**Status**: Draft

**Input**: User description: "Demo web del solver híbrido clásico-cuántico existente para asignar vuelos a puertas (QAP), con dos vistas según la cuenta: demo (ejecutar en vivo y comparar, con opción de hardware cuántico real) y devops (versión, gates, despliegues, salud, consumo de QPU y alertas). Límites de QPU: 30 s por ejecución, alerta al superar 120 s, bloqueo a 300 s. Presentación el 2026-12-17."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ejecutar el solver híbrido en vivo (Priority: P1)

El ingeniero del curso abre el enlace, entra con la cuenta `demo`, elige una instancia del problema
de asignar vuelos a puertas, ejecuta el método híbrido en simulador y ve el progreso hasta obtener
la asignación final. Compara ese resultado con un método clásico.

**Why this priority**: es la parte híbrida en acción. Sin ella no hay demostración.

**Independent Test**: entrar como `demo`, ejecutar N=3 y qap10, y comprobar que cada ejecución
termina con una asignación válida junto al resultado clásico.

**Acceptance Scenarios**:

1. **Given** una sesión `demo`, **When** elige N=3 y ejecuta el método híbrido, **Then** ve el estado
   de la ejecución y, al terminar, la asignación, el costo, la diferencia con el óptimo y el tiempo.
2. **Given** una ejecución de qap10 en curso, **When** recarga la página, **Then** la ejecución
   continúa y puede volver a ver su estado.
3. **Given** un resultado híbrido terminado, **When** abre la comparación, **Then** ve lado a lado el
   costo, la diferencia con el óptimo y el tiempo de al menos un método clásico en la misma instancia.
4. **Given** cualquier resultado, **When** lo consulta, **Then** ve si provino de un simulador o de
   hardware real, y sus datos de procedencia.

---

### User Story 2 - Ver el proceso DevOps aplicado (Priority: P2)

El ingeniero entra con la cuenta `devops` y ve qué versión está desplegada, si pasó los controles de
calidad, los últimos despliegues y la salud del servicio.

**Why this priority**: el proceso DevOps es el tema evaluado. Depende de que exista un servicio que
mostrar.

**Independent Test**: entrar como `devops` y comprobar que la versión, los controles y la salud
mostrados coinciden con los del sistema real.

**Acceptance Scenarios**:

1. **Given** una sesión `devops`, **When** abre el panel, **Then** ve la versión desplegada, su fecha
   y el resultado de cada control de calidad.
2. **Given** un cambio que no pasa un control, **When** consulta el panel, **Then** ve el control
   fallido y que la versión en producción no cambió.
3. **Given** un despliegue cuya verificación falla, **When** se revierte, **Then** el panel muestra la
   reversión y la versión anterior como activa.
4. **Given** una sesión `demo`, **When** intenta acceder al panel DevOps, **Then** el sistema lo
   rechaza aunque conozca la dirección.

---

### User Story 3 - Ejecutar en hardware cuántico real con cuota protegida (Priority: P3)

El administrador (cuenta `devops`) autoriza el uso de hardware cuántico real por un tiempo limitado y
puede revocarlo desde la interfaz. Mientras la autorización esté vigente, la cuenta `demo` puede
enviar la instancia N=3 a hardware. El último resultado real guardado se puede consultar siempre. El
sistema controla el consumo para no agotar la cuota gratuita.

**Why this priority**: aporta evidencia en hardware, pero depende de una cola externa impredecible.
La demostración debe funcionar sin ella.

**Independent Test**: autorizar el acceso, enviar una ejecución N=3 a hardware y verificar el consumo
registrado; comprobar el vencimiento, la revocación y, con consumos simulados, la alerta y el bloqueo.

**Acceptance Scenarios**:

1. **Given** autorización vigente y cuota disponible, **When** envía N=3 a hardware, **Then** ve que está en cola o en
   ejecución y, al terminar, el equipo usado y los segundos consumidos.
2. **Given** la cola sin avanzar, **When** abre la sección de hardware, **Then** ve el último
   resultado real guardado, con fecha e identificado como guardado.
3. **Given** un consumo acumulado que pasa de 115 s a 125 s, **When** se actualiza el consumo,
   **Then** se emite una sola alerta, visible en el panel DevOps.
4. **Given** 250 s consumidos y 30 s reservados, **When** solicita otra ejecución, **Then** se rechaza
   con el motivo y el simulador sigue disponible.
5. **Given** ninguna autorización vigente, **When** `demo` intenta usar el hardware, **Then** se
   rechaza, se indica que falta la autorización del administrador y el simulador sigue disponible.
6. **Given** una sesión `devops`, **When** autoriza el hardware por 30 minutos, **Then** ambas vistas
   muestran la hora de vencimiento y `demo` puede enviar N=3 hasta ese momento.
7. **Given** una autorización vigente, **When** el administrador la revoca, **Then** los envíos
   nuevos se rechazan de inmediato y se cancela el trabajo que siga en la cola del proveedor.

### Edge Cases

- **Parámetros fuera de rango:** se rechazan antes de ejecutar, indicando el límite.
- **Cola local llena:** se rechaza la solicitud e invita a reintentar; las ejecuciones activas siguen.
- **Servicio reiniciado durante una ejecución:** queda como fallida, nunca "en curso" indefinidamente.
- **Sin muestras válidas en hardware:** se informa "sin asignación válida"; no se inventa ni se repara.
- **Consumo de QPU no consultable:** se bloquean los envíos a hardware y se explica la causa.
- **Dos envíos simultáneos a hardware:** solo se acepta uno.
- **La autorización vence con un trabajo ya enviado:** el trabajo termina; no se aceptan otros.
- **Se revoca con un trabajo ya ejecutándose en la QPU:** el trabajo termina y registra su consumo.
- **Se autoriza de nuevo antes del vencimiento:** la autorización nueva reemplaza a la anterior.
- **Servicio reiniciado con una autorización vigente:** conserva su vencimiento original.
- **Información de despliegues no disponible:** el panel muestra el último dato con su hora.
- **Óptimo no alcanzado:** se muestra la diferencia real sin ocultarla.

## Requirements *(mandatory)*

### Functional Requirements

**Acceso**

- **FR-001**: El sistema MUST exigir inicio de sesión para ver cualquier vista o ejecutar cálculos.
- **FR-002**: El sistema MUST ofrecer dos roles, `demo` y `devops`, y mostrar a cada uno solo su vista.
- **FR-003**: El sistema MUST verificar el rol en cada solicitud, sin depender de lo que oculte la pantalla.
- **FR-004**: El sitio MUST pedir a los buscadores que no lo indexen.

**Ejecución y comparación**

- **FR-005**: El usuario `demo` MUST poder elegir entre las instancias N=3, N=4 y qap10.
- **FR-006**: El usuario `demo` MUST poder ejecutar el método híbrido y al menos un método clásico.
- **FR-007**: El sistema MUST ejecutar los cálculos en segundo plano e informar los estados en cola,
  en curso, terminado o fallido.
- **FR-008**: El sistema MUST mostrar el avance de las ejecuciones por iteraciones.
- **FR-009**: El sistema MUST mostrar por resultado la asignación, el costo, la diferencia porcentual
  con el óptimo conocido y la duración.
- **FR-010**: El sistema MUST presentar lado a lado los resultados híbrido y clásico de una instancia.
- **FR-011**: El sistema MUST validar que toda asignación mostrada asigne cada vuelo a una puerta distinta.
- **FR-012**: El sistema MUST rechazar parámetros fuera de los límites y solicitudes que excedan la cola.

**Trazabilidad**

- **FR-013**: Cada resultado MUST indicar si proviene de simulador o de hardware real.
- **FR-014**: Cada ejecución MUST guardar versión del sistema, versiones de dependencias, equipo o
  simulador usado, semilla, número de muestras y fecha.

**Hardware cuántico**

- **FR-015**: El usuario `demo` MUST poder enviar la instancia N=3 a hardware real; las demás solo
  se ejecutan en simulador.
- **FR-016**: Cada envío a hardware MUST limitarse a 30 segundos de uso de QPU.
- **FR-017**: El sistema MUST emitir una alerta por cada cruce de 120 segundos acumulados en la
  ventana de cuota vigente.
- **FR-018**: El sistema MUST rechazar un envío si lo consumido, más lo reservado, más 30 segundos,
  supera 300 segundos, o si no puede conocer el consumo.
- **FR-019**: El sistema MUST admitir una sola ejecución de hardware a la vez.
- **FR-020**: El sistema MUST conservar y mostrar el último resultado real con su fecha.
- **FR-027**: El acceso al hardware MUST estar deshabilitado por defecto y requerir una autorización
  vigente del administrador en cada envío, además de los límites de cuota.
- **FR-028**: Solo la cuenta `devops` MUST poder autorizar y revocar. Cada autorización MUST durar
  entre 5 y 120 minutos (30 por defecto) y vencer sin intervención.
- **FR-029**: La interfaz `devops` MUST tener un apartado para autorizar, ver el tiempo restante y
  revocar. La revocación MUST bloquear los envíos nuevos de inmediato y cancelar el trabajo en cola.
- **FR-030**: El sistema MUST guardar cuándo se otorgó, vence y se revocó cada autorización, y mostrar
  a `demo` si el hardware está autorizado y hasta cuándo.

**Panel DevOps**

- **FR-021**: El usuario `devops` MUST ver la versión desplegada y el historial reciente de
  despliegues y reversiones.
- **FR-022**: El usuario `devops` MUST ver el resultado de cada control de calidad de la última versión.
- **FR-023**: El usuario `devops` MUST ver la salud del servicio y su última comprobación.
- **FR-024**: El usuario `devops` MUST ver el consumo de QPU frente a 120, 300 y 600 segundos, y las alertas.

**Proceso de entrega**

- **FR-025**: Ningún cambio MUST llegar a producción sin pasar los controles de calidad, incluidos
  los de resultados y recursos cuánticos.
- **FR-026**: El sistema MUST verificar cada despliegue y restaurar la versión anterior si falla.

### Key Entities

- **Cuenta**: identidad compartida para la demo, con un rol.
- **Instancia**: problema de asignación, con tamaño, flujos, distancias y óptimo conocido.
- **Ejecución**: solicitud sobre una instancia, con método, parámetros, estado y avance.
- **Resultado**: asignación, costo, diferencia con el óptimo, duración y procedencia de una ejecución.
- **Consumo de QPU**: segundos consumidos y reservados en la ventana vigente.
- **Autorización de hardware**: permiso temporal con inicio, vencimiento y revocación.
- **Alerta**: cruce de un umbral, con valor y fecha.
- **Despliegue**: versión, fecha, controles de calidad y estado (activo, fallido o revertido).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Una persona que no conoce el sistema completa su primera ejecución N=3 en menos de 2
  minutos desde que inicia sesión.
- **SC-002**: El 95 % de las solicitudes de ejecución se confirma en menos de 2 segundos.
- **SC-003**: El 100 % de las asignaciones mostradas es válido.
- **SC-004**: El método híbrido encuentra el óptimo de N=3 (24), y con 3 000 iteraciones logra en
  qap10 una diferencia media con el óptimo de 5 % o menos en 10 semillas.
- **SC-005**: Repetir una ejecución simulada con la misma versión, parámetros y semilla produce el
  mismo costo y la misma asignación.
- **SC-006**: El 100 % de los resultados muestra su origen y tiene procedencia completa.
- **SC-007**: El 100 % de los accesos con un rol no autorizado se rechaza.
- **SC-008**: Ningún envío a hardware se acepta cuando excedería los 300 segundos.
- **SC-009**: Los controles de calidad de un cambio terminan en menos de 5 minutos.
- **SC-010**: Un despliegue defectuoso se revierte en menos de 5 minutos.
- **SC-011**: La demostración principal se completa con el hardware cuántico no disponible.
- **SC-012**: El 100 % de los envíos a hardware sin autorización vigente se rechaza.

## Assumptions

- **Usuarios:** el ingeniero del curso y el equipo. Se espera una persona a la vez, hasta cinco.
- **Cuentas:** son dos, fijas y compartidas. No hay registro, recuperación ni gestión de usuarios.
- **Nombres visibles:** `devops` es "Administrador DevOps" y `demo` es "Usuario final". No hay más cuentas.
- **Administrador:** es la cuenta `devops`. Quien tenga su contraseña puede autorizar y revocar.
- **Acceso:** el enlace se entrega directamente; no se necesita dominio propio.
- **Sin ventaja cuántica:** la demo muestra el proceso, no una aceleración frente a lo clásico.
- **Demo breve:** una ejecución corta de qap10 puede quedar lejos del óptimo; SC-004 aplica a 3 000
  iteraciones.
- **Cuota:** 600 segundos por ventana de 28 días. Ensayos y presentación la comparten.
- **Umbrales de 120 y 300 segundos:** son decisiones del proyecto, no valores de un estándar.
- **Dependencias externas:** cuenta de nube con créditos, plan gratuito de hardware cuántico y
  servicio de alojamiento web.
- **Fuera de alcance:** subir instancias propias (incorporado en [006](../006-custom-matrices/spec.md)), ejecutar N=4 o qap10 en hardware, mitigación de
  errores, aplicación móvil y alta disponibilidad.
- **Fecha límite:** presentación el 2026-12-17, con cambios congelados al final del 2026-12-16.
