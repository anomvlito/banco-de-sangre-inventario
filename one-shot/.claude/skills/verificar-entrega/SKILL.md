---
name: verificar-entrega
description: Verifica de forma determinista que solucion/ cumple el contrato del banco de sangre - estructura, código sin comentarios, pruebas obligatorias, resultados con los datos reales, menú y README. Úsese después de cada pieza terminada y siempre antes de declarar completo el trabajo.
---

# Verificar la entrega

Desde la raíz del proyecto:

```
python3 -B .claude/skills/verificar-entrega/scripts/verificar.py solucion
```

- Termina con `VERIFICACION COMPLETA: N de N` y código 0 solo si todo pasa.
- Cada línea `FALLA` dice qué se esperaba y qué se obtuvo. Corregir `solucion/`, nunca el verificador, `datos/` ni el `README.md` de la raíz.
- Si un resultado esperado contradice el enunciado, no forzar el código: mostrar la contradicción y detenerse.
- No escribir los resultados esperados como constantes en el código. Deben salir de aplicar las reglas.
- Si falta `pytest`, crear un entorno virtual fuera de `solucion/` e instalarlo ahí.
- Mostrar la salida completa en la conversación: es la evidencia de que el objetivo se cumplió.
