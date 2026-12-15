# Feature Specification: Subir matrices propias de flujos y distancias

**Feature Branch**: `006-custom-matrices`

**Created**: 2026-12-15

**Status**: Draft

**Input**: User description: "Que el usuario final pueda subir sus propias matrices de flujos (F) y distancias (D) y
ejecutar sobre ellas el método híbrido y los clásicos, con la misma validación, trazabilidad y comparación que las
instancias incluidas."

**Relación con 001**: la spec [001](../001-hybrid-qap-demo/spec.md) dejaba "subir instancias propias" fuera de alcance.
Esta spec lo incorpora sin cambiar el resto de 001.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ejecutar sobre matrices propias (Priority: P1)

El usuario `demo` elige "Propias", sube o pega la matriz de flujos entre vuelos y la de distancias entre puertas,
ejecuta el método híbrido y lo compara con un método clásico sobre la misma instancia.

**Why this priority**: permite probar el solver con datos distintos a qap10, por ejemplo las instancias oficiales de
la final, sin tocar el código ni desplegar.

**Independent Test**: subir las matrices N=3 de qap10 como propias y obtener costo 24, igual que la instancia incluida.

**Acceptance Scenarios**:

1. **Given** una sesión `demo` y dos archivos CSV válidos de N×N, **When** los sube y ejecuta el híbrido, **Then** ve
   la asignación, el costo, la diferencia con el óptimo exacto de esas matrices y el tiempo.
2. **Given** un resultado híbrido sobre matrices propias, **When** ejecuta la búsqueda local, **Then** ve ambos
   resultados lado a lado sobre las mismas matrices.
3. **Given** un trabajo sobre matrices propias, **When** recarga la página, **Then** recupera el trabajo y el plano con
   esas matrices.
4. **Given** cualquier resultado sobre matrices propias, **When** consulta su procedencia, **Then** ve el óptimo de
   referencia usado para la diferencia y si provino de simulador.

### User Story 2 - Rechazar matrices inválidas (Priority: P1)

El sistema rechaza antes de ejecutar cualquier matriz que no describa un problema válido e indica la causa.

**Why this priority**: sin validación, una matriz mal formada consume la cola o produce costos sin sentido.

**Independent Test**: enviar matrices no cuadradas, de distinto tamaño, asimétricas, con diagonal distinta de cero,
con negativos o fuera de tamaño; todas se rechazan sin crear trabajo.

**Acceptance Scenarios**:

1. **Given** un archivo con una celda no numérica, **When** ejecuta, **Then** se indica la fila y la columna y no se
   envía nada.
2. **Given** matrices válidas por separado pero de tamaños distintos, **When** ejecuta, **Then** se rechaza indicando
   ambos tamaños.
3. **Given** una solicitud a la API que esquiva la pantalla, **When** trae matrices inválidas, **Then** la API la
   rechaza con `422`.

### Edge Cases

- **Separadores:** se aceptan coma, punto y coma, tabulador o espacios; se ignoran líneas vacías.
- **Encabezados o texto:** una celda no numérica se rechaza indicando fila y columna.
- **Decimales:** se rechazan; las instancias del reto son enteras.
- **Matrices propias en hardware:** se rechazan; el hardware sigue limitado a la instancia N=3 incluida.
- **Matrices en una instancia incluida:** se rechazan para no mezclar datos.
- **Óptimo desconocido:** no ocurre; con N ≤ 10 el óptimo exacto se calcula por fuerza bruta (10! en ~3 s).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-031**: El usuario `demo` MUST poder elegir "Propias" y proporcionar F y D, subiendo un CSV o pegándolo.
- **FR-032**: F y D MUST ser cuadradas, del mismo tamaño N con 3 ≤ N ≤ 10, simétricas, con diagonal cero y enteros
  entre 0 y 1000.
- **FR-033**: La API MUST validar FR-032 en el servidor y responder `422` sin crear trabajo; la pantalla MUST
  indicar la causa del rechazo.
- **FR-034**: Con matrices propias, el usuario MUST poder ejecutar el híbrido y los dos métodos clásicos. El híbrido
  usa QAOA directo si N ≤ 4 (N² qubits) y QAOA-LNS de 9 qubits si N ≥ 5.
- **FR-035**: La diferencia con el óptimo MUST calcularse contra el óptimo exacto de esas matrices, y el resultado
  MUST mostrar ese óptimo de referencia.
- **FR-036**: El trabajo MUST guardar las matrices y devolverlas en su consulta, para recargar y para la procedencia
  (FR-014).
- **FR-037**: El cambio del contrato MUST ser compatible hacia atrás (principio II).
- **FR-038**: Las matrices propias MUST NOT enviarse a hardware real.

### Key Entities

- **Instancia propia**: F y D de N×N proporcionadas por el usuario, guardadas con la ejecución, con su óptimo exacto.

## Success Criteria *(mandatory)*

- **SC-013**: Las matrices N=3 de qap10 subidas como propias dan costo 24 y diferencia 0 %, igual que la incluida.
- **SC-014**: El 100 % de las matrices inválidas de FR-032 se rechaza sin crear trabajo.
- **SC-015**: Una ejecución sobre matrices propias de N=10 termina en el mismo orden de tiempo que qap10.
- **SC-016**: Los gates de CI siguen en verde y terminan en menos de 5 minutos (SC-009).

## Assumptions

- Los CSV no llevan encabezados; la fila i y la columna i son el vuelo i (en F) o la puerta i (en D).
- El tope de 10 mantiene la fuerza bruta en segundos y el cuerpo de la solicitud en pocos KiB.
- Las matrices propias no se guardan como instancias reutilizables: viven con cada ejecución.
- **Fuera de alcance:** N > 10, matrices asimétricas, decimales, instancias guardadas por usuario y hardware real.
