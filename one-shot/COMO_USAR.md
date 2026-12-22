# One-shot del banco de sangre

`solucion/` es el resultado que generó la IA. Para repetir el ejercicio se borra de la copia.

```
cp -r /ruta/a/one-shot ~/prueba-one-shot
cd ~/prueba-one-shot
rm -r solucion
git init -q && git add -A && git -c user.name=base -c user.email=base@localhost commit -qm base
claude --permission-mode auto
```

Dentro de Claude Code, pegar el contenido completo de `GOAL.txt`. `/goal` sin argumentos muestra el avance y `/goal clear` lo cancela.

Sin abrir la interfaz: `claude -p "$(cat GOAL.txt)" --permission-mode auto`

Se necesita Python 3.11 o superior. Copiar la carpeta fuera del proyecto original es importante: ahí no se ven ni la solución existente ni sus instrucciones.
