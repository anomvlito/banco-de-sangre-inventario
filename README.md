# Banco de sangre: servicio de inventario

Biblioteca en Python (`banco_sangre`) con un menú de consola. Controla el inventario, reserva unidades compatibles, descarta las vencidas, avisa a tiempo y dice a qué donantes convocar. Resuelve el problema 2 del desafío.

## Cómo ejecutar

Requiere Python 3.11 o superior. El programa no usa dependencias externas.

```
python3 main.py
```

El menú parte en vista de resumen; `d` alterna con el detalle. Recorrido corto: `5` procesa las solicitudes del paquete, `9` muestra las alertas, `11` los donantes por convocar y `13` el registro de cambios.

La fecha nunca se toma del reloj del computador: por defecto es el 16-12-2026 a las 15:00 y se cambia con `--ahora "2026-12-17 00:00"`.

Las pruebas necesitan `pytest`:

```
python3 -m pip install -r requirements-dev.txt
python3 -m pytest -q
```

## Dónde está cada regla

| Regla | Implementación | Pruebas principales |
|---|---|---|
| R1 vida útil | `Unidad.vence`, `Componente.vida_util` | `test_ca4_...`, `test_r1_...` |
| R2 estados y 24 horas | `TRANSICIONES`, `BancoDeSangre._actualizar` | `test_r2_...` |
| R3 compatibilidad | `GrupoSanguineo.puede_recibir_de` | `test_ca3_...`, `test_r3_...` |
| R4 preferencia | `GrupoSanguineo.nivel_preferencia`, `BancoDeSangre._candidatas` | `test_ca1_...`, `test_ca2_...`, `test_r4_...` |
| R5 vencidas | `Unidad.vencida_en`, `BancoDeSangre._actualizar` | `test_ca6_...`, `test_r5_...` |
| R6 repetidas y simultáneas | `BancoDeSangre.solicitar` | `test_ca5_...`, `test_r6_...` |
| R7 alertas | `BancoDeSangre.alertas` | `test_ca4_...`, `test_r7_...` |
| R8 donantes | `Donante.elegible_en`, `BancoDeSangre.donantes_elegibles` | `test_ca7_...`, `test_r8_...` |

Los siete criterios de aceptación son pruebas automáticas que leen sus datos de `ejemplos_aceptacion.json`. Los valores ajustables están en `banco_sangre/parametros.py`, y los umbrales se leen de `umbrales.json`.

## Modelo de estados

| Desde | Hacia | Cuándo |
|---|---|---|
| (ingreso) | disponible | Se registra una donación |
| disponible | reservada | Una solicitud la elige |
| disponible | descartada | Está vencida al evaluarla |
| reservada | transfundida | Se confirma su uso |
| reservada | descartada | Vence antes de usarse |
| reservada | disponible | Pasan 24 horas sin uso, o se reasigna (excepción explicada abajo) |

Antes de responder, toda operación que recibe la fecha y hora pone el inventario al día con `BancoDeSangre._actualizar`: libera las reservas de 24 horas y descarta las vencidas. Así, la respuesta no depende de qué se consultó antes.

Transfundida y descartada son estados finales. Cualquier otro cambio lanza `TransicionInvalida`. El estado es de solo lectura: cambia únicamente con los métodos de `Unidad`.

La baja manual de una unidad por un motivo distinto del vencimiento existe en el modelo (`Unidad.descartar`), pero no tiene opción en el menú.

## Decisiones

### Supuestos donde el enunciado o los datos no definen

| Tema | Decisión | Motivo |
|---|---|---|
| Unidad que vence hoy | No se usa; se descarta | Criterio conservador. Se cambia con `SE_USA_EL_DIA_QUE_VENCE` |
| 14 unidades reservadas sin fecha de reserva en `unidades.csv` | Se cuentan desde las 00:00 del 16-12 | No liberar de inmediato sangre que alguien puede estar esperando |
| No alcanza la cantidad pedida | Se reserva lo que hay y se informa cuánto falta | Rechazar todo deja al paciente sin unidades que sí existen. Se cambia con `RESERVA_PARCIAL` |
| Mismo `request_id` con otro contenido | Se rechaza con `SolicitudConflictiva` | No adivinar cuál de los dos pedidos es el correcto |
| Solicitudes de plaquetas o plasma | Se rechazan | Su compatibilidad está fuera de alcance |
| Grupo mal escrito, por ejemplo `0-` con cero | Se rechaza y se muestran los válidos | Un grupo sanguíneo no se corrige por suposición |

### Mínimo de datos personales

Pacientes y donantes existen solo como un código (`PAC-504`, `D-10`) y los datos que las reglas necesitan. No hay nombre, RUT, edad ni teléfono, y una solicitud con un identificador de paciente que no tenga la forma `PAC-<número>` se rechaza. Por eso el sistema entrega la lista de donantes por convocar, pero el contacto ocurre fuera de él.

### Reasignación de reservas: excepción acotada a R2

**Qué dice R2.** Una unidad pasa de disponible a reservada y de reservada a transfundida. Desde disponible o reservada puede pasar a descartada. Una reserva no usada en 24 horas vuelve a disponible. Cualquier otro cambio se rechaza.

**El problema.** R4 elige la mejor unidad en el momento de reservar: primero el mismo grupo, después un grupo compatible que no sea O-, y O- al final. Pero el inventario cambia después de reservar: llegan donaciones y se liberan reservas. Si para entonces existe una unidad que R4 habría preferido, la reserva original queda peor de lo necesario. Con R2 leída de forma literal, esa unidad queda bloqueada hasta que se transfunda o hasta que pasen 24 horas.

**Lo medimos con los datos del paquete.** Se procesaron las 40 solicitudes del 16-12 y se revisó el inventario a las 00:00 del 17-12, cuando se liberan las 14 reservas que ya venían en `unidades.csv`.

- Durante el 16-12 no hay ninguna reserva que mejorar: no entran unidades nuevas y R4 ya eligió la mejor disponible en cada caso.
- A las 00:00 del 17-12 aparecen 4 reservas mejorables:

| Solicitud | Receptor | Unidad reservada | Unidad preferida por R4 | Unidad que vuelve al stock |
|---|---|---|---|---|
| REQ-0025 | B- | U-1005 (O-) | U-1037 (B-) | O- |
| REQ-0029 | B- | U-1079 (O-) | U-1076 (B-) | O- |
| REQ-0010 | AB+ | U-1146 (A+) | U-1147 (AB+) | A+ |
| REQ-0011 | AB+ | U-1164 (A+) | U-1088 (AB+) | A+ |

A esa hora el stock de O- está en 0, con un mínimo de 10. Reasignar devuelve 2 unidades O-, el grupo más escaso y el único que sirve a cualquier receptor en una urgencia. Sin la excepción, esas unidades quedan bloqueadas hasta que se cumplan 24 horas (13:00 y 13:48 del 17-12).

**La excepción.** Una reserva puede volver a disponible antes de las 24 horas solo si se cumplen las cuatro condiciones:

1. En el mismo paso, la misma solicitud queda cubierta con otra unidad.
2. La unidad nueva es compatible con el receptor (R3) y no está vencida (R5).
3. La unidad nueva tiene un nivel de preferencia R4 estrictamente mejor. El desempate por vencimiento no basta: cambiar una unidad por otra del mismo nivel obliga a repetir la prueba cruzada para ganar unos días.
4. El cambio lo confirma una persona (el tecnólogo). El sistema solo lo sugiere.

**Por qué conserva la intención de R2.** R2 protege dos cosas: que el paciente tenga su unidad asegurada y que el estado no cambie de forma arbitraria. Con la excepción, el paciente nunca queda sin unidad: primero se reserva la nueva y después se libera la anterior, dentro del mismo bloqueo. El cambio queda además en el registro de cambios de estado, con su motivo. Cualquier otro intento de liberar una reserva antes de 24 horas sigue rechazado.

**Dónde está.**

- Sugerencias: `BancoDeSangre.alertas` (campo `reasignaciones`), menú opción 9.
- Reasignación: `BancoDeSangre.reasignar`, menú opción 10.
- Nivel de preferencia R4: `GrupoSanguineo.nivel_preferencia`.
- Pruebas: `test_r2_excepcion_sugiere_reasignar_con_datos_reales`, `test_r2_excepcion_reasignar_devuelve_o_neg_sin_dejar_al_paciente_sin_bolsa` y `test_r2_sin_mejora_de_nivel_la_reserva_no_se_libera`.

**Cómo verlo.**

```
python3 -B main.py --ahora "2026-12-17 00:00"
```

Luego elegir 5 (procesar las solicitudes), 9 (ver las 4 sugerencias) y 10 (reasignar U-1005 a U-1037).

### Reenvío de una solicitud cuya reserva ya no existe

R6 exige que un `request_id` repetido no reserve dos veces. Repetir la respuesta original tal cual tenía un error: si la reserva se liberó a las 24 horas o la unidad se descartó, el reenvío informaba una unidad que ya no estaba apartada para ese paciente.

Un reenvío nunca crea una reserva nueva, pero informa el estado actual:

| Situación al reenviar | Respuesta |
|---|---|
| Las unidades siguen reservadas o ya se transfundieron | La misma respuesta original |
| Algunas ya no están asignadas a la solicitud | `parcial`, con las vigentes y cuántas faltan |
| Ninguna sigue asignada | `expirada`, con las unidades que quedaron sin efecto |
| La solicitud fue rechazada | Sigue rechazada, aunque haya llegado stock |

Para volver a pedir sangre se envía un `request_id` nuevo. Está en `BancoDeSangre.solicitar` y `_resultado_vigente`.

## Pruebas de casos borde y simulación

`tests/test_casos_borde.py` prueba los límites exactos: las 64 combinaciones de compatibilidad (R3), la unidad que vence hoy y la que vence mañana (R5), 23:59 contra 24:00 horas de reserva (R2), 3 contra 4 días de alerta (R7), 89 contra 90 días sin donar (R8), pedir justo el stock y una unidad más, y el banco vacío.

`tests/test_simulacion.py` genera 500 escenarios de 30 pasos con azar de semilla fija, por lo que el resultado es reproducible. Cada paso solicita, reenvía, dona, transfunde, revisa alertas, reasigna o pide la recomendación semanal, y el reloj avanza. Las respuestas se comparan con un modelo del banco escrito aparte en la prueba. Se verifica que:

1. Las unidades elegidas son las que corresponden según R3, R4 y R5, calculadas por ese modelo con su propia tabla de compatibilidad.
2. Un reenvío no cambia el inventario e informa solo unidades asignadas a esa solicitud (R6).
3. Ninguna reserva dura 24 horas o más (R2).
4. Ninguna unidad se reserva ni se transfunde vencida (R5).
5. El registro de cambios reconstruye el estado de cada unidad, solo con transiciones permitidas (R2).
6. Las alertas (R7) y la recomendación semanal coinciden con las del modelo.

Para comprobar que la simulación detecta errores, se introdujeron ocho fallas a propósito, cada una en una copia del código:

| Falla introducida | Escenarios que fallan, de 500 |
|---|---|
| Ninguna (control) | 0 |
| Rh ignorado | 394 |
| Sin desempate por vencimiento | 352 |
| Uso de unidades el día que vencen | 396 |
| Reservas que nunca se liberan | 483 |
| Vencidas que no se descartan | 447 |
| Reenvío sin revisar vigencia | 352 |
| Recomendación sin poner al día el inventario | 89 |
| Plasma contado en la demanda | 294 |

## Lo que suma (sección «Suma si» del enunciado)

### Dos solicitudes simultáneas por la misma unidad

**Qué se implementó.** `BancoDeSangre` tiene un único `threading.RLock`. Toda operación que lee el inventario y después cambia el estado de una unidad ocurre completa dentro de ese bloqueo: `solicitar`, `transfundir`, `reasignar`, `registrar_donacion`, `alertas`, `recomendacion_semanal` y `liberar_reservas_expiradas`. Así, buscar candidatas, elegir y reservar es un solo paso que ningún otro hilo puede interrumpir.

**Por qué hace falta aunque Python tenga GIL.** El GIL impide que dos hilos ejecuten bytecode en paralelo, pero el intérprete alterna entre hilos cada pocos milisegundos. Reservar no es una sola instrucción: si el cambio de hilo ocurre entre «ver que la unidad está disponible» y «marcarla reservada», dos solicitudes ven la misma unidad libre. Sin el bloqueo, la segunda solicitud termina en un error de transición (R2) en vez de recibir una respuesta. Con el bloqueo, recibe «rechazada: sin unidades compatibles».

**Cómo se prueba.** Las pruebas lanzan hilos reales que parten al mismo tiempo con `threading.Barrier`:

- `test_r6_dos_solicitudes_simultaneas_no_comparten_unidad`: dos solicitudes distintas compiten por una sola unidad. Exactamente una queda reservada y la otra rechazada.
- `test_r6_mismo_request_id_simultaneo_reserva_una_vez`: cuatro hilos envían el mismo `request_id` a la vez. Se reserva una sola unidad.

**Alcance.** El CLI atiende a una persona y usa un solo hilo, así que en el uso normal nunca llegan dos solicitudes al mismo tiempo. La protección está en la biblioteca (`banco_sangre`), que es segura para hilos: si mañana se pone detrás de un servidor que atiende a varios hospitales a la vez (por ejemplo, `ThreadingHTTPServer` de la biblioteca estándar), no cambia nada del dominio. En un despliegue con varios procesos, el bloqueo se reemplazaría por una transacción en la base de datos, con la misma idea.

**Cuando dos solicitudes quieren la última unidad.** Gana la que entra primero al bloqueo. No hay otra regla de prioridad porque las solicitudes no traen ningún dato de urgencia, y decidir quién necesita más la sangre es una decisión clínica. R4 evita casi todos los conflictos: si llegan juntos un receptor O- y uno A+, y quedan una unidad O- y una A+, cada uno recibe la suya en cualquier orden. El conflicto real solo aparece cuando la misma unidad es la única opción para ambos, y en ese caso cambiar el orden no aumenta el número de pacientes atendidos.

### Registro de cada cambio de estado

Cada cambio guarda fecha y hora, unidad, estado anterior, estado nuevo, motivo y un número de secuencia que conserva el orden cuando dos cambios tienen la misma hora. También se registra el ingreso de una donación. Se consulta con `BancoDeSangre.registro_de_cambios` (menú opción 13).

El registro parte al cargar los datos: `unidades.csv` no trae las fechas de reserva, uso o descarte anteriores.

### Recomendación de cuántas unidades de cada grupo pedir esta semana

`pedir = mínimo + demanda de 7 días - unidades que siguen vigentes en 7 días`, sin bajar de cero. Está en `BancoDeSangre.recomendacion_semanal` (menú opción 12). Con los datos del paquete, después de procesar el 16-12:

| Grupo | Demanda 7 días | Vigentes | Mínimo | Pedir |
|---|---|---|---|---|
| O- | 70 | 0 | 10 | 80 |
| O+ | 77 | 18 | 25 | 84 |
| A+ | 168 | 5 | 20 | 183 |
| A- | 21 | 3 | 8 | 26 |
| B+ | 35 | 1 | 10 | 44 |
| B- | 21 | 0 | 4 | 25 |
| AB+ | 14 | 0 | 4 | 18 |
| AB- | 0 | 0 | 2 | 2 |

**Límite importante.** La demanda se proyecta desde un solo día, porque es lo único que hay, y ese día parece armado para probar (una solicitud cada 12 minutos). El cálculo sirve; las cantidades no deben usarse como pronóstico. Con historial real se entrega la demanda diaria como parámetro.

La demanda incluye solo glóbulos rojos y cuenta el grupo de las unidades reservadas, no el del receptor. Por eso O- aparece alto: 5 de sus unidades cubrieron a receptores B-.

## Qué quedó fuera

- **Lo que excluye el enunciado:** interfaz gráfica, compatibilidad de plaquetas y plasma, y autenticación. Los roles del menú son etiquetas, no permisos.
- **Persistencia:** cada ejecución parte de los archivos del paquete. Lo hecho en una sesión no se guarda al cerrar.
- **Prioridad clínica:** las solicitudes no traen urgencia. Con ese dato, se agregaría una cola de prioridad en la entrada.
- **Vínculo entre donación y donante:** registrar una donación no actualiza la fecha del donante, porque ni la historia de usuario ni `unidades.csv` los relacionan.

## Uso de IA y cómo se validó

Se usó un asistente de IA (Claude Code) para escribir el código, las pruebas y este documento, para analizar los datos y para discutir alternativas. Las decisiones de alcance y de negocio las tomó una persona, entre ellas la excepción a R2, el mínimo de datos personales y no usar dependencias. El programa no llama a ningún modelo de IA.

Cómo se validó:

1. Los resultados esperados de los siete criterios vienen de `ejemplos_aceptacion.json`, no de la IA.
2. La simulación calcula la respuesta correcta con una tabla propia, separada del código que prueba.
3. Se introdujeron fallas a propósito para confirmar que la simulación las detecta.
4. El menú se probó a mano. Así se encontró que aceptaba identificadores mal escritos, y se corrigió.

## Comparación: desarrollo supervisado y «semi supervisado»

La solución de este repositorio se construyó por partes, con una persona decidiendo en cada paso. Para compararla, se pidió a la misma IA construir todo de nuevo con un solo prompt y sin intervención. En `one-shot/` están el prompt (`GOAL.txt`), las dos skills que lo guían y cómo repetirlo (`COMO_USAR.md`). El código que generó no se incluye.

No partió de cero: las skills incluyen las decisiones ya tomadas aquí y un verificador con los resultados esperados. Por eso es «semi supervisado».

Se ejecutaron las mismas 12.000 operaciones al azar en ambas versiones. Las diferencias mostraron tres casos borde que nuestras pruebas no cubrían, ya corregidos:

| Caso borde | Prueba agregada |
|---|---|
| La recomendación semanal no liberaba antes las reservas de 24 horas | `test_suma_recomendacion_no_depende_de_haber_mirado_las_alertas` |
| Un pedido de plasma rechazado sumaba a la demanda de glóbulos rojos | `test_demanda_observada_ignora_componentes_fuera_de_alcance` |
| Un reenvío informaba como reservada una unidad ya vencida | `test_r6_reenvio_no_informa_una_unidad_que_ya_vencio` |

También se reforzó la simulación, que ahora compara con un modelo aparte. Tras corregir, ambas versiones dan los mismos resultados y solo difieren en el tipo de error de algunos rechazos.

## Pregunta de la defensa

> ¿Qué pasa con tu diseño si un hospital pide 30 unidades de O negativo de una vez y solo hay 12?

**Reserva las 12, informa que faltan 18 y avisa.** Para un receptor O-:

1. Solo O- es compatible (R3), así que no hay reemplazo posible dentro de las reglas.
2. Las 12 se reservan en un solo paso. Otra solicitud simultánea no puede llevarse una parte, y un reenvío no reserva de nuevo.
3. La respuesta es `parcial`, con las 12 unidades y `faltan 18`. Nunca aparenta estar completa.
4. Al consultar las alertas, O- aparece con 0 disponibles y mínimo 10, y la convocatoria lista a los 5 donantes O- elegibles: D-63, D-49, D-57, D-10 y D-58.

**El costo.** El banco queda sin O- para la próxima urgencia. El sistema no decide si conviene guardar algunas: es una decisión clínica y las solicitudes no traen urgencia. Las reservas sin usar vuelven al stock a las 24 horas, y con `RESERVA_PARCIAL = False` se rechaza el pedido completo.

**Lo que no resuelve.** Cinco donantes no cubren 18 unidades. El sistema muestra el déficit a tiempo; conseguir el resto exige pedir a otros bancos.

Si el receptor no es O-, el sistema usa primero su propio grupo y los demás compatibles, y deja O- para el final (R4).

La prueba es `test_reserva_parcial_informa_cuantas_faltan`.
