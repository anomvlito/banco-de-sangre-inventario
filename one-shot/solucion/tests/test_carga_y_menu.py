import shutil

import pytest
from conftest import DATOS

from banco_sangre.carga import cargar_banco
from banco_sangre.cli import main
from banco_sangre.excepciones import ErrorDeCarga


@pytest.mark.parametrize("archivo, linea, texto", [
    ("unidades.csv", 3, "U-1002,0-,globulos_rojos,2026-12-03,disponible"),
    ("unidades.csv", 3, "U-1002,O+,globulos_rojos,2026-13-03,disponible"),
    ("unidades.csv", 3, "U-1002,O+,globulos_rojos,2026-12-03,perdida"),
    ("unidades.csv", 3, "U-1002,O+,globulos_rojos"),
    ("unidades.csv", 3, "U-1001,O+,globulos_rojos,2026-12-03,disponible"),
    ("donantes.csv", 2, "D-1,O+,2026-08-22,quizas"),
    ("establecimientos.csv", 2, "999003,Hospital,99,13101,11"),
    ("solicitudes.jsonl", 1, "{"),
    ("solicitudes.jsonl", 2, "[]"),
    ("solicitudes.jsonl", 2, "{}"),
])
def test_fila_mala_informa_archivo_y_linea(tmp_path, archivo, linea, texto):
    carpeta = tmp_path / "datos"
    shutil.copytree(DATOS, carpeta)
    lineas = (carpeta / archivo).read_text(encoding="utf-8").splitlines()
    lineas[linea - 1] = texto
    (carpeta / archivo).write_text("\n".join(lineas) + "\n", encoding="utf-8")
    with pytest.raises(ErrorDeCarga, match=f"{archivo}, línea {linea}:"):
        cargar_banco(carpeta)


def test_carpeta_inexistente_es_error_de_carga(tmp_path):
    with pytest.raises(ErrorDeCarga):
        cargar_banco(tmp_path / "nada")


@pytest.fixture
def usar_menu(monkeypatch, capsys):
    def correr(entradas, *opciones):
        respuestas = iter(entradas)

        def responder(_):
            try:
                return next(respuestas)
            except StopIteration:
                raise EOFError from None

        monkeypatch.setattr("builtins.input", responder)
        assert main(list(opciones)) == 0
        return capsys.readouterr().out
    return correr


def test_menu_solicita_con_id_por_defecto_y_transfunde(usar_menu):
    salida = usar_menu(["6", "", "PAC-900", "1", "1", "8", "U-9", "u-1102", "0"])
    assert "REQ-M001  reservada  U-1102" in salida
    assert "no existe la unidad U-9" in salida
    assert "U-1102  O-  globulos_rojos  vence 2026-12-20  transfundida" in salida


def test_menu_vacio_cancela_sin_cambios(usar_menu):
    salida = usar_menu(["6", "", "PAC-900", "", "13", "0"])
    assert "Operación cancelada" in salida
    assert "Cambios de estado: 0" in salida


def test_menu_conserva_los_campos_buenos_de_la_donacion(usar_menu):
    salida = usar_menu(["7", "9", "O-", "sangre", "globulos_rojos", "16-12-2026", "2026-12-17", "2026-12-16", "0"])
    assert salida.count("Dato no válido") == 4
    assert "U-1201  O-  globulos_rojos  vence 2027-01-27  disponible" in salida


def test_menu_confirma_una_reasignacion(usar_menu):
    salida = usar_menu(["5", "10", "x", "1", "0"], "--ahora", "2026-12-17 00:00")
    assert "Número de" not in salida
    assert "no es una de las sugerencias numeradas" in salida
    assert "U-1037  B-  globulos_rojos  vence 2026-12-23  reservada  para REQ-0025" in salida


def test_menu_opcion_desconocida_y_fin_de_entrada(usar_menu):
    assert "Opción no válida" in usar_menu(["99"])


def test_solo_cargar_no_abre_el_menu(usar_menu):
    salida = usar_menu([], "--solo-cargar")
    assert "200 unidades, 40 solicitudes, 80 donantes" in salida
    assert "Opción" not in salida
