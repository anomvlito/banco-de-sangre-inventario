# Problema 2 · Back-end e integraciones
## Banco de sangre: que no se venza ni falte

Construir el servicio que lleva el inventario de un banco de sangre: recibe donaciones, reserva la unidad correcta para cada solicitud, descarta lo vencido y avisa antes de que un grupo se acabe.

## El problema

Un banco de sangre ficticio controla su inventario en planillas. Algunas unidades se vencen sin usarse mientras otro grupo se acaba, y a veces se reserva sangre O negativo para quien podía recibir otro grupo. Las alertas llegan tarde y no se sabe a quién convocar a donar.

## Quién lo usa

- **Tecnólogo médico del banco de sangre:** registra donaciones y reserva unidades.
- **Médico solicitante (pabellón, urgencia):** pide sangre para un paciente.
- **Coordinadora de donantes:** convoca a donar cuando falta un grupo.

## Historias de usuario

1. Como tecnólogo, quiero registrar una donación con su grupo, componente y fecha de extracción, y que el sistema calcule su vencimiento.
2. Como médico, quiero solicitar glóbulos rojos para un paciente y que el sistema reserve la unidad adecuada.
3. Como tecnólogo, quiero que las unidades vencidas se descarten solas y que no se puedan usar.
4. Como tecnólogo, quiero alertas de unidades por vencer y de grupos con poco stock.
5. Como coordinadora, quiero la lista de donantes elegibles del grupo que falta, ordenada por a quién convocar primero.

## Reglas de negocio

| # | Regla |
|---|---|
| R1 | Vida útil desde la extracción (valores de ejemplo de este enunciado, no son norma técnica): glóbulos rojos 42 días, plaquetas 5 días y plasma 365 días. |
| R2 | Estados de una unidad: disponible → reservada → transfundida. Desde disponible o reservada se puede pasar a descartada (vencida o dada de baja). Una reserva no usada en 24 horas vuelve a disponible. Cualquier otro cambio se rechaza. |
| R3 | Compatibilidad de glóbulos rojos (reglas simplificadas del enunciado): el receptor O recibe O; A recibe A u O; B recibe B u O; AB recibe cualquiera. Un receptor Rh negativo solo recibe Rh negativo; uno Rh positivo recibe ambos. |
| R4 | Al reservar, el orden de preferencia es: grupo idéntico al del receptor, luego compatibles que no sean O negativo y al final O negativo. A igual criterio, se usa primero la unidad que vence antes. |
| R5 | Una unidad vencida nunca se reserva ni se transfunde: se descarta al evaluarla. |
| R6 | Una misma solicitud (request_id) repetida no reserva dos veces, y dos solicitudes simultáneas no pueden reservar la misma unidad. |
| R7 | Alertas: unidades que vencen en 3 días o menos (1 día o menos para plaquetas) y grupos de glóbulos rojos con stock disponible bajo su umbral (por ejemplo O negativo 10, O positivo 25, A positivo 20). |
| R8 | Un donante es elegible si su última donación fue hace 90 días o más y no está marcado como diferido. Para convocar, se listan los elegibles del grupo en alerta, primero quien lleva más tiempo sin donar. |

## Criterios de aceptación

| # | Dado / cuando / entonces |
|---|---|
| CA1 | Dados, el 16-12, O+ U-101 (vence 20-12) y U-102 (vence 18-12), cuando un receptor O+ pide glóbulos rojos, entonces se reserva U-102. |
| CA2 | Dados un receptor A+ y solo existen A- U-301 (vence 25-12), O+ U-302 (vence 20-12) y O- U-303, cuando pide, entonces se reserva U-302 y queda U-303 para el final. |
| CA3 | Dado un receptor A-, cuando solo hay O+ y A+ disponibles, entonces la solicitud se rechaza por falta de unidades compatibles. |
| CA4 | Dados glóbulos rojos extraídos el 05-11, cuando se registra la donación, entonces vencen el 17-12; y plaquetas extraídas el 12-12 vencen también el 17-12 y a la fecha de referencia generan la alerta de «vence en 1 día». |
| CA5 | Dada la misma solicitud enviada dos veces, cuando se procesa, entonces existe una sola reserva. |
| CA6 | Dada una unidad vencida, cuando se intenta reservar, entonces se rechaza y la unidad queda descartada. |
| CA7 | Dados los donantes D-10 (última donación 10-09) y D-11 (última donación 01-10), cuando se convoca por un grupo en alerta, entonces solo D-10 es elegible. |

## Archivos que recibes

| Archivo | Contenido |
|---|---|
| unidades.csv | Unas 200 unidades ficticias: unidad_id, grupo (O+, O-, A+...), componente, fecha_extraccion, estado. |
| solicitudes.jsonl | Unas 40 solicitudes: request_id, hospital solicitante, paciente, receptor_grupo, componente, cantidad, fecha_hora. Incluye repetidas a propósito. |
| establecimientos.csv | El hospital ficticio que solicita sangre, con código DEIS inventado, región, comuna y servicio de salud. |
| donantes.csv | Unos 80 donantes ficticios: donante_id, grupo, fecha_ultima_donacion, diferido (si/no). |
| umbrales.json | Umbral de stock por grupo. |
| ejemplos_aceptacion.json | Los casos de los criterios de aceptación con su resultado esperado, para usar como pruebas. |
| CODIGOS_N231.md | Códigos de la Norma Técnica N°231 usados (tipo de identificador, región, comuna, servicio de salud) y copia de esas listas. La norma no regula la sangre: los códigos de grupo y componente son de este desafío. |
| LEEME.txt | Aviso de datos 100 % ficticios, diccionario de columnas y fecha de referencia 16-12-2026. Las reglas de compatibilidad y vida útil son ejemplos de este desafío. |

## Qué entregas

- API, librería o servicio (cualquier lenguaje).
- Pruebas de los criterios de aceptación.
- README con modelo de estados, decisiones y uso de IA.

## Suma si...

- Registro de cada cambio de estado.
- Prueba de dos solicitudes simultáneas por la misma unidad.
- Recomendación de cuántas unidades de cada grupo pedir esta semana.

## Fuera de alcance

- Interfaz gráfica (basta API, CLI o pruebas).
- Compatibilidad de plaquetas y plasma.
- Autenticación.

## Pregunta para la defensa en el Build Day

> ¿Qué pasa con tu diseño si un hospital pide 30 unidades de O negativo de una vez y solo hay 12?
