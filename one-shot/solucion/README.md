# Banco de sangre: inventario, reservas y alertas

Librería y menú de consola en Python que registran donaciones, reservan glóbulos rojos compatibles, descartan lo vencido y avisan qué falta y a quién convocar. Los datos son 100 % ficticios. Las reglas de compatibilidad y vida útil son las del enunciado, no norma técnica.

## Cómo ejecutar

Se necesita Python 3.11 o superior. El programa no tiene dependencias externas. Desde esta carpeta:

```
python3 main.py
```

| Opción | Para qué sirve |
|---|---|
| `--ahora "2026-12-17 00:00"` | Fecha y hora con que se evalúan las reglas. Por defecto, `2026-12-16 15:00` |
| `--datos CARPETA` | Usar otra carpeta de datos con el mismo formato |
| `--detalle` | Partir mostrando todas las filas |
| `--solo-cargar` | Validar los archivos y terminar |

Recorrido sugerido: 5 (procesar solicitudes), 9 (alertas), 11 (convocar), 12 (recomendación) y 13 (registro). El inventario vive en memoria: al salir se pierden los cambios.

Pruebas, en un entorno virtual creado fuera de esta carpeta:

```
python3 -m venv ../entorno-pruebas
../entorno-pruebas/bin/pip install -r requirements-dev.txt
../entorno-pruebas/bin/python -B -m pytest -q
```

Uso como librería:

```python
from datetime import datetime
from banco_sangre.carga import cargar_banco

banco = cargar_banco()
resultados = banco.procesar_solicitudes()
alertas = banco.alertas(datetime(2026, 12, 16, 15, 0))
```

Con los datos entregados, a las 15:00 del 16-12-2026:

- Se cargan 200 unidades, 40 solicitudes y 80 donantes.
- De las 40 solicitudes, 5 son reenvíos. De las 35 distintas, 34 quedan reservadas con 57 unidades y 1 se rechaza: `REQ-0031`, un receptor O- cuando ya no quedan unidades O-.
- Se descartan 16 unidades que seguían marcadas como disponibles y estaban vencidas.
- Los 8 grupos quedan bajo su mínimo.

## Dónde está cada regla

| Regla | Código | Pruebas principales |
|---|---|---|
| R1 vida útil | `Unidad.vence`, `VIDA_UTIL_DIAS` | `test_ca4_vencimientos_y_alerta_plaquetas_1_dia`, `test_r1_vida_util` |
| R2 estados y 24 horas | `Unidad` (tabla `TRANSICIONES`), `BancoDeSangre.liberar_reservas_expiradas` | `test_r2_transiciones_invalidas_se_rechazan`, `test_r2_reserva_sin_usar_24h_vuelve_a_disponible` |
| R3 compatibilidad | `GrupoSanguineo.puede_recibir_de` | `test_ca3_a_neg_sin_compatibles_se_rechaza`, `test_r3_tabla_completa_de_compatibilidad` |
| R4 preferencia | `GrupoSanguineo.nivel_preferencia`, `BancoDeSangre.solicitar` | `test_ca1_receptor_o_pos_reserva_la_que_vence_antes`, `test_ca2_a_pos_prefiere_o_pos_y_deja_o_neg_al_final` |
| R5 vencidas | `Unidad.vencida_en`, `Unidad.reservar`, `Unidad.transfundir` | `test_ca6_unidad_vencida_se_rechaza_y_queda_descartada`, `test_r5_unidad_vencida_se_descarta_al_usarla` |
| R6 idempotencia y concurrencia | `BancoDeSangre.solicitar` con `threading.Lock` | `test_ca5_solicitud_repetida_una_sola_reserva`, `test_r6_dos_solicitudes_simultaneas_no_comparten_unidad`, `test_r6_mismo_request_id_simultaneo_reserva_una_vez` |
| R7 alertas | `BancoDeSangre.alertas` | `test_r7_limites_de_alerta_por_vencer`, `test_r7_alerta_stock_bajo_umbral` |
| R8 donantes | `Donante.elegible_en`, `BancoDeSangre.convocatoria` | `test_ca7_solo_d10_es_elegible`, `test_r8_diferido_no_es_elegible`, `test_r8_limite_de_90_dias` |

`banco.py` coordina las operaciones, `modelos/` contiene las reglas de cada concepto, `carga.py` valida los archivos, `cli.py` es el menú y `parametros.py` reúne las constantes.

## Modelo de estados

```
disponible ---> reservada ---> transfundida
   |    ^           |  |
   |    +-----------+  |
   |   24 horas o      |
   |   reasignación    |
   v                   v
        descartada
```

| Desde | Puede pasar a |
|---|---|
| disponible | reservada, descartada |
| reservada | transfundida, disponible, descartada |
| transfundida | ninguno |
| descartada | ninguno |

Todo otro cambio lanza `TransicionInvalida` y no altera la unidad. El estado es de solo lectura y cada cambio válido agrega un registro con hora, estado anterior, estado nuevo, motivo y secuencia.

No hay un proceso en segundo plano. Las operaciones que atienden solicitudes, transfunden, alertan, reasignan o recomiendan primero liberan las reservas expiradas y descartan lo vencido a la hora recibida. Las vistas de inventario no modifican estados.

## Decisiones

**Vencimiento y reservas**

- Una unidad no se usa el día en que vence. Se cambia con `SE_USA_EL_DIA_QUE_VENCE`.
- Las reservadas del archivo no traen hora de reserva: cuentan desde las 00:00 del 16-12-2026.
- La reserva sigue vigente a las 23:59 y expira a las 24:00 exactas.
- Si no alcanza la cantidad, se reserva lo que hay y el resultado es `parcial`, con `faltan`. Con `RESERVA_PARCIAL = False` se rechaza entera.

**Reenvíos**

- Un reenvío nunca reserva de nuevo. Informa lo que queda vigente: `reservada`, `parcial` o `expirada`. Una rechazada sigue rechazada.
- La hora no se compara. El mismo `request_id` con otro contenido lanza `SolicitudConflictiva`. En el lote del día, ese conflicto figura como rechazo y no detiene las demás solicitudes.
- Para volver a pedir después de una expiración o un rechazo se necesita un `request_id` nuevo.

**Reasignación, excepción acotada a R2**

- Una reserva se libera antes de 24 horas solo si la misma solicitud recibe en el mismo paso otra unidad vigente, compatible y de mejor nivel R4. Primero se reserva la nueva y luego se libera la anterior.
- El sistema sugiere y una persona confirma. Vencer antes no basta para reasignar.
- La unidad nueva inicia su propio plazo de 24 horas.
- Si varias reservas compiten por la misma unidad, las sugerencias siguen el orden del inventario.

**Alertas y stock**

- El stock cuenta solo glóbulos rojos disponibles y no vencidos.
- La alerta por vencer cubre unidades disponibles. R7 no precisa el estado. Efecto concreto: `U-1094`, reservada en el archivo, vence el 17-12 y no aparece en la alerta del 16-12.
- Plaquetas y plasma se cargan, vencen y alertan, pero una solicitud de ellos se rechaza con `componente fuera de alcance`.

**Datos**

- `paciente_id` y `request_id` tienen formato fijo y no se guardan nombres de pacientes.
- El grupo acepta espacios y minúsculas. `0-` con cero se rechaza y muestra los válidos.
- Una donación con extracción futura o ya vencida se rechaza.
- Un archivo con una fila mala no se carga: el error indica archivo y línea.
- Los códigos de establecimiento, región, comuna, servicio de salud e identificador se validan contra los datos y catálogos N231 entregados.

## Pruebas

La suite tiene 678 pruebas y todas pasan. Los casos CA1 a CA7 leen entradas y resultados desde `datos/ejemplos_aceptacion.json`.

- **Límites a ambos lados:** hoy y mañana, 23:59 y 24:00, 89 y 90 días, 3 y 4 días de alerta.
- **Concurrencia:** hilos reales que parten juntos con `threading.Barrier`.
- **Simulación:** `test_simulacion_las_reglas_se_cumplen_en_cualquier_orden` usa 500 semillas fijas con 40 pasos cada una. Un modelo escrito aparte en las pruebas, con su propia tabla de compatibilidad, calcula lo esperado y se compara tras cada paso.

Para comprobar que la simulación detecta errores, se introdujo cada falla por separado en una copia temporal:

| Falla introducida | Escenarios que fallan, de 500 |
|---|---|
| Ninguna (control) | 0 |
| Ignorar el Rh | 429 |
| Quitar el desempate por vencimiento | 366 |
| Usar unidades vencidas | 500 |
| No liberar reservas a las 24 horas | 356 |
| Responder un reenvío sin revisar la vigencia | 269 |

## Lo que suma

- **Registro de cada cambio de estado:** 73 cambios tras procesar el día, 57 reservas y 16 descartes. Prueba: `test_suma_registro_de_cada_cambio_de_estado`.
- **Dos solicitudes simultáneas por la misma unidad:** una reserva y la otra se rechaza.
- **Recomendación semanal:** `pedir = max(0, mínimo + demanda de 7 días - vigentes en 7 días)`. Prueba: `test_suma_recomendacion_semanal_cubre_demanda_y_minimo`.

| Grupo | O- | O+ | A- | A+ | B- | B+ | AB- | AB+ |
|---|---|---|---|---|---|---|---|---|
| Pedir | 80 | 84 | 26 | 183 | 25 | 44 | 2 | 18 |

La demanda se proyecta desde un solo día de prueba, así que no es un pronóstico. Se cuenta por el grupo de las unidades reservadas, y lo que faltó se suma al grupo del receptor. Si hay solicitudes de varios días se promedia por día con solicitudes. Con historia real, `demanda_diaria` permite entregar otra estimación.

## Qué quedó fuera

- Interfaz gráfica, autenticación y compatibilidad de plaquetas y plasma, excluidas por el enunciado.
- Persistencia: no hay base de datos. El candado protege hilos de un mismo proceso, no varios procesos o servidores.
- Dar de baja una unidad no vencida desde el menú. El modelo lo permite con `Unidad.descartar`.
- Reponer automáticamente lo que faltó en una reserva parcial.

## Uso de IA

Un asistente de IA (Claude Code) escribió el código, las pruebas y este documento a partir del enunciado, un contrato técnico y un verificador automático entregados de antemano. Las decisiones donde el enunciado calla venían en ese contrato, salvo detalles menores que resolvió la IA, como el plazo nuevo al reasignar o el trato de conflictos en el lote.

Cómo se validó:

- Con la suite de pruebas, las 5 fallas introducidas a propósito y el verificador sobre los datos reales.
- El verificador fijó un detalle: la primera versión sugería reasignaciones por orden de llegada de las solicitudes y no coincidía con lo esperado. Ni el enunciado ni el contrato definen ese orden, y se adoptó el del inventario.
- Ninguna persona revisó el código durante esta construcción. Esa revisión queda pendiente.

## Pregunta de la defensa

> ¿Qué pasa con tu diseño si un hospital pide 30 unidades de O negativo de una vez y solo hay 12?

Se reservan las 12 y la respuesta es `parcial`, con `faltan` igual a 18. El receptor O- solo puede recibir O-, así que no hay sustituto. Todo ocurre bajo el candado: otra solicitud simultánea no puede tomar las mismas unidades.

- **Después:** el stock disponible de O- queda en 0, aparece la alerta y se puede convocar a donantes O- elegibles. Las 18 faltantes entran en la demanda de la recomendación semanal.
- **Si no se usan:** a las 24 horas las 12 vuelven a disponible, y un reenvío responde `expirada` en vez de prometer unidades que ya no están reservadas.
- **Costo de esta decisión:** un solo pedido deja sin O- a la siguiente urgencia. El sistema no aplica un tope por solicitud ni prioridad clínica. `RESERVA_PARCIAL = False` evita la entrega parcial, pero deja al solicitante sin ninguna.
- **Siguiente mejora:** exigir la confirmación de una persona cuando un pedido deje a O- bajo su mínimo.
