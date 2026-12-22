import ast
import io
import re
import subprocess
import sys
import tokenize
from collections import Counter
from datetime import date, datetime
from pathlib import Path

sys.dont_write_bytecode = True
RAIZ = Path.cwd()
SOL = Path(sys.argv[1] if len(sys.argv) > 1 else "solucion").resolve()
NOMBRES = """
test_ca1_receptor_o_pos_reserva_la_que_vence_antes
test_ca2_a_pos_prefiere_o_pos_y_deja_o_neg_al_final
test_ca3_a_neg_sin_compatibles_se_rechaza
test_ca4_vencimientos_y_alerta_plaquetas_1_dia
test_ca5_solicitud_repetida_una_sola_reserva
test_ca6_unidad_vencida_se_rechaza_y_queda_descartada
test_ca7_solo_d10_es_elegible
test_r2_transiciones_invalidas_se_rechazan
test_r2_reserva_sin_usar_24h_vuelve_a_disponible
test_r2_excepcion_sugiere_reasignar_con_datos_reales
test_r2_sin_mejora_de_nivel_la_reserva_no_se_libera
test_r3_tabla_completa_de_compatibilidad
test_r6_dos_solicitudes_simultaneas_no_comparten_unidad
test_r6_mismo_request_id_simultaneo_reserva_una_vez
test_r6_reenvio_tras_24_horas_no_informa_una_reserva_que_ya_no_existe
test_r7_alerta_stock_bajo_umbral
test_r8_diferido_no_es_elegible
test_suma_registro_de_cada_cambio_de_estado
test_suma_recomendacion_semanal_cubre_demanda_y_minimo
test_simulacion_las_reglas_se_cumplen_en_cualquier_orden
""".split()
SECCIONES = ["Cómo ejecutar", "Dónde está cada regla", "Modelo de estados", "Decisiones", "Pruebas",
             "Lo que suma", "Qué quedó fuera", "Uso de IA", "Pregunta de la defensa"]
resultados = []


def revisar(nombre, obtenido, esperado=True):
    ok = obtenido == esperado
    resultados.append(ok)
    print(f"{'ok   ' if ok else 'FALLA'} {nombre}" + ("" if ok else f"\n      esperado: {esperado}\n      obtenido: {obtenido}"))


def grupo_de_revisiones(nombre, funcion):
    print(f"\n== {nombre}")
    try:
        funcion()
    except Exception as error:
        revisar(f"{nombre} sin errores", f"{type(error).__name__}: {error}")


def estructura():
    faltan = [r for r in ("main.py", "README.md", "pytest.ini", "requirements-dev.txt", ".gitignore",
                          "banco_sangre/banco.py", "banco_sangre/carga.py", "banco_sangre/cli.py",
                          "banco_sangre/excepciones.py", "banco_sangre/parametros.py",
                          "banco_sangre/modelos/__init__.py", "tests/conftest.py") if not (SOL / r).is_file()]
    revisar("archivos obligatorios presentes", faltan, [])
    leer = lambda base: {str(p.relative_to(base)): p.read_bytes() for p in base.rglob("*") if p.is_file()}
    revisar("datos copiados sin cambios", leer(RAIZ / "datos") == leer(SOL / "datos"))
    comentados, reloj, externos = [], [], set()
    for ruta in SOL.rglob("*.py"):
        fuente, corta = ruta.read_text(encoding="utf-8"), str(ruta.relative_to(SOL))
        arbol = ast.parse(fuente)
        comentario = any(t.type == tokenize.COMMENT for t in tokenize.generate_tokens(io.StringIO(fuente).readline))
        documentables = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        if comentario or any(ast.get_docstring(n) for n in ast.walk(arbol) if isinstance(n, documentables)):
            comentados.append(corta)
        if "tests" in ruta.relative_to(SOL).parts:
            continue
        if re.search(r"\.(now|today|utcnow)\(|time\.time\(", fuente):
            reloj.append(corta)
        for nodo in ast.walk(arbol):
            modulos = [a.name for a in nodo.names] if isinstance(nodo, ast.Import) else \
                [nodo.module or ""] if isinstance(nodo, ast.ImportFrom) and not nodo.level else []
            externos |= {m.split(".")[0] for m in modulos} - set(sys.stdlib_module_names) - {"banco_sangre"}
    revisar("código sin comentarios ni docstrings", comentados, [])
    revisar("la lógica no usa el reloj del sistema", reloj, [])
    revisar("sin dependencias externas", sorted(externos), [])


def pruebas():
    r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-rA", "--tb=line", "-p", "no:cacheprovider"],
                       cwd=SOL, capture_output=True, text=True)
    print("     ", (r.stdout.strip().splitlines() or [r.stderr.strip()])[-1])
    estados = Counter(re.findall(r"^(PASSED|FAILED|ERROR|SKIPPED|XFAIL)", r.stdout, re.M))
    revisar("pytest termina sin fallas ni pruebas omitidas", (r.returncode, set(estados)), (0, {"PASSED"}))
    pasan = Counter(re.findall(r"^PASSED \S*::(test_\w+)", r.stdout, re.M))
    revisar("pruebas obligatorias pasan", [n for n in NOMBRES if not pasan[n]], [])
    revisar("simulación con 500 escenarios o más", pasan[NOMBRES[-1]] >= 500)
    revisar("tabla R3 con las 64 combinaciones", pasan["test_r3_tabla_completa_de_compatibilidad"] >= 64)


def datos_reales():
    from banco_sangre.carga import cargar_banco
    tarde, medianoche = datetime(2026, 12, 16, 15, 0), datetime(2026, 12, 17, 0, 0)
    b = cargar_banco()
    revisar("carga 200 unidades, 40 solicitudes y 80 donantes",
            (len(b.unidades), len(b.solicitudes), len(b.donantes)), (200, 40, 80))
    revisar("9 unidades O- útiles antes de procesar",
            {str(g): n for g, n in b.stock_disponible(tarde.date()).items()}["O-"], 9)
    procesadas = b.procesar_solicitudes()
    nuevas = [r for _, r in procesadas if not r.repetida]
    revisar("34 reservadas y 1 rechazada", dict(Counter(str(r.estado) for r in nuevas)), {"reservada": 34, "rechazada": 1})
    revisar("la rechazada es REQ-0031", [r.request_id for r in nuevas if str(r.estado) == "rechazada"], ["REQ-0031"])
    revisar("5 repetidas sin nueva reserva", sum(r.repetida for _, r in procesadas), 5)
    revisar("57 unidades reservadas", sum(len(r.unidades) for r in nuevas), 57)
    a = b.alertas(tarde)
    revisar("alertas de vencimiento", [x.unidad_id for x in a.por_vencer], ["U-1034", "U-1158"])
    revisar("alertas de stock", {str(x.grupo): (x.disponibles, x.minimo) for x in a.stock_bajo},
            {"O-": (0, 10), "O+": (18, 25), "A+": (5, 20), "A-": (3, 8), "B+": (1, 10), "B-": (0, 4),
             "AB+": (0, 4), "AB-": (0, 2)})
    revisar("sin reasignaciones durante el 16-12", len(a.reasignaciones), 0)
    revisar("convocatoria O- en orden", [d.donante_id for g, l in b.convocatoria(tarde).items() if str(g) == "O-" for d in l],
            ["D-63", "D-49", "D-57", "D-10", "D-58"])
    revisar("recomendación semanal", {str(r.grupo): r.pedir for r in b.recomendacion_semanal(tarde)},
            {"O-": 80, "O+": 84, "A+": 183, "A-": 26, "B+": 44, "B-": 25, "AB+": 18, "AB-": 2})
    revisar("73 cambios en el registro", len(b.registro_de_cambios()), 73)
    c = cargar_banco()
    c.procesar_solicitudes()
    revisar("14 reservas del CSV expiran a las 00:00 del 17-12", len(c.liberar_reservas_expiradas(medianoche)), 14)
    revisar("4 reasignaciones sugeridas",
            sorted((s.request_id, s.unidad_actual, s.unidad_sugerida) for s in c.alertas(medianoche).reasignaciones),
            [("REQ-0010", "U-1146", "U-1147"), ("REQ-0011", "U-1164", "U-1088"),
             ("REQ-0025", "U-1005", "U-1037"), ("REQ-0029", "U-1079", "U-1076")])
    c.reasignar("U-1005", "U-1037", medianoche)
    revisar("reasignar libera la O- y conserva la reserva",
            (str(c.unidad("U-1005").estado), c.unidad("U-1037").reservada_para), ("disponible", "REQ-0025"))


def defensa():
    from banco_sangre.banco import BancoDeSangre
    from banco_sangre.modelos import Componente, GrupoSanguineo, Solicitud, Umbrales, Unidad
    ahora, o_neg = datetime(2026, 12, 16, 9, 0), GrupoSanguineo.desde_texto(" o - ")
    unidades = [Unidad(f"U-{i}", o_neg, Componente.GLOBULOS_ROJOS, date(2026, 12, 10)) for i in range(12)]
    b = BancoDeSangre(unidades, [], [], [], Umbrales({}, {}), {})
    pedido = Solicitud("REQ-30", 999003, "PAC-1", 7, o_neg, Componente.GLOBULOS_ROJOS, 30, ahora)
    r = b.solicitar(pedido, ahora)
    revisar("30 O- con 12: parcial, 12 reservadas, faltan 18", (str(r.estado), len(r.unidades), r.faltan), ("parcial", 12, 18))
    r = b.solicitar(pedido, datetime(2026, 12, 17, 9, 0))
    revisar("reenvío a las 24 horas: expirada y sin unidades", (str(r.estado), r.unidades, r.repetida), ("expirada", (), True))


def menu():
    def correr(entradas, *opciones):
        r = subprocess.run([sys.executable, "-B", "main.py", *opciones], cwd=SOL, capture_output=True, text=True,
                           input="\n".join(entradas) + "\n", timeout=60)
        return r.returncode, r.stdout, r.stderr
    vistas = ["1", "2", "3", "4", "5", "9", "11", "12", "13"]
    codigo, salida, error = correr(vistas + ["d"] + vistas + ["0"])
    revisar("todas las vistas en resumen y detalle", (codigo, error), (0, ""))
    codigo, salida, error = correr(["6", "PAC-900", "req-m001", "0-", "pac-900", "0-", " o- ", "dos", "1", "0"])
    revisar("la solicitud se recupera de campos mal escritos", (codigo, error, "REQ-M001" in salida and "U-1102" in salida),
            (0, "", True))
    codigo, salida, error = correr(["7", "1", "1", "2026-12-16", "0"])
    revisar("la donación calcula su vencimiento", (codigo, "U-1201" in salida and "2027-01-27" in salida), (0, True))


def documento():
    t = (SOL / "README.md").read_text(encoding="utf-8")
    titulos = "\n".join(l for l in t.splitlines() if l.startswith("#"))
    revisar("secciones del README", [s for s in SECCIONES if s not in titulos], [])
    revisar("README sin guiones largos, emojis ni pendientes",
            re.findall("[\u2014\u2600-\u27bf\U0001f300-\U0001faff]|\\(pendiente\\)|TODO", t), [])
    revisar("README nombra R1 a R8", [f"R{i}" for i in range(1, 9) if f"R{i}" not in t], [])
    codigo = "\n".join(p.read_text(encoding="utf-8") for p in (SOL / "tests").rglob("*.py"))
    citadas = set(re.findall(r"`(test_\w+)`", t))
    revisar("las pruebas citadas existen", sorted(n for n in citadas if f"def {n}(" not in codigo), [])
    textos = [p for p in SOL.rglob("*") if p.is_file() and "datos" not in p.relative_to(SOL).parts
              and p.suffix in (".py", ".md", ".txt", ".ini")]
    personales = r"/home/\w+|/Users/\w+|[\w.]+@[\w-]+\.\w+"
    revisar("sin correos ni rutas personales", [p.name for p in textos if re.search(personales, p.read_text(encoding="utf-8"))], [])


sys.path.insert(0, str(SOL))
for nombre, funcion in [("Estructura", estructura), ("Pruebas", pruebas), ("Datos reales", datos_reales),
                        ("Defensa", defensa), ("Menú", menu), ("README", documento)]:
    grupo_de_revisiones(nombre, funcion)
print("\n== Limpieza")
revisar("sin carpetas de caché", [p.name for p in SOL.rglob("*") if p.name in ("__pycache__", ".pytest_cache")], [])
estado = "COMPLETA" if all(resultados) else "INCOMPLETA"
print(f"\nVERIFICACION {estado}: {sum(resultados)} de {len(resultados)}")
sys.exit(0 if all(resultados) else 1)
