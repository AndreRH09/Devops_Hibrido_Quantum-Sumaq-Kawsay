# Constitución de Quantum Sumaq Kawsay DevOps

## Core Principles

### I. El núcleo se envuelve, no se reescribe

- El código de `src/qap/` MUST reutilizarse sin cambiar su comportamiento numérico.
- La API, la ejecución en IBM Quantum y la interfaz MUST vivir en módulos nuevos que lo invoquen.
- Un cambio en `src/qap/` MUST justificarse en el PR y conservar los resultados de referencia de
  `results/*.json` dentro de las tolerancias de los gates.

**Razón:** el proyecto aplica DevOps a un programa existente. Si el núcleo cambia, los resultados
publicados dejan de servir como referencia.

### II. El contrato es la fuente única

- Toda función expuesta MUST estar descrita en un contrato OpenAPI versionado en el repositorio.
- CI MUST fallar si la API implementada difiere del contrato.
- Los cambios MUST ser compatibles hacia atrás, porque el front y la API se despliegan por separado.
- Toda entrada MUST tener límites declarados en el contrato y validados en el servidor.

**Razón:** el contrato permite desarrollar ambos lados en paralelo y detectar rupturas antes de
desplegar.

### III. Gates obligatorios, estadísticos para lo cuántico

- Ningún cambio llega a producción sin pasar todos los gates de CI.
- Las pruebas de resultados cuánticos MUST usar umbrales numéricos y semilla fija, nunca igualdad
  exacta de distribuciones.
- CI MUST verificar los recursos del circuito: qubits, profundidad y puertas de dos qubits.
- Las pruebas en hardware real MUST NOT bloquear la integración de cambios.
- Bajar un umbral MUST justificarse por escrito en el PR.

**Razón:** los resultados cuánticos son probabilísticos y la cola del hardware es impredecible.

### IV. La cuota de QPU se protege en el servidor

- Cada job en hardware MUST declarar un máximo de 30 segundos de QPU.
- El sistema MUST alertar cuando el consumo acumulado supere 120 segundos en la ventana vigente.
- Un envío MUST rechazarse si lo consumido, más lo reservado por jobs en curso, más 30 segundos,
  supera 300 segundos.
- Si no se puede conocer el consumo, el envío a hardware MUST rechazarse.
- El simulador MUST seguir disponible cuando el hardware esté bloqueado.

**Razón:** la cuota gratuita es de 600 segundos cada 28 días. Ensayos y presentación la comparten.

### V. Honestidad y trazabilidad

- Cada resultado MUST indicar si proviene de un simulador o de hardware real.
- Cada ejecución MUST registrar commit, versiones de dependencias, backend, semilla, shots y fecha.
- Un resultado guardado MUST mostrarse como tal, con su fecha, y nunca como ejecución en vivo.
- El proyecto MUST NOT afirmar ventaja cuántica y MUST mostrar al menos un control clásico.

**Razón:** los subproblemas actuales son triviales para un método clásico. El aporte es el proceso
DevOps, no la aceleración.

### VI. Los secretos quedan fuera del repositorio

- Credenciales y contraseñas MUST NOT aparecer en el repositorio, las imágenes, los logs ni el
  código enviado al navegador.
- CI MUST autenticarse en la nube con credenciales temporales.
- Los permisos por rol MUST verificarse en el servidor.

**Razón:** el repositorio y el enlace de la demo se comparten. Una clave filtrada consume cuota y
créditos reales.

### VII. Simplicidad

- Se MUST elegir la solución más simple que cumpla la especificación.
- Cada servicio, base de datos o dependencia nueva MUST responder a un requisito vigente.
- Una función incompleta en la fecha de congelamiento MUST retirarse de la demo.

**Razón:** la presentación es el 2026-12-17. Un flujo pequeño que funciona vale más que uno amplio
e inestable.

## Restricciones técnicas

- **API:** Python y Qiskit, empaquetados en una imagen Docker con dependencias de versión fija.
- **Frontend:** Next.js en Vercel.
- **Cómputo:** Amazon EC2, dentro de los créditos disponibles de la cuenta.
- **Hardware cuántico:** IBM Quantum, plan Open.
- Los cálculos largos MUST ejecutarse como trabajos asíncronos con límite de cola.
- La nube MUST tener una alerta de presupuesto antes de crear recursos con costo.

## Flujo de desarrollo y gates

1. El ciclo sigue el QSDLC de Weder et al. (2022): requisitos, división cuántico-clásica,
   arquitectura, implementación, pruebas, despliegue, observabilidad y análisis.
2. Requisitos y diseño se elaboran con Spec Kit. La especificación describe qué y por qué; la
   tecnología se decide en el plan.
3. Cada requisito MUST tener una medida verificable y al menos una prueba o comprobación asociada.
4. Los cambios entran a `main` mediante PR con los gates en verde.
5. Cada despliegue MUST usar una imagen identificada por commit, verificarse con una prueba de humo
   y poder revertirse a la versión anterior.
6. Los cambios se congelan al final del 2026-12-16; después solo se admiten correcciones que
   impidan la demo.

## Governance

- Esta constitución prevalece sobre otras prácticas del proyecto.
- Una enmienda se propone en un PR que explica el motivo, el impacto y los ajustes necesarios.
- La versión sigue SemVer: MAJOR elimina o redefine principios, MINOR añade principios o amplía
  reglas, PATCH aclara la redacción.
- Cada plan y cada PR MUST comprobar el cumplimiento de los principios. Una excepción MUST
  documentarse con su razón y la alternativa más simple descartada.

**Version**: 1.0.0 | **Ratified**: 2026-12-13 | **Last Amended**: 2026-12-13
