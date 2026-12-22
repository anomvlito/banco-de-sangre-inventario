# One-shot del banco de sangre

Desde la raíz del repositorio, copiar el kit y los datos a una carpeta aparte. Así la IA no ve la solución existente.

```
cp -r one-shot ~/prueba-one-shot
cp -r datos ~/prueba-one-shot/datos
cd ~/prueba-one-shot
git init -q && git add -A && git -c user.name=base -c user.email=base@localhost commit -qm base
claude --permission-mode auto
```

Dentro de Claude Code, pegar el contenido completo de `GOAL.txt`. La IA crea `solucion/` y la revisa con la skill `verificar-entrega`.

Se necesita Python 3.11 o superior y `pytest`.
